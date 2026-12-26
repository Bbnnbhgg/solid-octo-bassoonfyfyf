fn main() {
    let attributes = tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&[
            "request",
            "window_control",
            "auth_complete_google",
            "provider_bridge",
            "workspace_open",
            "workspace_bounds",
            "workspace_hide_all",
            "workspace_reload",
            "workspace_navigate",
            "workspace_reinject",
            "workspace_close",
            "workspace_list",
            "provider_storage",
        ]),
    );
    tauri_build::try_build(attributes).expect("failed to run tauri-build");
}
