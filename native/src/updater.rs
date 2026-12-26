use serde_json::{json, Value};
use std::{
    fs,
    path::{Path, PathBuf},
    time::Duration,
};
use tokio::time::timeout;

pub const REPO_SLUG: &str = "developsfrosty-byte/ZeroScript-Free";
pub const CURRENT_VERSION: &str = env!("CARGO_PKG_VERSION");

const WINDOWS_UPDATE_FILES: &[&str] = &[
    "config.json",
    "LICENSE",
    "README.md",
    "app.py",
    "bridge.py",
    "blender_mcp.py",
    "asset_vault.py",
    "launch_studio_mcp.py",
    "skills_manager.py",
    "macos_extras.py",
    "Start_ZeroScript_Python.bat",
];

const MACOS_UPDATE_FILES: &[&str] = &[
    "MacOS_Start.command",
    "config.json",
    "LICENSE",
    "README.md",
    "app.py",
    "bridge.py",
    "blender_mcp.py",
    "asset_vault.py",
    "launch_studio_mcp.py",
    "skills_manager.py",
    "macos_extras.py",
];

const UPDATE_DIRS: &[&str] = &[
    "app_ui",
    "skills",
    "game_assets",
    "zeroscript-extension",
    "luau_modules",
    "intelligence_data",
    "ui_icons",
    "zeroscript_kit",
];

fn curl_bin() -> &'static str {
    if cfg!(windows) {
        "curl.exe"
    } else {
        "curl"
    }
}

fn parse_semver(raw: &str) -> (u64, u64, u64) {
    let cleaned = raw.trim().trim_start_matches('v').trim_start_matches('V');
    let core = cleaned.split('-').next().unwrap_or(cleaned);
    let mut parts = core.split('.').map(|p| p.parse::<u64>().unwrap_or(0));
    (
        parts.next().unwrap_or(0),
        parts.next().unwrap_or(0),
        parts.next().unwrap_or(0),
    )
}

pub fn is_newer(latest: &str, current: &str) -> bool {
    parse_semver(latest) > parse_semver(current)
}

pub fn select_asset_for_platform(
    assets: &[Value],
    zipball_url: Option<&str>,
    is_windows: bool,
    is_macos: bool,
) -> (String, String, bool) {
    let mut download_url = String::new();
    let mut asset_name = String::new();

    if is_windows {
        for pass in 0..4 {
            for a in assets {
                let aname = a["name"].as_str().unwrap_or("");
                let lower = aname.to_ascii_lowercase();
                let aurl = a["browser_download_url"].as_str().unwrap_or("");
                if aurl.is_empty() {
                    continue;
                }
                let matched = match pass {
                    0 => lower == "zeroscript-windows-update.zip",
                    1 => lower.ends_with(".zip") && lower.contains("windows"),
                    2 => {
                        lower.ends_with(".zip")
                            && lower.contains("zeroscript")
                            && !lower.contains("macos")
                            && !lower.contains("darwin")
                            && !lower.contains("mac")
                    }
                    _ => lower == "zeroscript.exe",
                };
                if matched {
                    download_url = aurl.to_string();
                    asset_name = aname.to_string();
                    break;
                }
            }
            if !download_url.is_empty() {
                break;
            }
        }
        if download_url.is_empty() {
            if let Some(zb) = zipball_url.filter(|s| !s.is_empty()) {
                download_url = zb.to_string();
                asset_name = "ZeroScript-Update.zip".to_string();
            }
        }
        let can_auto_install = !download_url.is_empty();
        (download_url, asset_name, can_auto_install)
    } else if is_macos {
        for pass in 0..3 {
            for a in assets {
                let aname = a["name"].as_str().unwrap_or("");
                let lower = aname.to_ascii_lowercase();
                let aurl = a["browser_download_url"].as_str().unwrap_or("");
                if aurl.is_empty() {
                    continue;
                }
                let matched = match pass {
                    0 => lower == "zeroscript-macos-update.zip",
                    1 => {
                        lower.ends_with(".zip")
                            && (lower.contains("macos")
                                || lower.contains("darwin")
                                || lower.contains("mac"))
                    }
                    _ => lower.ends_with(".dmg"),
                };
                if matched {
                    download_url = aurl.to_string();
                    asset_name = aname.to_string();
                    break;
                }
            }
            if !download_url.is_empty() {
                break;
            }
        }
        if download_url.is_empty() {
            if let Some(zb) = zipball_url.filter(|s| !s.is_empty()) {
                download_url = zb.to_string();
                asset_name = "ZeroScript-Update.zip".to_string();
            }
        }
        let can_auto_install =
            !download_url.is_empty() && asset_name.to_ascii_lowercase().ends_with(".zip");
        (download_url, asset_name, can_auto_install)
    } else {
        if let Some(zb) = zipball_url.filter(|s| !s.is_empty()) {
            download_url = zb.to_string();
            asset_name = "ZeroScript-Update.zip".to_string();
        }
        (download_url, asset_name, false)
    }
}

async fn curl_get_json(url: &str) -> Result<Value, String> {
    let mut cmd = tokio::process::Command::new(curl_bin());
    cmd.args([
        "-fsSL",
        "--max-time",
        "15",
        "-H",
        "Accept: application/vnd.github+json",
        "-H",
        "User-Agent: ZeroScript-Updater/2.0",
        url,
    ]);
    #[cfg(windows)]
    cmd.creation_flags(0x08000000);
    let output = timeout(Duration::from_secs(20), cmd.output())
        .await
        .map_err(|_| "Update check timed out".to_string())?
        .map_err(|e| format!("Failed to run curl: {e}"))?;
    if !output.status.success() {
        return Err("No GitHub release found or network unavailable".to_string());
    }
    serde_json::from_slice(&output.stdout).map_err(|e| format!("Invalid release JSON: {e}"))
}

async fn curl_download(url: &str, dest: &Path) -> Result<(), String> {
    if let Some(parent) = dest.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let mut cmd = tokio::process::Command::new(curl_bin());
    cmd.args([
        "-fsSL",
        "--max-time",
        "180",
        "-H",
        "User-Agent: ZeroScript-Updater/2.0",
        "-o",
        &dest.to_string_lossy(),
        url,
    ]);
    #[cfg(windows)]
    cmd.creation_flags(0x08000000);
    let output = timeout(Duration::from_secs(190), cmd.output())
        .await
        .map_err(|_| "Update download timed out".to_string())?
        .map_err(|e| format!("Download failed: {e}"))?;
    if !output.status.success() {
        return Err("Could not download release package".to_string());
    }
    Ok(())
}

pub async fn check_latest() -> Value {
    let url = format!("https://api.github.com/repos/{REPO_SLUG}/releases/latest");
    let platform = if cfg!(windows) {
        "windows"
    } else if cfg!(target_os = "macos") {
        "macos"
    } else {
        "other"
    };
    match curl_get_json(&url).await {
        Ok(rel) => {
            let tag = rel["tag_name"].as_str().unwrap_or("").to_string();
            let name = rel["name"].as_str().unwrap_or(&tag).to_string();
            let notes = rel["body"]
                .as_str()
                .unwrap_or("")
                .chars()
                .take(1200)
                .collect::<String>();
            let html_url = rel["html_url"]
                .as_str()
                .unwrap_or("https://github.com/developsfrosty-byte/ZeroScript-Free/releases")
                .to_string();

            let assets = rel["assets"].as_array().cloned().unwrap_or_default();
            let (download_url, asset_name, can_auto_install) = select_asset_for_platform(
                &assets,
                rel["zipball_url"].as_str(),
                cfg!(windows),
                cfg!(target_os = "macos"),
            );

            let available = !tag.is_empty() && is_newer(&tag, CURRENT_VERSION);
            json!({
                "ok": true,
                "currentVersion": CURRENT_VERSION,
                "latestVersion": tag,
                "updateAvailable": available,
                "releaseName": name,
                "notes": notes,
                "downloadUrl": download_url,
                "assetName": asset_name,
                "canAutoInstall": can_auto_install,
                "platform": platform,
                "htmlUrl": html_url,
            })
        }
        Err(err) => json!({
            "ok": false,
            "currentVersion": CURRENT_VERSION,
            "updateAvailable": false,
            "canAutoInstall": false,
            "platform": platform,
            "error": err,
        }),
    }
}

pub async fn download_and_stage(
    root: &Path,
    url: &str,
    asset_name: &str,
) -> Result<PathBuf, String> {
    if !url.starts_with("https://") {
        return Err("Update URL must use HTTPS".to_string());
    }
    let tmp_dir = root.join(".update_tmp");
    let _ = fs::remove_dir_all(&tmp_dir);
    fs::create_dir_all(&tmp_dir).map_err(|e| e.to_string())?;
    let lower = asset_name.to_ascii_lowercase();
    let safe_name = if lower.ends_with(".exe") {
        "ZeroScript.exe"
    } else if lower.ends_with(".dmg") {
        "ZeroScript.dmg"
    } else {
        "update.zip"
    };
    let dest = tmp_dir.join(safe_name);
    curl_download(url, &dest).await?;
    let size = fs::metadata(&dest).map(|m| m.len()).unwrap_or(0);
    if size <= 1024 {
        let _ = fs::remove_file(&dest);
        return Err("Downloaded update package is empty or incomplete".to_string());
    }
    Ok(dest)
}

fn ps_quote_list(items: &[&str]) -> String {
    items
        .iter()
        .map(|s| format!("'{}'", s.replace('\'', "''")))
        .collect::<Vec<_>>()
        .join(", ")
}

fn sh_escape(s: &str) -> String {
    s.replace('\'', "'\"'\"'")
}

pub fn build_windows_swap_script(root: &Path, staged: &Path, parent_pid: u32) -> String {
    let root_str = root.to_string_lossy().replace('\'', "''");
    let staged_str = staged.to_string_lossy().replace('\'', "''");
    let files_ps = ps_quote_list(WINDOWS_UPDATE_FILES);
    let dirs_ps = ps_quote_list(UPDATE_DIRS);
    let is_exe = staged
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e.eq_ignore_ascii_case("exe"))
        .unwrap_or(false);

    let header = format!(
        r#"$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$root = '{root_str}'
$src = '{staged_str}'
$parentPid = {parent_pid}
$logDir = Join-Path $root 'logs'
$logFile = Join-Path $logDir 'updater.log'
New-Item -ItemType Directory -Path $logDir -Force -ErrorAction SilentlyContinue | Out-Null

function Write-UpdateLog([string]$msg) {{
  $ts = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
  Add-Content -Path $logFile -Value "[$ts] $msg" -ErrorAction SilentlyContinue
}}

function Copy-WithRetry([string]$from, [string]$to, [int]$retries = 24) {{
  for ($i = 1; $i -le $retries; $i++) {{
    try {{
      Copy-Item -Path $from -Destination $to -Force -ErrorAction Stop
      return $true
    }} catch {{
      if ($i -eq $retries) {{
        Write-UpdateLog "ERROR copying $from -> $to after $retries tries: $($_.Exception.Message)"
        return $false
      }}
      Start-Sleep -Milliseconds 500
    }}
  }}
  return $false
}}

Write-UpdateLog "Updater started (parentPid=$parentPid, root=$root, src=$src)"
if ($parentPid -gt 0) {{
  for ($w = 1; $w -le 40; $w++) {{
    $proc = Get-Process -Id $parentPid -ErrorAction SilentlyContinue
    if (-not $proc) {{ break }}
    Start-Sleep -Milliseconds 500
  }}
}}
Start-Sleep -Milliseconds 400
"#
    );

    if is_exe {
        format!(
            r#"{header}$exe = Join-Path $root 'ZeroScript.exe'
$exeOk = Copy-WithRetry -from $src -to $exe -retries 24
Write-UpdateLog "ZeroScript.exe copy ok=$exeOk"
if (Test-Path $exe) {{
  Start-Process -FilePath $exe -WorkingDirectory $root
}}
Write-UpdateLog "Exe swap complete"
Start-Sleep -Milliseconds 800
Remove-Item -Path (Join-Path $root '.update_tmp') -Recurse -Force -ErrorAction SilentlyContinue
"#
        )
    } else {
        format!(
            r#"{header}$exe = Join-Path $root 'ZeroScript.exe'
$unpacked = Join-Path $root '.update_tmp\unpacked'
if (Test-Path $unpacked) {{ Remove-Item -Path $unpacked -Recurse -Force -ErrorAction SilentlyContinue }}
try {{
  Expand-Archive -Path $src -DestinationPath $unpacked -Force -ErrorAction Stop
}} catch {{
  Write-UpdateLog "ERROR expanding archive: $($_.Exception.Message)"
  if (Test-Path $exe) {{ Start-Process -FilePath $exe -WorkingDirectory $root }}
  exit 1
}}
$sourceRoot = $unpacked
$dirs = @(Get-ChildItem -Path $unpacked -Directory -ErrorAction SilentlyContinue)
$files = @(Get-ChildItem -Path $unpacked -File -ErrorAction SilentlyContinue)
if ($dirs.Count -eq 1 -and $files.Count -eq 0) {{
  $sourceRoot = $dirs[0].FullName
}}
$candExe = Join-Path $sourceRoot 'ZeroScript.exe'
$exeOk = $true
if (Test-Path $candExe) {{
  $exeOk = Copy-WithRetry -from $candExe -to $exe -retries 24
  Write-UpdateLog "ZeroScript.exe copy ok=$exeOk"
}}
foreach ($f in @({files_ps})) {{
  $cand = Join-Path $sourceRoot $f
  if (Test-Path $cand) {{
    [void](Copy-WithRetry -from $cand -to (Join-Path $root $f) -retries 6)
  }}
}}
foreach ($d in @({dirs_ps})) {{
  $cand = Join-Path $sourceRoot $d
  if (Test-Path $cand) {{
    Copy-Item -Path $cand -Destination $root -Recurse -Force -ErrorAction SilentlyContinue
  }}
}}
Write-UpdateLog "Zip swap complete"
if (Test-Path $exe) {{
  Start-Process -FilePath $exe -WorkingDirectory $root
}}
Start-Sleep -Milliseconds 800
Remove-Item -Path (Join-Path $root '.update_tmp') -Recurse -Force -ErrorAction SilentlyContinue
"#
        )
    }
}

pub fn build_macos_swap_script(
    root: &Path,
    staged: &Path,
    app_bundle: Option<&Path>,
    parent_pid: u32,
) -> String {
    let root_esc = sh_escape(&root.to_string_lossy());
    let zip_esc = sh_escape(&staged.to_string_lossy());
    let app_esc = app_bundle
        .map(|p| sh_escape(&p.to_string_lossy()))
        .unwrap_or_default();
    let files_sh = MACOS_UPDATE_FILES
        .iter()
        .map(|s| format!("'{}'", sh_escape(s)))
        .collect::<Vec<_>>()
        .join(" ");
    let dirs_sh = UPDATE_DIRS
        .iter()
        .map(|s| format!("'{}'", sh_escape(s)))
        .collect::<Vec<_>>()
        .join(" ");

    format!(
        r#"#!/bin/sh
ROOT='{root_esc}'
ZIP='{zip_esc}'
APP_BUNDLE='{app_esc}'
PARENT_PID={parent_pid}
LOG_DIR="$ROOT/logs"
LOG_FILE="$LOG_DIR/updater.log"
mkdir -p "$LOG_DIR" 2>/dev/null || true

log() {{
  printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >>"$LOG_FILE" 2>/dev/null || true
}}

log "macOS updater started (parentPid=$PARENT_PID, root=$ROOT)"
if [ "$PARENT_PID" -gt 0 ] 2>/dev/null; then
  i=0
  while [ "$i" -lt 40 ]; do
    if ! kill -0 "$PARENT_PID" 2>/dev/null; then
      break
    fi
    sleep 0.5
    i=$((i + 1))
  done
fi
sleep 0.4

UNPACKED="$ROOT/.update_tmp/unpacked"
rm -rf "$UNPACKED"
mkdir -p "$UNPACKED"
if ! ditto -xk "$ZIP" "$UNPACKED" 2>>"$LOG_FILE"; then
  log "ERROR: failed to unpack update archive"
  if [ -n "$APP_BUNDLE" ] && [ -d "$APP_BUNDLE" ]; then
    open -n "$APP_BUNDLE" 2>/dev/null || true
  fi
  exit 1
fi

SOURCE_ROOT="$UNPACKED"
ENTRIES=$(find "$UNPACKED" -mindepth 1 -maxdepth 1)
ENTRY_COUNT=$(printf '%s\n' "$ENTRIES" | grep -c .)
if [ "$ENTRY_COUNT" -eq 1 ] && [ -d "$ENTRIES" ]; then
  case "$(basename "$ENTRIES")" in
    *.app) ;;
    *) SOURCE_ROOT="$ENTRIES" ;;
  esac
fi

for F in {files_sh}; do
  if [ -f "$SOURCE_ROOT/$F" ]; then
    cp -f "$SOURCE_ROOT/$F" "$ROOT/$F" 2>>"$LOG_FILE" || true
  fi
done
chmod +x "$ROOT/MacOS_Start.command" 2>/dev/null || true

for D in {dirs_sh}; do
  if [ -d "$SOURCE_ROOT/$D" ]; then
    ditto "$SOURCE_ROOT/$D" "$ROOT/$D" 2>>"$LOG_FILE" || true
  fi
done

if [ -d "$SOURCE_ROOT/ZeroScript.app" ] && [ -n "$APP_BUNDLE" ]; then
  APP_PARENT=$(dirname "$APP_BUNDLE")
  if [ -w "$APP_PARENT" ]; then
    rm -rf "${{APP_BUNDLE}}.old"
    if mv "$APP_BUNDLE" "${{APP_BUNDLE}}.old" 2>>"$LOG_FILE"; then
      if ditto "$SOURCE_ROOT/ZeroScript.app" "$APP_BUNDLE" 2>>"$LOG_FILE"; then
        rm -rf "${{APP_BUNDLE}}.old"
        xattr -dr com.apple.quarantine "$APP_BUNDLE" 2>/dev/null || true
        log "ZeroScript.app swap ok=true"
      else
        log "ERROR: ditto ZeroScript.app failed; rolling back"
        rm -rf "$APP_BUNDLE"
        mv "${{APP_BUNDLE}}.old" "$APP_BUNDLE" 2>>"$LOG_FILE" || true
      fi
    else
      log "ERROR: could not move existing ZeroScript.app"
    fi
  else
    log "ERROR: app bundle parent directory not writable: $APP_PARENT"
  fi
fi

log "macOS zip swap complete"
if [ -n "$APP_BUNDLE" ] && [ -d "$APP_BUNDLE" ]; then
  open -n "$APP_BUNDLE" 2>/dev/null || true
fi
sleep 1
rm -rf "$ROOT/.update_tmp" 2>/dev/null || true
"#
    )
}

#[cfg(windows)]
pub fn launch_update_swap(root: &Path, staged: &Path) -> Result<(), String> {
    use std::os::windows::process::CommandExt;
    let tmp_dir = root.join(".update_tmp");
    fs::create_dir_all(&tmp_dir).map_err(|e| e.to_string())?;
    let ps_path = tmp_dir.join("apply_update.ps1");
    let script = build_windows_swap_script(root, staged, std::process::id());
    fs::write(&ps_path, script).map_err(|e| e.to_string())?;
    let mut cmd = std::process::Command::new("powershell");
    cmd.args([
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-WindowStyle",
        "Hidden",
        "-File",
        &ps_path.to_string_lossy(),
    ]);
    cmd.creation_flags(0x08000000);
    cmd.spawn()
        .map_err(|e| format!("Failed to launch updater: {e}"))?;
    Ok(())
}

#[cfg(target_os = "macos")]
pub fn launch_update_swap(root: &Path, staged: &Path) -> Result<(), String> {
    use std::os::unix::fs::PermissionsExt;
    use std::process::Stdio;
    let is_zip = staged
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e.eq_ignore_ascii_case("zip"))
        .unwrap_or(false);
    if !is_zip {
        return Err(
            "Please download the latest macOS release package from GitHub Releases.".to_string(),
        );
    }
    let app_bundle = std::env::current_exe().ok().and_then(|exe| {
        exe.ancestors()
            .find(|p| p.extension().and_then(|e| e.to_str()) == Some("app"))
            .map(PathBuf::from)
    });
    let tmp_dir = root.join(".update_tmp");
    fs::create_dir_all(&tmp_dir).map_err(|e| e.to_string())?;
    let sh_path = tmp_dir.join("apply_update.sh");
    let script = build_macos_swap_script(root, staged, app_bundle.as_deref(), std::process::id());
    fs::write(&sh_path, script).map_err(|e| e.to_string())?;
    if let Ok(meta) = fs::metadata(&sh_path) {
        let mut perms = meta.permissions();
        perms.set_mode(0o755);
        let _ = fs::set_permissions(&sh_path, perms);
    }
    std::process::Command::new("sh")
        .arg(&sh_path)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("Failed to launch macOS updater: {e}"))?;
    Ok(())
}

#[cfg(all(not(windows), not(target_os = "macos")))]
pub fn launch_update_swap(_root: &Path, _staged: &Path) -> Result<(), String> {
    Err("Automatic binary swap is not supported on this OS; please download the latest release from GitHub.".to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn semver_comparison_handles_v_prefix() {
        assert!(is_newer("v2.3.0", "1.9.5"));
        assert!(!is_newer("v2.3.0", "2.3.0"));
        assert!(is_newer("v2.3.1", "2.3.0"));
        assert!(!is_newer("v1.9.5", "2.3.0"));
    }

    #[test]
    fn selects_windows_assets_without_picking_macos() {
        let assets = vec![
            json!({"name": "ZeroScript-macOS-Update.zip", "browser_download_url": "https://example.com/mac.zip"}),
            json!({"name": "ZeroScript-2.3.0.dmg", "browser_download_url": "https://example.com/mac.dmg"}),
            json!({"name": "ZeroScript-Windows-Update.zip", "browser_download_url": "https://example.com/win.zip"}),
            json!({"name": "ZeroScript.exe", "browser_download_url": "https://example.com/ZeroScript.exe"}),
        ];
        let (url, name, auto) = select_asset_for_platform(&assets, None, true, false);
        assert_eq!(url, "https://example.com/win.zip");
        assert_eq!(name, "ZeroScript-Windows-Update.zip");
        assert!(auto);

        // No windows zip -> should pick ZeroScript.exe, never macOS zip/dmg.
        let exe_only = vec![
            json!({"name": "ZeroScript-macOS-Update.zip", "browser_download_url": "https://example.com/mac.zip"}),
            json!({"name": "ZeroScript-2.3.0.dmg", "browser_download_url": "https://example.com/mac.dmg"}),
            json!({"name": "ZeroScript.exe", "browser_download_url": "https://example.com/ZeroScript.exe"}),
        ];
        let (url, name, auto) = select_asset_for_platform(&exe_only, None, true, false);
        assert_eq!(url, "https://example.com/ZeroScript.exe");
        assert_eq!(name, "ZeroScript.exe");
        assert!(auto);

        // Only zipball fallback when no compatible assets exist.
        let mac_only = vec![
            json!({"name": "ZeroScript-macOS-Update.zip", "browser_download_url": "https://example.com/mac.zip"}),
        ];
        let (url, name, auto) = select_asset_for_platform(
            &mac_only,
            Some("https://example.com/zipball"),
            true,
            false,
        );
        assert_eq!(url, "https://example.com/zipball");
        assert_eq!(name, "ZeroScript-Update.zip");
        assert!(auto);
    }

    #[test]
    fn selects_macos_assets_and_marks_dmg_manual() {
        let assets = vec![
            json!({"name": "ZeroScript-Windows-Update.zip", "browser_download_url": "https://example.com/win.zip"}),
            json!({"name": "ZeroScript.exe", "browser_download_url": "https://example.com/ZeroScript.exe"}),
            json!({"name": "ZeroScript-macOS-Update.zip", "browser_download_url": "https://example.com/mac.zip"}),
            json!({"name": "ZeroScript-2.3.0.dmg", "browser_download_url": "https://example.com/mac.dmg"}),
        ];
        let (url, name, auto) = select_asset_for_platform(&assets, None, false, true);
        assert_eq!(url, "https://example.com/mac.zip");
        assert_eq!(name, "ZeroScript-macOS-Update.zip");
        assert!(auto);

        let dmg_only = vec![
            json!({"name": "ZeroScript-Windows-Update.zip", "browser_download_url": "https://example.com/win.zip"}),
            json!({"name": "ZeroScript.exe", "browser_download_url": "https://example.com/ZeroScript.exe"}),
            json!({"name": "ZeroScript-2.3.0.dmg", "browser_download_url": "https://example.com/mac.dmg"}),
        ];
        let (url, name, auto) = select_asset_for_platform(&dmg_only, None, false, true);
        assert_eq!(url, "https://example.com/mac.dmg");
        assert_eq!(name, "ZeroScript-2.3.0.dmg");
        assert!(!auto);
    }

    #[test]
    fn windows_swap_script_includes_pid_wait_retry_and_all_payloads() {
        let script = build_windows_swap_script(
            Path::new(r"C:\Apps\ZeroScript"),
            Path::new(r"C:\Apps\ZeroScript\.update_tmp\update.zip"),
            4242,
        );
        assert!(script.contains("$parentPid = 4242"));
        assert!(script.contains("Copy-WithRetry"));
        assert!(script.contains("Get-Process -Id $parentPid"));
        assert!(script.contains("ZeroScript.exe"));
        for f in WINDOWS_UPDATE_FILES {
            assert!(script.contains(f), "missing file {f}");
        }
        for d in UPDATE_DIRS {
            assert!(script.contains(d), "missing dir {d}");
        }
    }

    #[test]
    fn macos_swap_script_includes_ditto_rollback_and_all_payloads() {
        let script = build_macos_swap_script(
            Path::new("/Users/test/Library/Application Support/ZeroScript"),
            Path::new("/Users/test/Library/Application Support/ZeroScript/.update_tmp/update.zip"),
            Some(Path::new("/Applications/ZeroScript.app")),
            9999,
        );
        assert!(script.contains("PARENT_PID=9999"));
        assert!(script.contains("ditto -xk"));
        assert!(script.contains("ZeroScript.app"));
        assert!(script.contains("rolling back"));
        for f in MACOS_UPDATE_FILES {
            assert!(script.contains(f), "missing file {f}");
        }
        for d in UPDATE_DIRS {
            assert!(script.contains(d), "missing dir {d}");
        }
    }
}
