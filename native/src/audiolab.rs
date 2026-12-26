use serde_json::{json, Value};
use std::{
    fs,
    path::{Path, PathBuf},
    sync::atomic::{AtomicU64, Ordering},
    time::{Duration, UNIX_EPOCH},
};
use tokio::time::timeout;

static SEQ: AtomicU64 = AtomicU64::new(1);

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

pub fn base64_encode(bytes: &[u8]) -> String {
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(bytes.len().div_ceil(3) * 4);
    for chunk in bytes.chunks(3) {
        let b0 = chunk[0] as usize;
        let b1 = chunk.get(1).copied().unwrap_or(0) as usize;
        let b2 = chunk.get(2).copied().unwrap_or(0) as usize;
        out.push(TABLE[b0 >> 2] as char);
        out.push(TABLE[((b0 & 0x03) << 4) | (b1 >> 4)] as char);
        out.push(if chunk.len() > 1 { TABLE[((b1 & 0x0f) << 2) | (b2 >> 6)] as char } else { '=' });
        out.push(if chunk.len() > 2 { TABLE[b2 & 0x3f] as char } else { '=' });
    }
    out
}

pub fn mask_key(key: &str) -> String {
    let k = key.trim();
    if k.len() <= 10 {
        return if k.is_empty() { String::new() } else { "••••".to_string() };
    }
    format!("{}••••{}", &k[..5], &k[k.len() - 4..])
}

pub fn read_env_key(root: &Path) -> String {
    for candidate in [root.join(".env.local"), root.join(".env")] {
        if let Ok(raw) = fs::read_to_string(candidate) {
            for line in raw.lines() {
                let t = line.trim();
                if t.starts_with('#') || !t.contains('=') {
                    continue;
                }
                if let Some((k, v)) = t.split_once('=') {
                    if k.trim() == "ELEVENLABS_API_KEY" {
                        let clean = v.trim().trim_matches('"').trim_matches('\'').trim();
                        if !clean.is_empty() {
                            return clean.to_string();
                        }
                    }
                }
            }
        }
    }
    std::env::var("ELEVENLABS_API_KEY").unwrap_or_default().trim().to_string()
}

pub fn resolve_api_key(root: &Path, settings: &Value, override_key: Option<&str>) -> String {
    if let Some(k) = override_key.map(str::trim).filter(|s| !s.is_empty()) {
        return k.to_string();
    }
    if let Some(k) = settings["elevenLabsApiKey"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
        return k.to_string();
    }
    read_env_key(root)
}

pub fn library_dir(root: &Path) -> PathBuf {
    root.join("audiolab")
}

pub fn read_library(root: &Path) -> Vec<Value> {
    let path = library_dir(root).join("library.json");
    fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .and_then(|v| v.as_array().cloned())
        .unwrap_or_default()
}

pub fn write_library(root: &Path, items: &[Value]) -> Result<(), String> {
    let dir = library_dir(root);
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let path = dir.join("library.json");
    let tmp = dir.join("library.json.tmp");
    let bytes = serde_json::to_vec_pretty(&Value::Array(items.to_vec())).map_err(|e| e.to_string())?;
    fs::write(&tmp, bytes).map_err(|e| e.to_string())?;
    fs::rename(tmp, path).map_err(|e| e.to_string())
}

async fn curl_bytes(
    method: &str,
    url: &str,
    api_key: &str,
    body: Option<&Value>,
    out_file: Option<&Path>,
    timeout_secs: u64,
) -> Result<(u16, Vec<u8>), String> {
    let seq = SEQ.fetch_add(1, Ordering::Relaxed);
    let pid = std::process::id();
    let dir = std::env::temp_dir();
    let cfg_path = dir.join(format!("zs_el_cfg_{pid}_{seq}.txt"));
    let body_path = dir.join(format!("zs_el_body_{pid}_{seq}.json"));
    let resp_path = out_file
        .map(PathBuf::from)
        .unwrap_or_else(|| dir.join(format!("zs_el_resp_{pid}_{seq}.bin")));

    let mut guards = vec![cfg_path.clone()];
    if out_file.is_none() {
        guards.push(resp_path.clone());
    }

    let mut cfg = String::new();
    cfg.push_str(&format!("url = {}\n", escape_curl_val(url)));
    cfg.push_str(&format!("request = {}\n", escape_curl_val(method)));
    cfg.push_str("silent\nshow-error\nlocation\n");
    cfg.push_str(&format!("max-time = {timeout_secs}\n"));
    cfg.push_str(&format!("output = {}\n", escape_curl_val(&resp_path.to_string_lossy())));
    cfg.push_str("write-out = \"%{http_code}\"\n");
    cfg.push_str(&format!("header = {}\n", escape_curl_val(&format!("xi-api-key: {}", api_key.trim()))));
    if body.is_some() {
        cfg.push_str(&format!("header = {}\n", escape_curl_val("Content-Type: application/json")));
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
        .map_err(|_| "ElevenLabs request timed out".to_string())?
        .map_err(|e| format!("Failed to invoke {curl_bin}: {e}"))?;

    let status_txt = String::from_utf8_lossy(&output.stdout).trim().to_string();
    let status = status_txt.parse::<u16>().unwrap_or(0);
    if status == 0 {
        let err = String::from_utf8_lossy(&output.stderr).trim().to_string();
        return Err(if err.is_empty() { "Network error reaching ElevenLabs API".into() } else { err });
    }
    let bytes = fs::read(&resp_path).unwrap_or_default();
    Ok((status, bytes))
}

fn api_error(status: u16, bytes: &[u8]) -> String {
    let val = serde_json::from_slice::<Value>(bytes).unwrap_or(Value::Null);
    let msg = val["detail"]["message"]
        .as_str()
        .or_else(|| val["detail"].as_str())
        .or_else(|| val["error"]["message"].as_str())
        .or_else(|| val["message"].as_str())
        .map(str::to_string)
        .unwrap_or_else(|| String::from_utf8_lossy(bytes).chars().take(280).collect());
    format!("ElevenLabs HTTP {status}: {}", msg.trim())
}

pub async fn fetch_voices_and_sub(api_key: &str) -> Result<Value, String> {
    if api_key.trim().is_empty() {
        return Err("Enter your ElevenLabs API key first".into());
    }
    let (v_res, s_res) = tokio::join!(
        curl_bytes("GET", "https://api.elevenlabs.io/v1/voices", api_key, None, None, 25),
        curl_bytes("GET", "https://api.elevenlabs.io/v1/user/subscription", api_key, None, None, 25),
    );
    let (v_st, v_bytes) = v_res?;
    if !(200..300).contains(&v_st) {
        return Err(api_error(v_st, &v_bytes));
    }
    let voices_doc = serde_json::from_slice::<Value>(&v_bytes).map_err(|e| e.to_string())?;
    let voices: Vec<Value> = voices_doc["voices"]
        .as_array()
        .cloned()
        .unwrap_or_default()
        .into_iter()
        .map(|v| {
            json!({
                "id": v["voice_id"],
                "name": v["name"],
                "category": v["category"].as_str().unwrap_or("premade"),
                "description": v["description"].as_str().unwrap_or(""),
                "labels": v["labels"],
                "previewUrl": v["preview_url"]
            })
        })
        .collect();

    let sub = if let Ok((s_st, s_bytes)) = s_res {
        if (200..300).contains(&s_st) {
            let s_doc = serde_json::from_slice::<Value>(&s_bytes).unwrap_or(Value::Null);
            json!({
                "tier": s_doc["tier"].as_str().unwrap_or("free"),
                "status": s_doc["status"].as_str().unwrap_or("active"),
                "used": s_doc["character_count"].as_u64().unwrap_or(0),
                "limit": s_doc["character_limit"].as_u64().unwrap_or(0),
            })
        } else {
            Value::Null
        }
    } else {
        Value::Null
    };

    Ok(json!({ "ok": true, "voices": voices, "subscription": sub }))
}

pub fn safe_slug(text: &str) -> String {
    let mut out = String::new();
    let mut prev_dash = true;
    for ch in text.to_lowercase().chars() {
        if ch.is_ascii_alphanumeric() {
            out.push(ch);
            prev_dash = false;
        } else if !prev_dash {
            out.push('-');
            prev_dash = true;
        }
        if out.len() >= 36 {
            break;
        }
    }
    let clean = out.trim_matches('-');
    if clean.is_empty() { "audio".to_string() } else { clean.to_string() }
}

pub async fn generate_audio(root: &Path, api_key: &str, body: &Value) -> Result<Value, String> {
    if api_key.trim().is_empty() {
        return Err("ElevenLabs API key is required".into());
    }
    let mode = body["mode"].as_str().unwrap_or("sfx").trim().to_ascii_lowercase();
    let prompt = body["prompt"].as_str().unwrap_or("").trim();
    if prompt.is_empty() {
        return Err("Enter a prompt or text first".into());
    }

    let output_format = body["outputFormat"].as_str().unwrap_or("mp3_44100_128");
    let (url, payload) = match mode.as_str() {
        "tts" => {
            let voice_id = body["voiceId"].as_str().unwrap_or("21m00Tcm4TlvDq8ikWAM").trim();
            if voice_id.is_empty() || !voice_id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
                return Err("Invalid voice ID".into());
            }
            let model_id = body["modelId"].as_str().unwrap_or("eleven_flash_v2_5");
            let stability = body["stability"].as_f64().unwrap_or(0.5).clamp(0.0, 1.0);
            let similarity = body["similarityBoost"].as_f64().unwrap_or(0.75).clamp(0.0, 1.0);
            let style = body["style"].as_f64().unwrap_or(0.0).clamp(0.0, 1.0);
            (
                format!("https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format={output_format}"),
                json!({
                    "text": prompt,
                    "model_id": model_id,
                    "voice_settings": {
                        "stability": stability,
                        "similarity_boost": similarity,
                        "style": style,
                        "use_speaker_boost": true
                    }
                }),
            )
        }
        "music" => {
            let mut p = json!({
                "prompt": prompt,
                "force_instrumental": body["forceInstrumental"].as_bool().unwrap_or(true),
            });
            if let Some(ms) = body["musicLengthMs"].as_u64() {
                p["music_length_ms"] = json!(ms.clamp(3000, 180000));
            }
            if let Some(m) = body["modelId"].as_str().filter(|s| !s.is_empty()) {
                p["model_id"] = json!(m);
            }
            (format!("https://api.elevenlabs.io/v1/music?output_format={output_format}"), p)
        }
        _ => {
            let mut p = json!({
                "text": prompt,
                "prompt_influence": body["promptInfluence"].as_f64().unwrap_or(0.35).clamp(0.0, 1.0),
                "model_id": body["modelId"].as_str().unwrap_or("eleven_text_to_sound_v2"),
            });
            if let Some(dur) = body["durationSeconds"].as_f64().filter(|&d| d >= 0.5) {
                p["duration_seconds"] = json!(dur.clamp(0.5, 30.0));
            }
            if body["loop"].as_bool() == Some(true) {
                p["loop"] = json!(true);
            }
            (format!("https://api.elevenlabs.io/v1/sound-generation?output_format={output_format}"), p)
        }
    };

    let dir = library_dir(root);
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let now = UNIX_EPOCH.elapsed().map(|d| d.as_secs()).unwrap_or(0);
    let seq = SEQ.fetch_add(1, Ordering::Relaxed);
    let id = format!("{mode}_{now}_{seq}");
    let file_name = format!("{id}_{}.mp3", safe_slug(prompt));
    let out_path = dir.join(&file_name);

    let (status, bytes) = curl_bytes("POST", &url, api_key, Some(&payload), Some(&out_path), 120).await?;
    if !(200..300).contains(&status) {
        let err_msg = api_error(status, &bytes);
        let _ = fs::remove_file(&out_path);
        return Err(err_msg);
    }
    if bytes.is_empty() {
        let _ = fs::remove_file(&out_path);
        return Err("ElevenLabs returned an empty audio stream".into());
    }

    let title = body["title"]
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| prompt.chars().take(48).collect());
    let voice_name = body["voiceName"].as_str().unwrap_or("").trim().to_string();

    let item = json!({
        "id": id,
        "mode": mode,
        "title": title,
        "prompt": prompt,
        "voiceName": voice_name,
        "fileName": file_name,
        "filePath": out_path.to_string_lossy(),
        "bytes": bytes.len(),
        "createdAt": now
    });

    let mut lib = read_library(root);
    lib.insert(0, item.clone());
    if lib.len() > 60 {
        lib.truncate(60);
    }
    write_library(root, &lib)?;

    Ok(json!({
        "ok": true,
        "item": item,
        "history": lib,
        "audioBase64": base64_encode(&bytes),
        "mimeType": "audio/mpeg"
    }))
}

fn lua_str(s: &str) -> String {
    serde_json::to_string(s).unwrap_or_else(|_| "\"\"".to_string())
}

pub fn stage_to_studio_sounds(root: &Path, file_name: &str, sounds_dir: &Path) -> Result<String, String> {
    if file_name.is_empty() || file_name.contains(['/', '\\']) || file_name.contains("..") {
        return Err("Invalid audio filename".into());
    }
    let src = library_dir(root).join(file_name);
    if !src.is_file() {
        return Err("Generated audio file missing on disk".into());
    }
    let dest_name = format!("zs_{file_name}");
    let dest = sounds_dir.join(&dest_name);
    fs::create_dir_all(sounds_dir).map_err(|e| e.to_string())?;
    fs::copy(&src, &dest).map_err(|e| format!("Failed copying into Studio sounds: {e}"))?;
    Ok(format!("rbxasset://sounds/{dest_name}"))
}

pub fn build_import_luau(clip_id: &str, title: &str, sound_id: &str, looped: bool) -> String {
    let clean_name: String = title
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == ' ' || *c == '_' || *c == '-')
        .take(40)
        .collect();
    let final_name = if clean_name.trim().is_empty() { "ZeroScriptSound" } else { clean_name.trim() };
    format!(
        r#"local SoundService = game:GetService("SoundService")
local ContentProvider = game:GetService("ContentProvider")
local Selection = game:GetService("Selection")
local clipId = {cid}
local folder = SoundService:FindFirstChild("ZeroScriptAudio")
if not folder then
    folder = Instance.new("Folder")
    folder.Name = "ZeroScriptAudio"
    folder.Parent = SoundService
end
local sound = nil
for _, child in ipairs(folder:GetChildren()) do
    if child:IsA("Sound") and child:GetAttribute("ZeroScriptClipId") == clipId then
        sound = child
        break
    end
end
if not sound then
    sound = Instance.new("Sound")
    sound.Parent = folder
end
sound.Name = {name}
sound.SoundId = {sid}
sound.Looped = {looped}
sound.Volume = 0.8
sound:SetAttribute("ZeroScriptClipId", clipId)
sound:SetAttribute("ZeroScriptNote", "Local Studio sound. Upload via Asset Manager for rbxassetid:// before publishing live.")
pcall(function() ContentProvider:PreloadAsync({{sound}}) end)
pcall(function() Selection:Set({{sound}}) end)
return {{
    ok = true,
    fullName = sound:GetFullName(),
    soundId = sound.SoundId,
    isLoaded = sound.IsLoaded,
    timeLength = sound.TimeLength
}}"#,
        cid = lua_str(clip_id),
        name = lua_str(final_name),
        sid = lua_str(sound_id),
        looped = if looped { "true" } else { "false" }
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn base64_and_slug_encode_cleanly() {
        assert_eq!(base64_encode(b"Man"), "TWFu");
        assert_eq!(base64_encode(b"Ma"), "TWE=");
        assert_eq!(base64_encode(b"M"), "TQ==");
        assert_eq!(safe_slug("Sci-Fi Laser!! Pew #1"), "sci-fi-laser-pew-1");
        assert_eq!(mask_key("sk_1234567890abcdef"), "sk_12••••cdef");
    }

    #[test]
    fn build_import_luau_escapes_and_targets_soundservice() {
        let code = build_import_luau("sfx_1", "Laser \"Pew\"!", "rbxasset://sounds/zs_sfx_1.mp3", true);
        assert!(code.contains("SoundService"));
        assert!(code.contains("ZeroScriptAudio"));
        assert!(code.contains("sound.SoundId = \"rbxasset://sounds/zs_sfx_1.mp3\""));
        assert!(code.contains("sound.Looped = true"));
        assert!(code.contains("ContentProvider:PreloadAsync"));
    }
}
