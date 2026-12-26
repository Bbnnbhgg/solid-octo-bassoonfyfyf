use serde_json::{json, Value};
use std::{
    fs::File,
    io::{self, Read, Write},
    sync::{
        atomic::{AtomicBool, AtomicU64, Ordering},
        Arc, Mutex,
    },
};

pub const DEFAULT_CLIENT_ID: &str = "1577993300651147264";
pub const DEFAULT_LOGO: &str = "https://raw.githubusercontent.com/alihsgsy272828xh/AstroX/main/brand.png";

pub fn encode_frame(op: u32, payload: &Value) -> Vec<u8> {
    let body = payload.to_string();
    let mut out = Vec::with_capacity(8 + body.len());
    out.extend_from_slice(&op.to_le_bytes());
    out.extend_from_slice(&(body.len() as u32).to_le_bytes());
    out.extend_from_slice(body.as_bytes());
    out
}

pub fn decode_frame<R: Read>(reader: &mut R) -> io::Result<(u32, Value)> {
    let mut header = [0u8; 8];
    reader.read_exact(&mut header)?;
    let op = u32::from_le_bytes([header[0], header[1], header[2], header[3]]);
    let len = u32::from_le_bytes([header[4], header[5], header[6], header[7]]) as usize;
    if len > 1_048_576 {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "Discord IPC frame too large"));
    }
    let mut buf = vec![0u8; len];
    reader.read_exact(&mut buf)?;
    let val = serde_json::from_slice(&buf)
        .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
    Ok((op, val))
}

#[allow(clippy::too_many_arguments)]
pub fn build_activity(
    pid: u32,
    start_ts: u64,
    studio_app: bool,
    studio_place: bool,
    tools_count: usize,
    skills_count: usize,
    clients: usize,
    last_tool: Option<&str>,
    logo: &str,
    nonce: u64,
) -> Value {
    let details = match last_tool.map(str::trim).filter(|s| !s.is_empty()) {
        Some(tool) => {
            let short: String = tool.chars().take(48).collect();
            format!("Coding with ZeroScript · {short}")
        }
        None => "Coding with ZeroScript".to_string(),
    };
    let state = if studio_place && clients > 0 {
        format!("Studio Ready · {tools_count} tools · {clients} AI active")
    } else if studio_place {
        format!("Roblox Studio Connected · {tools_count} tools")
    } else if studio_app {
        format!("Studio Open · {tools_count} tools · {skills_count} skills")
    } else if clients > 0 {
        format!("{clients} AI tab(s) linked · {skills_count} skills")
    } else {
        format!("{skills_count} skills ready · Local MCP Bridge")
    };
    let image = if logo.trim().is_empty() {
        DEFAULT_LOGO
    } else {
        logo.trim()
    };
    json!({
        "cmd": "SET_ACTIVITY",
        "args": {
            "pid": pid,
            "activity": {
                "details": details,
                "state": state,
                "timestamps": { "start": start_ts },
                "assets": {
                    "large_image": image,
                    "large_text": "ZeroScript v1.9.5 · AI Bridge for Roblox Studio"
                },
                "buttons": [
                    { "label": "GitHub", "url": "https://github.com/sebattfg/ZeroScript-Free" },
                    { "label": "Join Discord", "url": "https://discord.gg/D5G2HAzX8z" }
                ]
            }
        },
        "nonce": nonce.to_string()
    })
}

#[cfg(windows)]
type IpcPipe = File;
#[cfg(unix)]
type IpcPipe = std::os::unix::net::UnixStream;
#[cfg(not(any(windows, unix)))]
type IpcPipe = File;

struct Conn {
    pipe: IpcPipe,
    client_id: String,
}

#[derive(Default)]
pub struct Client {
    conn: Arc<Mutex<Option<Conn>>>,
    connected: Arc<AtomicBool>,
    nonce: Arc<AtomicU64>,
}

#[cfg(windows)]
fn open_pipe(client_id: &str) -> io::Result<IpcPipe> {
    use std::fs::OpenOptions;
    for slot in 0..10 {
        let path = format!(r"\\.\pipe\discord-ipc-{slot}");
        if let Ok(mut file) = OpenOptions::new().read(true).write(true).open(&path) {
            let hs = encode_frame(0, &json!({ "v": 1, "client_id": client_id }));
            file.write_all(&hs)?;
            file.flush()?;
            let _ = decode_frame(&mut file)?;
            return Ok(file);
        }
    }
    Err(io::Error::new(io::ErrorKind::NotFound, "Discord IPC pipe unavailable"))
}

#[cfg(unix)]
fn open_pipe(client_id: &str) -> io::Result<IpcPipe> {
    use std::os::unix::net::UnixStream;
    let mut bases = Vec::new();
    for var in ["XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP"] {
        if let Ok(val) = std::env::var(var) {
            let trimmed = val.trim_end_matches('/');
            if !trimmed.is_empty() {
                bases.push(trimmed.to_string());
                bases.push(format!("{trimmed}/app/com.discordapp.Discord"));
            }
        }
    }
    bases.push("/tmp".to_string());
    for base in bases {
        for slot in 0..10 {
            let path = format!("{base}/discord-ipc-{slot}");
            if let Ok(mut sock) = UnixStream::connect(&path) {
                let hs = encode_frame(0, &json!({ "v": 1, "client_id": client_id }));
                sock.write_all(&hs)?;
                sock.flush()?;
                let _ = decode_frame(&mut sock)?;
                return Ok(sock);
            }
        }
    }
    Err(io::Error::new(io::ErrorKind::NotFound, "Discord IPC socket unavailable"))
}

#[cfg(not(any(windows, unix)))]
fn open_pipe(_client_id: &str) -> io::Result<IpcPipe> {
    Err(io::Error::new(io::ErrorKind::Unsupported, "Discord IPC unsupported on this OS"))
}

impl Client {
    pub fn is_connected(&self) -> bool {
        self.connected.load(Ordering::Relaxed)
    }

    pub async fn sync(&self, client_id: String, activity_args: Value) -> bool {
        let conn = self.conn.clone();
        let connected = self.connected.clone();
        let nonce = self.nonce.fetch_add(1, Ordering::Relaxed) + 1;
        tokio::task::spawn_blocking(move || {
            let mut guard = conn.lock().expect("Discord IPC lock poisoned");
            if let Some(active) = guard.as_ref() {
                if active.client_id != client_id {
                    if let Some(mut old) = guard.take() {
                        let _ = old.pipe.write_all(&encode_frame(2, &json!({})));
                    }
                    connected.store(false, Ordering::Relaxed);
                }
            }
            if guard.is_none() {
                match open_pipe(&client_id) {
                    Ok(pipe) => {
                        *guard = Some(Conn {
                            pipe,
                            client_id: client_id.clone(),
                        });
                        connected.store(true, Ordering::Relaxed);
                    }
                    Err(_) => {
                        connected.store(false, Ordering::Relaxed);
                        return false;
                    }
                }
            }
            let Some(active) = guard.as_mut() else {
                connected.store(false, Ordering::Relaxed);
                return false;
            };
            let mut payload = activity_args;
            payload["nonce"] = json!(nonce.to_string());
            let frame = encode_frame(1, &payload);
            if active.pipe.write_all(&frame).is_err() || active.pipe.flush().is_err() {
                *guard = None;
                connected.store(false, Ordering::Relaxed);
                return false;
            }
            if decode_frame(&mut active.pipe).is_err() {
                *guard = None;
                connected.store(false, Ordering::Relaxed);
                return false;
            }
            true
        })
        .await
        .unwrap_or(false)
    }

    pub async fn clear(&self) {
        let conn = self.conn.clone();
        let connected = self.connected.clone();
        let nonce = self.nonce.fetch_add(1, Ordering::Relaxed) + 1;
        let _ = tokio::task::spawn_blocking(move || {
            let mut guard = conn.lock().expect("Discord IPC lock poisoned");
            if let Some(mut active) = guard.take() {
                let clr = json!({
                    "cmd": "SET_ACTIVITY",
                    "args": { "pid": std::process::id() },
                    "nonce": nonce.to_string()
                });
                let _ = active.pipe.write_all(&encode_frame(1, &clr));
                let _ = active.pipe.write_all(&encode_frame(2, &json!({})));
                let _ = active.pipe.flush();
            }
            connected.store(false, Ordering::Relaxed);
        })
        .await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    #[test]
    fn frame_roundtrip_preserves_opcode_and_json() {
        let payload = json!({"v": 1, "client_id": "123456"});
        let bytes = encode_frame(0, &payload);
        let mut cursor = Cursor::new(bytes);
        let (op, decoded) = decode_frame(&mut cursor).unwrap();
        assert_eq!(op, 0);
        assert_eq!(decoded, payload);
    }

    #[test]
    fn activity_formats_coding_with_zeroscript_and_logo() {
        let act = build_activity(
            42,
            1700000000,
            true,
            true,
            41,
            24,
            2,
            Some("execute_luau"),
            "",
            7,
        );
        assert_eq!(act["cmd"], "SET_ACTIVITY");
        assert_eq!(act["args"]["activity"]["details"], "Coding with ZeroScript · execute_luau");
        assert_eq!(act["args"]["activity"]["state"], "Studio Ready · 41 tools · 2 AI active");
        assert_eq!(act["args"]["activity"]["assets"]["large_image"], DEFAULT_LOGO);
        assert_eq!(act["args"]["activity"]["timestamps"]["start"], 1700000000);
    }
}
