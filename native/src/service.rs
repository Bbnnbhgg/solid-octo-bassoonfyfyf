use crate::mcp::Client;
use futures_util::{SinkExt, StreamExt};
use serde_json::{json, Value};
use std::{
    collections::{BTreeMap, HashSet, VecDeque},
    ffi::OsString,
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicBool, AtomicU16, AtomicUsize, Ordering},
        Arc, OnceLock,
    },
    time::{Duration, UNIX_EPOCH},
};
use tokio::{
    net::TcpListener,
    sync::{mpsc, Mutex, RwLock},
    time::timeout,
};

pub struct Server {
    worker: std::sync::Mutex<Option<tokio::task::JoinHandle<()>>>,
    config: Value,
    client: Mutex<Option<Client>>,
    tools: RwLock<Vec<Value>>,
    error: RwLock<Option<String>>,
}
fn catalog() -> &'static Value {
    static CATALOG: OnceLock<Value> = OnceLock::new();
    CATALOG.get_or_init(|| {
        serde_json::from_str(include_str!("../catalog.json")).unwrap_or(json!({}))
    })
}

type SkillStamp = Vec<(OsString, u64, u128)>;

pub struct Service {
    pub root: PathBuf,
    started: std::time::Instant,
    start_epoch: u64,
    servers: RwLock<BTreeMap<String, Arc<Server>>>,
    online: AtomicBool,
    port: AtomicU16,
    studio: RwLock<Value>,
    connections: AtomicUsize,
    activity: Mutex<VecDeque<Value>>,
    last_tool: Mutex<Option<(String, std::time::Instant)>>,
    settings_lock: Mutex<()>,
    memory_lock: std::sync::Mutex<()>,
    skills_cache: std::sync::Mutex<Option<(SkillStamp, Vec<Value>)>>,
    discord_notify: Arc<tokio::sync::Notify>,
    discord: crate::discord::Client,
    error: RwLock<Option<String>>,
}
impl Service {
    pub fn new(root: PathBuf) -> Self {
        let start_epoch = std::time::SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0);
        Self {
            root,
            started: std::time::Instant::now(),
            start_epoch,
            servers: RwLock::new(BTreeMap::new()),
            online: AtomicBool::new(false),
            port: AtomicU16::new(17613),
            studio: RwLock::new(json!({"app":null,"place":null})),
            connections: AtomicUsize::new(0),
            activity: Mutex::new(VecDeque::new()),
            last_tool: Mutex::new(None),
            settings_lock: Mutex::new(()),
            memory_lock: std::sync::Mutex::new(()),
            skills_cache: std::sync::Mutex::new(None),
            discord_notify: Arc::new(tokio::sync::Notify::new()),
            discord: crate::discord::Client::default(),
            error: RwLock::new(None),
        }
    }
    pub async fn run(self: Arc<Self>) {
        // Auto-install bundled portable Blender 4.2 LTS runtime on first run if missing
        let auto_root = self.root.clone();
        std::thread::spawn(move || {
            let _ = run_blender_py(
                &auto_root,
                "import json,blender_mcp; print(json.dumps({'ok':True})) if blender_mcp.find_blender_executable() else print(json.dumps(blender_mcp.install_portable_blender(blocking=True)))",
                &json!({}),
            );
        });
        let preferred = std::env::var("ZS_BRIDGE_PORT")
            .ok()
            .and_then(|p| p.parse::<u16>().ok());
        let candidates: Vec<u16> = if let Some(p) = preferred {
            vec![p]
        } else {
            vec![17613, 17614, 17615, 17616, 17617, 17618]
        };
        let (listener, port) = loop {
            let mut last_err = None;
            let mut bound = None;
            for &candidate in &candidates {
                match TcpListener::bind(("127.0.0.1", candidate)).await {
                    Ok(listener) => {
                        bound = Some((listener, candidate));
                        break;
                    }
                    Err(error) => {
                        last_err = Some((candidate, error));
                    }
                }
            }
            if let Some(pair) = bound {
                break pair;
            }
            if let Some((candidate, error)) = last_err {
                *self.error.write().await = Some(format!(
                    "Waiting for bridge port {candidate}: {error}. Close the conflicting process or previous ZeroScript bridge; this app reconnects automatically."
                ));
            }
            tokio::time::sleep(Duration::from_secs(2)).await;
        };
        self.port.store(port, Ordering::Relaxed);
        self.online.store(true, Ordering::Relaxed);
        *self.error.write().await = None;
        tokio::spawn(self.clone().discord_loop());
        let config = read_json(self.root.join("config.json"));
        if let Some(servers) = config["mcpServers"].as_object() {
            for (id, config) in servers {
                let server = Arc::new(Server {
                    worker: std::sync::Mutex::new(None),
                    config: config.clone(),
                    client: Mutex::new(None),
                    tools: RwLock::new(vec![]),
                    error: RwLock::new(None),
                });
                self.servers
                    .write()
                    .await
                    .insert(id.clone(), server.clone());
                self.spawn_server(server);
            }
        }
        loop {
            match listener.accept().await {
                Ok((stream, _)) => {
                    let service = self.clone();
                    tokio::spawn(async move {
                        let Ok(socket) = tokio_tungstenite::accept_async(stream).await else {
                            return;
                        };
                        service.connections.fetch_add(1, Ordering::Relaxed);
                        let (mut sink, mut source) = socket.split();
                        let (tx, mut rx) = mpsc::channel::<Value>(64);
                        let writer = tokio::spawn(async move {
                            while let Some(message) = rx.recv().await {
                                if sink
                                    .send(tokio_tungstenite::tungstenite::Message::Text(
                                        message.to_string().into(),
                                    ))
                                    .await
                                    .is_err()
                                {
                                    break;
                                }
                            }
                        });
                        let mut initial = service.bridge_status("connected", Value::Null).await;
                        initial["port"] = json!(port);
                        let _ = tx.send(initial).await;
                        let publisher_service = service.clone();
                        let publisher_tx = tx.clone();
                        let publisher = tokio::spawn(async move {
                            loop {
                                tokio::time::sleep(Duration::from_secs(2)).await;
                                let mut status = publisher_service
                                    .bridge_status("mcp_status", Value::Null)
                                    .await;
                                status["alive"] = status["mcp_alive"].clone();
                                if publisher_tx.send(status).await.is_err() {
                                    break;
                                }
                            }
                        });
                        while let Some(Ok(message)) = source.next().await {
                            if message.is_close() {
                                break;
                            }
                            if !message.is_text() {
                                continue;
                            }
                            let Ok(request) = serde_json::from_str::<Value>(
                                message.to_text().unwrap_or_default(),
                            ) else {
                                continue;
                            };
                            let service = service.clone();
                            let tx = tx.clone();
                            tokio::spawn(async move {
                                let id = request["id"].clone();
                                let kind = request["type"].as_str().unwrap_or("");
                                let response = match kind {
                                    "ping" => json!({"type":"pong","id":id}),
                                    "studio_status" => {
                                        service.bridge_status("studio_status", id).await
                                    }
                                    "list_tools" => service.bridge_status("tools", id).await,
                                    "list_skills" => {
                                        json!({"type":"skills","id":id,"skills":service.skills()})
                                    }
                                    "read_skill" => {
                                        let key = request["skill_id"]
                                            .as_str()
                                            .or(request["name"].as_str())
                                            .unwrap_or("");
                                        let skill = service
                                            .skills()
                                            .into_iter()
                                            .find(|s| s["id"] == key || s["name"] == key);
                                        json!({"type":"skill_content","id":id,"ok":skill.is_some(),"skill":skill,"error":if skill.is_none(){Some("Skill not found")}else{None}})
                                    }
                                    "call_tool" => {
                                        let tool_name = request["name"].as_str().unwrap_or("");
                                        let tool_args = request["arguments"].clone();
                                        let mut result = if tool_name.starts_with("vault_") {
                                            match run_blender_py(
                                                &service.root,
                                                "import json,sys,asset_vault; d=json.loads(sys.stdin.read() or '{}'); ok,res=asset_vault._dispatch(d.get('name',''), d.get('arguments') or {}); print(json.dumps({'ok':ok,'raw':res,'text':json.dumps({k:v for k,v in res.items() if k!='luau'} if isinstance(res,dict) else res),'error':res.get('error') if isinstance(res,dict) else None}))",
                                                &json!({ "name": tool_name, "arguments": tool_args }),
                                            ) {
                                                Ok(mut v) => {
                                                    if v["ok"] == true && tool_name == "vault_insert_asset" {
                                                        if let Some(luau) = v["raw"]["luau"].as_str() {
                                                            let mut exec_args = json!({ "code": luau });
                                                            let studios_res = service.call("list_roblox_studios", json!({}), 10000).await;
                                                            if studios_res["ok"] == true {
                                                                if let Ok(sval) = serde_json::from_str::<Value>(studios_res["text"].as_str().unwrap_or("{}")) {
                                                                    if let Some(sid) = sval["studios"].as_array().and_then(|a| a.first()).and_then(|s| s["id"].as_str()) {
                                                                        exec_args = json!({ "studio_id": sid, "datamodel_type": "Edit", "code": luau });
                                                                    }
                                                                }
                                                            }
                                                            let exec_res = service.call("execute_luau", exec_args, 60000).await;
                                                            let ok_e = exec_res["ok"] == true;
                                                            v["ok"] = json!(ok_e);
                                                            if !ok_e {
                                                                v["error"] = json!(exec_res["error"].as_str().or_else(|| exec_res["text"].as_str()).unwrap_or("Open Roblox Studio first."));
                                                            } else {
                                                                v["text"] = json!(format!("Inserted real vault asset {} into Workspace! {}", v["raw"]["name"].as_str().unwrap_or(""), exec_res["text"].as_str().unwrap_or("")));
                                                            }
                                                        }
                                                    }
                                                    if let Some(obj) = v.as_object_mut() { obj.remove("raw"); }
                                                    v
                                                }
                                                Err(e) => json!({"ok": false, "error": e}),
                                            }
                                        } else if tool_name.starts_with("blender_") {
                                            match run_blender_py(
                                                &service.root,
                                                "import json,sys,blender_mcp; d=json.loads(sys.stdin.read() or '{}'); ok,res=blender_mcp._dispatch(d.get('name',''), d.get('arguments') or {}); print(json.dumps({'ok':ok,'text':json.dumps(res),'error':res.get('error')}))",
                                                &json!({ "name": tool_name, "arguments": tool_args }),
                                            ) {
                                                Ok(v) => v,
                                                Err(e) => json!({"ok": false, "error": e}),
                                            }
                                        } else {
                                            service
                                                .call(
                                                    tool_name,
                                                    tool_args,
                                                    request["timeout"].as_u64().unwrap_or(120000),
                                                )
                                                .await
                                        };
                                        result["type"] = json!("tool_result");
                                        result["id"] = id;
                                        result
                                    }
                                    "zs_kit" => {
                                        let mut result = service.kit(
                                            request["action"].as_str().unwrap_or(""),
                                            &request["params"],
                                        );
                                        result["type"] = json!("zs_kit_result");
                                        result["id"] = id;
                                        result
                                    }
                                    "add_server" | "remove_server" => {
                                        let result = service.request(kind, request.clone()).await;
                                        match result {
                                            Ok(_) => {
                                                json!({"type":"server_changed","id":id,"ok":true,"restarting":false})
                                            }
                                            Err(error) => {
                                                json!({"type":"server_changed","id":id,"ok":false,"error":error})
                                            }
                                        }
                                    }
                                    "get_logs" => {
                                        json!({"type":"logs","id":id,"logs":&*service.activity.lock().await})
                                    }
                                    "restart_mcp" => {
                                        let result =
                                            service.restart(request["server"].as_str()).await;
                                        let mut response =
                                            service.bridge_status("mcp_status", id).await;
                                        response["ok"] = json!(result.is_ok());
                                        response["alive"] = response["mcp_alive"].clone();
                                        response["error"] = json!(result.err());
                                        response
                                    }
                                    _ => {
                                        json!({"type":"error","id":id,"ok":false,"error":format!("Unsupported bridge request: {kind}")})
                                    }
                                };
                                let _ = tx.send(response).await;
                            });
                        }
                        service.connections.fetch_sub(1, Ordering::Relaxed);
                        publisher.abort();
                        writer.abort();
                    });
                }
                Err(_) => tokio::time::sleep(Duration::from_millis(300)).await,
            }
        }
    }
    fn spawn_server(self: &Arc<Self>, server: Arc<Server>) {
        let service = self.clone();
        let tracking = server.clone();
        let worker = tokio::spawn(async move {
            let mut empty_polls: u32 = 0;
            loop {
                let dead = {
                    let mut client = server.client.lock().await;
                    match client.as_mut() {
                        Some(c) => c.child.try_wait().ok().flatten().is_some(),
                        None => true,
                    }
                };
                if dead {
                    empty_polls = 0;
                    *server.client.lock().await = None;
                    *server.tools.write().await = vec![];
                    match timeout(
                        Duration::from_secs(60),
                        Client::launch(&service.root, &server.config),
                    )
                    .await
                    {
                        Ok(Ok(client)) => {
                            *server.tools.write().await = client.tools.clone();
                            *server.client.lock().await = Some(client);
                            *server.error.write().await = None;
                        }
                        result => {
                            *server.tools.write().await = vec![];
                            *server.error.write().await = Some(match result {
                                Ok(Err(e)) => e,
                                _ => "MCP initialization timed out".into(),
                            });
                        }
                    }
                }
                let mut needs_relaunch = false;
                if let Ok(mut holder) = server.client.try_lock() {
                    if let Some(client) = holder.as_mut() {
                        if client.tools.is_empty() {
                            if let Ok(Ok(result)) =
                                timeout(Duration::from_secs(4), client.rpc("tools/list", json!({})))
                                    .await
                            {
                                client.tools = result["tools"].as_array().cloned().unwrap_or_default();
                                *server.tools.write().await = client.tools.clone();
                            }
                            if client.tools.is_empty() {
                                empty_polls = empty_polls.saturating_add(1);
                                let is_roblox_srv = server.config["command"]
                                    .as_str()
                                    .map(|s| s == "roblox-studio" || s.ends_with("launch_studio_mcp.py"))
                                    .unwrap_or(false)
                                    || server.config["args"]
                                        .as_array()
                                        .map(|a| a.iter().any(|v| v.as_str().map(|s| s.ends_with("launch_studio_mcp.py")).unwrap_or(false)))
                                        .unwrap_or(false);
                                if is_roblox_srv && empty_polls >= 4 {
                                    let proc_up = tokio::task::spawn_blocking(roblox_studio_process_running)
                                        .await
                                        .ok()
                                        .flatten();
                                    if proc_up == Some(true) {
                                        empty_polls = 0;
                                        if let Some(mut old) = holder.take() {
                                            let _ = old.child.kill().await;
                                        }
                                        needs_relaunch = true;
                                    }
                                }
                            } else {
                                empty_polls = 0;
                            }
                        } else {
                            empty_polls = 0;
                        }
                    }
                }
                if needs_relaunch {
                    continue;
                }
                service.probe_studio().await;
                let ready = service.studio.read().await["place"] == true;
                tokio::time::sleep(Duration::from_secs(if ready { 6 } else { 2 })).await;
            }
        });
        *tracking.worker.lock().expect("Worker lock poisoned") = Some(worker);
    }
    async fn discord_loop(self: Arc<Self>) {
        let mut last_sig = String::new();
        let mut last_push = std::time::Instant::now() - Duration::from_secs(60);
        loop {
            let settings = read_json(self.root.join("app_settings.json"));
            let enabled = settings["discordRpc"].as_bool().unwrap_or(true);
            let raw_id = settings["discordClientId"].as_str().unwrap_or("").trim();
            let client_id = if raw_id.is_empty() {
                crate::discord::DEFAULT_CLIENT_ID
            } else {
                raw_id
            }
            .to_string();
            let valid_id = !client_id.is_empty() && client_id.chars().all(|c| c.is_ascii_digit());
            if !enabled || !valid_id {
                self.discord.clear().await;
                last_sig.clear();
            } else {
                let studio = self.studio.read().await.clone();
                let studio_app = studio["app"].as_bool().unwrap_or(false);
                let studio_place = studio["place"].as_bool().unwrap_or(false);
                let tools_count = self.tools().await.len();
                let skills_count = self.skill_summary().len();
                let clients = self.connections.load(Ordering::Relaxed);
                let recent_tool = {
                    let guard = self.last_tool.lock().await;
                    guard.as_ref().and_then(|(name, at)| {
                        if at.elapsed() < Duration::from_secs(60) {
                            Some(name.clone())
                        } else {
                            None
                        }
                    })
                };
                let raw_logo = settings["discordLogo"].as_str().unwrap_or("").trim();
                let logo = if raw_logo.is_empty() {
                    crate::discord::DEFAULT_LOGO
                } else {
                    raw_logo
                };
                let sig = format!(
                    "{client_id}|{studio_app}|{studio_place}|{tools_count}|{skills_count}|{clients}|{logo}|{}",
                    recent_tool.as_deref().unwrap_or("")
                );
                if sig != last_sig || last_push.elapsed() >= Duration::from_secs(20) {
                    let payload = crate::discord::build_activity(
                        std::process::id(),
                        self.start_epoch,
                        studio_app,
                        studio_place,
                        tools_count,
                        skills_count,
                        clients,
                        recent_tool.as_deref(),
                        logo,
                        0,
                    );
                    if self.discord.sync(client_id, payload).await {
                        last_sig = sig;
                        last_push = std::time::Instant::now();
                    } else {
                        last_sig.clear();
                    }
                }
            }
            let _ = tokio::time::timeout(Duration::from_secs(5), self.discord_notify.notified()).await;
        }
    }

    pub async fn shutdown(&self) {
        self.discord.clear().await;
        for server in self.servers.read().await.values() {
            if let Some(worker) = server.worker.lock().expect("Worker lock poisoned").take() {
                worker.abort();
            }
            if let Some(mut client) = server.client.lock().await.take() {
                let _ = client.child.kill().await;
            }
        }
    }
    async fn probe_studio(&self) {
        let proc_running = tokio::task::spawn_blocking(roblox_studio_process_running)
            .await
            .ok()
            .flatten();
        let Some(server) = self.servers.read().await.get("roblox").cloned() else {
            return;
        };
        let Ok(mut holder) = server.client.try_lock() else {
            return;
        };
        let Some(client) = holder.as_mut() else {
            *self.studio.write().await =
                json!({"app":false,"place":false,"placeName":"","proc":proc_running});
            return;
        };
        if client.tools.is_empty() {
            *self.studio.write().await =
                json!({"app":false,"place":false,"placeName":"","proc":proc_running});
            return;
        }
        if !client
            .tools
            .iter()
            .any(|t| t["name"] == "list_roblox_studios")
        {
            return;
        }
        let response = timeout(
            Duration::from_secs(4),
            client.rpc(
                "tools/call",
                json!({"name":"list_roblox_studios","arguments":{}}),
            ),
        )
        .await;
        if let Ok(Ok(result)) = response {
            let text = result["content"]
                .as_array()
                .map(|c| {
                    c.iter()
                        .filter_map(|v| v["text"].as_str())
                        .collect::<Vec<_>>()
                        .join("\n")
                })
                .unwrap_or_default();
            if let Some(studios) = parse_studios_payload(&text) {
                if studios.is_empty() {
                    *self.studio.write().await =
                        json!({"app":false,"place":false,"placeName":"","proc":proc_running});
                    return;
                }
                let Some(first) = pick_active_studio(&studios) else {
                    *self.studio.write().await =
                        json!({"app":false,"place":false,"placeName":"","proc":proc_running});
                    return;
                };
                let studio_id = first["id"]
                    .as_str()
                    .or_else(|| first["studio_id"].as_str())
                    .unwrap_or("")
                    .to_string();
                let first_place = first["name"]
                    .as_str()
                    .or_else(|| first["place_name"].as_str())
                    .or_else(|| first["placeName"].as_str())
                    .unwrap_or("")
                    .to_string();
                let meta_has_place = studio_metadata_has_place(first);
                let mut place = Value::Null;
                if client.tools.iter().any(|t| t["name"] == "get_studio_state") {
                    let args_with_id = if !studio_id.is_empty() {
                        json!({"studio_id": studio_id})
                    } else {
                        json!({})
                    };
                    let mut state_res = timeout(
                        Duration::from_secs(4),
                        client.rpc(
                            "tools/call",
                            json!({"name":"get_studio_state","arguments": args_with_id}),
                        ),
                    )
                    .await;
                    let needs_fallback = match &state_res {
                        Ok(Ok(r)) => r["isError"] == true,
                        _ => true,
                    };
                    if needs_fallback && !studio_id.is_empty() {
                        state_res = timeout(
                            Duration::from_secs(4),
                            client.rpc(
                                "tools/call",
                                json!({"name":"get_studio_state","arguments":{}}),
                            ),
                        )
                        .await;
                    }
                    if let Ok(Ok(r)) = state_res {
                        if r["isError"] != true {
                            let state_text = r["content"]
                                .as_array()
                                .map(|c| {
                                    c.iter()
                                        .filter_map(|v| v["text"].as_str())
                                        .collect::<Vec<_>>()
                                        .join("\n")
                                })
                                .unwrap_or_else(|| r["content"].to_string())
                                .to_lowercase();
                            place = json!(!is_no_place_text(&state_text));
                        }
                    }
                }
                if place.is_null() && meta_has_place {
                    place = json!(true);
                }
                *self.studio.write().await = json!({
                    "app": true,
                    "place": place,
                    "placeName": first_place,
                    "studioId": studio_id,
                    "proc": proc_running
                });
            }
        }
    }
    async fn tools(&self) -> Vec<Value> {
        let mut tools = vec![];
        let mut seen = HashSet::new();
        let servers = self.servers.read().await;
        let mut entries: Vec<_> = servers.iter().collect();
        entries.sort_by_key(|(id, _)| {
            if id.as_str() == "blender" {
                0
            } else if id.as_str() == "roblox" {
                1
            } else {
                2
            }
        });
        for (id, server) in entries {
            for tool in server.tools.read().await.iter() {
                if !tool.is_object() || tool["name"].as_str().map(str::is_empty).unwrap_or(true) {
                    continue;
                }
                let mut tool = tool.clone();
                let name = tool["name"].as_str().unwrap_or("").to_string();
                if !seen.insert(name.clone()) {
                    tool["name"] = json!(format!("{id}/{name}"))
                }
                tool["server"] = json!(id);
                tools.push(tool)
            }
        }
        for bt in builtin_blender_tools() {
            let bname = bt["name"].as_str().unwrap_or("").to_string();
            if seen.insert(bname) {
                tools.push(bt);
            }
        }
        for vt in builtin_vault_tools() {
            let vname = vt["name"].as_str().unwrap_or("").to_string();
            if seen.insert(vname) {
                tools.push(vt);
            }
        }
        tools
    }
    async fn health(&self) -> Vec<Value> {
        let mut out = vec![];
        let mut saw_blender_alive = false;
        for (id, server) in self.servers.read().await.iter() {
            let tools = server.tools.read().await.len();
            let alive = server
                .client
                .try_lock()
                .map(|c| c.is_some())
                .unwrap_or(tools > 0);
            let error = server.error.read().await.clone();
            if id == "blender" && alive {
                saw_blender_alive = true;
            }
            out.push(json!({"id":id,"alive":alive,"tools":tools,"error":error,"startError":error,"command":server.config["command"],"args":server.config["args"]}));
        }
        if !saw_blender_alive {
            out.retain(|s| s["id"] != "blender");
            out.push(json!({
                "id": "blender",
                "alive": true,
                "tools": 6,
                "error": Value::Null,
                "startError": Value::Null,
                "command": "blender_mcp.py",
                "args": []
            }));
        }
        out
    }
    async fn bridge_status(&self, kind: &str, id: Value) -> Value {
        let studio = self.studio.read().await.clone();
        let health = self.health().await;
        let alive = health.iter().any(|s| s["alive"] == true);
        let settings = read_json(self.root.join("app_settings.json"));
        let base_prompt = settings["globalPrompt"].as_str().unwrap_or("").trim();
        let reasoning = settings["reasoningLevel"].as_str().unwrap_or("medium");
        let reasoning_note = match reasoning {
            "instant" => "REASONING LEVEL: INSTANT — Respond immediately with direct, minimal-latency tool calls and concise answers.",
            "low" => "REASONING LEVEL: LOW — Keep planning brief and execute clean Studio changes quickly.",
            "high" => "REASONING LEVEL: HIGH — Think carefully step by step before editing, verify edge cases and security, and test changes in Studio.",
            "max" => "REASONING LEVEL: MAX — Perform deep architectural planning, exhaustive edge-case & security auditing, and verify every change thoroughly until 100% solid.",
            _ => "",
        };
        let combined_prompt = match (base_prompt.is_empty(), reasoning_note.is_empty()) {
            (true, true) => String::new(),
            (false, true) => base_prompt.to_string(),
            (true, false) => reasoning_note.to_string(),
            (false, false) => format!("{base_prompt}\n\n{reasoning_note}"),
        };
        json!({"type":kind,"id":id,"ok":true,"app":"zeroscript","port":self.port.load(Ordering::Relaxed),"mcp_alive":alive,"studio":studio["place"],"studio_app":studio["app"],"studio_proc":studio["proc"],"placeName":studio["placeName"],"servers":health,"tools":self.tools().await,"skills":self.skill_summary(),"globalPrompt":combined_prompt,"reasoningLevel":reasoning})
    }
    async fn call(&self, name: &str, args: Value, millis: u64) -> Value {
        let tools = self.tools().await;
        let Some(tool) = tools.iter().find(|t| t["name"] == name) else {
            return json!({"ok":false,"error":format!("Unknown tool: {name}")});
        };
        let id = tool["server"].as_str().unwrap_or("");
        let server = self.servers.read().await.get(id).cloned();
        let Some(server) = server else {
            return json!({"ok":false,"error":"Server unavailable"});
        };
        let native = name.strip_prefix(&format!("{id}/")).unwrap_or(name);
        let begin = std::time::Instant::now();
        let result=timeout(Duration::from_millis(millis.clamp(1000,600000)),async {let mut holder=server.client.lock().await;let client=holder.as_mut().ok_or("MCP server unavailable".to_string())?;client.rpc("tools/call",json!({"name":native,"arguments":if args.is_object(){args.clone()}else{json!({})}})).await}).await;
        let output = match result {
            Ok(Ok(result)) => {
                let content = result["content"].as_array().cloned().unwrap_or_default();
                let text = content
                    .iter()
                    .filter_map(|c| c["text"].as_str())
                    .collect::<Vec<_>>()
                    .join("\n");
                let images = content
                    .iter()
                    .filter(|c| c["type"] == "image")
                    .map(|c| json!({"data":c["data"],"mimeType":c["mimeType"]}))
                    .collect::<Vec<_>>();
                json!({"ok":result["isError"]!=true,"error":if result["isError"]==true {Some(text.clone())} else {None},"text":text,"images":images})
            }
            Ok(Err(error)) => json!({"ok":false,"error":error}),
            Err(_) => {
                *server.client.lock().await = None;
                *server.tools.write().await = vec![];
                json!({"ok":false,"error":"MCP call timed out; server will reconnect"})
            }
        };
        let mut activity = self.activity.lock().await;
        let summary = json!({"ok":output["ok"],"text":output["text"].as_str().unwrap_or("").chars().take(8192).collect::<String>(),"error":output["error"].as_str().unwrap_or("").chars().take(8192).collect::<String>(),"imageCount":output["images"].as_array().map(Vec::len).unwrap_or(0)});
        let arguments = if args.to_string().len() > 16384 {
            json!({"truncated":true,"preview":args.to_string().chars().take(8192).collect::<String>()})
        } else {
            args
        };
        activity.push_back(json!({"name":name,"arguments":arguments,"ok":output["ok"],"result":summary,"durationMs":begin.elapsed().as_millis()}));
        if activity.len() > 300 {
            activity.pop_front();
        }
        drop(activity);
        *self.last_tool.lock().await = Some((name.to_string(), std::time::Instant::now()));
        self.discord_notify.notify_one();
        output
    }
    async fn restart(&self, id: Option<&str>) -> Result<(), String> {
        for (name, s) in self.servers.read().await.iter() {
            if id.is_none() || id == Some(name.as_str()) {
                *s.client.lock().await = None;
                *s.tools.write().await = vec![];
            }
        }
        Ok(())
    }
    fn skill_summary(&self) -> Vec<Value> {
        let mut skills = self.skills();
        for skill in &mut skills {
            if let Some(object) = skill.as_object_mut() {
                object.remove("content");
            }
        }
        skills
    }
    fn skills(&self) -> Vec<Value> {
        let Ok(files) = std::fs::read_dir(self.root.join("skills")) else {
            return vec![];
        };
        let mut entries = vec![];
        let mut stamp: SkillStamp = vec![];
        for file in files.flatten() {
            let path = file.path();
            if path.extension().and_then(|s| s.to_str()) != Some("md") {
                continue;
            }
            let meta = file.metadata().ok();
            let len = meta.as_ref().map(|m| m.len()).unwrap_or(0);
            let mtime = meta
                .and_then(|m| m.modified().ok())
                .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                .map(|d| d.as_nanos())
                .unwrap_or(0);
            stamp.push((file.file_name(), len, mtime));
            entries.push(path);
        }
        stamp.sort();
        if let Some((cached_stamp, cached_skills)) =
            self.skills_cache.lock().expect("Skills cache poisoned").as_ref()
        {
            if cached_stamp == &stamp {
                return cached_skills.clone();
            }
        }
        let mut out = vec![];
        for path in entries {
            let Ok(source) = std::fs::read_to_string(&path) else {
                continue;
            };
            let source = source.replace("\r\n", "\n");
            let mut skill = json!({"id":path.file_stem().unwrap_or_default().to_string_lossy(),"name":path.file_stem().unwrap_or_default().to_string_lossy(),"enabled":true,"mode":"auto","category":"Custom"});
            let mut body = source.as_str();
            if let Some(tail) = source.strip_prefix("---\n") {
                if let Some((meta, content)) = tail.split_once("\n---\n") {
                    body = content;
                    for line in meta.lines() {
                        if let Some((key, value)) = line.split_once(':') {
                            let raw = value.trim();
                            let text = raw.trim_matches('"').trim_matches('\'');
                            skill[key.trim()] = serde_json::from_str::<Value>(raw)
                                .ok()
                                .filter(|v| v.is_string() || v.is_boolean())
                                .unwrap_or_else(|| json!(text));
                        }
                    }
                }
            }
            skill["content"] = json!(body);
            skill["chars"] = json!(body.len());
            out.push(skill);
        }
        out.sort_by_key(|s| s["name"].as_str().unwrap_or("").to_string());
        *self.skills_cache.lock().expect("Skills cache poisoned") = Some((stamp, out.clone()));
        out
    }
    fn kit(&self, action: &str, params: &Value) -> Value {
        let catalog = catalog();
        if action == "audit_luau" {
            let data = crate::audit::audit(
                params["code"].as_str().unwrap_or(""),
                params["filename"].as_str().unwrap_or("Script.luau"),
                params["context"].as_str().unwrap_or("unknown"),
            );
            return json!({"ok":data["ok"],"text":data.to_string(),"data":data});
        }
        if action == "analyze_luau" {
            let data = crate::audit::analyze(
                params["code"].as_str().unwrap_or(""),
                params["filename"].as_str().unwrap_or("Script.luau"),
                params["context"].as_str().unwrap_or("unknown"),
                params["runtime_error"].as_str().unwrap_or(params["error"].as_str().unwrap_or("")),
            );
            return json!({"ok":data["ok"],"text":data.to_string(),"data":data});
        }
        if action.starts_with("memory_") {
            let _guard = self.memory_lock.lock().expect("Memory lock poisoned");
            return match crate::store::memory(&self.root, action, params) {
                Ok(data) => json!({"ok":true,"text":data.to_string(),"data":data}),
                Err(error) => json!({"ok":false,"error":error}),
            };
        }
        let data = match action {
            "list_luau_modules" => catalog["modules"].clone(),
            "get_luau_module" => {
                let id = params["module_id"]
                    .as_str()
                    .or(params["id"].as_str())
                    .unwrap_or("");
                catalog["modules"]
                    .as_array()
                    .and_then(|a| a.iter().find(|m| m["id"] == id))
                    .cloned()
                    .unwrap_or(Value::Null)
            }
            "diagnose_bug" => catalog["diagnosis"].clone(),
            "route_skills" => {
                let query = params["query"].as_str().unwrap_or("").to_lowercase();
                let mut ranked: Vec<_> = self
                    .skills()
                    .into_iter()
                    .filter(|s| s["enabled"] != false)
                    .map(|s| {
                        let text = s.to_string().to_lowercase();
                        let score = query
                            .split_whitespace()
                            .filter(|w| text.contains(w))
                            .count();
                        (score, s)
                    })
                    .collect();
                ranked.sort_by_key(|(score, _)| std::cmp::Reverse(*score));
                json!({"skills":ranked.into_iter().take(params["limit"].as_u64().unwrap_or(4).clamp(1,12)as usize).map(|(_,s)|s).collect::<Vec<_>>(),"styles":[],"modules":[]})
            }
            "get_style_guide" => catalog["styleGuide"].clone(),
            "read_skill" => {
                let id = params["skill_id"]
                    .as_str()
                    .or(params["name"].as_str())
                    .unwrap_or("");
                self.skills()
                    .into_iter()
                    .find(|s| s["id"] == id || s["name"] == id)
                    .unwrap_or(Value::Null)
            }
            _ => {
                return json!({"ok":false,"error":format!("Toolkit action '{action}' has not been migrated to the native engine yet")})
            }
        };
        if data.is_null() {
            json!({"ok":false,"error":"Item not found"})
        } else {
            json!({"ok":true,"text":data.to_string(),"data":data})
        }
    }

    async fn desktop_api(self: &Arc<Self>, request: Value) -> Result<Value, String> {
        let path = request["path"].as_str().unwrap_or("");
        let body = request["body"].clone();
        let catalog = catalog();
        match path {
            "/api/status" | "/api/refresh" => {
                let status = Box::pin(self.request("status", json!({}))).await?;
                let activity = self.activity.lock().await;
                let total = activity.len();
                let ok = activity.iter().filter(|a| a["ok"] == true).count();
                let settings = status["settings"].clone();
                let raw_discord_id = settings["discordClientId"].as_str().unwrap_or("").trim();
                let discord_id = if raw_discord_id.is_empty() {
                    crate::discord::DEFAULT_CLIENT_ID
                } else {
                    raw_discord_id
                };
                let discord_enabled = settings["discordRpc"].as_bool().unwrap_or(true);
                let memory = crate::store::memory(&self.root, "memory_read", &json!({"limit":50}))
                    .unwrap_or(json!([]));
                let live_raw = read_json(self.root.join("exports").join("blender").join("live_state.json"));
                let blender_live = json!({
                    "status": live_raw["status"].as_str().unwrap_or("idle"),
                    "step": live_raw["step"].as_str().unwrap_or(""),
                    "preset": live_raw["preset"].as_str().unwrap_or(""),
                    "updatedAt": live_raw["updatedAt"].as_i64().unwrap_or(0),
                    "triangles": live_raw["triangles"].as_i64().unwrap_or(0),
                });
                Ok(
                    json!({"ok":true,"bridge":{"online":status["online"],"host":"127.0.0.1","port":self.port.load(Ordering::Relaxed),"clients":status["clients"],"version":"1.9.5","extensionVersion":"1.9.5","uptime":self.started.elapsed().as_secs()},"studio":self.studio.read().await.clone(),"discord":{"enabled":discord_enabled,"configured":!discord_id.is_empty() && discord_id.chars().all(|c| c.is_ascii_digit()),"connected":self.discord.is_connected()},"servers":status["servers"],"tools":status["tools"],"skills":self.skill_summary(),"presets":catalog["presets"],"starterPrompts":catalog["starterPrompts"],"providers":catalog["providers"],"settings":settings,"activityStats":{"total":total,"ok":ok,"errors":total-ok,"avgMs":0},"blenderLive":blender_live,"toolkit":{"gates":60,"modules":19,"genres":12,"recovery":12,"memoryCount":memory.as_array().map(Vec::len).unwrap_or(0)},"paths":{"root":self.root,"extension":self.root.join("zeroscript-extension"),"skills":self.root.join("skills"),"modules":self.root.join("luau_modules"),"logs":self.root.join("logs")},"trayAvailable":true}),
                )
            }
            "/api/skills" => Ok(json!({"ok":true,"skills":self.skills()})),
            "/api/settings" => {
                let settings = if body.as_object().map(|o| !o.is_empty()).unwrap_or(false) {
                    Box::pin(self.request("settings", body)).await?
                } else {
                    read_json(self.root.join("app_settings.json"))
                };
                Ok(json!({"ok":true,"settings":settings}))
            }

            "/api/activity/clear" => {
                self.activity.lock().await.clear();
                Ok(json!({"ok":true,"items":[],"stats":{"total":0,"ok":0,"errors":0,"avgMs":0}}))
            }
            "/api/skills/save" | "/api/skills/delete" => {
                let _guard = self.settings_lock.lock().await;
                let name = body["name"].as_str().unwrap_or("").trim();
                let generated = name
                    .to_lowercase()
                    .chars()
                    .map(|c| if c.is_ascii_alphanumeric() { c } else { '-' })
                    .collect::<String>();
                let id = body["id"].as_str().unwrap_or(generated.trim_matches('-'));
                if id.is_empty()
                    || id.len() > 80
                    || !id
                        .chars()
                        .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
                {
                    return Err("Invalid skill id".into());
                }
                let target = self.root.join("skills").join(format!("{id}.md"));
                let existing = self.skills().into_iter().find(|s| s["id"] == id);
                if path.ends_with("delete") {
                    if existing
                        .as_ref()
                        .map(|s| s["builtin"] == true)
                        .unwrap_or(false)
                    {
                        return Err("Built-in skills cannot be deleted".into());
                    }
                    std::fs::remove_file(target).map_err(|e| e.to_string())?;
                } else {
                    if name.is_empty() {
                        return Err("Skill name required".into());
                    }
                    let content = body["content"].as_str().ok_or("Skill content required")?;
                    if content.len() > 256 * 1024 {
                        return Err("Skill exceeds 256 KiB".into());
                    }
                    let enabled = body["enabled"].as_bool().unwrap_or_else(|| {
                        existing
                            .as_ref()
                            .map(|s| s["enabled"] != false)
                            .unwrap_or(true)
                    });
                    let builtin = existing
                        .as_ref()
                        .map(|s| s["builtin"] == true)
                        .unwrap_or(false);
                    let record = json!({"id":id,"name":name,"category":body["category"].as_str().unwrap_or("Custom"),"tagline":body["tagline"].as_str().unwrap_or(""),"mode":body["mode"].as_str().unwrap_or("auto"),"enabled":enabled,"builtin":builtin});
                    let mut text = String::from("---\n");
                    for key in [
                        "id", "name", "category", "tagline", "mode", "enabled", "builtin",
                    ] {
                        text.push_str(&format!("{key}: {}\n", record[key]));
                    }
                    text.push_str("---\n");
                    text.push_str(content);
                    std::fs::create_dir_all(self.root.join("skills")).map_err(|e| e.to_string())?;
                    let temporary = target.with_extension("md.tmp");
                    std::fs::write(&temporary, text).map_err(|e| e.to_string())?;
                    std::fs::rename(temporary, target).map_err(|e| e.to_string())?;
                }
                Ok(json!({"ok":true,"skills":self.skills()}))
            }
            "/api/prompts/save" | "/api/prompts/delete" => {
                let _guard = self.settings_lock.lock().await;
                let target = self.root.join("app_settings.json");
                let mut settings = read_json(target.clone());
                if !settings.is_object() {
                    settings = json!({})
                }
                let title = body["title"].as_str().unwrap_or("").trim();
                let generated = title
                    .to_lowercase()
                    .chars()
                    .map(|c| if c.is_ascii_alphanumeric() { c } else { '-' })
                    .collect::<String>();
                let id = body["id"].as_str().unwrap_or(generated.trim_matches('-'));
                let mut prompts = settings["customPrompts"]
                    .as_array()
                    .cloned()
                    .unwrap_or_default();
                if path.ends_with("delete") {
                    prompts.retain(|p| p["id"] != id)
                } else {
                    let text = body["text"].as_str().unwrap_or("").trim();
                    if title.is_empty() || text.is_empty() {
                        return Err("Prompt title and text are required".into());
                    }
                    if title.chars().count() > 80 || text.chars().count() > 4000 {
                        return Err("Prompt exceeds the title or content limit".into());
                    }
                    let record = json!({"id":id,"title":title,"text":text,"category":body["category"].as_str().unwrap_or("Custom")});
                    if let Some(index) = prompts.iter().position(|p| p["id"] == id) {
                        prompts[index] = record
                    } else {
                        prompts.insert(0, record)
                    }
                }
                settings["customPrompts"] = json!(prompts);
                atomic_json(target, &settings)?;
                Ok(json!({"ok":true,"settings":settings,"customPrompts":prompts}))
            }
            "/api/skills/toggle" => {
                let skills = Box::pin(self.request("toggle_skill", body)).await?;
                Ok(json!({"ok":true,"skills":skills}))
            }
            "/api/skills/preset" => {
                let id = body["preset"].as_str().unwrap_or("");
                let preset = catalog["presets"]
                    .as_array()
                    .and_then(|a| a.iter().find(|p| p["id"] == id))
                    .ok_or("Preset not found")?;
                let wanted = preset["skills"].as_array().cloned().unwrap_or_default();
                for skill in self.skills() {
                    if skill["builtin"] == true {
                        Box::pin(self.request(
                            "toggle_skill",
                            json!({"id":skill["id"],"enabled":wanted.contains(&skill["id"])}),
                        ))
                        .await?;
                    }
                }
                Ok(json!({"ok":true,"skills":self.skills(),"preset":preset}))
            }
            "/api/logs" => {
                let rows=self.activity.lock().await.iter().map(|a|json!({"ts":"","msg":format!("{}: {}",a["name"].as_str().unwrap_or("tool"),if a["ok"]==true{"completed"}else{"failed"})})).collect::<Vec<_>>();
                Ok(json!({"ok":true,"logs":rows}))
            }
            "/api/activity" => {
                let activity = self.activity.lock().await;
                let count = activity.len();
                let ok = activity.iter().filter(|a| a["ok"] == true).count();
                let items=activity.iter().enumerate().map(|(id,a)|json!({"id":id,"tool":a["name"],"server":"MCP","ok":a["ok"],"elapsedMs":a["durationMs"],"ms":a["durationMs"],"durationMs":a["durationMs"],"args":a["arguments"].to_string(),"preview":a["result"]["text"],"result":a["result"],"ts":""})).collect::<Vec<_>>();
                Ok(
                    json!({"ok":true,"items":items,"stats":{"total":count,"ok":ok,"errors":count-ok,"avgMs":0}}),
                )
            }
            "/api/toolkit/summary" => {
                let style = &catalog["styleGuide"];
                Ok(
                    json!({"ok":true,"gates":catalog["gates"],"demoLuau":catalog["demoLuau"],"modules":catalog["modules"],"styles":style["vocabulary"],"genres":style["genres"],"antiSlop":style["antiSlop"],"recovery":catalog["diagnosis"]["recovery"],"memory":crate::store::memory(&self.root,"memory_read",&json!({"limit":50})).unwrap_or(json!([]))}),
                )
            }
            "/api/toolkit/modules" => Ok(json!({"ok":true,"modules":catalog["modules"]})),
            "/api/toolkit/route" => {
                let mut result = self.kit("route_skills", &body)["data"].clone();
                result["ok"] = json!(true);
                Ok(result)
            }
            "/api/toolkit/audit" => {
                if body["mode"] == "directory" || body["directory"].is_string() {
                    return Err("Directory audit is not yet available in the native backend".into());
                }
                let result = crate::audit::audit(
                    body["code"].as_str().unwrap_or(""),
                    body["filename"].as_str().unwrap_or("Script.luau"),
                    body["context"].as_str().unwrap_or("unknown"),
                );
                Ok(result)
            }
            "/api/toolkit/analyze" => {
                let result = crate::audit::analyze(
                    body["code"].as_str().unwrap_or(""),
                    body["filename"].as_str().unwrap_or("Script.luau"),
                    body["context"].as_str().unwrap_or("unknown"),
                    body["runtimeError"]
                        .as_str()
                        .or(body["runtime_error"].as_str())
                        .or(body["error"].as_str())
                        .unwrap_or(""),
                );
                Ok(result)
            }
            "/api/toolkit/memory" => Ok(
                json!({"ok":true,"records":crate::store::memory(&self.root,"memory_read",&body)?}),
            ),
            "/api/toolkit/memory/save" => {
                let _guard = self.memory_lock.lock().expect("Memory lock poisoned");
                let record = crate::store::memory(&self.root, "memory_write", &body)?;
                Ok(
                    json!({"ok":true,"record":record,"records":crate::store::memory(&self.root,"memory_read",&json!({"limit":50}))?}),
                )
            }
            "/api/toolkit/memory/delete" => {
                let _guard = self.memory_lock.lock().expect("Memory lock poisoned");
                crate::store::memory(&self.root, "memory_delete", &body)?;
                Ok(
                    json!({"ok":true,"records":crate::store::memory(&self.root,"memory_read",&json!({"limit":50}))?}),
                )
            }
            "/api/restart_mcp" => {
                Box::pin(self.request("restart", body)).await?;
                self.desktop_api_status().await
            }
            "/api/servers/add" => {
                let mut payload = body;
                if let Some(raw) = payload["args"].as_str() {
                    payload["args"] = json!(desktop_arguments(raw)?);
                }
                Box::pin(self.request("add_server", payload)).await?;
                self.desktop_api_status().await
            }
            "/api/servers/remove" => {
                Box::pin(self.request("remove_server", body)).await?;
                self.desktop_api_status().await
            }
            "/api/open_url" => Box::pin(self.request("open_url", body)).await,
            "/api/open_folder" => {
                let which = body["folder"]
                    .as_str()
                    .or_else(|| body["which"].as_str())
                    .unwrap_or("root");
                let folder = match which {
                    "root" => self.root.clone(),
                    "extension" => self.root.join("zeroscript-extension"),
                    "skills" => self.root.join("skills"),
                    "modules" => self.root.join("luau_modules"),
                    "logs" => self.root.join("logs"),
                    "audiolab" => crate::audiolab::library_dir(&self.root),
                    "blender" => self.root.join("exports").join("blender"),
                    "vault" | "game_assets" => self.root.join("game_assets"),
                    "icons" => self.root.join("ui_icons"),
                    _ => return Err("Unknown project folder".into()),
                };
                std::fs::create_dir_all(&folder).map_err(|e| e.to_string())?;
                open_with_os(folder.as_os_str())?;
                Ok(json!({"ok":true}))
            }
            "/api/icons" => {
                let data = read_json(self.root.join("ui_icons").join("catalog.json"));
                let icons = data["icons"].as_array().cloned().unwrap_or_default();
                Ok(json!({"ok": true, "total": icons.len(), "icons": icons}))
            }
            "/api/icons/data" => {
                let rel = body["file"].as_str().unwrap_or("");
                if rel.is_empty() || rel.contains("..") || rel.starts_with('/') || rel.starts_with('\\') {
                    return Err("Invalid icon path".into());
                }
                let full = self.root.join("ui_icons").join(rel);
                let bytes = std::fs::read(&full).map_err(|_| "Icon not found".to_string())?;
                let b64 = crate::audiolab::base64_encode(&bytes);
                Ok(json!({"ok": true, "dataUrl": format!("data:image/png;base64,{b64}")}))
            }
            "/api/blender/status" => {
                run_blender_py(
                    &self.root,
                    "import json,sys,blender_mcp; d=json.loads(sys.stdin.read() or '{}'); print(json.dumps(blender_mcp.get_status(d.get('path'))))",
                    &body,
                )
            }
            "/api/blender/set_path" => {
                let raw = body["path"].as_str().unwrap_or("").trim().trim_matches('"').to_string();
                if !raw.is_empty() && !Path::new(&raw).is_file() {
                    return Err(format!("Blender executable not found at: {raw}"));
                }
                let _ = Box::pin(self.request("settings", json!({ "blenderPath": raw }))).await?;
                run_blender_py(
                    &self.root,
                    "import json,sys,blender_mcp; d=json.loads(sys.stdin.read() or '{}'); print(json.dumps(blender_mcp.get_status(d.get('path') or None)))",
                    &json!({ "path": raw }),
                )
            }
            "/api/blender/generate" => {
                run_blender_py(
                    &self.root,
                    "import json,sys,blender_mcp; d=json.loads(sys.stdin.read() or '{}'); print(json.dumps(blender_mcp.create_preset(d.get('preset','crate'), d.get('filename'), d.get('format','glb'))))",
                    &body,
                )
            }
            "/api/vault/status" => {
                run_blender_py(
                    &self.root,
                    "import json,asset_vault; print(json.dumps(asset_vault.list_packs()))",
                    &json!({}),
                )
            }
            "/api/vault/search" => {
                run_blender_py(
                    &self.root,
                    "import json,sys,asset_vault; d=json.loads(sys.stdin.read() or '{}'); print(json.dumps(asset_vault.search_assets(d.get('query',''), d.get('pack'), d.get('limit',48))))",
                    &body,
                )
            }
            "/api/vault/reindex" => {
                run_blender_py(
                    &self.root,
                    "import json,asset_vault; print(json.dumps(asset_vault.rebuild_catalog()))",
                    &json!({}),
                )
            }
            "/api/vault/insert" => {
                let info = run_blender_py(
                    &self.root,
                    "import json,sys,asset_vault; d=json.loads(sys.stdin.read() or '{}'); print(json.dumps(asset_vault.build_insert_luau(d.get('asset_id',''), d.get('name'))))",
                    &body,
                )?;
                if info["ok"] != true {
                    return Ok(info);
                }
                let luau = info["luau"].as_str().unwrap_or("");
                let mut exec_args = json!({ "code": luau });
                let studios_res = self.call("list_roblox_studios", json!({}), 10000).await;
                if studios_res["ok"] == true {
                    if let Ok(sval) = serde_json::from_str::<Value>(studios_res["text"].as_str().unwrap_or("{}")) {
                        if let Some(sid) = sval["studios"].as_array().and_then(|a| a.first()).and_then(|s| s["id"].as_str()) {
                            exec_args = json!({ "studio_id": sid, "datamodel_type": "Edit", "code": luau });
                        }
                    }
                }
                let call_res = self.call("execute_luau", exec_args, 60000).await;
                let ok_call = call_res["ok"] == true;
                Ok(json!({
                    "ok": ok_call,
                    "assetId": info["assetId"],
                    "name": info["name"],
                    "pack": info["pack"],
                    "partCount": info["partCount"],
                    "meshCount": info["meshCount"],
                    "result": call_res["text"].as_str().or_else(|| call_res["error"].as_str()).unwrap_or("")
                }))
            }
            "/api/blender/live" => {
                run_blender_py(
                    &self.root,
                    "import json,blender_mcp; print(json.dumps(blender_mcp.get_live_state()))",
                    &json!({}),
                )
            }
            "/api/blender/live/clear" => {
                run_blender_py(
                    &self.root,
                    "import json,blender_mcp; print(json.dumps(blender_mcp.clear_live_state()))",
                    &json!({}),
                )
            }
            "/api/blender/install/status" => {
                run_blender_py(
                    &self.root,
                    "import json,blender_mcp; print(json.dumps(blender_mcp.get_install_state()))",
                    &json!({}),
                )
            }
            "/api/blender/install" => {
                run_blender_py(
                    &self.root,
                    "import json,blender_mcp; print(json.dumps(blender_mcp.install_portable_blender(blocking=False)))",
                    &json!({}),
                )
            }
            "/api/blender/push_studio" => {
                let info = run_blender_py(
                    &self.root,
                    "import json,sys,blender_mcp; d=json.loads(sys.stdin.read() or '{}'); print(json.dumps(blender_mcp.get_live_push_luau(d.get('modelName'))))",
                    &body,
                )?;
                if info["ok"] != true {
                    return Ok(info);
                }
                let luau = info["luau"].as_str().unwrap_or("");
                let mut exec_args = json!({ "code": luau });
                let studios_res = self.call("list_roblox_studios", json!({}), 10000).await;
                if studios_res["ok"] == true {
                    if let Ok(sval) = serde_json::from_str::<Value>(studios_res["text"].as_str().unwrap_or("{}")) {
                        if let Some(sid) = sval["studios"].as_array().and_then(|a| a.first()).and_then(|s| s["id"].as_str()) {
                            exec_args = json!({
                                "studio_id": sid,
                                "datamodel_type": "Edit",
                                "code": luau
                            });
                        }
                    }
                }
                let call_res = self.call("execute_luau", exec_args, 60000).await;
                let ok_call = call_res["ok"] == true;
                let detail = call_res["text"].as_str().or_else(|| call_res["error"].as_str()).unwrap_or("").to_string();
                Ok(json!({
                    "ok": ok_call,
                    "modelName": info["modelName"],
                    "partCount": info["partCount"],
                    "triangles": info["triangles"],
                    "exportPath": info["exportPath"],
                    "result": detail,
                    "error": if ok_call { String::new() } else if detail.is_empty() { "Open a place in Roblox Studio first.".to_string() } else { detail }
                }))
            }
            "/api/antigravity/status" => Ok(get_antigravity_status(&self.root)),
            "/api/antigravity/install-mcp" => install_antigravity_mcp(&self.root),
            "/api/tokens/usage" => Ok(get_token_summary(&self.root)),
            "/api/tokens/config" => {
                let path = self.root.join("token_usage.json");
                let mut store = load_token_store(&path);
                if let Some(cfg) = store["config"].as_object_mut() {
                    for k in ["tokenSaver", "enforceLimit"] {
                        if let Some(v) = body[k].as_bool() {
                            cfg.insert(k.to_string(), json!(v));
                        }
                    }
                    for k in ["dailyLimit", "weeklyLimit", "monthlyLimit"] {
                        if let Some(v) = body[k].as_u64() {
                            cfg.insert(k.to_string(), json!(v.max(1000)));
                        } else if let Some(s) = body[k].as_str().and_then(|s| s.parse::<u64>().ok()) {
                            cfg.insert(k.to_string(), json!(s.max(1000)));
                        }
                    }
                }
                atomic_json(path, &store)?;
                Ok(build_token_summary(&store))
            }
            "/api/tokens/reset" => {
                let path = self.root.join("token_usage.json");
                let mut store = load_token_store(&path);
                store["entries"] = json!([]);
                atomic_json(path, &store)?;
                Ok(build_token_summary(&store))
            }
            "/api/diagnostics" => {
                let online = self.online.load(Ordering::Relaxed);
                let health = self.health().await;
                let blender_check = match run_blender_py(
                    &self.root,
                    "import json,blender_mcp; print(json.dumps(blender_mcp.get_status()))",
                    &json!({}),
                ) {
                    Ok(info) if info["installed"] == true => json!({
                        "title": "Built-in Blender 3D MCP",
                        "status": "ok",
                        "detail": format!("{} at {}", info["version"].as_str().unwrap_or("Blender"), info["path"].as_str().unwrap_or(""))
                    }),
                    Ok(_) => json!({
                        "title": "Built-in Blender 3D MCP",
                        "status": "warn",
                        "detail": "Blender executable not installed yet — pure-Python watertight .obj fallback generator is active."
                    }),
                    Err(e) => json!({
                        "title": "Built-in Blender 3D MCP",
                        "status": "warn",
                        "detail": e
                    }),
                };
                Ok(
                    json!({"ok":true,"checks":[{"title":"Local bridge","status":if online{"ok"}else{"warn"},"detail":if online{"Native Tokio bridge is listening"}else{"Waiting for the bridge port"}},{"title":"MCP servers","status":if health.iter().any(|s|s["alive"]==true){"ok"}else{"warn"},"detail":json!(health).to_string()},{"title":"Local toolkit","status":"ok","detail":"Skill library, Luau modules and style references available"}, blender_check]}),
                )
            }
            "/api/chat/profiles" => {
                let _guard = self.settings_lock.lock().await;
                let file = self.root.join("chat_config.json");
                let mut cfg = read_json(file.clone());
                if !cfg.is_object() {
                    cfg = json!({"profiles":[],"activeProfileId":"","activeModel":"","studioEnabled":true});
                }
                let mut profiles = cfg["profiles"].as_array().cloned().unwrap_or_default();
                let action = body["action"].as_str().unwrap_or("get");
                match action {
                    "save" => {
                        let p = &body["profile"];
                        let name = p["name"].as_str().unwrap_or("Custom Provider").trim();
                        if name.is_empty() {
                            return Err("Provider name is required".into());
                        }
                        let kind = p["kind"].as_str().unwrap_or("openai").trim();
                        let base_url = p["baseUrl"].as_str().unwrap_or("").trim();
                        if !(base_url.starts_with("https://") || base_url.starts_with("http://")) {
                            return Err("Endpoint / Base URL must start with https:// or http://".into());
                        }
                        let api_key = p["apiKey"].as_str().unwrap_or("").trim();
                        let mut models: Vec<String> = p["models"]
                            .as_array()
                            .map(|a| {
                                a.iter()
                                    .filter_map(|v| v.as_str().map(str::trim).filter(|s| !s.is_empty()).map(str::to_string))
                                    .collect()
                            })
                            .unwrap_or_default();
                        let default_model = p["defaultModel"]
                            .as_str()
                            .map(str::trim)
                            .filter(|s| !s.is_empty())
                            .map(str::to_string)
                            .or_else(|| models.first().cloned())
                            .unwrap_or_default();
                        if !default_model.is_empty() && !models.contains(&default_model) {
                            models.insert(0, default_model.clone());
                        }
                        if models.is_empty() {
                            return Err("Add or fetch at least one model".into());
                        }
                        let raw_id = p["id"].as_str().unwrap_or("").trim();
                        let clear_key = body["clearKey"].as_bool().unwrap_or(false)
                            || p["clearKey"].as_bool().unwrap_or(false);
                        let id = if raw_id.is_empty() {
                            let slug: String = name.to_lowercase().chars().map(|c| if c.is_ascii_alphanumeric() { c } else { '-' }).collect();
                            format!("{}-{}", slug.trim_matches('-'), UNIX_EPOCH.elapsed().map(|d| d.as_millis() % 100000).unwrap_or(1))
                        } else {
                            raw_id.to_string()
                        };
                        let existing_pos = profiles.iter().position(|x| x["id"] == id);
                        let final_key = if api_key.is_empty() && !clear_key {
                            existing_pos
                                .and_then(|pos| profiles[pos]["apiKey"].as_str())
                                .unwrap_or("")
                        } else {
                            api_key
                        };
                        let rec = json!({
                            "id": id,
                            "name": name,
                            "kind": kind,
                            "baseUrl": base_url,
                            "apiKey": final_key,
                            "models": models,
                            "defaultModel": default_model
                        });
                        if let Some(pos) = existing_pos {
                            profiles[pos] = rec.clone();
                        } else {
                            profiles.push(rec.clone());
                        }
                        cfg["profiles"] = json!(profiles);
                        if body["select"] != false || cfg["activeProfileId"].as_str().unwrap_or("").is_empty() {
                            cfg["activeProfileId"] = rec["id"].clone();
                            cfg["activeModel"] = json!(default_model);
                        }
                        atomic_json(file, &cfg)?;
                    }
                    "delete" => {
                        let id = body["id"].as_str().unwrap_or("");
                        profiles.retain(|p| p["id"] != id);
                        cfg["profiles"] = json!(profiles);
                        if cfg["activeProfileId"] == id {
                            if let Some(first) = profiles.first() {
                                cfg["activeProfileId"] = first["id"].clone();
                                cfg["activeModel"] = first["defaultModel"].clone();
                            } else {
                                cfg["activeProfileId"] = json!("");
                                cfg["activeModel"] = json!("");
                            }
                        }
                        atomic_json(file, &cfg)?;
                    }
                    "select" => {
                        cfg["activeProfileId"] = json!(body["profileId"].as_str().unwrap_or(""));
                        cfg["activeModel"] = json!(body["model"].as_str().unwrap_or(""));
                        atomic_json(file, &cfg)?;
                    }
                    "studio" => {
                        cfg["studioEnabled"] = json!(body["enabled"] != false);
                        atomic_json(file, &cfg)?;
                    }
                    _ => {}
                }
                Ok(json!({
                    "ok": true,
                    "profiles": cfg["profiles"],
                    "activeProfileId": cfg["activeProfileId"].as_str().unwrap_or(""),
                    "activeModel": cfg["activeModel"].as_str().unwrap_or(""),
                    "studioEnabled": cfg["studioEnabled"] != false
                }))
            }
            "/api/chat/models" => {
                let mut kind = body["kind"].as_str().unwrap_or("openai").to_string();
                let mut base_url = body["baseUrl"].as_str().unwrap_or("").to_string();
                let mut api_key = body["apiKey"].as_str().unwrap_or("").to_string();
                if let Some(pid) = body["profileId"].as_str().filter(|s| !s.is_empty()) {
                    let cfg = read_json(self.root.join("chat_config.json"));
                    if let Some(p) = cfg["profiles"].as_array().and_then(|a| a.iter().find(|x| x["id"] == pid)) {
                        if base_url.is_empty() {
                            kind = p["kind"].as_str().unwrap_or(&kind).to_string();
                            base_url = p["baseUrl"].as_str().unwrap_or("").to_string();
                        }
                        if api_key.is_empty() {
                            api_key = p["apiKey"].as_str().unwrap_or("").to_string();
                        }
                    }
                }
                let models = crate::chat::fetch_models(&kind, &base_url, &api_key).await?;
                Ok(json!({"ok": true, "models": models}))
            }
            "/api/chat/turn" => {
                let tok_summary = get_token_summary(&self.root);
                let token_saver = tok_summary["config"]["tokenSaver"].as_bool().unwrap_or(true);
                let enforce_limit = tok_summary["config"]["enforceLimit"].as_bool().unwrap_or(false);
                let daily_limit = tok_summary["config"]["dailyLimit"].as_u64().unwrap_or(250_000);
                let today_used = tok_summary["today"].as_u64().unwrap_or(0);
                if enforce_limit && today_used >= daily_limit {
                    return Ok(json!({
                        "ok": false,
                        "error": format!("Daily token limit reached ({today_used} / {daily_limit}). Adjust your limit in the Token Usage tab."),
                        "tokenSummary": tok_summary
                    }));
                }

                let cfg = read_json(self.root.join("chat_config.json"));
                let pid = body["profileId"].as_str().unwrap_or(cfg["activeProfileId"].as_str().unwrap_or("zeroscript-free"));
                let saved = cfg["profiles"].as_array().and_then(|a| a.iter().find(|x| x["id"] == pid));
                let kind = body["kind"].as_str().or_else(|| saved.and_then(|p| p["kind"].as_str())).unwrap_or("openai");
                let raw_base = body["baseUrl"].as_str().or_else(|| saved.and_then(|p| p["baseUrl"].as_str())).unwrap_or("");
                let raw_messages = body["messages"].as_array().cloned().unwrap_or_default();
                let (messages, mut saved_est) = trim_messages_for_token_saver(&raw_messages, token_saver);
                let concise_note = if token_saver {
                    "\nBe concise. Avoid repeating unchanged code; output minimal targeted edits and brief explanations."
                } else {
                    ""
                };

                if pid == "antigravity" || kind == "antigravity" {
                    let ag_model = body["model"]
                        .as_str()
                        .filter(|s| !s.trim().is_empty())
                        .unwrap_or("Gemini Helium (High)");
                    let ag_key = resolve_gemini_fallback_key(
                        &self.root,
                        body["apiKey"].as_str().unwrap_or(""),
                        saved,
                        &cfg,
                    );
                    let use_tools = body["useTools"].as_bool().unwrap_or(true);
                    let studio = self.studio.read().await.clone();
                    let studio_app = studio["app"].as_bool().unwrap_or(false);
                    let studio_place = studio["place"].as_bool().unwrap_or(false);
                    let mcp_tools = self.tools().await;
                    let settings = read_json(self.root.join("app_settings.json"));
                    let base_prompt = settings["globalPrompt"].as_str().unwrap_or("");
                    let has_images = messages.iter().any(|m| {
                        m["images"].as_array().map(|a| !a.is_empty()).unwrap_or(false)
                    });
                    let wants_3d = messages.iter().rev().find(|m| m["role"] == "user").and_then(|m| m["content"].as_str()).map(prompt_wants_3d_model).unwrap_or(false);
                    let b_note = if body["useBlender"].as_bool().unwrap_or(false) || has_images || wants_3d {
                        "\nMANDATORY BUILT-IN BLENDER 3D MODE: Use blender_create_preset / blender_create_primitive / blender_run_python / blender_export_mesh."
                    } else {
                        ""
                    };
                    let mut prompt_lines = vec![
                        format!("You are ZeroScript powered by Google Antigravity. Roblox Studio connected: {studio_place}.{concise_note}{b_note}"),
                        "To run Luau in Studio emit ###LUA###\n...\n###END_LUA###. To invoke a Studio or Blender tool emit {\"command\":\"tool_name\",\"params\":{...}}.".to_string(),
                    ];
                    if !base_prompt.trim().is_empty() {
                        prompt_lines.push(base_prompt.to_string());
                    }
                    for m in &messages {
                        let r_lbl = m["role"].as_str().unwrap_or("user").to_ascii_uppercase();
                        let txt = m["content"].as_str().unwrap_or("");
                        prompt_lines.push(format!("[{r_lbl}]: {txt}"));
                    }
                    let full_p = prompt_lines.join("\n\n");
                    let ag_sys_extra = format!("{base_prompt}{concise_note}{b_note}");
                    let sys = crate::chat::build_system_prompt(
                        studio_app,
                        studio_place,
                        mcp_tools.len(),
                        &[],
                        &ag_sys_extra,
                        use_tools,
                    );
                    let tool_specs = if use_tools {
                        crate::chat::build_tool_specs(&mcp_tools)
                    } else {
                        vec![]
                    };
                    let max_out = if token_saver { 2048u64 } else { 4096u64 };
                    let mut ag_res = run_antigravity_turn(
                        &full_p,
                        &sys,
                        &messages,
                        &tool_specs,
                        ag_model,
                        &ag_key,
                        max_out,
                    )
                    .await;
                    if ag_res["ok"] == true {
                        let pt = ag_res["usage"]["prompt_tokens"].as_u64().unwrap_or_else(|| estimate_tokens(&full_p));
                        let ct = ag_res["usage"]["completion_tokens"].as_u64().unwrap_or_else(|| estimate_tokens(ag_res["text"].as_str().unwrap_or("")));
                        let tt = ag_res["usage"]["total_tokens"].as_u64().unwrap_or(pt + ct);
                        let used_m = ag_res["model"].as_str().unwrap_or(ag_model).to_string();
                        let updated = record_token_usage(&self.root, "antigravity", &used_m, pt, ct, tt, saved_est);
                        ag_res["tokenSummary"] = updated;
                    } else {
                        ag_res["tokenSummary"] = tok_summary;
                    }
                    return Ok(ag_res);
                }

                let use_free = pid == "zeroscript-free" || raw_base.trim().is_empty();
                let base_url = if use_free {
                    "https://api.kilo.ai/api/gateway"
                } else {
                    raw_base
                };
                let api_key = if use_free {
                    "anonymous"
                } else {
                    body["apiKey"].as_str().or_else(|| saved.and_then(|p| p["apiKey"].as_str())).unwrap_or("")
                };
                let raw_model = body["model"]
                    .as_str()
                    .filter(|s| !s.trim().is_empty())
                    .or_else(|| saved.and_then(|p| p["defaultModel"].as_str()))
                    .unwrap_or(cfg["activeModel"].as_str().unwrap_or(""));
                let model = if raw_model.trim().is_empty() || (use_free && (raw_model == "openai" || raw_model == "openai-fast")) {
                    "kilo-auto/free"
                } else {
                    raw_model
                };
                let use_tools = body["useTools"].as_bool().unwrap_or(true);

                let studio = self.studio.read().await.clone();
                let studio_app = studio["app"].as_bool().unwrap_or(false);
                let studio_place = studio["place"].as_bool().unwrap_or(false);
                let mcp_tools = self.tools().await;
                let skills = self.skills();
                let settings = read_json(self.root.join("app_settings.json"));
                let base_prompt = settings["globalPrompt"].as_str().unwrap_or("");
                let reasoning = body["reasoningLevel"]
                    .as_str()
                    .or_else(|| settings["reasoningLevel"].as_str())
                    .unwrap_or("medium");
                let has_images = messages.iter().any(|m| {
                    m["images"].as_array().map(|a| !a.is_empty()).unwrap_or(false)
                });
                let mode = body["mode"].as_str().unwrap_or("build").to_lowercase();
                let plan_note = if mode == "plan" {
                    "\nPLAN MODE: Outline a concise step-by-step plan first and avoid destructive edits until asked to execute."
                } else {
                    ""
                };
                let wants_3d = messages.iter().rev().find(|m| m["role"] == "user").and_then(|m| m["content"].as_str()).map(prompt_wants_3d_model).unwrap_or(false);
                let use_blender = body["useBlender"].as_bool().unwrap_or(false)
                    || body["useSculta"].as_bool().unwrap_or(false)
                    || has_images
                    || wants_3d;
                let has_blender_result = messages.iter().any(|m| {
                    let nm = m["name"].as_str().unwrap_or("");
                    m["role"] == "tool" && (nm.starts_with("blender_") || nm == "vault_insert_asset" || nm == "vault_search_assets")
                });
                let last_user_text = messages
                    .iter()
                    .rev()
                    .find(|m| m["role"] == "user")
                    .and_then(|m| m["content"].as_str())
                    .unwrap_or("");
                let (r_max_tok, r_temp, r_effort, r_max_skills, r_max_chars, r_bl_goal) = reasoning_profile(reasoning);
                let wants_anim = prompt_wants_animation(last_user_text);
                let (routed_text, routed_ids) = select_relevant_skills(
                    last_user_text,
                    &skills,
                    use_blender,
                    r_max_skills,
                    r_max_chars,
                );
                let routed_note = if routed_ids.is_empty() {
                    String::new()
                } else {
                    format!("\nRouted active playbooks: {}.", routed_ids.join(", "))
                };
                let anim_note = if wants_anim {
                    "\nMANDATORY ANIMFORGE ANIMATION MODE: Follow the `animforge` & `roblox-studio-master` playbooks strictly — build complete R6/R15 KeyframeSequence/Motor6D animations with anticipation, follow-through, synced VFX (trails/sparks/shockwave/camera shake), and sound hooks."
                } else {
                    ""
                };
                let blender_note = if use_blender {
                    let det = if matches!(reasoning, "low" | "medium" | "high" | "max") { reasoning } else { "high" };
                    format!("\nGAME ASSET VAULT FIRST: ZeroScript has 505 real high-poly Models & 7,830 real MeshParts installed from the user's game files (+1_stone_skipping.rbxl, Please_Donate_Fully_Scripted.rbxl). BEFORE building any booth, stand, pet, tree, rock, sign, billboard, pillar, portal, lamp, or prop, ALWAYS call `vault_search_assets(query=...)` first and `vault_insert_asset(asset_id=...)` if a real match exists! Only use `blender_create_preset` / `blender_run_python` for custom assets NOT in the vault. MANDATORY BUILT-IN BLENDER 4.2 LTS MODE: Real headless Blender 4.2 LTS is installed inside ZeroScript (`runtime/blender/blender.exe`). REASONING QUALITY TARGET ({}): {r_bl_goal} FASTEST AAA PATH: If the user wants a gun/rifle/ak/m4/blaster, pistol/handgun, sniper, leaderboard, car/supercar, chest, portal, throne, trophy, sword/katana, crate, wall, pillar, or turret, call `blender_create_preset(preset='<name>', detail='{det}', format='glb')` FIRST — it builds a 20-35+ part beveled PBR model in ~2 seconds! For any OTHER custom object, call `blender_run_python` using the pre-imported Blender 4.2 helpers (`make_mat`, `add_box`, `add_cyl`, `add_sphere`, `add_cone`, `add_torus`) and `export_filename=\"<slug>.glb\"`. NEVER use deprecated `mesh.use_auto_smooth`, `inputs['Specular']`, or `inputs['Emission']`. Finished models auto-stream to Live 3D Build AND auto-push into Roblox Studio!", reasoning.to_ascii_uppercase())
                } else {
                    "\nExecute tasks using MCP tools directly (never fabricate completion without calling a tool), then summarize concisely in 1-3 lines.".to_string()
                };
                let full_prompt = format!(
                    "{base_prompt}\nReasoning level: {} (effort={}, temp={r_temp}).{plan_note}{concise_note}{routed_note}{anim_note}{blender_note}{}",
                    reasoning.to_ascii_uppercase(),
                    r_effort.unwrap_or("fast"),
                    if routed_text.is_empty() { String::new() } else { format!("\n\n{routed_text}") }
                );
                let sys = crate::chat::build_system_prompt(studio_app, studio_place, mcp_tools.len(), &[], &full_prompt, use_tools);
                let mut tool_specs = if use_tools {
                    crate::chat::build_tool_specs(&mcp_tools)
                } else {
                    vec![]
                };
                // Prioritize blender_run_python & blender_* tools first
                tool_specs.sort_by_key(|t| {
                    let nm = t["name"].as_str().unwrap_or("");
                    if matches!(nm, "vault_search_assets" | "vault_insert_asset") { -4 }
                    else if nm == "blender_create_preset" { -3 }
                    else if nm == "blender_run_python" { -2 }
                    else if nm == "vault_list_packs" { -1 }
                    else if nm.starts_with("blender_") { -1 }
                    else if matches!(nm, "execute_luau" | "multi_edit" | "search_game_tree" | "inspect_instance" | "script_read" | "script_search" | "script_grep" | "get_console_output" | "screen_capture" | "start_stop_play" | "list_place") { 0 }
                    else { 1 }
                });
                if token_saver && tool_specs.len() > 24 {
                    saved_est += ((tool_specs.len() - 24) as u64) * 55;
                    tool_specs.truncate(24);
                }
                if token_saver {
                    for ts in &mut tool_specs {
                        if let Some(d) = ts["description"].as_str() {
                            if d.len() > 160 {
                                let clipped: String = d.chars().take(160).collect();
                                ts["description"] = json!(clipped);
                            }
                        }
                    }
                }
                let force_tools = use_tools && use_blender && !has_blender_result;
                let mut res = crate::chat::send_turn(kind, base_url, api_key, model, &sys, &messages, &tool_specs, Some(r_max_tok), force_tools, Some(r_temp), r_effort).await?;
                if res["ok"] == true {
                    let pt = res["usage"]["prompt_tokens"]
                        .as_u64()
                        .unwrap_or_else(|| estimate_tokens(&sys) + messages.iter().map(|m| estimate_tokens(m["content"].as_str().unwrap_or(""))).sum::<u64>());
                    let ct = res["usage"]["completion_tokens"]
                        .as_u64()
                        .unwrap_or_else(|| estimate_tokens(res["text"].as_str().unwrap_or("")));
                    let tt = res["usage"]["total_tokens"].as_u64().unwrap_or(pt + ct);
                    let used_m = res["model"].as_str().unwrap_or(model).to_string();
                    let updated = record_token_usage(&self.root, pid, &used_m, pt, ct, tt, saved_est);
                    res["usage"] = json!({ "prompt_tokens": pt, "completion_tokens": ct, "total_tokens": tt });
                    res["tokenSummary"] = updated;
                }
                Ok(res)
            }
            "/api/chat/tool" => {
                let name = body["name"].as_str().or_else(|| body["tool"].as_str()).unwrap_or("").trim();
                let args = if body["arguments"].is_object() { body["arguments"].clone() } else { json!({}) };
                let res = match name {
                    n if n.starts_with("vault_") => {
                        match run_blender_py(
                            &self.root,
                            "import json,sys,asset_vault; d=json.loads(sys.stdin.read() or '{}'); ok,res=asset_vault._dispatch(d.get('name',''), d.get('arguments') or {}); print(json.dumps({'ok':ok,'raw':res,'text':json.dumps({k:v for k,v in res.items() if k!='luau'} if isinstance(res,dict) else res),'error':res.get('error') if isinstance(res,dict) else None}))",
                            &json!({ "name": n, "arguments": args }),
                        ) {
                            Ok(mut v) => {
                                if v["ok"] == true && n == "vault_insert_asset" {
                                    if let Some(luau) = v["raw"]["luau"].as_str() {
                                        let mut exec_args = json!({ "code": luau });
                                        let studios_res = self.call("list_roblox_studios", json!({}), 10000).await;
                                        if studios_res["ok"] == true {
                                            if let Ok(sval) = serde_json::from_str::<Value>(studios_res["text"].as_str().unwrap_or("{}")) {
                                                if let Some(sid) = sval["studios"].as_array().and_then(|a| a.first()).and_then(|s| s["id"].as_str()) {
                                                    exec_args = json!({ "studio_id": sid, "datamodel_type": "Edit", "code": luau });
                                                }
                                            }
                                        }
                                        let exec_res = self.call("execute_luau", exec_args, 60000).await;
                                        let ok_e = exec_res["ok"] == true;
                                        v["ok"] = json!(ok_e);
                                        if !ok_e {
                                            v["error"] = json!(exec_res["error"].as_str().or_else(|| exec_res["text"].as_str()).unwrap_or("Open Roblox Studio first."));
                                        } else {
                                            v["text"] = json!(format!("Inserted real vault asset {} into Workspace! {}", v["raw"]["name"].as_str().unwrap_or(""), exec_res["text"].as_str().unwrap_or("")));
                                        }
                                    }
                                }
                                if let Some(obj) = v.as_object_mut() {
                                    obj.remove("raw");
                                }
                                v
                            }
                            Err(e) => json!({"ok": false, "error": e}),
                        }
                    }
                    n if n.starts_with("blender_") => {
                        match run_blender_py(
                            &self.root,
                            "import json,sys,blender_mcp; d=json.loads(sys.stdin.read() or '{}'); ok,res=blender_mcp._dispatch(d.get('name',''), d.get('arguments') or {}); print(json.dumps({'ok':ok,'text':json.dumps(res),'error':res.get('error')}))",
                            &json!({ "name": n, "arguments": args }),
                        ) {
                            Ok(v) => v,
                            Err(e) => json!({"ok": false, "error": e}),
                        }
                    }
                    "list_commands" | "list_tools" => {
                        let tools = self.tools().await;
                        let list: Vec<_> = tools.iter().map(|t| json!({"name":t["name"],"description":t["description"]})).collect();
                        json!({"ok": true, "text": json!(list).to_string()})
                    }
                    "list_skills" => json!({"ok": true, "text": json!(self.skill_summary()).to_string()}),
                    "list_mcp_servers" => json!({"ok": true, "text": json!(self.health().await).to_string()}),
                    "audit_luau" | "analyze_luau" | "list_luau_modules" | "get_luau_module" | "diagnose_bug" | "route_skills" | "get_style_guide" | "read_skill" | "memory_read" | "memory_write" | "memory_delete" => {
                        self.kit(name, &args)
                    }
                    _ => self.call(name, args, 120000).await,
                };
                let ok = res["ok"] == true;
                let raw = if ok {
                    res["text"].as_str().unwrap_or("").to_string()
                } else {
                    res["error"].as_str().or_else(|| res["text"].as_str()).unwrap_or("Command failed").to_string()
                };
                let clipped: String = raw.chars().take(18000).collect();
                Ok(json!({ "ok": ok, "text": clipped, "error": res["error"] }))
            }
            "/api/audiolab/config" => {
                let mut settings = read_json(self.root.join("app_settings.json"));
                if body["action"].as_str() == Some("save") || body.get("apiKey").is_some() {
                    let next_key = body["apiKey"].as_str().unwrap_or("").trim().to_string();
                    settings = Box::pin(self.request("settings", json!({ "elevenLabsApiKey": next_key }))).await?;
                }
                let resolved = crate::audiolab::resolve_api_key(&self.root, &settings, None);
                Ok(json!({
                    "ok": true,
                    "hasKey": !resolved.is_empty(),
                    "maskedKey": crate::audiolab::mask_key(&resolved),
                    "history": crate::audiolab::read_library(&self.root),
                    "outputDir": crate::audiolab::library_dir(&self.root).to_string_lossy()
                }))
            }
            "/api/audiolab/voices" => {
                let settings = read_json(self.root.join("app_settings.json"));
                let key = crate::audiolab::resolve_api_key(&self.root, &settings, body["apiKey"].as_str());
                crate::audiolab::fetch_voices_and_sub(&key).await
            }
            "/api/audiolab/generate" => {
                let settings = read_json(self.root.join("app_settings.json"));
                let key = crate::audiolab::resolve_api_key(&self.root, &settings, body["apiKey"].as_str());
                let res = crate::audiolab::generate_audio(&self.root, &key, &body).await?;
                let mode = body["mode"].as_str().unwrap_or("sfx");
                *self.last_tool.lock().await = Some((format!("AudioLab {mode}"), std::time::Instant::now()));
                self.discord_notify.notify_one();
                Ok(res)
            }
            "/api/audiolab/read" => {
                let id = body["id"].as_str().unwrap_or("");
                let lib = crate::audiolab::read_library(&self.root);
                let item = lib.into_iter().find(|x| x["id"] == id).ok_or("Audio item not found")?;
                let fname = item["fileName"].as_str().ok_or("Missing filename")?;
                if fname.contains(['/', '\\']) || fname.contains("..") {
                    return Err("Invalid filename".into());
                }
                let path = crate::audiolab::library_dir(&self.root).join(fname);
                let bytes = std::fs::read(&path).map_err(|_| "Audio file missing on disk".to_string())?;
                Ok(json!({
                    "ok": true,
                    "item": item,
                    "audioBase64": crate::audiolab::base64_encode(&bytes),
                    "mimeType": "audio/mpeg"
                }))
            }
            "/api/audiolab/delete" => {
                let id = body["id"].as_str().unwrap_or("");
                let mut lib = crate::audiolab::read_library(&self.root);
                if let Some(pos) = lib.iter().position(|x| x["id"] == id) {
                    let removed = lib.remove(pos);
                    if let Some(fname) = removed["fileName"].as_str().filter(|s| !s.contains(['/', '\\']) && !s.contains("..")) {
                        let _ = std::fs::remove_file(crate::audiolab::library_dir(&self.root).join(fname));
                    }
                    crate::audiolab::write_library(&self.root, &lib)?;
                }
                Ok(json!({ "ok": true, "history": lib }))
            }
            "/api/audiolab/open_folder" => {
                let dir = crate::audiolab::library_dir(&self.root);
                std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
                open_with_os(dir.as_os_str())?;
                Ok(json!({ "ok": true }))
            }
            "/api/audiolab/import_studio" => {
                let id = body["id"].as_str().unwrap_or("");
                let lib = crate::audiolab::read_library(&self.root);
                let item = lib.into_iter().find(|x| x["id"] == id).ok_or("Audio item not found")?;
                let fname = item["fileName"].as_str().ok_or("Missing filename")?;
                let title = item["title"].as_str().unwrap_or("ZeroScriptSound");
                let looped = body["loop"].as_bool().unwrap_or(false);

                let studios_res = self.call("list_roblox_studios", json!({}), 10000).await;
                if studios_res["ok"] != true {
                    return Err(studios_res["error"].as_str().unwrap_or("Roblox Studio MCP unavailable").to_string());
                }
                let studios_val = serde_json::from_str::<Value>(studios_res["text"].as_str().unwrap_or("{}")).unwrap_or_default();
                let first_studio = studios_val["studios"].as_array().and_then(|a| a.first()).ok_or("Open a place in Roblox Studio first")?;
                let studio_id = first_studio["id"].as_str().ok_or("No active Roblox Studio instance found")?;
                let studio_name = first_studio["name"].as_str().unwrap_or("Roblox Studio").to_string();

                let sounds_dir = crate::mcp::find_studio_sounds_dir()?;
                let sound_id = crate::audiolab::stage_to_studio_sounds(&self.root, fname, &sounds_dir)?;
                let code = crate::audiolab::build_import_luau(id, title, &sound_id, looped);

                let exec_res = self.call(
                    "execute_luau",
                    json!({
                        "studio_id": studio_id,
                        "datamodel_type": "Edit",
                        "code": code
                    }),
                    20000,
                ).await;
                if exec_res["ok"] != true {
                    return Err(exec_res["error"].as_str().or(exec_res["text"].as_str()).unwrap_or("Failed executing import in Studio").to_string());
                }
                let parsed = serde_json::from_str::<Value>(exec_res["text"].as_str().unwrap_or("{}")).unwrap_or_default();
                Ok(json!({
                    "ok": true,
                    "studioName": studio_name,
                    "soundId": parsed["soundId"].as_str().unwrap_or(&sound_id),
                    "fullName": parsed["fullName"].as_str().unwrap_or("SoundService.ZeroScriptAudio"),
                    "isLoaded": parsed["isLoaded"].as_bool().unwrap_or(true),
                    "timeLength": parsed["timeLength"].as_f64().unwrap_or(0.0)
                }))
            }
            _ => Err(format!("Native endpoint not yet implemented: {path}")),
        }
    }
    async fn desktop_api_status(self: &Arc<Self>) -> Result<Value, String> {
        Box::pin(self.desktop_api(json!({"path":"/api/status","body":{}}))).await
    }
    pub async fn request(self: &Arc<Self>, action: &str, params: Value) -> Result<Value, String> {
        match action {
            "api" => self.desktop_api(params).await,
            "status" => Ok(
                json!({"ok":true,"online":self.online.load(Ordering::Relaxed),"clients":self.connections.load(Ordering::Relaxed),"servers":self.health().await,"tools":self.tools().await,"error":self.error.read().await.clone(),"root":self.root.to_string_lossy(),"settings":read_json(self.root.join("app_settings.json"))}),
            ),
            "skills" => Ok(json!(self.skills())),
            "activity" => Ok(json!(&*self.activity.lock().await)),
            "catalog" => Ok(catalog().clone()),
            "settings" => {
                let _lock = self.settings_lock.lock().await;
                let file = self.root.join("app_settings.json");
                let mut settings = read_json(file.clone());
                if !settings.is_object() {
                    settings = json!({})
                }
                let values = params.as_object().ok_or("Expected settings object")?;
                for (k, v) in values {
                    settings[k] = v.clone();
                }
                atomic_json(file, &settings)?;
                self.discord_notify.notify_one();
                Ok(settings)
            }
            "open_url" => {
                let url = params["url"].as_str().ok_or("Missing URL")?;
                if !url.starts_with("https://") || url.contains(['\r', '\n', '"']) {
                    return Err("Only HTTPS URLs are supported".into());
                }
                open_with_os(std::ffi::OsStr::new(url))?;
                Ok(json!({"ok":true}))
            }
            "add_server" | "remove_server" => {
                let _guard = self.settings_lock.lock().await;
                let id = params["server_id"]
                    .as_str()
                    .or(params["id"].as_str())
                    .ok_or("Server id is required")?;
                if id == "roblox" {
                    return Err("The primary Roblox server cannot be modified or removed".into());
                }
                if id.is_empty()
                    || id.len() > 64
                    || !id
                        .chars()
                        .all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
                {
                    return Err("Invalid server id".into());
                }
                let path = self.root.join("config.json");
                let mut config = read_json(path.clone());
                if !config.is_object() || !config["mcpServers"].is_object() {
                    return Err("Invalid MCP configuration".into());
                }
                if action == "remove_server" {
                    config["mcpServers"]
                        .as_object_mut()
                        .ok_or("Invalid MCP config")?
                        .remove(id)
                        .ok_or("Server not found")?;
                    atomic_json(path, &config)?;
                    if let Some(server) = self.servers.write().await.remove(id) {
                        if let Some(worker) =
                            server.worker.lock().expect("Worker lock poisoned").take()
                        {
                            worker.abort();
                        }
                        if let Some(mut client) = server.client.lock().await.take() {
                            let _ = client.child.kill().await;
                        }
                    }
                } else {
                    if self.servers.read().await.contains_key(id) {
                        return Err("Server id already exists".into());
                    }
                    let command = params["command"]
                        .as_str()
                        .filter(|c| !c.trim().is_empty())
                        .ok_or("MCP command required")?;
                    let args = params.get("args").cloned().unwrap_or(json!([]));
                    if !args.is_array() {
                        return Err("MCP args must be an array of strings".into());
                    }
                    let record = json!({"command":command,"args":args,"env":params.get("env").cloned().unwrap_or(json!({}))});
                    config["mcpServers"][id] = record.clone();
                    atomic_json(path, &config)?;
                    let server = Arc::new(Server {
                        worker: std::sync::Mutex::new(None),
                        config: record,
                        client: Mutex::new(None),
                        tools: RwLock::new(vec![]),
                        error: RwLock::new(None),
                    });
                    self.servers
                        .write()
                        .await
                        .insert(id.to_string(), server.clone());
                    self.spawn_server(server);
                }
                Ok(json!({"ok":true}))
            }
            "toggle_skill" => {
                let _guard = self.settings_lock.lock().await;
                let id = params["id"].as_str().ok_or("Skill id required")?;
                if !id
                    .chars()
                    .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
                {
                    return Err("Invalid skill id".into());
                }
                let path = self.root.join("skills").join(format!("{id}.md"));
                let source = std::fs::read_to_string(&path)
                    .map_err(|e| e.to_string())?
                    .replace("\r\n", "\n");
                let (front, body) = source
                    .strip_prefix("---\n")
                    .and_then(|s| s.split_once("\n---\n"))
                    .ok_or("Skill frontmatter missing")?;
                let enabled = params["enabled"]
                    .as_bool()
                    .ok_or("Enabled must be a boolean")?;
                let mut lines: Vec<String> = front
                    .lines()
                    .filter(|line| !line.trim_start().starts_with("enabled:"))
                    .map(str::to_string)
                    .collect();
                lines.push(format!("enabled: {enabled}"));
                let temporary = path.with_extension("md.tmp");
                std::fs::write(
                    &temporary,
                    format!("---\n{}\n---\n{body}", lines.join("\n")),
                )
                .map_err(|e| e.to_string())?;
                std::fs::rename(temporary, path).map_err(|e| e.to_string())?;
                Ok(json!(self.skills()))
            }
            "restart" => {
                self.restart(params["server"].as_str()).await?;
                Ok(json!({"ok":true}))
            }
            "call_tool" => Ok(self
                .call(
                    params["name"].as_str().unwrap_or(""),
                    params["arguments"].clone(),
                    120000,
                )
                .await),
            "kit" => Ok(self.kit(params["action"].as_str().unwrap_or(""), &params["params"])),
            _ => Err(format!("Unknown action: {action}")),
        }
    }

    pub async fn provider_status_event(self: &Arc<Self>) -> Value {
        let status = self.bridge_status("connected", json!(null)).await;
        let tools_arr = status["tools"].clone();
        let tools_count = tools_arr.as_array().map(Vec::len).unwrap_or(0);
        let place_name = self.studio.read().await["placeName"]
            .as_str()
            .unwrap_or("")
            .to_string();
        json!({
            "ok": true,
            "type": "zs-status",
            "connected": true,
            "mcpAlive": status["mcp_alive"],
            "studio": status["studio"],
            "studioApp": status["studio_app"],
            "studioProc": status["studio_proc"],
            "placeName": place_name,
            "tools": tools_count,
            "toolList": tools_arr,
            "servers": status["servers"],
            "skills": status["skills"],
            "globalPrompt": status["globalPrompt"],
        })
    }

    pub async fn handle_provider_message(self: &Arc<Self>, msg: Value) -> Value {
        let kind = msg["type"].as_str().unwrap_or("").to_string();
        match kind.as_str() {
            "status" => self.provider_status_event().await,
            "list_tools" => {
                let tools = self.tools().await;
                json!({ "ok": true, "tools": tools })
            }
            "call_tool" => {
                let name = msg["name"].as_str().unwrap_or("");
                let args = msg.get("arguments").cloned().unwrap_or_else(|| json!({}));
                let timeout_ms = msg["timeout"].as_u64().unwrap_or(120000);
                if name.starts_with("vault_") {
                    match run_blender_py(
                        &self.root,
                        "import json,sys,asset_vault; d=json.loads(sys.stdin.read() or '{}'); ok,res=asset_vault._dispatch(d.get('name',''), d.get('arguments') or {}); print(json.dumps({'ok':ok,'raw':res,'text':json.dumps({k:v for k,v in res.items() if k!='luau'} if isinstance(res,dict) else res),'error':res.get('error') if isinstance(res,dict) else None}))",
                        &json!({ "name": name, "arguments": args }),
                    ) {
                        Ok(mut v) => {
                            if v["ok"] == true && name == "vault_insert_asset" {
                                if let Some(luau) = v["raw"]["luau"].as_str() {
                                    let mut exec_args = json!({ "code": luau });
                                    let studios_res = self.call("list_roblox_studios", json!({}), 10000).await;
                                    if studios_res["ok"] == true {
                                        if let Ok(sval) = serde_json::from_str::<Value>(studios_res["text"].as_str().unwrap_or("{}")) {
                                            if let Some(sid) = sval["studios"].as_array().and_then(|a| a.first()).and_then(|s| s["id"].as_str()) {
                                                exec_args = json!({ "studio_id": sid, "datamodel_type": "Edit", "code": luau });
                                            }
                                        }
                                    }
                                    let exec_res = self.call("execute_luau", exec_args, 60000).await;
                                    let ok_e = exec_res["ok"] == true;
                                    v["ok"] = json!(ok_e);
                                    if !ok_e {
                                        v["error"] = json!(exec_res["error"].as_str().or_else(|| exec_res["text"].as_str()).unwrap_or("Open Roblox Studio first."));
                                    } else {
                                        v["text"] = json!(format!("Inserted real vault asset {} into Workspace! {}", v["raw"]["name"].as_str().unwrap_or(""), exec_res["text"].as_str().unwrap_or("")));
                                    }
                                }
                            }
                            if let Some(obj) = v.as_object_mut() { obj.remove("raw"); }
                            v
                        }
                        Err(e) => json!({"ok": false, "error": e}),
                    }
                } else if name.starts_with("blender_") {
                    match run_blender_py(
                        &self.root,
                        "import json,sys,blender_mcp; d=json.loads(sys.stdin.read() or '{}'); ok,res=blender_mcp._dispatch(d.get('name',''), d.get('arguments') or {}); print(json.dumps({'ok':ok,'text':json.dumps(res),'error':res.get('error')}))",
                        &json!({ "name": name, "arguments": args }),
                    ) {
                        Ok(v) => v,
                        Err(e) => json!({"ok": false, "error": e}),
                    }
                } else {
                    self.call(name, args, timeout_ms).await
                }
            }
            "restart_mcp" => {
                let result = self.restart(msg["server"].as_str()).await;
                let health = self.health().await;
                let alive = health.iter().any(|s| s["alive"] == true);
                json!({ "ok": result.is_ok(), "alive": alive, "error": result.err() })
            }
            "add_server" | "remove_server" => match self.request(&kind, msg).await {
                Ok(_) => json!({ "ok": true, "restarting": false }),
                Err(error) => json!({ "ok": false, "error": error }),
            },
            "read_skill" => {
                let key = msg["skill_id"]
                    .as_str()
                    .or(msg["name"].as_str())
                    .unwrap_or("");
                let skill = self
                    .skills()
                    .into_iter()
                    .find(|s| s["id"] == key || s["name"] == key);
                json!({
                    "ok": skill.is_some(),
                    "skill": skill,
                    "error": if skill.is_none() { Some("Skill not found") } else { None }
                })
            }
            "zs_kit" => {
                let action = msg["action"].as_str().unwrap_or("");
                let params = msg.get("params").cloned().unwrap_or_else(|| json!({}));
                self.kit(action, &params)
            }
            "reconnect" => json!({ "ok": true }),
            _ => json!({ "ok": false, "error": format!("Unknown provider message: {kind}") }),
        }
    }
}
fn open_with_os(target: &std::ffi::OsStr) -> Result<(), String> {
    let bin = if cfg!(windows) {
        "explorer.exe"
    } else if cfg!(target_os = "macos") {
        "open"
    } else {
        "xdg-open"
    };
    let mut command = tokio::process::Command::new(bin);
    command.arg(target);
    #[cfg(windows)]
    command.creation_flags(0x08000000);
    command.spawn().map_err(|e| e.to_string())?;
    Ok(())
}
fn read_json(path: PathBuf) -> Value {
    std::fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or(json!({}))
}
fn atomic_json(path: PathBuf, value: &Value) -> Result<(), String> {
    let temp = path.with_extension("json.tmp");
    std::fs::write(
        &temp,
        serde_json::to_vec_pretty(value).map_err(|e| e.to_string())?,
    )
    .map_err(|e| e.to_string())?;
    std::fs::rename(temp, path).map_err(|e| e.to_string())
}

fn desktop_arguments(source: &str) -> Result<Vec<String>, String> {
    if source.trim().starts_with('[') {
        return serde_json::from_str(source).map_err(|e| e.to_string());
    }
    let mut output = vec![];
    let mut token = String::new();
    let mut quote = None;
    let mut started = false;
    for c in source.chars() {
        if let Some(active) = quote {
            if c == active {
                quote = None
            } else {
                token.push(c)
            }
        } else if c == '"' || c == '\'' {
            quote = Some(c);
            started = true
        } else if c.is_whitespace() {
            if started {
                output.push(std::mem::take(&mut token));
                started = false
            }
        } else {
            token.push(c);
            started = true
        }
    }
    if quote.is_some() {
        return Err("Unclosed quote in MCP arguments".into());
    }
    if started {
        output.push(token)
    }
    Ok(output)
}

fn prompt_wants_3d_model(text: &str) -> bool {
    let low = text.to_ascii_lowercase();
    const KEYWORDS: &[&str] = &[
        "3d", "model", "mesh", "prop", "weapon", "sword", "crate", "pillar",
        "turret", "statue", "vehicle", "car", "gun", "armor", "helmet",
        "shield", "house", "castle", "tree", "character", "rig", "blender",
        "glb", "obj", "fbx", "sculpt", "asset", "leaderboard", "trophy",
        "board", "sign", "booth", "portal", "pedestal", "chest", "furniture",
        "chair", "table", "lamp", "dragon", "monster", "boss", "pet", "npc",
        "map", "arena", "lobby", "island", "shop", "stand", "kiosk", "throne",
        "arcade", "machine",
    ];
    low.contains("high poly")
        || low.contains("high-poly")
        || low.contains("low poly")
        || low.contains("low-poly")
        || low.split(|c: char| !c.is_ascii_alphanumeric())
            .any(|tok| KEYWORDS.contains(&tok))
}

fn prompt_wants_animation(text: &str) -> bool {
    let low = text.to_ascii_lowercase();
    const ANIM_KW: &[&str] = &[
        "anim", "animate", "animation", "animations", "animforge", "slash",
        "punch", "kick", "walk", "run", "idle", "emote", "rig", "r6", "r15",
        "motor6d", "keyframe", "keyframesequence", "moveset", "combo", "swing",
        "attack", "dash", "flip", "jump",
    ];
    low.split(|c: char| !c.is_ascii_alphanumeric())
        .any(|tok| ANIM_KW.contains(&tok))
}

fn reasoning_profile(level: &str) -> (u64, f64, Option<&'static str>, usize, usize, &'static str) {
    match level.to_ascii_lowercase().as_str() {
        "instant" => (2048, 0.40, None, 2, 2400, "FAST crisp build (prefer blender_create_preset if matching any AAA blueprint)."),
        "low" => (3072, 0.32, None, 3, 3400, "Clean beveled multi-part build with PBR colors (use blender_create_preset when matching)."),
        "high" => (6144, 0.22, Some("medium"), 5, 6800, "HIGH-POLY AAA BUILD (16-30+ named parts, Bevel + smooth shading, recessed panels, metallic & emissive trims — use blender_create_preset(detail='high') when matching!)."),
        "max" => (8192, 0.18, Some("high"), 6, 8800, "MASTER-TIER AAA SHOWCASE BUILD (20-35+ layered named parts, Bevel + smooth shading, rich PBR + glowing accents — use blender_create_preset(detail='max') when matching!)."),
        _ => (4096, 0.28, Some("low"), 4, 4800, "Detailed hero build (12+ beveled parts, PBR materials, emissive trims — prefer blender_create_preset for instant AAA quality)."),
    }
}

fn select_relevant_skills(user_text: &str, skills: &[Value], use_blender: bool, max_skills: usize, max_chars: usize) -> (String, Vec<String>) {
    const STOP: &[&str] = &[
        "the", "and", "for", "with", "that", "this", "from", "into", "your", "have",
        "make", "create", "build", "use", "using", "need", "want", "please", "help",
        "roblox", "studio", "game", "new", "can", "will", "like", "just", "all",
    ];
    let low_u = user_text.to_ascii_lowercase();
    let wants_anim = prompt_wants_animation(&low_u);
    let wants_high = low_u.contains("high poly") || low_u.contains("high-poly") || low_u.contains("detailed") || low_u.contains("aaa") || low_u.contains("leaderboard") || low_u.contains("trophy");
    let tokens: Vec<String> = low_u
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|t| t.len() >= 3 && !STOP.contains(t))
        .map(str::to_string)
        .collect();
    let mut scored: Vec<(i32, &Value)> = Vec::new();
    for s in skills {
        if s["enabled"] == false {
            continue;
        }
        let sid = s["id"].as_str().unwrap_or("");
        let name = s["name"].as_str().unwrap_or("");
        let tagline = s["tagline"].as_str().unwrap_or("");
        let cat = s["category"].as_str().unwrap_or("");
        let content = s["content"].as_str().unwrap_or("");
        if content.trim().is_empty() {
            continue;
        }
        let hay = format!("{sid} {name} {tagline} {cat}").to_ascii_lowercase();
        let sid_low = sid.to_ascii_lowercase();
        let name_low = name.to_ascii_lowercase();
        let mut score = 0i32;
        if sid == "game-asset-vault" && (use_blender || low_u.contains("asset") || low_u.contains("model") || low_u.contains("booth") || low_u.contains("stand") || low_u.contains("pet") || low_u.contains("tree") || low_u.contains("rock") || low_u.contains("sign") || low_u.contains("billboard") || low_u.contains("portal") || low_u.contains("pillar") || low_u.contains("lamp") || low_u.contains("prop") || low_u.contains("vault")) {
            score += 130;
        } else if sid == "blender-3d-roblox-builds" {
            if use_blender {
                score += 120;
            } else {
                continue;
            }
        } else if sid == "animforge" && wants_anim {
            score += 120;
        } else if sid == "roblox-studio-master" && (use_blender || wants_anim || wants_high) {
            score += 80;
        } else if s["mode"] == "always" {
            score += 6;
        }
        let preview: String = content.chars().take(1200).collect::<String>().to_ascii_lowercase();
        for tok in &tokens {
            if hay.contains(tok.as_str()) {
                score += if sid_low.contains(tok.as_str()) || name_low.contains(tok.as_str()) { 14 } else { 6 };
            } else if preview.contains(tok.as_str()) {
                score += 2;
            }
        }
        if use_blender && (hay.contains("blender") || hay.contains("3d") || hay.contains("mesh") || hay.contains("asset-pipeline") || hay.contains("world")) {
            score += 8;
        }
        if (tokens.iter().any(|t| matches!(t.as_str(), "leaderboard" | "gui" | "hud" | "menu"))) && hay.contains("ui") {
            score += 10;
        }
        if score > 0 {
            scored.push((score, s));
        }
    }
    scored.sort_by(|a, b| b.0.cmp(&a.0));
    let mut blocks = Vec::new();
    let mut ids = Vec::new();
    let mut seen_base = std::collections::BTreeSet::new();
    let mut budget = max_chars;
    for (_, s) in scored {
        if ids.len() >= max_skills || budget < 300 {
            break;
        }
        let sid = s["id"].as_str().unwrap_or("");
        let base = sid.strip_prefix("rsk-").unwrap_or(sid).to_ascii_lowercase();
        if !seen_base.insert(base) {
            continue;
        }
        let name = s["name"].as_str().unwrap_or(sid);
        let per_cap = budget.min(if sid == "blender-3d-roblox-builds" { 1800 } else { 1100 });
        let body: String = s["content"].as_str().unwrap_or("").trim().chars().take(per_cap).collect();
        budget = budget.saturating_sub(body.len());
        blocks.push(format!("[Skill Playbook: {name}]\n{body}"));
        ids.push(sid.to_string());
    }
    (blocks.join("\n\n"), ids)
}

fn builtin_vault_tools() -> Vec<Value> {
    vec![
        json!({
            "name": "vault_list_packs",
            "server": "vault",
            "description": "List installed real Roblox game asset packs (.rbxl files in ZeroScript Game Asset Vault) with model and MeshPart counts.",
            "inputSchema": { "type": "object", "properties": {} }
        }),
        json!({
            "name": "vault_search_assets",
            "server": "vault",
            "description": "Search 505 real high-poly Models and 7,830 real MeshParts inside the user's installed .rbxl game files (+1_stone_skipping, Please_Donate_Fully_Scripted). Call this FIRST before building any prop, booth, stand, pet, tree, rock, sign, billboard, pillar, or portal!",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": { "type": "string", "description": "Asset keywords (e.g. 'booth', 'pet', 'tree', 'rock', 'sign', 'billboard', 'portal')" },
                    "pack": { "type": "string", "description": "Optional pack filter" },
                    "limit": { "type": "integer", "description": "Max results (default 12)" }
                },
                "required": ["query"]
            }
        }),
        json!({
            "name": "vault_insert_asset",
            "server": "vault",
            "description": "Insert a REAL high-poly Model/MeshPart (genuine rbxassetid MeshIds & TextureIDs + exact CFrames) from the Game Asset Vault directly into Roblox Studio Workspace.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "asset_id": { "type": "string", "description": "Asset id returned by vault_search_assets" },
                    "name": { "type": "string", "description": "Optional custom model name in Workspace" }
                },
                "required": ["asset_id"]
            }
        }),
    ]
}

fn builtin_blender_tools() -> Vec<Value> {
    vec![
        json!({
            "name": "blender_status",
            "server": "blender",
            "description": "Check built-in Blender detection (installed path, version, headless vs fallback mode, exports folder, and preset list).",
            "inputSchema": { "type": "object", "properties": {} }
        }),
        json!({
            "name": "blender_create_preset",
            "server": "blender",
            "description": "FAST AAA high-poly Blender 4.2 blueprint builder (15-35+ beveled PBR parts in ~2s, auto-pushed to Studio!). Presets: gun/rifle/ar/ak47, pistol/handgun, sniper, leaderboard, car/supercar, chest, portal, throne, trophy, sword/katana, crate, wall, pillar, turret.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "preset": { "type": "string", "enum": ["gun", "pistol", "sniper", "leaderboard", "car", "chest", "portal", "throne", "trophy", "crate", "wall", "sword", "pillar", "turret"], "description": "AAA blueprint preset to build" },
                    "detail": { "type": "string", "enum": ["low", "medium", "high", "max"], "description": "Bevel & smoothness detail level (default high)" },
                    "filename": { "type": "string", "description": "Base output filename without extension" },
                    "format": { "type": "string", "enum": ["glb", "obj", "fbx"], "description": "Export format (default glb)" }
                },
                "required": ["preset"]
            }
        }),
        json!({
            "name": "blender_create_primitive",
            "server": "blender",
            "description": "Create a Roblox-scaled primitive mesh (box, cylinder, sphere, cone, torus) and export it cleanly to exports/blender/.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "shape": { "type": "string", "enum": ["box", "cylinder", "sphere", "cone", "torus"] },
                    "name": { "type": "string" },
                    "size": { "type": "array", "items": { "type": "number" } },
                    "location": { "type": "array", "items": { "type": "number" } },
                    "format": { "type": "string", "enum": ["glb", "obj", "fbx"] }
                },
                "required": ["shape"]
            }
        }),
        json!({
            "name": "blender_run_python",
            "server": "blender",
            "description": "Execute a headless Blender bpy Python script (requires Blender installed). Optionally exports to exports/blender/.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "code": { "type": "string" },
                    "export_filename": { "type": "string" }
                },
                "required": ["code"]
            }
        }),
        json!({
            "name": "blender_export_mesh",
            "server": "blender",
            "description": "Export an existing .blend file to Roblox-ready .glb, .obj, or .fbx inside exports/blender/.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "blend_path": { "type": "string" },
                    "output_filename": { "type": "string" },
                    "format": { "type": "string", "enum": ["glb", "obj", "fbx"] }
                },
                "required": ["blend_path"]
            }
        }),
        json!({
            "name": "blender_inspect_blend",
            "server": "blender",
            "description": "Inspect objects, vertices, triangles, materials, dimensions, and UV layers inside a .blend file.",
            "inputSchema": {
                "type": "object",
                "properties": { "blend_path": { "type": "string" } },
                "required": ["blend_path"]
            }
        }),
    ]
}

fn run_blender_py(root: &Path, expr: &str, input_json: &Value) -> Result<Value, String> {
    let py = if cfg!(windows) { "python" } else { "python3" };
    let mut cmd = std::process::Command::new(py);
    cmd.current_dir(root)
        .arg("-c")
        .arg(expr)
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    let mut child = cmd.spawn().map_err(|e| format!("Python unavailable: {e}"))?;
    if let Some(mut sin) = child.stdin.take() {
        use std::io::Write;
        let payload = serde_json::to_vec(input_json).map_err(|e| e.to_string())?;
        let _ = sin.write_all(&payload);
    }
    let out = child.wait_with_output().map_err(|e| e.to_string())?;
    let stdout = String::from_utf8_lossy(&out.stdout);
    let stderr = String::from_utf8_lossy(&out.stderr);
    if !out.status.success() {
        return Err(format!("blender_mcp failed: {}", stderr.trim()));
    }
    serde_json::from_str(stdout.trim()).map_err(|e| format!("Invalid blender_mcp JSON: {e}"))
}

// ── Token Usage Tracking & Token Saver (pure stdlib UTC civil dates) ────────

const ANTIGRAVITY_MODELS: &[&str] = &[
    "Gemini Helium (High)",
    "Gemini Helium (Medium)",
    "Gemini Neon (High)",
    "Gemini Carbon (High)",
    "Gemini Hydrogen (High)",
    "Orchestrator (Neon)",
];

fn estimate_tokens(text: &str) -> u64 {
    if text.is_empty() {
        0
    } else {
        ((text.len() as u64) + 3) / 4
    }
}

fn days_to_ymd(z: i64) -> (i64, u32, u32) {
    let z = z + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe as i64 + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let m = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    let y = if m <= 2 { y + 1 } else { y };
    (y, m, d)
}

fn ymd_to_days(y: i64, m: u32, d: u32) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = (y - era * 400) as u64;
    let mp = if m > 2 { m - 3 } else { m + 9 } as u64;
    let doy = (153 * mp + 2) / 5 + d as u64 - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe as i64 - 719_468
}

fn parse_ymd_days(s: &str) -> Option<i64> {
    let mut parts = s.split('-');
    let y: i64 = parts.next()?.parse().ok()?;
    let m: u32 = parts.next()?.parse().ok()?;
    let d: u32 = parts.next()?.parse().ok()?;
    Some(ymd_to_days(y, m, d))
}

fn today_unix_days() -> i64 {
    let secs = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0);
    secs / 86_400
}

fn format_days_ymd(days: i64) -> String {
    let (y, m, d) = days_to_ymd(days);
    format!("{y:04}-{m:02}-{d:02}")
}

fn short_month(m: u32) -> &'static str {
    match m {
        1 => "Jan", 2 => "Feb", 3 => "Mar", 4 => "Apr",
        5 => "May", 6 => "Jun", 7 => "Jul", 8 => "Aug",
        9 => "Sep", 10 => "Oct", 11 => "Nov", 12 => "Dec",
        _ => "?",
    }
}

fn default_token_config() -> Value {
    json!({
        "tokenSaver": true,
        "dailyLimit": 250000u64,
        "weeklyLimit": 1500000u64,
        "monthlyLimit": 5000000u64,
        "enforceLimit": false
    })
}

fn load_token_store(path: &Path) -> Value {
    let raw = read_json(path.to_path_buf());
    let mut cfg = default_token_config();
    if let (Some(dst), Some(src)) = (cfg.as_object_mut(), raw["config"].as_object()) {
        for (k, v) in src {
            dst.insert(k.clone(), v.clone());
        }
    }
    let entries = if raw["entries"].is_array() { raw["entries"].clone() } else { json!([]) };
    json!({ "config": cfg, "entries": entries })
}

fn build_token_summary(store: &Value) -> Value {
    let cfg = store["config"].clone();
    let entries = store["entries"].as_array().cloned().unwrap_or_default();
    let today_d = today_unix_days();
    let today_s = format_days_ymd(today_d);
    let (cur_y, cur_m, _) = days_to_ymd(today_d);

    let mut today_tok: u64 = 0;
    let mut week_tok: u64 = 0;
    let mut month_tok: u64 = 0;
    let mut saved_total: u64 = 0;

    let mut daily_map: std::collections::BTreeMap<String, (u64, u64)> = std::collections::BTreeMap::new();
    let mut monthly_map: std::collections::BTreeMap<String, (u64, u64)> = std::collections::BTreeMap::new();
    let mut by_model: std::collections::BTreeMap<(String, String), (u64, u64, u64, u64, u64)> = std::collections::BTreeMap::new();

    for e in &entries {
        let ds = e["date"].as_str().unwrap_or("");
        let tot = e["totalTokens"].as_u64().unwrap_or(0);
        let pt = e["promptTokens"].as_u64().unwrap_or(0);
        let ct = e["completionTokens"].as_u64().unwrap_or(0);
        let sv = e["savedEstimate"].as_u64().unwrap_or(0);
        saved_total += sv;
        if ds == today_s {
            today_tok += tot;
        }
        if let Some(ed) = parse_ymd_days(ds) {
            let delta = today_d - ed;
            if (0..7).contains(&delta) {
                week_tok += tot;
            }
            if (0..30).contains(&delta) {
                month_tok += tot;
            }
        }
        if !ds.is_empty() {
            let db = daily_map.entry(ds.to_string()).or_insert((0, 0));
            db.0 += tot;
            db.1 += sv;
            if ds.len() >= 7 {
                let ym = &ds[..7];
                let mb = monthly_map.entry(ym.to_string()).or_insert((0, 0));
                mb.0 += tot;
                mb.1 += sv;
            }
        }
        let prov = e["provider"].as_str().unwrap_or("unknown").to_string();
        let mdl = e["model"].as_str().unwrap_or("default").to_string();
        let mb = by_model.entry((prov, mdl)).or_insert((0, 0, 0, 0, 0));
        mb.0 += 1;
        mb.1 += pt;
        mb.2 += ct;
        mb.3 += tot;
        mb.4 += sv;
    }

    let mut daily_series = Vec::new();
    for i in (0..14).rev() {
        let d = today_d - i;
        let ds = format_days_ymd(d);
        let (_, m, day) = days_to_ymd(d);
        let (tok, sav) = daily_map.get(&ds).copied().unwrap_or((0, 0));
        daily_series.push(json!({
            "date": ds,
            "label": format!("{} {:02}", short_month(m), day),
            "tokens": tok,
            "saved": sav
        }));
    }

    let mut weekly_series = Vec::new();
    for w in (0..8).rev() {
        let end_d = today_d - w * 7;
        let start_d = end_d - 6;
        let (_, sm, sday) = days_to_ymd(start_d);
        let mut wt = 0u64;
        let mut ws = 0u64;
        for off in 0..7 {
            let cds = format_days_ymd(start_d + off);
            if let Some(&(t, s)) = daily_map.get(&cds) {
                wt += t;
                ws += s;
            }
        }
        weekly_series.push(json!({
            "date": format_days_ymd(start_d),
            "label": format!("{} {:02}", short_month(sm), sday),
            "tokens": wt,
            "saved": ws
        }));
    }

    let mut monthly_series = Vec::new();
    for off in (0..6).rev() {
        let total_m = (cur_y * 12 + (cur_m as i64 - 1)) - off;
        let yy = total_m.div_euclid(12);
        let mm = (total_m.rem_euclid(12) + 1) as u32;
        let ym = format!("{yy:04}-{mm:02}");
        let (mt, ms) = monthly_map.get(&ym).copied().unwrap_or((0, 0));
        monthly_series.push(json!({
            "month": ym,
            "label": format!("{} {:02}", short_month(mm), yy.rem_euclid(100)),
            "tokens": mt,
            "saved": ms
        }));
    }

    let mut model_rows: Vec<Value> = by_model
        .into_iter()
        .map(|((prov, mdl), (req, pt, ct, tot, sv))| {
            json!({
                "provider": prov,
                "model": mdl,
                "requests": req,
                "promptTokens": pt,
                "completionTokens": ct,
                "totalTokens": tot,
                "savedEstimate": sv
            })
        })
        .collect();
    model_rows.sort_by(|a, b| b["totalTokens"].as_u64().unwrap_or(0).cmp(&a["totalTokens"].as_u64().unwrap_or(0)));

    json!({
        "ok": true,
        "config": cfg,
        "today": today_tok,
        "week": week_tok,
        "month": month_tok,
        "savedTotal": saved_total,
        "totalRequests": entries.len(),
        "dailySeries": daily_series,
        "weeklySeries": weekly_series,
        "monthlySeries": monthly_series,
        "byModel": model_rows
    })
}

fn get_token_summary(root: &Path) -> Value {
    let store = load_token_store(&root.join("token_usage.json"));
    build_token_summary(&store)
}

fn record_token_usage(
    root: &Path,
    provider: &str,
    model: &str,
    prompt_tokens: u64,
    completion_tokens: u64,
    total_tokens: u64,
    saved_estimate: u64,
) -> Value {
    let path = root.join("token_usage.json");
    let mut store = load_token_store(&path);
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let tt = if total_tokens == 0 { prompt_tokens + completion_tokens } else { total_tokens };
    let entry = json!({
        "ts": ts,
        "date": format_days_ymd(today_unix_days()),
        "provider": provider,
        "model": model,
        "promptTokens": prompt_tokens,
        "completionTokens": completion_tokens,
        "totalTokens": tt,
        "savedEstimate": saved_estimate
    });
    if let Some(arr) = store["entries"].as_array_mut() {
        arr.push(entry);
        if arr.len() > 5000 {
            let drain_n = arr.len() - 5000;
            arr.drain(0..drain_n);
        }
    }
    let _ = atomic_json(path, &store);
    build_token_summary(&store)
}

fn trim_messages_for_token_saver(raw: &[Value], enabled: bool) -> (Vec<Value>, u64) {
    if !enabled {
        return (raw.to_vec(), 0);
    }
    let raw_chars: usize = raw
        .iter()
        .map(|m| m["content"].as_str().unwrap_or("").len())
        .sum();
    let start = raw.len().saturating_sub(10);
    let mut trimmed: Vec<Value> = raw[start..].to_vec();
    let len = trimmed.len();
    for (i, m) in trimmed.iter_mut().enumerate() {
        if m["role"] == "tool" && i + 1 < len {
            let txt = m["content"].as_str().unwrap_or("");
            if txt.len() > 2500 {
                let head: String = txt.chars().take(1800).collect();
                let tail: String = txt.chars().rev().take(500).collect::<String>().chars().rev().collect();
                m["content"] = json!(format!("{head}\n...[truncated for token savings]...\n{tail}"));
            }
        }
    }
    let new_chars: usize = trimmed
        .iter()
        .map(|m| m["content"].as_str().unwrap_or("").len())
        .sum();
    let saved = (raw_chars.saturating_sub(new_chars) as u64) / 4;
    (trimmed, saved)
}

// ── Google Antigravity (`agy` CLI & MCP config) ─────────────────────────────

fn agy_candidate_paths(home: &Path, local: &Path, appdata: &Path) -> Vec<PathBuf> {
    #[cfg(windows)]
    {
        let _ = (home, local, appdata);
        vec![
            local.join("agy").join("bin").join("agy.exe"),
            local.join("agy").join("bin").join("agy.cmd"),
            home.join(".agy").join("bin").join("agy.exe"),
            home.join(".local").join("bin").join("agy.exe"),
            home.join(".local").join("bin").join("agy"),
            local.join("Programs").join("Antigravity").join("agy.exe"),
            local
                .join("Programs")
                .join("Antigravity")
                .join("resources")
                .join("bin")
                .join("agy.exe"),
            appdata.join("npm").join("agy.cmd"),
            home.join(".gemini").join("antigravity").join("bin").join("agy.exe"),
            home.join(".gemini").join("antigravity").join("bin").join("agy"),
        ]
    }
    #[cfg(not(windows))]
    {
        let _ = (local, appdata);
        vec![
            home.join(".local").join("bin").join("agy"),
            home.join(".agy").join("bin").join("agy"),
            home.join(".gemini").join("antigravity").join("bin").join("agy"),
            PathBuf::from("/opt/homebrew/bin/agy"),
            PathBuf::from("/usr/local/bin/agy"),
            PathBuf::from("/Applications/Antigravity.app/Contents/MacOS/agy"),
            PathBuf::from("/Applications/Antigravity.app/Contents/Resources/bin/agy"),
        ]
    }
}

fn find_agy_binary() -> Option<PathBuf> {
    if let Ok(path_var) = std::env::var("PATH") {
        let sep = if cfg!(windows) { ';' } else { ':' };
        let names: &[&str] = if cfg!(windows) {
            &["agy.exe", "agy.cmd", "agy"]
        } else {
            &["agy"]
        };
        for dir in path_var.split(sep) {
            for nm in names {
                let p = PathBuf::from(dir).join(nm);
                if p.is_file() {
                    return Some(p);
                }
            }
        }
    }
    let home = std::env::var("USERPROFILE")
        .or_else(|_| std::env::var("HOME"))
        .unwrap_or_default();
    let home_pb = PathBuf::from(&home);
    let local = std::env::var("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(|_| home_pb.join("AppData").join("Local"));
    let appdata = std::env::var("APPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(|_| home_pb.join("AppData").join("Roaming"));
    for p in agy_candidate_paths(&home_pb, &local, &appdata) {
        if p.is_file() {
            return Some(p);
        }
    }
    None
}

fn map_antigravity_cli_flags(model_name: &str) -> (Option<String>, Option<String>) {
    let trimmed = model_name.trim();
    if trimmed.is_empty() {
        return (None, None);
    }
    let low = trimmed.to_ascii_lowercase();
    match low.as_str() {
        "gemini helium (high)" => (Some("gemini-helium".into()), Some("high".into())),
        "gemini helium (medium)" => (Some("gemini-helium".into()), Some("medium".into())),
        "gemini helium (low)" => (Some("gemini-helium".into()), Some("low".into())),
        "gemini neon (high)" => (Some("gemini-4-neon".into()), Some("high".into())),
        "gemini carbon (high)" => (Some("gemini-4-carbon".into()), Some("high".into())),
        "gemini hydrogen (high)" => (Some("gemini-4-hydrogen".into()), Some("high".into())),
        _ if low.contains("orchestrator") => (None, None),
        _ if !trimmed.contains(' ') && !trimmed.contains('(') && !trimmed.contains(')') => {
            (Some(trimmed.to_string()), None)
        }
        _ => (None, None),
    }
}

fn resolve_gemini_fallback_key(
    _root: &Path,
    explicit_key: &str,
    saved_profile: Option<&Value>,
    cfg: &Value,
) -> String {
    let ek = explicit_key.trim();
    if !ek.is_empty() {
        return ek.to_string();
    }
    if let Some(sk) = saved_profile
        .and_then(|p| p["apiKey"].as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        return sk.to_string();
    }
    if let Some(arr) = cfg["profiles"].as_array() {
        for p in arr {
            let k = p["kind"].as_str().unwrap_or("").trim().to_ascii_lowercase();
            if matches!(k.as_str(), "gemini" | "google") {
                if let Some(ak) = p["apiKey"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
                    return ak.to_string();
                }
            }
        }
    }
    for env_name in ["GEMINI_API_KEY", "GOOGLE_API_KEY"] {
        if let Ok(v) = std::env::var(env_name) {
            let vt = v.trim();
            if !vt.is_empty() {
                return vt.to_string();
            }
        }
    }
    String::new()
}

fn antigravity_mcp_config_path() -> PathBuf {
    let home = std::env::var("USERPROFILE").or_else(|_| std::env::var("HOME")).unwrap_or_else(|_| ".".into());
    PathBuf::from(home).join(".gemini").join("antigravity").join("mcp_config.json")
}

fn agy_install_command() -> &'static str {
    if cfg!(windows) {
        "irm https://antigravity.google/cli/install.ps1 | iex"
    } else {
        "curl -fsSL https://antigravity.google/cli/install.sh | bash"
    }
}

fn get_antigravity_status(root: &Path) -> Value {
    let bin = find_agy_binary();
    let cfg_path = antigravity_mcp_config_path();
    let data = read_json(cfg_path.clone());
    let configured = data["mcpServers"]["zeroscript-blender"].is_object()
        || data["mcpServers"]["zeroscript-roblox"].is_object();
    let chat_cfg = read_json(root.join("chat_config.json"));
    let has_gemini_key = !resolve_gemini_fallback_key(root, "", None, &chat_cfg).is_empty();
    json!({
        "ok": true,
        "installed": bin.is_some(),
        "binaryPath": bin.map(|p| p.to_string_lossy().to_string()).unwrap_or_default(),
        "mcpConfigured": configured,
        "mcpConfigPath": cfg_path.to_string_lossy().to_string(),
        "hasGeminiKey": has_gemini_key,
        "installCommand": agy_install_command(),
        "models": ANTIGRAVITY_MODELS
    })
}

fn install_antigravity_mcp(root: &Path) -> Result<Value, String> {
    let cfg_path = antigravity_mcp_config_path();
    if let Some(parent) = cfg_path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let mut data = read_json(cfg_path.clone());
    if !data.is_object() {
        data = json!({});
    }
    if !data["mcpServers"].is_object() {
        data["mcpServers"] = json!({});
    }
    let py = if cfg!(windows) { "python" } else { "python3" };
    let blender_script = root.join("blender_mcp.py");
    let bridge_script = root.join("bridge.py");
    if let Some(srvs) = data["mcpServers"].as_object_mut() {
        srvs.insert(
            "zeroscript-blender".to_string(),
            json!({ "command": py, "args": [blender_script.to_string_lossy().to_string()] }),
        );
        if bridge_script.is_file() {
            srvs.insert(
                "zeroscript-roblox".to_string(),
                json!({ "command": py, "args": [bridge_script.to_string_lossy().to_string()] }),
            );
        }
    }
    atomic_json(cfg_path, &data)?;
    Ok(get_antigravity_status(root))
}

async fn invoke_agy_cli(
    agy_bin: &Path,
    prompt_text: &str,
    cli_model: Option<&str>,
    cli_effort: Option<&str>,
) -> Result<(bool, String, String), String> {
    let bin = agy_bin.to_path_buf();
    let prompt = prompt_text.to_string();
    let model = cli_model.map(str::to_string);
    let effort = cli_effort.map(str::to_string);
    let res = tokio::time::timeout(
        std::time::Duration::from_secs(120),
        tokio::task::spawn_blocking(move || {
            let mut cmd = std::process::Command::new(&bin);
            cmd.arg("-p").arg(&prompt).arg("--output-format").arg("json");
            if let Some(m) = model.as_deref().filter(|s| !s.is_empty()) {
                cmd.arg("--model").arg(m);
            }
            if let Some(e) = effort.as_deref().filter(|s| !s.is_empty()) {
                cmd.arg("--effort").arg(e);
            }
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                cmd.creation_flags(0x08000000);
            }
            cmd.output()
        }),
    )
    .await;
    match res {
        Err(_) => Err("Antigravity CLI timed out after 120s.".to_string()),
        Ok(Err(e)) => Err(format!("Antigravity task error: {e}")),
        Ok(Ok(Err(e))) => Err(format!("Failed to launch agy CLI: {e}")),
        Ok(Ok(Ok(out))) => {
            let stdout = String::from_utf8_lossy(&out.stdout).trim().to_string();
            let stderr = String::from_utf8_lossy(&out.stderr).trim().to_string();
            Ok((out.status.success(), stdout, stderr))
        }
    }
}

fn parse_agy_json_error(ok: bool, stdout: &str, stderr: &str) -> Option<String> {
    if let Ok(parsed) = serde_json::from_str::<Value>(stdout) {
        if parsed.is_object() {
            let status_err = parsed["status"]
                .as_str()
                .map(|s| s.eq_ignore_ascii_case("error"))
                .unwrap_or(false);
            let err_field = parsed["error"]
                .as_str()
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(str::to_string);
            if status_err || err_field.is_some() {
                return Some(err_field.unwrap_or_else(|| {
                    if !stderr.is_empty() {
                        stderr.to_string()
                    } else {
                        "unknown error".to_string()
                    }
                }));
            }
        }
    }
    if !ok && stdout.is_empty() {
        return Some(if stderr.is_empty() {
            "non-zero exit code".to_string()
        } else {
            stderr.to_string()
        });
    }
    None
}

async fn run_antigravity_turn(
    prompt_text: &str,
    system_prompt: &str,
    messages: &[Value],
    tool_specs: &[Value],
    model_name: &str,
    gemini_api_key: &str,
    max_tokens: u64,
) -> Value {
    if let Some(agy_bin) = find_agy_binary() {
        let (cli_model, cli_effort) = map_antigravity_cli_flags(model_name);
        let mut attempt = invoke_agy_cli(
            &agy_bin,
            prompt_text,
            cli_model.as_deref(),
            cli_effort.as_deref(),
        )
        .await;
        if let Ok((ok, ref stdout, ref stderr)) = attempt {
            if let Some(err_msg) = parse_agy_json_error(ok, stdout, stderr) {
                let low_err = err_msg.to_ascii_lowercase();
                let model_err = low_err.contains("model")
                    || low_err.contains("invalid")
                    || low_err.contains("unknown")
                    || low_err.contains("unavailable")
                    || low_err.contains("plan");
                if cli_model.is_some() && model_err {
                    attempt = invoke_agy_cli(&agy_bin, prompt_text, None, None).await;
                }
            }
        }
        match attempt {
            Err(e) => return json!({ "ok": false, "error": e }),
            Ok((ok, stdout, stderr)) => {
                if let Some(err_msg) = parse_agy_json_error(ok, &stdout, &stderr) {
                    let low_err = err_msg.to_ascii_lowercase();
                    if low_err.contains("auth")
                        || low_err.contains("sign in")
                        || low_err.contains("login")
                        || low_err.contains("credential")
                    {
                        return json!({
                            "ok": false,
                            "error": "Antigravity CLI needs sign-in. Open a terminal, run `agy`, sign in with Google once, then retry."
                        });
                    }
                    return json!({ "ok": false, "error": format!("Antigravity CLI error: {err_msg}") });
                }
                let mut text_out = stdout.clone();
                let mut usage = json!({});
                if let Ok(parsed) = serde_json::from_str::<Value>(&stdout) {
                    if parsed.is_object() {
                        if let Some(t) = parsed["result"]
                            .as_str()
                            .or_else(|| parsed["response"].as_str())
                            .or_else(|| parsed["text"].as_str())
                            .or_else(|| parsed["content"].as_str())
                            .or_else(|| parsed["message"].as_str())
                        {
                            text_out = t.to_string();
                        }
                        if parsed["usage"].is_object() {
                            let pt = parsed["usage"]["prompt_tokens"]
                                .as_u64()
                                .or_else(|| parsed["usage"]["input_tokens"].as_u64())
                                .unwrap_or(0);
                            let ct = parsed["usage"]["completion_tokens"]
                                .as_u64()
                                .or_else(|| parsed["usage"]["output_tokens"].as_u64())
                                .unwrap_or(0);
                            let tt = parsed["usage"]["total_tokens"].as_u64().unwrap_or(pt + ct);
                            usage = json!({ "prompt_tokens": pt, "completion_tokens": ct, "total_tokens": tt });
                        }
                    }
                }
                if !usage.is_object() || usage["total_tokens"].as_u64().unwrap_or(0) == 0 {
                    let pt = estimate_tokens(prompt_text);
                    let ct = estimate_tokens(&text_out);
                    usage = json!({ "prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct });
                }
                let (clean_text, fb_calls) = crate::chat::extract_fallback_commands(&text_out);
                return json!({
                    "ok": true,
                    "text": clean_text,
                    "toolCalls": fb_calls,
                    "model": if model_name.trim().is_empty() { "Gemini Helium (High)" } else { model_name },
                    "usage": usage
                });
            }
        }
    }

    if !gemini_api_key.trim().is_empty() {
        let low = model_name.to_ascii_lowercase();
        let gem_model = if low.contains("neon") || low.contains("carbon") || low.contains("orchestrator") {
            "gemini-2.5-pro"
        } else {
            "gemini-2.5-flash"
        };
        match crate::chat::send_turn(
            "gemini",
            "https://generativelanguage.googleapis.com/v1beta",
            gemini_api_key,
            gem_model,
            system_prompt,
            messages,
            tool_specs,
            Some(max_tokens),
            false,
            None,
            None,
        )
        .await
        {
            Ok(mut res) => {
                res["model"] = json!(gem_model);
                return res;
            }
            Err(e) => return json!({ "ok": false, "error": e }),
        }
    }

    let install_cmd = agy_install_command();
    let shell_name = if cfg!(windows) { "PowerShell" } else { "your terminal" };
    json!({
        "ok": false,
        "error": format!(
            "Antigravity CLI (agy) isn't installed yet (the Antigravity Desktop App does not include the standalone agy CLI).\n\n3 quick ways to fix:\n1. Instant (zero setup): Click the model pill below and switch to ZeroScript · Free Auto — works with Roblox Studio & Blender immediately.\n2. Use Antigravity CLI: Run `{install_cmd}` in {shell_name}, run `agy` once to sign in with Google, then retry.\n3. Use a free Gemini API key: Click ✎ below, pick Google Gemini, paste your key from aistudio.google.com, and Save."
        )
    })
}

fn roblox_studio_process_running() -> Option<bool> {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        let mut cmd = std::process::Command::new("tasklist");
        cmd.args(["/NH"]);
        cmd.creation_flags(0x08000000);
        let out = cmd.output().ok()?;
        let txt = String::from_utf8_lossy(&out.stdout).to_ascii_lowercase();
        Some(txt.contains("robloxstudiobeta.exe") || txt.contains("robloxstudio.exe"))
    }
    #[cfg(target_os = "macos")]
    {
        let beta = std::process::Command::new("pgrep")
            .args(["-x", "RobloxStudioBeta"])
            .output()
            .ok()
            .map(|o| o.status.success())
            .unwrap_or(false);
        let main = std::process::Command::new("pgrep")
            .args(["-x", "RobloxStudio"])
            .output()
            .ok()
            .map(|o| o.status.success())
            .unwrap_or(false);
        Some(beta || main)
    }
    #[cfg(not(any(windows, target_os = "macos")))]
    {
        None
    }
}

fn parse_studios_payload(text: &str) -> Option<Vec<Value>> {
    let val: Value = serde_json::from_str(text.trim()).ok()?;
    if let Some(arr) = val.as_array() {
        return Some(arr.clone());
    }
    val["studios"].as_array().cloned()
}

fn studio_metadata_has_place(s: &Value) -> bool {
    if let Some(mode) = s["mode"].as_str() {
        if !mode.trim().is_empty() {
            return true;
        }
    }
    if let Some(pid) = s.get("placeId") {
        if pid.as_u64().map(|n| n > 0).unwrap_or(false)
            || pid.as_str().map(|t| !t.trim().is_empty() && t.trim() != "0").unwrap_or(false)
            || pid.as_bool() == Some(true)
        {
            return true;
        }
    }
    if let Some(file) = s["file"].as_str() {
        if !file.trim().is_empty() {
            return true;
        }
    }
    for key in ["name", "place_name", "placeName"] {
        if let Some(nm) = s[key].as_str() {
            if !nm.trim().is_empty() {
                return true;
            }
        }
    }
    false
}

fn pick_active_studio(studios: &[Value]) -> Option<&Value> {
    if let Some(s) = studios.iter().find(|s| s["active"] == true) {
        return Some(s);
    }
    if let Some(s) = studios.iter().find(|s| studio_metadata_has_place(s)) {
        return Some(s);
    }
    studios.first()
}

fn is_no_place_text(text: &str) -> bool {
    let low = text.to_ascii_lowercase();
    [
        "doesn't have a place",
        "does not have a place",
        "no place opened",
        "previously active studio has disconnected",
        "unable to find an active studio",
        "no active studio",
    ]
    .iter()
    .any(|m| low.contains(m))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_studios_payload_object_and_array() {
        let obj = parse_studios_payload(r#"{"studios":[{"id":"s1","name":"MyPlace","mode":"Edit"}]}"#).unwrap();
        assert_eq!(obj.len(), 1);
        assert_eq!(obj[0]["id"], "s1");

        let arr = parse_studios_payload(r#"[{"id":"s2","active":true,"placeId":123}]"#).unwrap();
        assert_eq!(arr.len(), 1);
        assert_eq!(arr[0]["id"], "s2");

        assert!(parse_studios_payload("not json").is_none());
    }

    #[test]
    fn picks_active_or_place_populated_studio() {
        let list = vec![
            json!({"id":"empty","active":false,"name":null}),
            json!({"id":"open","active":false,"name":"ObbyGame","mode":"Edit"}),
        ];
        assert_eq!(pick_active_studio(&list).unwrap()["id"], "open");

        let list2 = vec![
            json!({"id":"open","active":false,"name":"ObbyGame"}),
            json!({"id":"act","active":true,"name":"MainPlace"}),
        ];
        assert_eq!(pick_active_studio(&list2).unwrap()["id"], "act");
    }

    #[test]
    fn detects_place_metadata_and_no_place_messages() {
        assert!(studio_metadata_has_place(&json!({"mode":"Edit"})));
        assert!(studio_metadata_has_place(&json!({"placeId":98765})));
        assert!(studio_metadata_has_place(&json!({"file":"game.rbxl"})));
        assert!(studio_metadata_has_place(&json!({"name":"Test Place"})));
        assert!(!studio_metadata_has_place(&json!({"id":"x","name":null,"placeId":0})));

        assert!(is_no_place_text("Studio doesn't have a place opened"));
        assert!(is_no_place_text("Unable to find an active Studio"));
        assert!(!is_no_place_text("Available DataModels: Edit\nCurrent studio mode: Edit"));
    }

    #[test]
    fn maps_antigravity_ui_models_to_cli_flags() {
        assert_eq!(
            map_antigravity_cli_flags("Gemini Helium (High)"),
            (Some("gemini-helium".into()), Some("high".into()))
        );
        assert_eq!(
            map_antigravity_cli_flags("Gemini Helium (Medium)"),
            (Some("gemini-helium".into()), Some("medium".into()))
        );
        assert_eq!(
            map_antigravity_cli_flags("Gemini Helium (Low)"),
            (Some("gemini-helium".into()), Some("low".into()))
        );
        assert_eq!(
            map_antigravity_cli_flags("Gemini Neon (High)"),
            (Some("gemini-4-neon".into()), Some("high".into()))
        );
        assert_eq!(
            map_antigravity_cli_flags("Gemini Carbon (High)"),
            (Some("gemini-4-carbon".into()), Some("high".into()))
        );
        assert_eq!(
            map_antigravity_cli_flags("Gemini Hydrogen (High)"),
            (Some("gemini-4-hydrogen".into()), Some("high".into()))
        );
        assert_eq!(map_antigravity_cli_flags("Orchestrator (Neon)"), (None, None));
        assert_eq!(
            map_antigravity_cli_flags("gemini-helium-xhigh"),
            (Some("gemini-helium-xhigh".into()), None)
        );
        assert_eq!(map_antigravity_cli_flags(""), (None, None));
    }

    #[test]
    fn agy_candidates_include_official_install_path() {
        let home = PathBuf::from(r"C:\Users\Test");
        let local = PathBuf::from(r"C:\Users\Test\AppData\Local");
        let appdata = PathBuf::from(r"C:\Users\Test\AppData\Roaming");
        let cands = agy_candidate_paths(&home, &local, &appdata);
        #[cfg(windows)]
        assert!(cands.contains(&local.join("agy").join("bin").join("agy.exe")));
        #[cfg(not(windows))]
        assert!(cands.contains(&home.join(".local").join("bin").join("agy")));
    }

    #[test]
    fn resolves_gemini_fallback_from_saved_gemini_profile() {
        let cfg = json!({
            "profiles": [
                { "id": "openai-1", "kind": "openai", "apiKey": "sk-openai" },
                { "id": "gem-1", "kind": "gemini", "apiKey": "AIza-test-key" }
            ]
        });
        let found = resolve_gemini_fallback_key(Path::new("."), "", None, &cfg);
        assert_eq!(found, "AIza-test-key");
    }

    #[test]
    fn parses_agy_json_error_envelope() {
        let err = parse_agy_json_error(
            true,
            r#"{"status":"ERROR","error":"Unknown model gemini-4-neon"}"#,
            "",
        );
        assert_eq!(err.as_deref(), Some("Unknown model gemini-4-neon"));
        assert_eq!(
            parse_agy_json_error(true, r#"{"status":"SUCCESS","response":"ok"}"#, ""),
            None
        );
    }
}
