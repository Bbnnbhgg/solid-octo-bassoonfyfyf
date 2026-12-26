use serde_json::{json, Value};
use std::{fs, path::Path, time::Duration};
use tokio::{
    io::{AsyncReadExt, AsyncWriteExt},
    net::TcpListener,
    time::timeout,
};

fn auth_file(root: &Path) -> std::path::PathBuf {
    root.join("auth_profile.json")
}

pub fn read_profile(root: &Path) -> Value {
    let raw = fs::read_to_string(auth_file(root)).unwrap_or_default();
    let val: Value = serde_json::from_str(&raw).unwrap_or_else(|_| json!({}));
    if val["signedIn"] == true {
        val
    } else {
        json!({
            "signedIn": false,
            "provider": "",
            "name": "",
            "email": "",
            "picture": "",
            "clientId": val["clientId"].as_str().unwrap_or(""),
        })
    }
}

pub fn save_profile(root: &Path, mut profile: Value) -> Result<Value, String> {
    let existing = read_profile(root);
    if profile.get("clientId").is_none() {
        profile["clientId"] = existing["clientId"].clone();
    }
    let tmp = auth_file(root).with_extension("json.tmp");
    fs::write(&tmp, serde_json::to_string_pretty(&profile).map_err(|e| e.to_string())?)
        .map_err(|e| e.to_string())?;
    let _ = fs::rename(&tmp, auth_file(root));
    Ok(profile)
}

pub fn sign_out(root: &Path) -> Value {
    let existing = read_profile(root);
    let cleared = json!({
        "signedIn": false,
        "provider": "",
        "name": "",
        "email": "",
        "picture": "",
        "clientId": existing["clientId"].as_str().unwrap_or(""),
    });
    let _ = save_profile(root, cleared.clone());
    cleared
}

fn open_browser_url(url: &str) -> Result<(), String> {
    let bin = if cfg!(windows) {
        "explorer.exe"
    } else if cfg!(target_os = "macos") {
        "open"
    } else {
        "xdg-open"
    };
    let mut cmd = std::process::Command::new(bin);
    cmd.arg(url);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    cmd.spawn().map_err(|e| e.to_string())?;
    Ok(())
}

fn url_encode(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for b in s.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                out.push(b as char);
            }
            _ => out.push_str(&format!("%{b:02X}")),
        }
    }
    out
}

pub async fn start_google_oauth(
    root: &Path,
    client_id: &str,
    client_secret: &str,
) -> Result<Value, String> {
    let cid = client_id.trim();
    if cid.is_empty() {
        return Err("Enter your Google OAuth Desktop Client ID first (or use Quick Local Profile).".into());
    }

    let listener = TcpListener::bind("127.0.0.1:0")
        .await
        .map_err(|e| format!("Could not start local auth callback server: {e}"))?;
    let port = listener
        .local_addr()
        .map_err(|e| e.to_string())?
        .port();
    let redirect_uri = format!("http://127.0.0.1:{port}/auth/callback");

    let auth_url = format!(
        "https://accounts.google.com/o/oauth2/v2/auth?client_id={}&redirect_uri={}&response_type=code&scope={}&access_type=offline&prompt=select_account",
        url_encode(cid),
        url_encode(&redirect_uri),
        url_encode("openid email profile")
    );
    open_browser_url(&auth_url)?;

    let (mut stream, _) = timeout(Duration::from_secs(120), listener.accept())
        .await
        .map_err(|_| "Google sign-in timed out after 2 minutes".to_string())?
        .map_err(|e| e.to_string())?;

    let mut buf = [0u8; 4096];
    let n = stream.read(&mut buf).await.unwrap_or(0);
    let req_str = String::from_utf8_lossy(&buf[..n]);
    let first_line = req_str.lines().next().unwrap_or("");
    let path_part = first_line.split_whitespace().nth(1).unwrap_or("/");
    let parsed = url::Url::parse(&format!("http://127.0.0.1{path_part}"))
        .map_err(|_| "Invalid OAuth callback request".to_string())?;

    let mut code = String::new();
    let mut err_msg = String::new();
    for (k, v) in parsed.query_pairs() {
        if k == "code" {
            code = v.into_owned();
        } else if k == "error" {
            err_msg = v.into_owned();
        }
    }

    let html = if !code.is_empty() {
        "<html><body style='background:#09090d;color:#ececf1;font-family:sans-serif;display:grid;place-items:center;height:100vh;margin:0'><div style='text-align:center'><h2>Signed in to ZeroScript</h2><p style='color:#9b9ba8'>You can close this tab and return to ZeroScript Studio.</p></div></body></html>"
    } else {
        "<html><body style='background:#09090d;color:#fb7185;font-family:sans-serif;display:grid;place-items:center;height:100vh;margin:0'><div><h2>Google Sign-In Cancelled</h2></div></body></html>"
    };
    let resp = format!(
        "HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
        html.len(),
        html
    );
    let _ = stream.write_all(resp.as_bytes()).await;

    if !err_msg.is_empty() || code.is_empty() {
        return Err(if err_msg.is_empty() {
            "No authorization code returned".into()
        } else {
            format!("Google OAuth error: {err_msg}")
        });
    }

    // Exchange authorization code for access token via curl
    let mut form = format!(
        "code={}&client_id={}&redirect_uri={}&grant_type=authorization_code",
        url_encode(&code),
        url_encode(cid),
        url_encode(&redirect_uri)
    );
    if !client_secret.trim().is_empty() {
        form.push_str(&format!("&client_secret={}", url_encode(client_secret.trim())));
    }

    let mut tok_cmd = tokio::process::Command::new("curl");
    tok_cmd.args([
        "-fsSL",
        "--max-time",
        "20",
        "-X",
        "POST",
        "-H",
        "Content-Type: application/x-www-form-urlencoded",
        "-d",
        &form,
        "https://oauth2.googleapis.com/token",
    ]);
    #[cfg(windows)]
    tok_cmd.creation_flags(0x08000000);
    let tok_out = tok_cmd.output().await.map_err(|e| e.to_string())?;
    let tok_json: Value = serde_json::from_slice(&tok_out.stdout)
        .map_err(|_| "Failed to exchange Google OAuth token (check Client ID/Secret)".to_string())?;
    let access_token = tok_json["access_token"]
        .as_str()
        .ok_or_else(|| tok_json["error_description"].as_str().unwrap_or("Missing access_token").to_string())?;

    // Fetch Google user profile
    let mut info_cmd = tokio::process::Command::new("curl");
    info_cmd.args([
        "-fsSL",
        "--max-time",
        "15",
        "-H",
        &format!("Authorization: Bearer {access_token}"),
        "https://openidconnect.googleapis.com/v1/userinfo",
    ]);
    #[cfg(windows)]
    info_cmd.creation_flags(0x08000000);
    let info_out = info_cmd.output().await.map_err(|e| e.to_string())?;
    let user: Value = serde_json::from_slice(&info_out.stdout)
        .map_err(|_| "Could not read Google user profile".to_string())?;

    let profile = json!({
        "signedIn": true,
        "provider": "google",
        "name": user["name"].as_str().unwrap_or("Google User"),
        "email": user["email"].as_str().unwrap_or(""),
        "picture": user["picture"].as_str().unwrap_or(""),
        "clientId": cid,
    });
    save_profile(root, profile)
}

pub fn open_google_signin_window(app: &tauri::AppHandle, root: &Path) -> Result<Value, String> {
    use tauri::{webview::PageLoadEvent, Manager, WebviewUrl, WebviewWindowBuilder};

    if let Some(existing) = app.get_webview_window("auth-google") {
        let _ = existing.show();
        let _ = existing.set_focus();
        return Ok(json!({"ok": true, "opened": true}));
    }

    let profile_dir = root.join("webview_profile");
    let _ = fs::create_dir_all(&profile_dir);
    let url = url::Url::parse(
        "https://accounts.google.com/ServiceLogin?continue=https%3A%2F%2Fmyaccount.google.com%2F",
    )
    .map_err(|e| e.to_string())?;

    let app_handle = app.clone();
    let capture_js = r#"(function(){
      if (window.__ZS_AUTH_DONE__) return;
      if (!location.hostname.includes('myaccount.google.com')) return;
      const tryCapture = () => {
        if (window.__ZS_AUTH_DONE__) return;
        const body = document.body ? document.body.innerText || '' : '';
        const emailMatch = body.match(/[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/);
        const imgs = Array.from(document.querySelectorAll('img')).filter(i => i.src && i.src.includes('googleusercontent.com'));
        const pic = imgs[0] ? imgs[0].src : '';
        const welcome = body.match(/Welcome,\s*([^\n]+)/i);
        let name = welcome ? welcome[1].trim() : '';
        if (!name) {
          const h1 = document.querySelector('h1');
          if (h1 && h1.textContent) name = h1.textContent.replace(/^Welcome,\s*/i, '').trim();
        }
        if (!emailMatch && !name) return false;
        window.__ZS_AUTH_DONE__ = true;
        const t = window.__TAURI_INTERNALS__;
        if (t && typeof t.invoke === 'function') {
          t.invoke('auth_complete_google', {
            name: name || (emailMatch ? emailMatch[0].split('@')[0] : 'Google User'),
            email: emailMatch ? emailMatch[0] : '',
            picture: pic
          }).catch(() => {});
        }
        return true;
      };
      if (!tryCapture()) {
        let tries = 0;
        const iv = setInterval(() => {
          tries++;
          if (tryCapture() || tries > 20) clearInterval(iv);
        }, 600);
      }
    })();"#;

    let _win = WebviewWindowBuilder::new(app, "auth-google", WebviewUrl::External(url))
        .title("Sign in with Google — ZeroScript")
        .inner_size(520.0, 680.0)
        .center()
        .data_directory(profile_dir)
        .user_agent("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36 Edg/134.0.0.0")
        .on_page_load(move |wv, payload| {
            if matches!(payload.event(), PageLoadEvent::Finished) {
                if let Ok(u) = wv.url() {
                    if u.host_str().map(|h| h.contains("myaccount.google.com")).unwrap_or(false) {
                        let _ = wv.eval(capture_js);
                    }
                }
            }
            let _ = &app_handle;
        })
        .build()
        .map_err(|e| format!("Could not open Google Sign-In window: {e}"))?;

    Ok(json!({"ok": true, "opened": true}))
}

