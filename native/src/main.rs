#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod audit;
mod audiolab;
mod auth;
mod chat;
mod discord;
mod mcp;
mod service;
mod store;
mod updater;
mod workspace;

use serde_json::{json, Value};
use std::{path::PathBuf, sync::Arc};
use tauri::{
    webview::WebviewBuilder, window::WindowBuilder, LogicalPosition, LogicalSize, Manager,
    WebviewUrl,
};

#[tauri::command]
async fn request(
    app: tauri::AppHandle,
    action: String,
    params: Option<Value>,
    state: tauri::State<'_, Arc<service::Service>>,
) -> Result<Value, String> {
    if action == "api" {
        let p = params.as_ref();
        let path = p.and_then(|v| v["path"].as_str()).unwrap_or("");
        if path == "/api/updater/check" {
            return Ok(updater::check_latest().await);
        }
        if path == "/api/auth/status" {
            return Ok(json!({"ok": true, "profile": auth::read_profile(&project_root())}));
        }
        if path == "/api/auth/google" {
            let body = p.and_then(|v| v.get("body")).cloned().unwrap_or_else(|| json!({}));
            let cid = body["clientId"]
                .as_str()
                .filter(|s| !s.trim().is_empty())
                .map(str::to_string)
                .or_else(|| std::env::var("GOOGLE_CLIENT_ID").ok())
                .unwrap_or_default();
            let secret = body["clientSecret"]
                .as_str()
                .map(str::to_string)
                .or_else(|| std::env::var("GOOGLE_CLIENT_SECRET").ok())
                .unwrap_or_default();
            if !cid.trim().is_empty() {
                return match auth::start_google_oauth(&project_root(), &cid, &secret).await {
                    Ok(profile) => Ok(json!({"ok": true, "profile": profile})),
                    Err(error) => Ok(json!({"ok": false, "error": error})),
                };
            }
            return match auth::open_google_signin_window(&app, &project_root()) {
                Ok(v) => Ok(v),
                Err(error) => Ok(json!({"ok": false, "error": error})),
            };
        }
        if path == "/api/auth/local" {
            let body = p.and_then(|v| v.get("body")).cloned().unwrap_or_else(|| json!({}));
            let name = body["name"].as_str().unwrap_or("Builder").trim();
            let email = body["email"].as_str().unwrap_or("").trim();
            let profile = json!({
                "signedIn": true,
                "provider": "local",
                "name": if name.is_empty() { "Builder" } else { name },
                "email": email,
                "picture": "",
            });
            let saved = auth::save_profile(&project_root(), profile)?;
            return Ok(json!({"ok": true, "profile": saved}));
        }
        if path == "/api/auth/logout" {
            return Ok(json!({"ok": true, "profile": auth::sign_out(&project_root())}));
        }
        if path == "/api/updater/apply" {
            let body = p.and_then(|v| v.get("body")).cloned().unwrap_or_else(|| serde_json::json!({}));
            #[cfg(target_os = "macos")]
            let default_asset = "ZeroScript-macOS-Update.zip";
            #[cfg(not(target_os = "macos"))]
            let default_asset = "ZeroScript-Windows-Update.zip";
            let mut url = body["downloadUrl"].as_str().unwrap_or("").to_string();
            let mut asset = body["assetName"].as_str().filter(|s| !s.is_empty()).unwrap_or(default_asset).to_string();
            if url.is_empty() {
                let info = updater::check_latest().await;
                if info["updateAvailable"] != true {
                    return Ok(serde_json::json!({"ok": false, "error": "Already up to date"}));
                }
                if info["canAutoInstall"] == false {
                    return Ok(serde_json::json!({"ok": false, "error": "Please download this update from GitHub Releases."}));
                }
                url = info["downloadUrl"].as_str().unwrap_or("").to_string();
                asset = info["assetName"].as_str().filter(|s| !s.is_empty()).unwrap_or(default_asset).to_string();
            }
            let root = project_root();
            let staged = updater::download_and_stage(&root, &url, &asset).await?;
            updater::launch_update_swap(&root, &staged)?;
            let _ = tokio::time::timeout(std::time::Duration::from_secs(2), state.shutdown()).await;
            app.exit(0);
            return Ok(serde_json::json!({"ok": true, "restarting": true}));
        }
    }
    if action == "quit"
        || action == "api"
            && params
                .as_ref()
                .map(|p| p["path"] == "/api/quit")
                .unwrap_or(false)
    {
        let _ = tokio::time::timeout(std::time::Duration::from_secs(2), state.shutdown()).await;
        app.exit(0);
        return Ok(serde_json::json!({"ok":true}));
    }
    state
        .request(&action, params.unwrap_or(serde_json::json!({})))
        .await
}

#[tauri::command]
async fn auth_complete_google(
    app: tauri::AppHandle,
    name: String,
    email: String,
    picture: String,
) -> Result<Value, String> {
    let profile = json!({
        "signedIn": true,
        "provider": "google",
        "name": if name.trim().is_empty() { "Google User" } else { name.trim() },
        "email": email.trim(),
        "picture": picture.trim(),
    });
    let saved = auth::save_profile(&project_root(), profile)?;
    if let Some(auth_win) = app.get_webview_window("auth-google") {
        let _ = auth_win.close();
    }
    if let Some(ui) = app.get_webview("ui") {
        if let Ok(js_val) = serde_json::to_string(&saved) {
            let _ = ui.eval(&format!("window.__zsAuthUpdated && window.__zsAuthUpdated({js_val});"));
        }
    }
    if let Some(main_win) = app.get_window("main") {
        let _ = main_win.set_focus();
    }
    Ok(json!({"ok": true, "profile": saved}))
}

#[tauri::command]
async fn provider_bridge(
    payload: Value,
    state: tauri::State<'_, Arc<service::Service>>,
) -> Result<Value, String> {
    Ok(state.handle_provider_message(payload).await)
}

fn should_minimize_to_tray() -> bool {
    let raw = std::fs::read_to_string(project_root().join("app_settings.json")).unwrap_or_default();
    serde_json::from_str::<Value>(&raw)
        .ok()
        .and_then(|v| v["minimizeToTray"].as_bool())
        .unwrap_or(true)
}

#[tauri::command]
async fn window_control(
    app: tauri::AppHandle,
    action: String,
    state: tauri::State<'_, Arc<service::Service>>,
) -> Result<Value, String> {
    let Some(w) = app.get_window("main") else {
        return Err("Main window unavailable".into());
    };
    match action.as_str() {
        "minimize" => {
            w.minimize().map_err(|e| e.to_string())?;
        }
        "toggle_maximize" | "maximize" => {
            if w.is_maximized().unwrap_or(false) {
                w.unmaximize().map_err(|e| e.to_string())?;
            } else {
                w.maximize().map_err(|e| e.to_string())?;
            }
        }
        "start_drag" => {
            w.start_dragging().map_err(|e| e.to_string())?;
        }
        "hide" => {
            w.hide().map_err(|e| e.to_string())?;
        }
        "close" => {
            if should_minimize_to_tray() {
                w.hide().map_err(|e| e.to_string())?;
            } else {
                let _ =
                    tokio::time::timeout(std::time::Duration::from_secs(2), state.shutdown()).await;
                app.exit(0);
            }
        }
        "quit" => {
            let _ = tokio::time::timeout(std::time::Duration::from_secs(2), state.shutdown()).await;
            app.exit(0);
        }
        _ => {}
    }
    Ok(serde_json::json!({
        "ok": true,
        "maximized": w.is_maximized().unwrap_or(false)
    }))
}

fn project_root() -> PathBuf {
    if let Some(root) = std::env::var_os("ZS_ROOT") {
        return PathBuf::from(root);
    }
    let exe = std::env::current_exe().unwrap_or_default();
    let mut candidates = vec![
        exe.parent().map(PathBuf::from).unwrap_or_default(),
        PathBuf::from(env!("CARGO_MANIFEST_DIR")),
    ];
    if let Some(profile) = std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME")) {
        let home = PathBuf::from(profile);
        candidates.push(home.join("ZeroScript-Free"));
        candidates.push(home.join("Desktop").join("ZeroScript-Free"));
    }
    for base in candidates {
        for dir in base.ancestors() {
            if dir.join("config.json").is_file() && dir.join("skills").is_dir() {
                return dir.to_path_buf();
            }
            let res = dir.join("Resources");
            if res.join("config.json").is_file() {
                if let Some(root) = install_bundle_data(&res) {
                    return root;
                }
                return res;
            }
        }
    }
    exe.parent()
        .unwrap_or(std::path::Path::new("."))
        .to_path_buf()
}

fn install_bundle_data(resources: &std::path::Path) -> Option<PathBuf> {
    let home = std::env::var_os("HOME").map(PathBuf::from)?;
    let root = home
        .join("Library")
        .join("Application Support")
        .join("ZeroScript");
    std::fs::create_dir_all(&root).ok()?;
    copy_file_if_missing(&resources.join("config.json"), &root.join("config.json"));
    for name in [
        "assets",
        "game_assets",
        "ui_icons",
        "skills",
        "luau_modules",
        "zeroscript_kit",
        "intelligence_data",
        "zeroscript-extension",
    ] {
        copy_tree_if_missing(&resources.join(name), &root.join(name));
    }
    root.join("config.json").is_file().then_some(root)
}

fn copy_file_if_missing(source: &std::path::Path, target: &std::path::Path) {
    if target.exists() || !source.is_file() {
        return;
    }
    if let Some(parent) = target.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    let _ = std::fs::copy(source, target);
}

fn copy_tree_if_missing(source: &std::path::Path, target: &std::path::Path) {
    let Ok(entries) = std::fs::read_dir(source) else {
        return;
    };
    for entry in entries.flatten() {
        let source_path = entry.path();
        let target_path = target.join(entry.file_name());
        if source_path.is_dir() {
            copy_tree_if_missing(&source_path, &target_path);
        } else {
            copy_file_if_missing(&source_path, &target_path);
        }
    }
}

fn main() {
    if std::env::args().any(|arg| arg == "--bridge-only") {
        tokio::runtime::Runtime::new()
            .expect("Tokio runtime unavailable")
            .block_on(Arc::new(service::Service::new(project_root())).run());
        return;
    }
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .setup(|app| {
            let root = project_root();
            let service = Arc::new(service::Service::new(root.clone()));
            app.manage(service.clone());
            app.manage(workspace::WorkspaceState::new(root));
            tauri::async_runtime::spawn(service.clone().run());

            // Create frameless main window sized cleanly for 1080p/laptop DPI scaling.
            let win = WindowBuilder::new(app, "main")
                .title("ZeroScript Studio")
                .inner_size(1180.0, 760.0)
                .min_inner_size(860.0, 560.0)
                .decorations(false)
                .resizable(true)
                .center()
                .build()?;

            let ui_builder = WebviewBuilder::new("ui", WebviewUrl::App("index.html".into()))
                .auto_resize();
            win.add_child(
                ui_builder,
                LogicalPosition::new(0.0, 0.0),
                LogicalSize::new(1180.0, 760.0),
            )?;

            // Periodically push Studio/Bridge status to all open in-app AI provider webviews.
            let status_app = app.handle().clone();
            let status_svc = service.clone();
            tauri::async_runtime::spawn(async move {
                let mut ticker = tokio::time::interval(std::time::Duration::from_secs(2));
                loop {
                    ticker.tick().await;
                    let ev = status_svc.provider_status_event().await;
                    workspace::broadcast_status_to_providers(&status_app, &ev);
                }
            });

            let show =
                tauri::menu::MenuItem::with_id(app, "show", "Open ZeroScript", true, None::<&str>)?;
            let quit =
                tauri::menu::MenuItem::with_id(app, "quit", "Quit ZeroScript", true, None::<&str>)?;
            let menu = tauri::menu::Menu::with_items(app, &[&show, &quit])?;
            let mut tray = tauri::tray::TrayIconBuilder::new()
                .tooltip("ZeroScript Studio — local bridge")
                .menu(&menu)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => {
                        if let Some(w) = app.get_window("main") {
                            let _ = w.show();
                            let _ = w.set_focus();
                        }
                    }
                    "quit" => {
                        let handle = app.clone();
                        let service = app.state::<Arc<service::Service>>().inner().clone();
                        tauri::async_runtime::spawn(async move {
                            let _ = tokio::time::timeout(
                                std::time::Duration::from_secs(2),
                                service.shutdown(),
                            )
                            .await;
                            handle.exit(0);
                        });
                    }
                    _ => {}
                });
            if let Some(icon) = app.default_window_icon() {
                tray = tray.icon(icon.clone());
            }
            tray.build(app)?;
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                if should_minimize_to_tray() {
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            request,
            window_control,
            auth_complete_google,
            provider_bridge,
            workspace::workspace_open,
            workspace::workspace_bounds,
            workspace::workspace_hide_all,
            workspace::workspace_reload,
            workspace::workspace_navigate,
            workspace::workspace_reinject,
            workspace::workspace_close,
            workspace::workspace_list,
            workspace::provider_storage,
        ])
        .build(tauri::generate_context!())
        .expect("ZeroScript could not start")
        .run(|app, event| {
            #[cfg(target_os = "macos")]
            if let tauri::RunEvent::Reopen {
                has_visible_windows: false,
                ..
            } = event
            {
                if let Some(w) = app.get_window("main") {
                    let _ = w.show();
                    let _ = w.set_focus();
                }
            }
            let _ = (app, event);
        });
}
