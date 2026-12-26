use serde_json::{json, Value};
use std::{path::Path, process::Stdio};
use tokio::{
    io::{AsyncBufReadExt, AsyncWriteExt, BufReader},
    process::{Child, ChildStdin, ChildStdout, Command},
};

pub struct Client {
    pub child: Child,
    input: ChildStdin,
    output: BufReader<ChildStdout>,
    sequence: u64,
    pub tools: Vec<Value>,
}
impl Client {
    pub async fn launch(root: &Path, config: &Value) -> Result<Self, String> {
        let program = config["command"].as_str().ok_or("Missing MCP command")?;
        let args_contain_launcher = config["args"]
            .as_array()
            .map(|a| a.iter().any(|v| v.as_str().map(|s| s.ends_with("launch_studio_mcp.py")).unwrap_or(false)))
            .unwrap_or(false);
        let is_roblox_builtin = program == "roblox-studio"
            || program.ends_with("launch_studio_mcp.py")
            || args_contain_launcher;
        let is_py_script = !is_roblox_builtin && program.ends_with(".py") && root.join(program).is_file();
        let mut cmd = if is_roblox_builtin {
            Command::new(find_studio()?)
        } else if is_py_script {
            let py = if cfg!(windows) { "python" } else { "python3" };
            let mut c = Command::new(py);
            c.arg(root.join(program));
            c
        } else if root.join(program).is_file() {
            Command::new(root.join(program))
        } else {
            Command::new(program)
        };
        if !is_roblox_builtin {
            if let Some(args) = config["args"].as_array() {
                for arg in args {
                    cmd.arg(arg.as_str().ok_or("MCP arguments must be strings")?);
                }
            }
        }
        if let Some(env) = config["env"].as_object() {
            for (key, value) in env {
                cmd.env(
                    key,
                    value
                        .as_str()
                        .ok_or("MCP environment values must be strings")?,
                );
            }
        }
        #[cfg(windows)]
        cmd.creation_flags(0x08000000);
        let mut child = cmd
            .current_dir(root)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .kill_on_drop(true)
            .spawn()
            .map_err(|e| e.to_string())?;
        let input = child.stdin.take().ok_or("MCP stdin unavailable")?;
        let output = BufReader::new(child.stdout.take().ok_or("MCP stdout unavailable")?);
        if let Some(stderr) = child.stderr.take() {
            tokio::spawn(async move {
                let mut lines = BufReader::new(stderr).lines();
                while let Ok(Some(_)) = lines.next_line().await {}
            });
        }
        let mut client = Self {
            child,
            input,
            output,
            sequence: 0,
            tools: vec![],
        };
        client.rpc("initialize",json!({"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"ZeroScript","version":"1.9.5"}})).await?;
        client
            .write(json!({"jsonrpc":"2.0","method":"notifications/initialized"}))
            .await?;
        let tools = client.rpc("tools/list", json!({})).await?;
        client.tools = tools["tools"].as_array().cloned().unwrap_or_default();
        Ok(client)
    }
    async fn write(&mut self, message: Value) -> Result<(), String> {
        let mut data = serde_json::to_vec(&message).map_err(|e| e.to_string())?;
        data.push(b'\n');
        self.input.write_all(&data).await.map_err(|e| e.to_string())
    }
    pub async fn rpc(&mut self, method: &str, params: Value) -> Result<Value, String> {
        self.sequence += 1;
        let id = self.sequence;
        self.write(json!({"jsonrpc":"2.0","id":id,"method":method,"params":params}))
            .await?;
        loop {
            let mut line = String::new();
            if self
                .output
                .read_line(&mut line)
                .await
                .map_err(|e| e.to_string())?
                == 0
            {
                return Err("MCP server exited".into());
            }
            let Ok(message) = serde_json::from_str::<Value>(&line) else {
                continue;
            };
            if message["id"] == id {
                if let Some(error) = message.get("error") {
                    return Err(error.to_string());
                }
                return Ok(message["result"].clone());
            }
            if message.get("method").is_some() && message.get("id").is_some() {
                self.write(json!({"jsonrpc":"2.0","id":message["id"],"error":{"code":-32601,"message":"Client requests are not supported"}})).await?;
            }
        }
    }
}
pub fn find_studio_sounds_dir() -> Result<std::path::PathBuf, String> {
    let mcp_path = find_studio()?;
    let bin = Path::new(&mcp_path);
    #[cfg(target_os = "macos")]
    {
        if let Some(contents) = bin.parent().and_then(|p| p.parent()) {
            let res = contents.join("Resources/content/sounds");
            if res.is_dir() {
                return Ok(res);
            }
        }
    }
    let dir = bin
        .parent()
        .ok_or("Roblox Studio directory unavailable")?
        .join("content/sounds");
    if dir.is_dir() {
        Ok(dir)
    } else {
        Err("Roblox Studio content/sounds directory not found".into())
    }
}

fn find_studio() -> Result<String, String> {
    if let Ok(path) = std::env::var("ZS_STUDIO_MCP_PATH") {
        let candidate = Path::new(&path);
        if candidate.is_file() {
            return Ok(path);
        }
        #[cfg(target_os = "macos")]
        {
            let mac_bin = candidate.join("Contents/MacOS/StudioMCP");
            if mac_bin.is_file() {
                return Ok(mac_bin.to_string_lossy().into_owned());
            }
        }
        #[cfg(windows)]
        {
            let win_bin = candidate.join("StudioMCP.exe");
            if win_bin.is_file() {
                return Ok(win_bin.to_string_lossy().into_owned());
            }
        }
    }
    #[cfg(target_os = "macos")]
    {
        let mut bundles = vec![
            Path::new("/Applications/RobloxStudio.app").to_path_buf(),
            Path::new("/Applications/Roblox.app").to_path_buf(),
            Path::new("/Applications/RobloxStudioBeta.app").to_path_buf(),
        ];
        if let Ok(home) = std::env::var("HOME") {
            let user_apps = Path::new(&home).join("Applications");
            bundles.push(user_apps.join("RobloxStudio.app"));
            bundles.push(user_apps.join("Roblox.app"));
            bundles.push(user_apps.join("RobloxStudioBeta.app"));
        }
        for app in bundles {
            let studio_mcp = app.join("Contents/MacOS/StudioMCP");
            if studio_mcp.is_file() {
                return Ok(studio_mcp.to_string_lossy().into_owned());
            }
        }
        return Err("StudioMCP not found in /Applications/RobloxStudio.app".into());
    }
    #[cfg(windows)]
    {
        let mut roots = vec![];
        if let Ok(base) = std::env::var("LOCALAPPDATA") {
            roots.push(Path::new(&base).join("Roblox/Versions"));
        }
        if let Ok(pf86) = std::env::var("ProgramFiles(x86)") {
            roots.push(Path::new(&pf86).join("Roblox/Versions"));
        }
        if let Ok(pf) = std::env::var("ProgramFiles") {
            roots.push(Path::new(&pf).join("Roblox/Versions"));
        }
        let mut paired = vec![];
        let mut fallback = vec![];
        for versions in roots {
            if let Ok(entries) = std::fs::read_dir(versions) {
                for e in entries.flatten() {
                    let dir = e.path();
                    let mcp = dir.join("StudioMCP.exe");
                    if mcp.is_file() {
                        if dir.join("RobloxStudioBeta.exe").is_file()
                            || dir.join("RobloxStudio.exe").is_file()
                        {
                            paired.push(mcp);
                        } else {
                            fallback.push(mcp);
                        }
                    }
                }
            }
        }
        let mut paths = if !paired.is_empty() { paired } else { fallback };
        paths.sort_by_key(|p| std::fs::metadata(p).and_then(|m| m.modified()).ok());
        return paths
            .pop()
            .map(|p| p.to_string_lossy().into_owned())
            .ok_or("StudioMCP.exe not found — install Roblox Studio and enable Studio as MCP Server".into());
    }
    #[cfg(not(any(windows, target_os = "macos")))]
    Err("Roblox Studio MCP discovery is only supported on Windows and macOS".into())
}
