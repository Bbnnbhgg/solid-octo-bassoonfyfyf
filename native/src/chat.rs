use serde_json::{json, Value};
use std::{
    collections::BTreeSet,
    fs,
    path::PathBuf,
    sync::atomic::{AtomicU64, Ordering},
    time::Duration,
};
use tokio::time::timeout;

static TEMP_SEQ: AtomicU64 = AtomicU64::new(1);

struct TempGuard(Vec<PathBuf>);

impl Drop for TempGuard {
    fn drop(&mut self) {
        for p in &self.0 {
            let _ = fs::remove_file(p);
        }
    }
}

fn escape_curl_val(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '"' => out.push_str("\\\""),
            '\r' | '\n' => out.push(' '),
            _ => out.push(ch),
        }
    }
    out.push('"');
    out
}

pub fn normalize_protocol(kind: &str) -> &'static str {
    match kind.trim().to_ascii_lowercase().as_str() {
        "anthropic" | "claude" => "anthropic",
        "gemini" | "google" => "gemini",
        _ => "openai",
    }
}

pub fn endpoint_urls(kind: &str, base_url: &str, model: &str) -> Result<(String, String), String> {
    let raw = base_url.trim().trim_end_matches('/');
    if raw.is_empty() {
        return Err("Endpoint / Base URL is required".into());
    }
    if !(raw.starts_with("https://") || raw.starts_with("http://")) {
        return Err("Endpoint URL must start with https:// or http://".into());
    }
    let proto = normalize_protocol(kind);
    match proto {
        "anthropic" => {
            let root = raw.strip_suffix("/messages").unwrap_or(raw).trim_end_matches('/');
            Ok((format!("{root}/messages"), format!("{root}/models")))
        }
        "gemini" => {
            let root = raw.split("/models/").next().unwrap_or(raw).trim_end_matches('/');
            let m = model.trim().trim_start_matches("models/");
            let chat = if m.is_empty() {
                format!("{root}/models")
            } else {
                format!("{root}/models/{m}:generateContent")
            };
            Ok((chat, format!("{root}/models")))
        }
        _ => {
            if raw.contains("text.pollinations.ai/openai") {
                Ok((
                    "https://text.pollinations.ai/openai".to_string(),
                    "https://text.pollinations.ai/models".to_string(),
                ))
            } else if raw.ends_with("/chat/completions") {
                let root = raw.strip_suffix("/chat/completions").unwrap_or(raw).trim_end_matches('/');
                Ok((raw.to_string(), format!("{root}/models")))
            } else if raw.ends_with("/responses") {
                let root = raw.strip_suffix("/responses").unwrap_or(raw).trim_end_matches('/');
                Ok((format!("{root}/chat/completions"), format!("{root}/models")))
            } else {
                Ok((format!("{raw}/chat/completions"), format!("{raw}/models")))
            }
        }
    }
}

async fn http_json(
    method: &str,
    url: &str,
    headers: &[(String, String)],
    body: Option<&Value>,
    timeout_secs: u64,
) -> Result<(u16, Value), String> {
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let pid = std::process::id();
    let dir = std::env::temp_dir();
    let cfg_path = dir.join(format!("zs_curl_cfg_{pid}_{seq}.txt"));
    let body_path = dir.join(format!("zs_curl_body_{pid}_{seq}.json"));

    let mut guards = vec![cfg_path.clone()];
    let mut cfg = String::new();
    cfg.push_str(&format!("url = {}\n", escape_curl_val(url)));
    cfg.push_str(&format!("request = {}\n", escape_curl_val(method)));
    cfg.push_str("silent\nshow-error\nlocation\n");
    cfg.push_str(&format!("max-time = {timeout_secs}\n"));
    cfg.push_str("write-out = \"\\n%{http_code}\"\n");
    cfg.push_str("user-agent = \"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36\"\n");
    for (k, v) in headers {
        let line = format!("{k}: {v}");
        cfg.push_str(&format!("header = {}\n", escape_curl_val(&line)));
    }
    if let Some(payload) = body {
        let json_bytes = serde_json::to_vec(payload).map_err(|e| e.to_string())?;
        fs::write(&body_path, json_bytes).map_err(|e| e.to_string())?;
        guards.push(body_path.clone());
        cfg.push_str(&format!(
            "data-binary = {}\n",
            escape_curl_val(&format!("@{}", body_path.to_string_lossy()))
        ));
    }
    fs::write(&cfg_path, cfg).map_err(|e| e.to_string())?;
    let _cleanup = TempGuard(guards);

    let curl_bin = if cfg!(windows) { "curl.exe" } else { "curl" };
    let mut cmd = tokio::process::Command::new(curl_bin);
    cmd.arg("-K").arg(&cfg_path);
    #[cfg(windows)]
    cmd.creation_flags(0x08000000);

    let output = timeout(Duration::from_secs(timeout_secs + 5), cmd.output())
        .await
        .map_err(|_| "Request timed out".to_string())?
        .map_err(|e| format!("Failed to invoke {curl_bin}: {e}"))?;

    let stdout = String::from_utf8_lossy(&output.stdout).replace("\r\n", "\n");
    if !output.status.success() && stdout.trim().is_empty() {
        let err = String::from_utf8_lossy(&output.stderr).trim().to_string();
        return Err(if err.is_empty() {
            "Network error reaching provider".into()
        } else {
            err
        });
    }

    let (raw_body, code_str) = stdout.trim_end().rsplit_once('\n').unwrap_or((stdout.trim(), "0"));
    let status = code_str.trim().parse::<u16>().unwrap_or(0);
    if status == 0 {
        let err = String::from_utf8_lossy(&output.stderr).trim().to_string();
        return Err(if err.is_empty() {
            "Could not connect to endpoint".into()
        } else {
            err
        });
    }
    let parsed = serde_json::from_str::<Value>(raw_body)
        .unwrap_or_else(|_| json!({ "_raw": raw_body }));
    Ok((status, parsed))
}

async fn http_json_with_retry(
    method: &str,
    url: &str,
    headers: &[(String, String)],
    body: Option<&Value>,
    timeout_secs: u64,
) -> Result<(u16, Value), String> {
    let delays = [600u64, 1500u64];
    for attempt in 0..=delays.len() {
        match http_json(method, url, headers, body, timeout_secs).await {
            Ok((status, data)) => {
                let transient = matches!(status, 408 | 429 | 500 | 502 | 503 | 504);
                if transient && attempt < delays.len() {
                    tokio::time::sleep(Duration::from_millis(delays[attempt])).await;
                    continue;
                }
                return Ok((status, data));
            }
            Err(err) => {
                if attempt < delays.len() {
                    tokio::time::sleep(Duration::from_millis(delays[attempt])).await;
                    continue;
                }
                return Err(err);
            }
        }
    }
    unreachable!()
}

fn provider_error(status: u16, data: &Value) -> String {
    let msg = data["error"]["message"]
        .as_str()
        .or_else(|| data["error"].as_str())
        .or_else(|| data["message"].as_str())
        .or_else(|| data["_raw"].as_str())
        .unwrap_or("Provider returned an error");
    let clipped: String = msg.trim().chars().take(320).collect();
    format!("HTTP {status}: {clipped}")
}

pub async fn fetch_models(kind: &str, base_url: &str, api_key: &str) -> Result<Vec<String>, String> {
    let proto = normalize_protocol(kind);
    let (_, models_url) = endpoint_urls(proto, base_url, "")?;
    let mut headers = vec![("Accept".to_string(), "application/json".to_string())];
    let key = api_key.trim();
    match proto {
        "anthropic" => {
            if !key.is_empty() {
                headers.push(("x-api-key".into(), key.into()));
            }
            headers.push(("anthropic-version".into(), "2023-06-01".into()));
        }
        "gemini" => {
            if !key.is_empty() {
                headers.push(("x-goog-api-key".into(), key.into()));
            }
        }
        _ => {
            if !key.is_empty() {
                headers.push(("Authorization".into(), format!("Bearer {key}")));
            }
        }
    }

    let (status, data) = http_json("GET", &models_url, &headers, None, 25).await?;
    let mut ids = BTreeSet::new();
    if (200..300).contains(&status) {
        if let Some(arr) = data["data"].as_array() {
            for item in arr {
                if let Some(id) = item["id"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
                    ids.insert(id.to_string());
                }
            }
        } else if let Some(arr) = data["models"].as_array() {
            for item in arr {
                if let Some(methods) = item["supportedGenerationMethods"].as_array() {
                    if !methods.iter().any(|m| m.as_str() == Some("generateContent")) {
                        continue;
                    }
                }
                if let Some(id) = item["name"]
                    .as_str()
                    .or_else(|| item["id"].as_str())
                    .map(|s| s.trim().trim_start_matches("models/"))
                    .filter(|s| !s.is_empty())
                {
                    ids.insert(id.to_string());
                }
            }
        }
    }

    // Ollama native fallback when baseUrl is Ollama root or /v1 lacks loaded tags
    if ids.is_empty() && proto == "openai" && base_url.contains("11434") {
        let root = base_url.trim().trim_end_matches('/').strip_suffix("/v1").unwrap_or(base_url.trim().trim_end_matches('/'));
        if let Ok((st, tags)) = http_json("GET", &format!("{root}/api/tags"), &headers, None, 10).await {
            if (200..300).contains(&st) {
                if let Some(arr) = tags["models"].as_array() {
                    for item in arr {
                        if let Some(name) = item["name"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
                            ids.insert(name.to_string());
                        }
                    }
                }
            }
        }
    }

    if !(200..300).contains(&status) && ids.is_empty() {
        return Err(provider_error(status, &data));
    }
    if ids.is_empty() {
        return Err("Endpoint returned 0 models — type a model ID manually below.".into());
    }
    Ok(ids.into_iter().collect())
}

fn sanitize_schema_node(node: &Value, gemini_mode: bool) -> Value {
    let Some(obj) = node.as_object() else {
        return json!({ "type": "string" });
    };
    let mut out = serde_json::Map::new();
    let ty = obj.get("type").and_then(|v| v.as_str()).unwrap_or(if obj.contains_key("properties") { "object" } else { "string" });
    out.insert("type".into(), json!(ty));
    if let Some(desc) = obj.get("description").and_then(|v| v.as_str()) {
        out.insert("description".into(), json!(desc.chars().take(240).collect::<String>()));
    }
    if let Some(en) = obj.get("enum").and_then(|v| v.as_array()) {
        let strings: Vec<_> = en.iter().filter(|x| x.is_string()).cloned().collect();
        if !strings.is_empty() {
            out.insert("enum".into(), json!(strings));
        }
    }
    if ty == "object" {
        let mut props_out = serde_json::Map::new();
        if let Some(props) = obj.get("properties").and_then(|v| v.as_object()) {
            for (k, v) in props {
                props_out.insert(k.clone(), sanitize_schema_node(v, gemini_mode));
            }
        }
        out.insert("properties".into(), Value::Object(props_out));
        if let Some(req) = obj.get("required").and_then(|v| v.as_array()) {
            let keys: Vec<_> = req.iter().filter(|x| x.is_string()).cloned().collect();
            if !keys.is_empty() {
                out.insert("required".into(), json!(keys));
            }
        }
    } else if ty == "array" {
        let items = obj.get("items").map(|it| sanitize_schema_node(it, gemini_mode)).unwrap_or_else(|| json!({ "type": "string" }));
        out.insert("items".into(), items);
    }
    if !gemini_mode {
        // Keep clean schema without $schema noise
    }
    Value::Object(out)
}

pub fn build_tool_specs(mcp_tools: &[Value]) -> Vec<Value> {
    let mut specs = Vec::new();
    let mut seen = BTreeSet::new();

    for t in mcp_tools {
        let Some(name) = t["name"].as_str().map(str::trim).filter(|s| !s.is_empty()) else {
            continue;
        };
        if !seen.insert(name.to_string()) {
            continue;
        }
        let desc = t["description"]
            .as_str()
            .unwrap_or("Execute Roblox Studio command")
            .lines()
            .next()
            .unwrap_or("")
            .trim()
            .chars()
            .take(220)
            .collect::<String>();
        let schema = sanitize_schema_node(&t["inputSchema"], false);
        specs.push(json!({
            "name": name,
            "description": desc,
            "parameters": schema
        }));
    }

    let builtins = [
        ("route_skills", "Find the best ZeroScript skill playbooks for a topic.", json!({"type":"object","properties":{"query":{"type":"string","description":"Topic or system to build"}},"required":["query"]})),
        ("read_skill", "Load a ZeroScript skill playbook by id or name.", json!({"type":"object","properties":{"skill_id":{"type":"string","description":"Skill id"}},"required":["skill_id"]})),
        ("audit_luau", "Run the 60-gate ZeroScript Luau quality auditor on code.", json!({"type":"object","properties":{"code":{"type":"string"},"filename":{"type":"string"},"context":{"type":"string"}},"required":["code"]})),
        ("analyze_luau", "Analyze Luau source for syntax/type issues and optional runtime errors.", json!({"type":"object","properties":{"code":{"type":"string"},"filename":{"type":"string"},"context":{"type":"string"},"runtime_error":{"type":"string"}},"required":["code"]})),
        ("list_luau_modules", "List built-in standalone Luau starter modules.", json!({"type":"object","properties":{}})),
        ("get_luau_module", "Get full Luau source code for a built-in starter module.", json!({"type":"object","properties":{"module_id":{"type":"string"}},"required":["module_id"]})),
        ("memory_read", "Read saved project memory entries.", json!({"type":"object","properties":{"limit":{"type":"integer"}}})),
        ("memory_write", "Save a concise durable project decision to memory.", json!({"type":"object","properties":{"key":{"type":"string"},"value":{"type":"string"}},"required":["key","value"]})),
    ];
    for (name, desc, schema) in builtins {
        if seen.insert(name.to_string()) {
            specs.push(json!({ "name": name, "description": desc, "parameters": schema }));
        }
    }
    specs
}

pub fn build_system_prompt(
    studio_app: bool,
    studio_place: bool,
    tools_count: usize,
    skills: &[Value],
    global_prompt: &str,
    use_tools: bool,
) -> String {
    let mut parts = vec![
        "You are ZeroScript Studio AI inside the ZeroScript desktop app.".to_string(),
        if use_tools {
            format!(
                "Roblox Studio MCP is ACTIVE automatically ({tools_count} tools; studio_open={studio_app}, place_ready={studio_place}). NEVER ask to start an agent and NEVER say you lack access — invoke tools directly whenever Studio inspection or editing is requested."
            )
        } else {
            "Chat Studio mode: direct conversation (tools paused by user).".to_string()
        },
        "OUTPUT FORMAT (STRICT):
- Keep answers concise, crisp, and technical. No filler preambles, no small talk, no closing fluff.
- NEVER output triple quotes (\"\"\"), Python-style docstrings, horizontal star dividers (***), or walls of raw asterisks (**).
- Use plain `-` bullets, backticks for paths/symbols, and fenced ```luau blocks only for code the user actually needs to read.
- NEVER dump raw tool call JSON objects ({\"command\":...}) or huge raw tool logs into your reply text — use native tool calling and summarize results in 1-3 short lines."
            .to_string(),
        "ROBLOX ANTI-SLOP: Keep SmoothPlastic materials, NO workspace.Terrain unless asked, pass timeout to WaitForChild(name, 5), use `script_read` before `multi_edit`, and verify edited code with `analyze_luau`."
            .to_string(),
    ];

    let active_skills: Vec<_> = skills.iter().filter(|s| s["enabled"] != false).collect();
    if use_tools && !active_skills.is_empty() {
        let mut always = Vec::new();
        let mut auto_ids = Vec::new();
        for s in active_skills {
            if s["mode"] == "always" {
                if let (Some(name), Some(content)) = (s["name"].as_str(), s["content"].as_str()) {
                    always.push(format!("[Skill: {name}]\n{}", content.trim()));
                }
            } else if let Some(id) = s["id"].as_str() {
                auto_ids.push(id.to_string());
            }
        }
        if !auto_ids.is_empty() {
            parts.push(format!(
                "Available skills (call `read_skill` or `route_skills` when needed): {}",
                auto_ids.join(", ")
            ));
        }
        for block in always {
            parts.push(block);
        }
    }

    let gp = global_prompt.trim();
    if !gp.is_empty() {
        parts.push(format!("User custom instructions:\n{gp}"));
    }
    parts.join("\n\n")
}

pub fn sanitize_reply_text(input: &str) -> String {
    let mut s = input.replace("\r\n", "\n");
    // Strip DSML / internal marker leakage if a model emits it
    if let Some(idx) = s.find("<|DSML|") {
        s.truncate(idx);
    }
    // Remove Python-style """ triple-quote lines or wrappers cleanly
    let mut cleaned_lines = Vec::new();
    for line in s.lines() {
        let trimmed = line.trim();
        // Skip standalone """ or """lang lines
        if trimmed == "\"\"\"" || (trimmed.starts_with("\"\"\"") && trimmed.len() <= 16) {
            continue;
        }
        // Skip decorative star/dash divider lines (***, * * *, *****)
        if !trimmed.is_empty()
            && trimmed.len() >= 3
            && trimmed.chars().all(|c| c == '*' || c == ' ')
        {
            continue;
        }
        // Strip leading/trailing """ wrapped inline on a single line
        let line_clean = if trimmed.starts_with("\"\"\"") && trimmed.ends_with("\"\"\"") && trimmed.len() >= 6 {
            line.replace("\"\"\"", "")
        } else {
            line.replace("\"\"\"", "")
        };
        cleaned_lines.push(line_clean);
    }

    let mut collapsed = Vec::new();
    let mut blanks = 0usize;
    for line in cleaned_lines {
        if line.trim().is_empty() {
            blanks += 1;
            if blanks <= 1 {
                collapsed.push(String::new());
            }
        } else {
            blanks = 0;
            collapsed.push(line);
        }
    }
    collapsed.join("\n").trim().to_string()
}

pub fn extract_fallback_commands(input: &str) -> (String, Vec<Value>) {
    let mut text = input.replace("\r\n", "\n");
    let mut calls = Vec::new();

    // Parse Nemotron / Kilo inline <|tool_call|><|tool_name|>...<|tool_args|>...<|tool_call_end|>
    while let Some(start) = text.find("<|tool_call|>") {
        let end = text[start..]
            .find("<|tool_call_end|>")
            .map(|rel| start + rel + "<|tool_call_end|>".len())
            .unwrap_or(text.len());
        let chunk = &text[start..end];
        if let Some(n_start) = chunk.find("<|tool_name|>") {
            let after_name = &chunk[n_start + "<|tool_name|>".len()..];
            let (raw_name, raw_args) = if let Some(a_idx) = after_name.find("<|tool_args|>") {
                let n = after_name[..a_idx].trim();
                let a = after_name[a_idx + "<|tool_args|>".len()..]
                    .trim_end_matches("<|tool_call_end|>")
                    .trim();
                (n, a)
            } else {
                (after_name.trim_end_matches("<|tool_call_end|>").trim(), "{}")
            };
            if !raw_name.is_empty() {
                let parsed_args = serde_json::from_str::<Value>(raw_args).unwrap_or_else(|_| json!({}));
                calls.push(json!({
                    "id": format!("fb_{}", TEMP_SEQ.fetch_add(1, Ordering::Relaxed)),
                    "name": raw_name,
                    "arguments": parsed_args,
                    "fromFallback": true
                }));
            }
        }
        let before = text[..start].trim_end();
        let after = text[end..].trim_start();
        text = format!("{before}\n{after}").trim().to_string();
    }

    // Check ###LUA### ... ###END_LUA### fallback
    if let Some(start) = text.find("###LUA###") {
        if let Some(rel_end) = text[start + 9..].find("###END_LUA###") {
            let end = start + 9 + rel_end;
            let code = text[start + 9..end].trim().to_string();
            calls.push(json!({
                "id": format!("fb_{}", TEMP_SEQ.fetch_add(1, Ordering::Relaxed)),
                "name": "execute_luau",
                "arguments": { "code": code, "datamodel_type": "Edit" },
                "fromFallback": true
            }));
            let before = text[..start].trim_end();
            let after = text[end + 13..].trim_start();
            text = format!("{before}\n{after}").trim().to_string();
        }
    }

    // Check JSON {"command": "..."} fallback when model didn't emit native tool_calls
    if calls.is_empty() && text.contains("\"command\"") {
        if let Some(cmd_pos) = text.find("\"command\"") {
            if let Some(open) = text[..cmd_pos].rfind('{') {
                let bytes = text.as_bytes();
                let mut depth = 0i32;
                let mut in_str = false;
                let mut esc = false;
                let mut close = None;
                for (i, &b) in bytes[open..].iter().enumerate() {
                    if in_str {
                        if esc {
                            esc = false;
                        } else if b == b'\\' {
                            esc = true;
                        } else if b == b'"' {
                            in_str = false;
                        }
                    } else if b == b'"' {
                        in_str = true;
                    } else if b == b'{' {
                        depth += 1;
                    } else if b == b'}' {
                        depth -= 1;
                        if depth == 0 {
                            close = Some(open + i);
                            break;
                        }
                    }
                }
                if let Some(end_brace) = close {
                    if let Ok(obj) = serde_json::from_str::<Value>(&text[open..=end_brace]) {
                        if let Some(name) = obj["command"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
                            let args = if obj["params"].is_object() {
                                obj["params"].clone()
                            } else if obj["arguments"].is_object() {
                                obj["arguments"].clone()
                            } else {
                                json!({})
                            };
                            calls.push(json!({
                                "id": format!("fb_{}", TEMP_SEQ.fetch_add(1, Ordering::Relaxed)),
                                "name": name,
                                "arguments": args,
                                "fromFallback": true
                            }));
                            let mut before = text[..open].trim_end().to_string();
                            let mut after = text[end_brace + 1..].trim_start().to_string();
                            if before.ends_with("```json") || before.ends_with("```") {
                                before = before.trim_end_matches("```json").trim_end_matches("```").trim_end().to_string();
                            }
                            if after.starts_with("```") {
                                after = after.trim_start_matches("```").trim_start().to_string();
                            }
                            text = format!("{before}\n{after}").trim().to_string();
                        }
                    }
                }
            }
        }
    }

    (sanitize_reply_text(&text), calls)
}

#[allow(clippy::too_many_arguments)]
pub async fn send_turn(
    kind: &str,
    base_url: &str,
    api_key: &str,
    model: &str,
    system_prompt: &str,
    messages: &[Value],
    tools: &[Value],
    max_output_tokens: Option<u64>,
    force_tools: bool,
    temperature: Option<f64>,
    reasoning_effort: Option<&str>,
) -> Result<Value, String> {
    let proto = normalize_protocol(kind);
    let model = model.trim();
    if model.is_empty() {
        return Err("Select or add a model first".into());
    }
    let (chat_url, _) = endpoint_urls(proto, base_url, model)?;
    let key = api_key.trim();

    match proto {
        "anthropic" => {
            if key.is_empty() {
                return Err("Anthropic API key is required".into());
            }
            let headers = vec![
                ("Content-Type".into(), "application/json".into()),
                ("x-api-key".into(), key.into()),
                ("anthropic-version".into(), "2023-06-01".into()),
            ];
            let mut msg_list = Vec::new();
            for m in messages {
                let role = m["role"].as_str().unwrap_or("user");
                if role == "tool" {
                    if m["fromFallback"] == true {
                        let tname = m["name"].as_str().unwrap_or("command");
                        let text = format!("Output of '{tname}':\n{}", m["content"].as_str().unwrap_or(""));
                        msg_list.push(json!({ "role": "user", "content": text }));
                        continue;
                    }
                    let block = json!({
                        "type": "tool_result",
                        "tool_use_id": m["toolCallId"].as_str().unwrap_or("tool_1"),
                        "content": m["content"].as_str().unwrap_or("")
                    });
                    if let Some(prev) = msg_list.last_mut().filter(|p: &&mut Value| p["role"] == "user" && p["content"].is_array()) {
                        if let Some(arr) = prev["content"].as_array_mut() {
                            arr.push(block);
                            continue;
                        }
                    }
                    msg_list.push(json!({ "role": "user", "content": [block] }));
                } else if role == "assistant" {
                    let mut blocks = Vec::new();
                    let txt = m["content"].as_str().unwrap_or("").trim();
                    if !txt.is_empty() {
                        blocks.push(json!({ "type": "text", "text": txt }));
                    }
                    if let Some(tcs) = m["toolCalls"].as_array() {
                        for tc in tcs {
                            if tc["fromFallback"] == true {
                                continue;
                            }
                            blocks.push(json!({
                                "type": "tool_use",
                                "id": tc["id"].as_str().unwrap_or("tool_1"),
                                "name": tc["name"].as_str().unwrap_or(""),
                                "input": if tc["arguments"].is_object() { tc["arguments"].clone() } else { json!({}) }
                            }));
                        }
                    }
                    if blocks.is_empty() && m["toolCalls"].as_array().map(|a| !a.is_empty()).unwrap_or(false) {
                        blocks.push(json!({ "type": "text", "text": "Executed Studio command." }));
                    }
                    if !blocks.is_empty() {
                        msg_list.push(json!({ "role": "assistant", "content": blocks }));
                    }
                } else {
                    let txt = m["content"].as_str().unwrap_or("");
                    let imgs: Vec<&str> = m["images"]
                        .as_array()
                        .map(|a| {
                            a.iter()
                                .filter_map(|v| v.as_str())
                                .filter(|s| s.starts_with("data:image/"))
                                .take(4)
                                .collect()
                        })
                        .unwrap_or_default();
                    if !imgs.is_empty() {
                        let mut parts = Vec::new();
                        for u in imgs {
                            if let Some((meta, b64)) = u.split_once(",") {
                                let mime = meta
                                    .strip_prefix("data:")
                                    .and_then(|s| s.strip_suffix(";base64"))
                                    .unwrap_or("image/jpeg");
                                parts.push(json!({
                                    "type": "image",
                                    "source": { "type": "base64", "media_type": mime, "data": b64 }
                                }));
                            }
                        }
                        parts.push(json!({
                            "type": "text",
                            "text": if txt.is_empty() { "Build this reference object using Built-in Blender 3D for Roblox Studio." } else { txt }
                        }));
                        msg_list.push(json!({ "role": "user", "content": parts }));
                    } else {
                        msg_list.push(json!({ "role": "user", "content": txt }));
                    }
                }
            }
            let ant_max = max_output_tokens.unwrap_or(4096).min(8192);
            let mut body = json!({
                "model": model,
                "max_tokens": ant_max,
                "system": system_prompt,
                "messages": msg_list
            });
            if !tools.is_empty() {
                let ant_tools: Vec<_> = tools
                    .iter()
                    .map(|t| json!({
                        "name": t["name"],
                        "description": t["description"],
                        "input_schema": t["parameters"]
                    }))
                    .collect();
                body["tools"] = json!(ant_tools);
            }
            let (status, data) = http_json_with_retry("POST", &chat_url, &headers, Some(&body), 120).await?;
            if !(200..300).contains(&status) {
                return Err(provider_error(status, &data));
            }
            let mut text_parts = Vec::new();
            let mut tool_calls = Vec::new();
            if let Some(arr) = data["content"].as_array() {
                for block in arr {
                    match block["type"].as_str() {
                        Some("text") => {
                            if let Some(t) = block["text"].as_str() {
                                text_parts.push(t.to_string());
                            }
                        }
                        Some("tool_use") => {
                            tool_calls.push(json!({
                                "id": block["id"].as_str().unwrap_or("tool_1"),
                                "name": block["name"].as_str().unwrap_or(""),
                                "arguments": if block["input"].is_object() { block["input"].clone() } else { json!({}) }
                            }));
                        }
                        _ => {}
                    }
                }
            }
            let raw_text = text_parts.join("\n");
            let (clean_text, fallback_calls) = if tool_calls.is_empty() {
                extract_fallback_commands(&raw_text)
            } else {
                (sanitize_reply_text(&raw_text), vec![])
            };
            if tool_calls.is_empty() {
                tool_calls = fallback_calls;
            }
            let ant_pt = data["usage"]["input_tokens"].as_u64().unwrap_or(0);
            let ant_ct = data["usage"]["output_tokens"].as_u64().unwrap_or(0);
            Ok(json!({
                "ok": true,
                "text": clean_text,
                "toolCalls": tool_calls,
                "truncated": data["stop_reason"].as_str() == Some("max_tokens"),
                "usage": {
                    "prompt_tokens": ant_pt,
                    "completion_tokens": ant_ct,
                    "total_tokens": ant_pt + ant_ct
                }
            }))
        }
        "gemini" => {
            if key.is_empty() {
                return Err("Gemini API key is required".into());
            }
            let headers = vec![
                ("Content-Type".into(), "application/json".into()),
                ("x-goog-api-key".into(), key.into()),
            ];
            let mut contents = Vec::new();
            for m in messages {
                let role = m["role"].as_str().unwrap_or("user");
                if role == "tool" {
                    if m["fromFallback"] == true {
                        let tname = m["name"].as_str().unwrap_or("command");
                        contents.push(json!({ "role": "user", "parts": [{ "text": format!("Output of '{tname}':\n{}", m["content"].as_str().unwrap_or("")) }] }));
                        continue;
                    }
                    let part = json!({
                        "functionResponse": {
                            "name": m["name"].as_str().unwrap_or("tool"),
                            "response": { "result": m["content"].as_str().unwrap_or("") }
                        }
                    });
                    if let Some(prev) = contents.last_mut().filter(|c: &&mut Value| c["role"] == "user" && c["parts"].as_array().map(|a| a.iter().any(|p| p.get("functionResponse").is_some())).unwrap_or(false)) {
                        if let Some(arr) = prev["parts"].as_array_mut() {
                            arr.push(part);
                            continue;
                        }
                    }
                    contents.push(json!({ "role": "user", "parts": [part] }));
                } else if role == "assistant" {
                    let mut parts = Vec::new();
                    let txt = m["content"].as_str().unwrap_or("").trim();
                    if !txt.is_empty() {
                        parts.push(json!({ "text": txt }));
                    }
                    if let Some(tcs) = m["toolCalls"].as_array() {
                        for tc in tcs {
                            if tc["fromFallback"] == true {
                                continue;
                            }
                            parts.push(json!({
                                "functionCall": {
                                    "name": tc["name"].as_str().unwrap_or(""),
                                    "args": if tc["arguments"].is_object() { tc["arguments"].clone() } else { json!({}) }
                                }
                            }));
                        }
                    }
                    if parts.is_empty() && m["toolCalls"].as_array().map(|a| !a.is_empty()).unwrap_or(false) {
                        parts.push(json!({ "text": "Executed Studio command." }));
                    }
                    if !parts.is_empty() {
                        contents.push(json!({ "role": "model", "parts": parts }));
                    }
                } else {
                    contents.push(json!({ "role": "user", "parts": [{ "text": m["content"].as_str().unwrap_or("") }] }));
                }
            }
            let mut body = json!({
                "systemInstruction": { "parts": [{ "text": system_prompt }] },
                "contents": contents
            });
            if let Some(mt) = max_output_tokens {
                body["generationConfig"] = json!({ "maxOutputTokens": mt });
            }
            if !tools.is_empty() {
                let decls: Vec<_> = tools
                    .iter()
                    .map(|t| json!({
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": sanitize_schema_node(&t["parameters"], true)
                    }))
                    .collect();
                body["tools"] = json!([{ "functionDeclarations": decls }]);
            }
            let (status, data) = http_json_with_retry("POST", &chat_url, &headers, Some(&body), 120).await?;
            if !(200..300).contains(&status) {
                return Err(provider_error(status, &data));
            }
            let mut text_parts = Vec::new();
            let mut tool_calls = Vec::new();
            if let Some(parts) = data["candidates"][0]["content"]["parts"].as_array() {
                for p in parts {
                    if let Some(t) = p["text"].as_str() {
                        text_parts.push(t.to_string());
                    }
                    if p["functionCall"].is_object() {
                        let name = p["functionCall"]["name"].as_str().unwrap_or("");
                        if !name.is_empty() {
                            tool_calls.push(json!({
                                "id": format!("gem_{}", TEMP_SEQ.fetch_add(1, Ordering::Relaxed)),
                                "name": name,
                                "arguments": if p["functionCall"]["args"].is_object() { p["functionCall"]["args"].clone() } else { json!({}) }
                            }));
                        }
                    }
                }
            }
            let raw_text = text_parts.join("\n");
            let (clean_text, fallback_calls) = if tool_calls.is_empty() {
                extract_fallback_commands(&raw_text)
            } else {
                (sanitize_reply_text(&raw_text), vec![])
            };
            if tool_calls.is_empty() {
                tool_calls = fallback_calls;
            }
            let gem_pt = data["usageMetadata"]["promptTokenCount"].as_u64().unwrap_or(0);
            let gem_ct = data["usageMetadata"]["candidatesTokenCount"].as_u64().unwrap_or(0);
            let gem_tt = data["usageMetadata"]["totalTokenCount"].as_u64().unwrap_or(gem_pt + gem_ct);
            Ok(json!({
                "ok": true,
                "text": clean_text,
                "toolCalls": tool_calls,
                "truncated": data["candidates"][0]["finishReason"].as_str() == Some("MAX_TOKENS"),
                "usage": {
                    "prompt_tokens": gem_pt,
                    "completion_tokens": gem_ct,
                    "total_tokens": gem_tt
                }
            }))
        }
        _ => {
            let mut headers = vec![("Content-Type".into(), "application/json".into())];
            if !key.is_empty() {
                headers.push(("Authorization".into(), format!("Bearer {key}")));
            }
            let mut msg_list = vec![json!({ "role": "system", "content": system_prompt })];
            for m in messages {
                let role = m["role"].as_str().unwrap_or("user");
                if role == "tool" {
                    if m["fromFallback"] == true {
                        let tname = m["name"].as_str().unwrap_or("command");
                        msg_list.push(json!({
                            "role": "user",
                            "content": format!("Output of '{tname}':\n{}", m["content"].as_str().unwrap_or(""))
                        }));
                    } else {
                        msg_list.push(json!({
                            "role": "tool",
                            "tool_call_id": m["toolCallId"].as_str().unwrap_or("tool_1"),
                            "content": m["content"].as_str().unwrap_or("")
                        }));
                    }
                } else if role == "assistant" {
                    let content_txt = m["content"].as_str().unwrap_or("").trim();
                    let native_tcs: Vec<Value> = m["toolCalls"]
                        .as_array()
                        .map(|a| a.iter().filter(|tc| tc["fromFallback"] != true).cloned().collect())
                        .unwrap_or_default();
                    let mut entry = json!({
                        "role": "assistant",
                        "content": if content_txt.is_empty() && !native_tcs.is_empty() {
                            Value::Null
                        } else if content_txt.is_empty() {
                            json!("Executed Studio command.")
                        } else {
                            json!(content_txt)
                        }
                    });
                    if !native_tcs.is_empty() {
                        let mapped: Vec<_> = native_tcs
                            .iter()
                            .map(|tc| json!({
                                "id": tc["id"].as_str().unwrap_or("tool_1"),
                                "type": "function",
                                "function": {
                                    "name": tc["name"].as_str().unwrap_or(""),
                                    "arguments": tc["arguments"].to_string()
                                }
                            }))
                            .collect();
                        entry["tool_calls"] = json!(mapped);
                    }
                    msg_list.push(entry);
                } else {
                    let txt = m["content"].as_str().unwrap_or("");
                    let imgs: Vec<&str> = m["images"]
                        .as_array()
                        .map(|a| {
                            a.iter()
                                .filter_map(|v| v.as_str())
                                .filter(|s| s.starts_with("data:image/"))
                                .take(4)
                                .collect()
                        })
                        .unwrap_or_default();
                    if !imgs.is_empty() {
                        let mut parts = vec![json!({
                            "type": "text",
                            "text": if txt.is_empty() { "Build this reference object using Built-in Blender 3D for Roblox Studio." } else { txt }
                        })];
                        for u in imgs {
                            parts.push(json!({ "type": "image_url", "image_url": { "url": u } }));
                        }
                        msg_list.push(json!({ "role": "user", "content": parts }));
                    } else {
                        msg_list.push(json!({ "role": "user", "content": txt }));
                    }
                }
            }
            let is_free_relay = chat_url.contains("text.pollinations.ai");
            if is_free_relay {
                if let Some(first) = msg_list.first_mut() {
                    let short_sys: String = system_prompt.chars().take(900).collect();
                    let hint = if !tools.is_empty() {
                        "\nTo run Luau in Roblox Studio, wrap code in ###LUA###\\n...\\n###END_LUA###. To call a Studio tool (search_game_tree, inspect_instance, script_read, multi_edit, start_stop_play), output {\"command\":\"tool_name\",\"params\":{...}}."
                    } else {
                        ""
                    };
                    first["content"] = json!(format!("{short_sys}{hint}"));
                }
            }
            let has_img_content = msg_list.iter().any(|m| m["content"].is_array());
            let effective_model = if has_img_content && model == "kilo-auto/free" {
                "nvidia/nemotron-3.5-super-vl:free"
            } else {
                model
            };
            let mut body = json!({
                "model": effective_model,
                "messages": msg_list
            });
            if let Some(mt) = max_output_tokens {
                body["max_tokens"] = json!(mt);
            }
            if let Some(temp) = temperature {
                body["temperature"] = json!(temp);
            }
            if let Some(eff) = reasoning_effort {
                if !is_free_relay {
                    body["reasoning"] = json!({ "effort": eff });
                }
            }
            if !tools.is_empty() && !is_free_relay {
                let oa_tools: Vec<_> = tools
                    .iter()
                    .map(|t| json!({ "type": "function", "function": t }))
                    .collect();
                body["tools"] = json!(oa_tools);
                body["tool_choice"] = json!(if force_tools { "required" } else { "auto" });
            }
            let (mut status, mut data) = http_json_with_retry("POST", &chat_url, &headers, Some(&body), 120).await?;
            if status == 400 && (body.get("reasoning").is_some() || (force_tools && body.get("tool_choice").is_some())) {
                if let Some(obj) = body.as_object_mut() {
                    obj.remove("reasoning");
                }
                if force_tools && body.get("tool_choice").is_some() {
                    body["tool_choice"] = json!("auto");
                }
                let retry = http_json_with_retry("POST", &chat_url, &headers, Some(&body), 120).await?;
                status = retry.0;
                data = retry.1;
            }
            if status == 413 && body.get("tools").is_some() {
                if let Some(obj) = body.as_object_mut() {
                    obj.remove("tools");
                    obj.remove("tool_choice");
                }
                let retry = http_json_with_retry("POST", &chat_url, &headers, Some(&body), 120).await?;
                status = retry.0;
                data = retry.1;
            }
            if has_img_content && matches!(status, 400 | 404 | 502 | 503) && chat_url.contains("api.kilo.ai") {
                body["model"] = json!("openrouter/free");
                if let Ok((st, dt)) = http_json("POST", &chat_url, &headers, Some(&body), 90).await {
                    status = st;
                    data = dt;
                }
                if !(200..300).contains(&status) {
                    let stripped: Vec<Value> = msg_list
                        .iter()
                        .map(|m| {
                            if let Some(arr) = m["content"].as_array() {
                                let joined = arr
                                    .iter()
                                    .filter_map(|p| p["text"].as_str())
                                    .collect::<Vec<_>>()
                                    .join(" ");
                                json!({ "role": m["role"], "content": joined })
                            } else {
                                m.clone()
                            }
                        })
                        .collect();
                    body["model"] = json!("kilo-auto/free");
                    body["messages"] = json!(stripped);
                    if let Ok((st, dt)) = http_json("POST", &chat_url, &headers, Some(&body), 90).await {
                        status = st;
                        data = dt;
                    }
                }
            }
            if is_free_relay && status == 400 {
                for _ in 0..3 {
                    tokio::time::sleep(Duration::from_millis(500)).await;
                    body["model"] = json!("openai");
                    if let Ok((st, dt)) = http_json("POST", &chat_url, &headers, Some(&body), 120).await {
                        status = st;
                        data = dt;
                        if (200..300).contains(&status) {
                            break;
                        }
                    }
                }
            }
            if !(200..300).contains(&status) {
                return Err(provider_error(status, &data));
            }
            let choice = &data["choices"][0];
            let msg = &choice["message"];
            let mut raw_text = msg["content"].as_str().unwrap_or("").to_string();
            let mut tool_calls = Vec::new();
            if let Some(tcs) = msg["tool_calls"].as_array() {
                for tc in tcs {
                    let name = tc["function"]["name"].as_str().unwrap_or("");
                    if name.is_empty() {
                        continue;
                    }
                    let raw_args = &tc["function"]["arguments"];
                    let args = if raw_args.is_object() {
                        raw_args.clone()
                    } else if let Some(s) = raw_args.as_str() {
                        serde_json::from_str::<Value>(s).unwrap_or_else(|_| json!({}))
                    } else {
                        json!({})
                    };
                    tool_calls.push(json!({
                        "id": tc["id"].as_str().filter(|s| !s.is_empty()).unwrap_or("tool_1"),
                        "name": name,
                        "arguments": args
                    }));
                }
            }
            if raw_text.trim().is_empty() && tool_calls.is_empty() {
                if let Some(rc) = msg["reasoning_content"]
                    .as_str()
                    .or_else(|| msg["reasoning"].as_str())
                {
                    let (_, r_fb) = extract_fallback_commands(rc);
                    if !r_fb.is_empty() {
                        tool_calls = r_fb;
                    } else if !rc.trim().is_empty() {
                        raw_text = rc.to_string();
                    }
                }
            }
            let (clean_text, fallback_calls) = if tool_calls.is_empty() {
                extract_fallback_commands(&raw_text)
            } else {
                (sanitize_reply_text(&raw_text), vec![])
            };
            if tool_calls.is_empty() {
                tool_calls = fallback_calls;
            }
            Ok(json!({
                "ok": true,
                "text": clean_text,
                "toolCalls": tool_calls,
                "truncated": choice["finish_reason"].as_str() == Some("length"),
                "usage": data["usage"]
            }))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn endpoint_urls_handle_all_provider_protocols() {
        let (c, m) = endpoint_urls("openai", "https://api.openai.com/v1/", "gpt-4.1").unwrap();
        assert_eq!(c, "https://api.openai.com/v1/chat/completions");
        assert_eq!(m, "https://api.openai.com/v1/models");

        let (ac, am) = endpoint_urls("anthropic", "https://api.anthropic.com/v1", "claude-sonnet-4-20250514").unwrap();
        assert_eq!(ac, "https://api.anthropic.com/v1/messages");
        assert_eq!(am, "https://api.anthropic.com/v1/models");

        let (gc, gm) = endpoint_urls("gemini", "https://generativelanguage.googleapis.com/v1beta", "models/gemini-2.5-flash").unwrap();
        assert_eq!(gc, "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent");
        assert_eq!(gm, "https://generativelanguage.googleapis.com/v1beta/models");
    }

    #[test]
    fn sanitize_strips_triple_quotes_and_star_dividers() {
        let dirty = "\"\"\"\nHello\n* * *\n***\nWorld \"\"\"done\"\"\"\n\n\n\nEnd";
        let clean = sanitize_reply_text(dirty);
        assert!(!clean.contains("\"\"\""));
        assert!(!clean.contains("* * *"));
        assert!(!clean.contains("***"));
        assert_eq!(clean, "Hello\nWorld done\n\nEnd");
    }

    #[test]
    fn extracts_fallback_json_command_cleanly() {
        let raw = "Done checking.\n```json\n{\"command\":\"get_studio_state\",\"params\":{}}\n```";
        let (clean, calls) = extract_fallback_commands(raw);
        assert_eq!(calls.len(), 1);
        assert_eq!(calls[0]["name"], "get_studio_state");
        assert_eq!(clean, "Done checking.");
    }
}
