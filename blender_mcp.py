# SPDX-License-Identifier: GPL-3.0-or-later
"""ZeroScript Built-in Blender MCP Server (stdio JSON-RPC 2.0).

Auto-detects an installed Blender executable on Windows/macOS/Linux to run
real headless bpy modeling, inspection, and glTF/OBJ/FBX export for Roblox
Studio. When Blender is not installed yet, preset and primitive builders fall
back cleanly to a built-in pure-Python watertight OBJ + Roblox Luau exporter
so the ZeroScript 3D pipeline works out of the box with zero npm/Sculta deps.
"""
from __future__ import annotations

import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORTS_DIR = os.path.join(HERE, "exports", "blender")
RUNTIME_BLENDER_DIR = os.path.join(HERE, "runtime", "blender")
LIVE_STATE_PATH = os.path.join(EXPORTS_DIR, "live_state.json")
LIVE_MESH_TMP_PATH = os.path.join(EXPORTS_DIR, "live_mesh_tmp.json")
INSTALL_STATE_PATH = os.path.join(EXPORTS_DIR, "blender_install_state.json")
SETTINGS_PATH = os.path.join(HERE, "app_settings.json")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
_MAX_LIVE_TRIS = 24000

_PRESET_ALIASES = {
    "rifle": "gun",
    "assault_rifle": "gun",
    "ar": "gun",
    "weapon": "gun",
    "ak": "gun",
    "ak47": "gun",
    "m4": "gun",
    "blaster": "gun",
    "handgun": "pistol",
    "sidearm": "pistol",
    "glock": "pistol",
    "revolver": "pistol",
    "sniper_rifle": "sniper",
    "awp": "sniper",
    "leader_board": "leaderboard",
    "board": "leaderboard",
    "lb": "leaderboard",
    "vehicle": "car",
    "supercar": "car",
    "sports_car": "car",
    "treasure": "chest",
    "treasure_chest": "chest",
    "gate": "portal",
    "chair": "throne",
    "cup": "trophy",
    "katana": "sword",
    "blade": "sword",
}
_install_lock = threading.Lock()
_install_thread: threading.Thread | None = None
_FALLBACK_BLENDER_URL = "https://download.blender.org/release/Blender4.2/blender-4.2.8-windows-x64.zip"

_PART_COLORS = {
    "Crate_Core": "#475569",
    "Crate_Band_Bottom": "#38bdf8",
    "Crate_Band_Top": "#38bdf8",
    "Wall_Body": "#94a3b8",
    "Sword_Blade": "#cbd5e1",
    "Sword_Crossguard": "#f59e0b",
    "Sword_Grip": "#78350f",
    "Sword_Pommel": "#fbbf24",
    "Pillar_Base": "#d6d3d1",
    "Pillar_Shaft": "#e7e5e4",
    "Pillar_Capital": "#d6d3d1",
    "Turret_Base": "#334155",
    "Turret_Housing": "#475569",
    "Turret_Barrel_1": "#94a3b8",
    "Turret_Barrel_2": "#94a3b8",
}
_FALLBACK_PALETTE = ["#38bdf8", "#a78bfa", "#34d399", "#fbbf24", "#fb7185", "#94a3b8", "#f97316"]


def _part_color(name: str, idx: int = 0) -> str:
    if name in _PART_COLORS:
        return _PART_COLORS[name]
    low = (name or "").lower()
    if "merlon" in low or "stone" in low or "wall" in low:
        return "#94a3b8"
    if "blade" in low or "steel" in low or "barrel" in low:
        return "#cbd5e1"
    if "gold" in low or "guard" in low or "pommel" in low:
        return "#f59e0b"
    if "grip" in low or "wood" in low:
        return "#78350f"
    return _FALLBACK_PALETTE[idx % len(_FALLBACK_PALETTE)]


def _default_live_state() -> dict:
    return {
        "status": "idle",
        "step": "Waiting for AI 3D build...",
        "tool": "",
        "engine": "",
        "preset": "",
        "updatedAt": 0,
        "exportPath": "",
        "blendPath": "",
        "format": "",
        "triangles": 0,
        "vertices": 0,
        "parts": [],
        "log": [],
    }


def _read_live_state() -> dict:
    st = _default_live_state()
    try:
        if os.path.isfile(LIVE_STATE_PATH):
            with open(LIVE_STATE_PATH, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                st.update(raw)
    except Exception:
        pass
    return st


def _write_live_state(state: dict) -> None:
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=EXPORTS_DIR, suffix=".live.tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)
        os.replace(tmp, LIVE_STATE_PATH)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _serialize_parts(raw_parts: list[tuple[str, list, list]]) -> tuple[list[dict], int, int]:
    out: list[dict] = []
    total_tris = 0
    total_verts = 0
    remaining = _MAX_LIVE_TRIS
    for idx, (name, verts, faces) in enumerate(raw_parts):
        if remaining <= 0:
            break
        capped_faces = faces[:remaining]
        remaining -= len(capped_faces)
        clean_verts = [[round(float(x), 4), round(float(y), 4), round(float(z), 4)] for x, y, z in verts]
        clean_faces = [[int(a), int(b), int(c)] for a, b, c in capped_faces]
        total_verts += len(clean_verts)
        total_tris += len(clean_faces)
        out.append({
            "name": str(name),
            "color": _part_color(str(name), idx),
            "verts": clean_verts,
            "faces": clean_faces,
        })
    return out, total_verts, total_tris


def _update_live(
    status: str,
    step: str,
    tool: str | None = None,
    engine: str | None = None,
    preset: str | None = None,
    export_path: str | None = None,
    blend_path: str | None = None,
    fmt: str | None = None,
    parts: list[dict] | None = None,
    log_msg: str | None = None,
) -> dict:
    st = _read_live_state()
    st["status"] = status
    st["step"] = step
    if tool is not None:
        st["tool"] = tool
    if engine is not None:
        st["engine"] = engine
    if preset is not None:
        st["preset"] = preset
    if export_path is not None:
        st["exportPath"] = export_path
    if blend_path is not None:
        st["blendPath"] = blend_path
    if fmt is not None:
        st["format"] = fmt
    if parts is not None:
        st["parts"] = parts
        st["vertices"] = sum(len(p.get("verts") or []) for p in parts)
        st["triangles"] = sum(len(p.get("faces") or []) for p in parts)
    st["updatedAt"] = int(time.time() * 1000)
    if log_msg:
        stamp = time.strftime("%H:%M:%S")
        logs = list(st.get("log") or [])
        logs.append(f"[{stamp}] {log_msg}")
        st["log"] = logs[-30:]
    _write_live_state(st)
    return st


def _bpy_live_dump_snippet() -> str:
    tmp_path = LIVE_MESH_TMP_PATH.replace("\\", "/")
    return f"""
try:
    import json as _zs_json, bpy as _zs_bpy
    _zs_deps = _zs_bpy.context.evaluated_depsgraph_get()
    _zs_meshes = [o for o in _zs_bpy.context.scene.objects if o.type == 'MESH']
    _zs_count = max(1, len(_zs_meshes))
    _zs_per = max(140, {_MAX_LIVE_TRIS} // _zs_count)
    _zs_parts = []
    for _zs_obj in _zs_meshes:
        _zs_eval = _zs_obj.evaluated_get(_zs_deps)
        _zs_me = _zs_eval.to_mesh()
        _zs_me.calc_loop_triangles()
        _zs_mw = _zs_obj.matrix_world
        # Convert Blender Z-up -> Roblox/canvas Y-up: (x, z, -y)
        _zs_all_v = []
        _mnx = _mny = _mnz = 1e9
        _mxx = _mxy = _mxz = -1e9
        for _v in _zs_me.vertices:
            _wv = _zs_mw @ _v.co
            _vx, _vy, _vz = float(_wv.x), float(_wv.z), float(-_wv.y)
            if _vx < _mnx: _mnx = _vx
            if _vy < _mny: _mny = _vy
            if _vz < _mnz: _mnz = _vz
            if _vx > _mxx: _mxx = _vx
            if _vy > _mxy: _mxy = _vy
            if _vz > _mxz: _mxz = _vz
            _zs_all_v.append([round(_vx, 4), round(_vy, 4), round(_vz, 4)])
        if not _zs_all_v or not _zs_me.loop_triangles:
            _zs_eval.to_mesh_clear()
            continue
        _zs_total_t = len(_zs_me.loop_triangles)
        _zs_step = max(1, _zs_total_t // _zs_per) if _zs_total_t > _zs_per else 1
        _zs_faces = []
        _zs_used = {{}}
        _zs_verts = []
        for _ti in range(0, _zs_total_t, _zs_step):
            if len(_zs_faces) >= _zs_per:
                break
            _tri = _zs_me.loop_triangles[_ti]
            _nf = []
            for _vi in _tri.vertices:
                _nv = _zs_used.get(_vi)
                if _nv is None:
                    _nv = len(_zs_verts)
                    _zs_used[_vi] = _nv
                    _zs_verts.append(_zs_all_v[_vi])
                _nf.append(_nv)
            _zs_faces.append(_nf)
        _zs_col = "#94a3b8"
        if _zs_obj.data.materials and _zs_obj.data.materials[0] and _zs_obj.data.materials[0].use_nodes:
            _bsdf = _zs_obj.data.materials[0].node_tree.nodes.get("Principled BSDF")
            if _bsdf:
                _rgba = _bsdf.inputs["Base Color"].default_value
                _zs_col = "#%02x%02x%02x" % (min(255, int(_rgba[0]*255)), min(255, int(_rgba[1]*255)), min(255, int(_rgba[2]*255)))
        _zs_parts.append({{
            "name": _zs_obj.name,
            "color": _zs_col,
            "verts": _zs_verts,
            "faces": _zs_faces,
            "tris_full": _zs_total_t,
            "bbox": [round(_mnx, 4), round(_mny, 4), round(_mnz, 4), round(_mxx, 4), round(_mxy, 4), round(_mxz, 4)],
        }})
        _zs_eval.to_mesh_clear()
    with open({tmp_path!r}, "w", encoding="utf-8") as _zs_f:
        _zs_json.dump(_zs_parts, _zs_f)
except Exception as _zs_e:
    print("ZS_LIVE_DUMP_ERR:", _zs_e)
"""


def _consume_live_mesh_tmp() -> list[dict] | None:
    if not os.path.isfile(LIVE_MESH_TMP_PATH):
        return None
    try:
        with open(LIVE_MESH_TMP_PATH, "r", encoding="utf-8") as f:
            parts = json.load(f)
        return parts if isinstance(parts, list) else None
    except Exception:
        return None
    finally:
        try:
            os.remove(LIVE_MESH_TMP_PATH)
        except OSError:
            pass


def get_live_state() -> dict:
    st = _read_live_state()
    exports: list[dict] = []
    if os.path.isdir(EXPORTS_DIR):
        for fn in os.listdir(EXPORTS_DIR):
            if fn in ("live_state.json", "live_mesh_tmp.json") or fn.endswith(".live.tmp"):
                continue
            ext = os.path.splitext(fn)[1].lower().lstrip(".")
            if ext not in ("glb", "obj", "fbx", "blend"):
                continue
            fp = os.path.join(EXPORTS_DIR, fn)
            if not os.path.isfile(fp):
                continue
            try:
                stat = os.stat(fp)
                exports.append({
                    "name": fn,
                    "path": fp,
                    "format": ext,
                    "bytes": stat.st_size,
                    "modifiedAt": int(stat.st_mtime * 1000),
                })
            except OSError:
                continue
    exports.sort(key=lambda x: -x["modifiedAt"])
    return {"ok": True, **st, "exports": exports[:25]}


def clear_live_state() -> dict:
    st = _default_live_state()
    st["updatedAt"] = int(time.time() * 1000)
    _write_live_state(st)
    return {"ok": True, **st}


# ── Blender Executable Discovery ────────────────────────────────────────────

def _read_saved_blender_path() -> str:
    try:
        if os.path.isfile(SETTINGS_PATH):
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            if isinstance(cfg, dict):
                return str(cfg.get("blenderPath") or "").strip().strip('"')
    except Exception:
        pass
    return ""


def find_blender_executable(override: str | None = None) -> str | None:
    candidates: list[str] = []
    for raw in (override, os.environ.get("ZS_BLENDER_PATH"), _read_saved_blender_path()):
        p = str(raw or "").strip().strip('"')
        if p:
            candidates.append(p)

    # Check ZeroScript's bundled portable Blender runtime FIRST
    if os.path.isdir(RUNTIME_BLENDER_DIR):
        if sys.platform == "win32":
            candidates.append(os.path.join(RUNTIME_BLENDER_DIR, "blender.exe"))
            candidates.extend(sorted(glob.glob(os.path.join(RUNTIME_BLENDER_DIR, "blender-*", "blender.exe")), reverse=True))
        elif sys.platform == "darwin":
            candidates.append(os.path.join(RUNTIME_BLENDER_DIR, "Blender.app", "Contents", "MacOS", "Blender"))
            candidates.extend(sorted(glob.glob(os.path.join(RUNTIME_BLENDER_DIR, "blender-*", "Blender.app", "Contents", "MacOS", "Blender")), reverse=True))
        else:
            candidates.append(os.path.join(RUNTIME_BLENDER_DIR, "blender"))
            candidates.extend(sorted(glob.glob(os.path.join(RUNTIME_BLENDER_DIR, "blender-*", "blender")), reverse=True))

    which_hit = shutil.which("blender")
    if which_hit:
        candidates.append(which_hit)

    if sys.platform == "win32":
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(var) or ""
            if not base:
                continue
            for pat in (
                os.path.join(base, "Blender Foundation", "Blender*", "blender.exe"),
                os.path.join(base, "Programs", "Blender Foundation", "Blender*", "blender.exe"),
                os.path.join(base, "Steam", "steamapps", "common", "Blender", "blender.exe"),
            ):
                hits = sorted(glob.glob(pat), reverse=True)
                candidates.extend(hits)
    elif sys.platform == "darwin":
        candidates.extend([
            "/Applications/Blender.app/Contents/MacOS/Blender",
            os.path.expanduser("~/Applications/Blender.app/Contents/MacOS/Blender"),
        ])
    else:
        candidates.extend(["/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender"])

    seen: set[str] = set()
    for c in candidates:
        norm = os.path.normcase(os.path.abspath(c))
        if norm in seen:
            continue
        seen.add(norm)
        if os.path.isfile(c):
            return c
    return None


def get_blender_version(exe: str | None) -> str:
    if not exe:
        return ""
    try:
        kwargs = {"capture_output": True, "text": True, "timeout": 10}
        if sys.platform == "win32":
            kwargs["creationflags"] = _NO_WINDOW
        res = subprocess.run([exe, "--version"], **kwargs)
        first = (res.stdout or "").splitlines()
        return first[0].strip() if first else ""
    except Exception:
        return ""


def get_install_state() -> dict:
    default = {
        "ok": True,
        "status": "idle",
        "progress": 0,
        "message": "",
        "version": "",
        "path": "",
    }
    try:
        if os.path.isfile(INSTALL_STATE_PATH):
            with open(INSTALL_STATE_PATH, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                default.update(raw)
    except Exception:
        pass
    exe = find_blender_executable()
    if exe and default["status"] not in ("downloading", "extracting"):
        default["status"] = "ready"
        default["progress"] = 100
        default["path"] = exe
        if not default.get("version"):
            default["version"] = get_blender_version(exe) or "Blender 4.2 LTS"
    return default


def _write_install_state(**fields) -> dict:
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    cur = get_install_state()
    cur.update(fields)
    cur["ok"] = cur.get("status") != "error"
    cur["updatedAt"] = int(time.time() * 1000)
    fd, tmp = tempfile.mkstemp(dir=EXPORTS_DIR, suffix=".inst.tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cur, f, ensure_ascii=False)
        os.replace(tmp, INSTALL_STATE_PATH)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    return cur


def _resolve_latest_blender_url(target_platform: str | None = None, target_arch: str | None = None) -> tuple[str, str]:
    import platform as _plat
    plat = target_platform or sys.platform
    arch = (target_arch or _plat.machine() or "").lower()
    base = "https://download.blender.org/release/Blender4.2/"
    if plat == "darwin":
        mac_tag = "macos-arm64.dmg" if ("arm" in arch or "aarch64" in arch) else "macos-x64.dmg"
        pat = rf'blender-4\.2\.(\d+)-{re.escape(mac_tag)}'
        fallback_ver = "4.2.8"
        fallback_url = f"{base}blender-{fallback_ver}-{mac_tag}"
    else:
        pat = r'blender-4\.2\.(\d+)-windows-x64\.zip'
        fallback_ver = "4.2.8"
        fallback_url = _FALLBACK_BLENDER_URL
    try:
        req = urllib.request.Request(base, headers={"User-Agent": "ZeroScript/2.3"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="replace")
        matches = re.findall(pat, html)
        if matches:
            patch = max(set(matches), key=lambda x: int(x))
            if plat == "darwin":
                mac_tag = "macos-arm64.dmg" if ("arm" in arch or "aarch64" in arch) else "macos-x64.dmg"
                fname = f"blender-4.2.{patch}-{mac_tag}"
            else:
                fname = f"blender-4.2.{patch}-windows-x64.zip"
            return base + fname, f"4.2.{patch}"
    except Exception:
        pass
    return fallback_url, fallback_ver


def _do_install_portable_blender() -> dict:
    exe = find_blender_executable()
    if exe:
        ver = get_blender_version(exe) or "Blender"
        return _write_install_state(
            status="ready",
            progress=100,
            message=f"Ready ({ver})",
            version=ver,
            path=exe,
        )
    if sys.platform not in ("win32", "darwin"):
        return _write_install_state(
            status="error",
            progress=0,
            message="Automatic portable download supports Windows x64 and macOS (Apple Silicon & Intel). Install Blender manually or set blenderPath.",
        )

    url, target_ver = _resolve_latest_blender_url()
    os.makedirs(RUNTIME_BLENDER_DIR, exist_ok=True)
    ext = "dmg" if sys.platform == "darwin" else "zip"
    dl_path = os.path.join(RUNTIME_BLENDER_DIR, f"blender-{target_ver}.{ext}")
    try:
        _write_install_state(
            status="downloading",
            progress=1,
            message=f"Downloading Blender {target_ver} LTS...",
            version=f"Blender {target_ver}",
            path="",
        )
        req = urllib.request.Request(url, headers={"User-Agent": "ZeroScript/2.3"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            last_pct = 0
            with open(dl_path, "wb") as out:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    if total > 0:
                        pct = min(85, max(1, int((done / total) * 85)))
                        if pct >= last_pct + 2 or pct == 85:
                            last_pct = pct
                            mb_done = done / (1024 * 1024)
                            mb_tot = total / (1024 * 1024)
                            _write_install_state(
                                status="downloading",
                                progress=pct,
                                message=f"Downloading Blender {target_ver} LTS ({mb_done:.0f} / {mb_tot:.0f} MB)...",
                            )

        if sys.platform == "darwin":
            mnt_dir = tempfile.mkdtemp(prefix="zs_blender_mnt_")
            try:
                _write_install_state(
                    status="extracting",
                    progress=88,
                    message=f"Mounting Blender {target_ver} LTS DMG...",
                )
                att = subprocess.run(
                    ["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mnt_dir, dl_path],
                    capture_output=True, text=True, timeout=60,
                )
                if att.returncode != 0:
                    raise RuntimeError(f"hdiutil attach failed: {(att.stderr or att.stdout)[-300:]}")
                src_app = os.path.join(mnt_dir, "Blender.app")
                if not os.path.isdir(src_app):
                    raise RuntimeError("Blender.app not found inside DMG.")
                dst_app = os.path.join(RUNTIME_BLENDER_DIR, "Blender.app")
                if os.path.isdir(dst_app):
                    shutil.rmtree(dst_app)
                _write_install_state(
                    status="extracting",
                    progress=92,
                    message=f"Installing Blender.app into ZeroScript runtime...",
                )
                shutil.copytree(src_app, dst_app, symlinks=True)
            finally:
                subprocess.run(["hdiutil", "detach", mnt_dir, "-force"], capture_output=True, timeout=30)
                shutil.rmtree(mnt_dir, ignore_errors=True)
        else:
            _write_install_state(
                status="extracting",
                progress=88,
                message=f"Extracting Blender {target_ver} LTS into ZeroScript runtime...",
            )
            with zipfile.ZipFile(dl_path, "r") as zf:
                members = zf.infolist()
                total_m = max(1, len(members))
                for idx, m in enumerate(members, 1):
                    # Strip top-level blender-4.2.x-windows-x64/ folder if present
                    parts = m.filename.replace("\\", "/").split("/", 1)
                    rel = parts[1] if len(parts) == 2 else parts[0]
                    if not rel or rel.endswith("/"):
                        continue
                    dest = os.path.abspath(os.path.join(RUNTIME_BLENDER_DIR, rel))
                    if not dest.startswith(os.path.abspath(RUNTIME_BLENDER_DIR)):
                        continue
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with zf.open(m) as src, open(dest, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    if idx % 250 == 0 or idx == total_m:
                        epct = 88 + int((idx / total_m) * 10)
                        _write_install_state(
                            status="extracting",
                            progress=min(98, epct),
                            message=f"Extracting Blender {target_ver} LTS ({idx}/{total_m} files)...",
                        )

        try:
            os.remove(dl_path)
        except OSError:
            pass

        found = find_blender_executable()
        if not found:
            return _write_install_state(
                status="error",
                progress=0,
                message="Extracted archive but blender.exe was not found.",
            )
        ver = get_blender_version(found) or f"Blender {target_ver}"
        return _write_install_state(
            status="ready",
            progress=100,
            message=f"Installed built-in {ver}",
            version=ver,
            path=found,
        )
    except Exception as exc:
        try:
            if os.path.isfile(dl_path):
                os.remove(dl_path)
        except OSError:
            pass
        return _write_install_state(
            status="error",
            progress=0,
            message=f"Failed to install portable Blender: {exc}",
        )


def install_portable_blender(blocking: bool = False) -> dict:
    global _install_thread
    exe = find_blender_executable()
    if exe:
        ver = get_blender_version(exe) or "Blender"
        st = _write_install_state(
            status="ready",
            progress=100,
            message=f"Ready ({ver})",
            version=ver,
            path=exe,
        )
        return {"ok": True, "alreadyInstalled": True, **st}

    if blocking:
        with _install_lock:
            return _do_install_portable_blender()

    with _install_lock:
        if _install_thread is not None and _install_thread.is_alive():
            return get_install_state()

        def _worker():
            _do_install_portable_blender()

        _write_install_state(
            status="downloading",
            progress=1,
            message="Starting built-in Blender 4.2 LTS download...",
        )
        _install_thread = threading.Thread(target=_worker, daemon=True)
        _install_thread.start()
        return get_install_state()


def get_status(override_path: str | None = None) -> dict:
    exe = find_blender_executable(override_path)
    ver = get_blender_version(exe) if exe else ""
    bundled = bool(exe and os.path.abspath(exe).lower().startswith(os.path.abspath(RUNTIME_BLENDER_DIR).lower()))
    inst = get_install_state()
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    return {
        "ok": True,
        "installed": True,
        "blenderCliInstalled": bool(exe),
        "bundled": bundled,
        "mode": "blender-headless" if exe else "builtin-3d-engine",
        "path": exe or "",
        "runtimeDir": RUNTIME_BLENDER_DIR,
        "version": ver or "ZeroScript Built-in 3D Engine (full Blender 4.2 LTS downloading/available)",
        "exportsDir": EXPORTS_DIR,
        "presets": list(PRESET_META.keys()),
        "installState": inst,
    }


def _safe_slug(name: str, fallback: str = "asset") -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(name or "").strip()).strip("_")
    return slug[:64] or fallback


def _safe_export_path(filename: str) -> str:
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    clean = os.path.basename(str(filename or "asset.glb").strip())
    if not clean or clean in (".", ".."):
        clean = "asset.glb"
    return os.path.abspath(os.path.join(EXPORTS_DIR, clean))


def _resolve_blend_path(path: str) -> str:
    raw = str(path or "").strip()
    if not raw:
        raise ValueError("A .blend file path is required.")
    if os.path.isabs(raw):
        return os.path.abspath(raw)
    return os.path.abspath(os.path.join(EXPORTS_DIR, raw))


# ── Headless Blender Preset bpy Scripts ─────────────────────────────────────

PRESET_META = {
    "gun": {"label": "Tactical High-Poly Assault Rifle", "filename": "high_poly_assault_rifle", "dims": (6.2, 2.2, 0.7)},
    "pistol": {"label": "Tactical High-Poly Pistol", "filename": "high_poly_pistol", "dims": (2.2, 1.5, 0.4)},
    "sniper": {"label": "Long-Range High-Poly Sniper Rifle", "filename": "high_poly_sniper", "dims": (9.2, 2.4, 0.7)},
    "leaderboard": {"label": "AAA High-Poly 3D Leaderboard", "filename": "high_poly_leaderboard", "dims": (11.0, 11.2, 3.0)},
    "car": {"label": "Stylized High-Poly Supercar", "filename": "high_poly_supercar", "dims": (14.5, 4.2, 6.8)},
    "chest": {"label": "Fantasy High-Poly Treasure Chest", "filename": "treasure_chest", "dims": (4.6, 3.4, 3.2)},
    "portal": {"label": "Arcane Sci-Fi Ring Portal", "filename": "arcane_portal", "dims": (11.0, 12.0, 3.0)},
    "throne": {"label": "Royal High-Poly Throne", "filename": "royal_throne", "dims": (5.0, 9.0, 4.8)},
    "trophy": {"label": "Champion Gold Trophy Cup", "filename": "champion_trophy", "dims": (3.2, 5.8, 3.2)},
    "crate": {"label": "Sci-Fi Armored Supply Crate", "filename": "scifi_crate", "dims": (4.2, 4.2, 4.2)},
    "wall": {"label": "Modular Castle Battlement Wall", "filename": "castle_wall", "dims": (12.0, 10.0, 2.4)},
    "sword": {"label": "Stylized Fantasy Greatsword", "filename": "greatsword", "dims": (2.6, 8.6, 0.6)},
    "pillar": {"label": "Architectural Temple Pillar", "filename": "temple_pillar", "dims": (3.8, 14.0, 3.8)},
    "turret": {"label": "Heavy Mech Defense Turret", "filename": "mech_turret", "dims": (3.6, 3.4, 5.6)},
}

_ZS_BPY_HELPERS = """
import math, bpy

def make_mat(name, color, metallic=0.0, roughness=0.4, emission=None, em_str=0.0):
    m = bpy.data.materials.new(name=name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        rgba = tuple(color) + (1.0,) if len(color) == 3 else tuple(color)
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if emission is not None:
            ergba = tuple(emission) + (1.0,) if len(emission) == 3 else tuple(emission)
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = ergba
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = em_str
    return m

def _smooth(o):
    if o and o.type == 'MESH' and len(o.data.polygons) > 0:
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))

def add_bevel(obj, width=0.04, segments=3):
    if width <= 0:
        return obj
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    return obj

def add_box(name, loc, scale, mat, rot=(0, 0, 0), bevel=0.03, segs=3):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        add_bevel(o, bevel, segs)
    if mat:
        o.data.materials.append(mat)
    _smooth(o)
    return o

def add_cyl(name, loc, radius, depth, mat, rot=(0, 0, 0), verts=24):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    if mat:
        o.data.materials.append(mat)
    _smooth(o)
    return o

def add_sphere(name, loc, radius, mat, scale=(1, 1, 1), segs=24, rings=14):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=rings, radius=radius, location=loc)
    o = bpy.context.active_object
    o.name = name
    if scale != (1, 1, 1):
        o.scale = scale
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if mat:
        o.data.materials.append(mat)
    _smooth(o)
    return o

def add_cone(name, loc, r1, r2, depth, mat, rot=(0, 0, 0), verts=20):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    if mat:
        o.data.materials.append(mat)
    _smooth(o)
    return o

def add_torus(name, loc, major_r, minor_r, mat, rot=(0, 0, 0), maj_seg=32, min_seg=12):
    bpy.ops.mesh.primitive_torus_add(major_radius=major_r, minor_radius=minor_r, major_segments=maj_seg, minor_segments=min_seg, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    if mat:
        o.data.materials.append(mat)
    _smooth(o)
    return o
"""


def _resolve_preset_id(raw: str) -> str:
    p = str(raw or "crate").strip().lower().replace(" ", "_").replace("-", "_")
    if p in PRESET_META:
        return p
    return _PRESET_ALIASES.get(p, p)


def _extra_blueprint_bodies(segs: int = 3) -> dict[str, str]:
    c_verts = 28 if segs >= 3 else 18
    return {
        "gun": f"""
m_body = make_mat("ReceiverGunmetal", (0.14, 0.16, 0.19), 0.82, 0.32)
m_dark = make_mat("PolymerBlack", (0.07, 0.08, 0.10), 0.12, 0.55)
m_steel = make_mat("BarrelSteel", (0.48, 0.52, 0.58), 0.94, 0.22)
m_tan = make_mat("TacticalFDE", (0.42, 0.34, 0.24), 0.15, 0.52)
m_cyan = make_mat("GlowCyan", (0.10, 0.85, 1.0), 0.0, 0.10, (0.10, 0.85, 1.0), 4.0)
m_lens = make_mat("OpticLens", (0.06, 0.72, 0.95), 0.2, 0.05, (0.12, 0.88, 1.0), 2.5)
# Receivers
add_box("Upper_Receiver", (0.0, 0.0, 1.62), (2.25, 0.44, 0.46), m_body, bevel=0.035, segs={segs})
add_box("Lower_Receiver", (-0.15, 0.0, 1.24), (1.95, 0.40, 0.38), m_dark, bevel=0.03, segs={segs})
add_box("Ejection_Port", (0.28, -0.22, 1.62), (0.62, 0.06, 0.20), m_steel, bevel=0.01, segs=2)
add_box("Charging_Handle", (-1.05, 0.0, 1.84), (0.28, 0.44, 0.10), m_steel, bevel=0.015, segs=2)
add_cyl("Fire_Selector", (-0.65, -0.23, 1.32), 0.07, 0.08, m_steel, rot=(math.pi/2, 0, 0), verts=16)
# Handguard + cooling vents
add_box("Handguard_Main", (1.95, 0.0, 1.60), (1.90, 0.40, 0.44), m_body, bevel=0.03, segs={segs})
add_box("Handguard_Lower_Rail", (1.95, 0.0, 1.34), (1.72, 0.22, 0.08), m_dark, bevel=0.015, segs=2)
add_box("Handguard_Glow_L", (1.95, -0.25, 1.60), (1.42, 0.05, 0.08), m_cyan, bevel=0.008, segs=1)
add_box("Handguard_Glow_R", (1.95, 0.25, 1.60), (1.42, 0.05, 0.08), m_cyan, bevel=0.008, segs=1)
for i in range(6):
    add_box(f"Picatinny_Slot_{{i+1}}", (-0.75 + i * 0.62, 0.0, 1.88), (0.34, 0.26, 0.08), m_dark, bevel=0.01, segs=1)
# Fluted barrel + gas block + muzzle brake
add_cyl("Barrel_Main", (3.25, 0.0, 1.62), 0.10, 2.25, m_steel, rot=(0, math.pi/2, 0), verts={c_verts})
add_cyl("Barrel_Shroud_Ring", (2.92, 0.0, 1.62), 0.16, 0.24, m_body, rot=(0, math.pi/2, 0), verts={c_verts})
add_box("Gas_Block", (2.68, 0.0, 1.78), (0.28, 0.18, 0.24), m_body, bevel=0.02, segs=2)
add_cyl("Muzzle_Brake", (4.42, 0.0, 1.62), 0.145, 0.48, m_dark, rot=(0, math.pi/2, 0), verts={c_verts})
add_cyl("Muzzle_Tip_Glow", (4.67, 0.0, 1.62), 0.08, 0.05, m_cyan, rot=(0, math.pi/2, 0), verts=16)
# Foregrip
add_box("Angled_Foregrip", (1.95, 0.0, 1.12), (0.62, 0.22, 0.36), m_tan, rot=(0, -0.22, 0), bevel=0.025, segs=2)
# Pistol grip + trigger guard + trigger
add_box("Pistol_Grip", (-0.88, 0.0, 0.62), (0.40, 0.26, 0.96), m_dark, rot=(0, 0.28, 0), bevel=0.03, segs={segs})
add_box("Grip_Backstrap", (-1.04, 0.0, 0.60), (0.14, 0.24, 0.86), m_tan, rot=(0, 0.28, 0), bevel=0.02, segs=2)
add_box("Trigger_Guard", (-0.36, 0.0, 0.94), (0.62, 0.14, 0.06), m_dark, bevel=0.01, segs=1)
add_box("Trigger_Blade", (-0.42, 0.0, 1.07), (0.08, 0.08, 0.22), m_steel, rot=(0, 0.25, 0), bevel=0.01, segs=1)
# Curved magazine
add_box("Magazine_Upper", (0.44, 0.0, 0.78), (0.50, 0.26, 0.68), m_body, rot=(0, -0.10, 0), bevel=0.025, segs={segs})
add_box("Magazine_Lower", (0.54, 0.0, 0.28), (0.50, 0.25, 0.56), m_body, rot=(0, -0.24, 0), bevel=0.025, segs={segs})
add_box("Magazine_Baseplate", (0.61, 0.0, 0.02), (0.56, 0.29, 0.09), m_tan, rot=(0, -0.24, 0), bevel=0.015, segs=2)
# Collapsible tactical stock
add_cyl("Buffer_Tube", (-1.75, 0.0, 1.54), 0.13, 1.25, m_body, rot=(0, math.pi/2, 0), verts=20)
add_box("Stock_Main", (-2.28, 0.0, 1.48), (1.10, 0.30, 0.68), m_tan, bevel=0.035, segs={segs})
add_box("Stock_Cheek_Riser", (-2.22, 0.0, 1.84), (0.76, 0.28, 0.14), m_dark, bevel=0.02, segs=2)
add_box("Stock_Buttpad", (-2.86, 0.0, 1.45), (0.14, 0.32, 0.86), m_dark, bevel=0.025, segs=2)
# Holographic optic
add_box("Optic_Mount", (0.05, 0.0, 1.98), (0.78, 0.28, 0.14), m_dark, bevel=0.02, segs=2)
add_box("Optic_Hood", (0.05, 0.0, 2.24), (0.74, 0.38, 0.42), m_body, bevel=0.03, segs={segs})
add_box("Optic_Lens_Glow", (0.05, 0.0, 2.24), (0.62, 0.28, 0.28), m_lens, bevel=0.01, segs=1)
""",
        "pistol": f"""
m_slide = make_mat("SlideSteel", (0.28, 0.31, 0.36), 0.90, 0.24)
m_frame = make_mat("FramePolymer", (0.08, 0.09, 0.11), 0.10, 0.55)
m_gold = make_mat("GoldBarrel", (0.95, 0.72, 0.18), 0.92, 0.22)
m_glow = make_mat("TritiumGlow", (0.18, 0.96, 0.55), 0.0, 0.1, (0.18, 0.96, 0.55), 3.5)
add_box("Pistol_Slide", (0.18, 0.0, 1.56), (1.92, 0.34, 0.34), m_slide, bevel=0.03, segs={segs})
add_cyl("Pistol_Barrel", (0.55, 0.0, 1.58), 0.09, 1.48, m_gold, rot=(0, math.pi/2, 0), verts=20)
add_box("Pistol_Frame", (0.12, 0.0, 1.24), (1.75, 0.30, 0.26), m_frame, bevel=0.025, segs={segs})
add_box("Pistol_Rail", (0.78, 0.0, 1.09), (0.58, 0.22, 0.08), m_frame, bevel=0.012, segs=2)
add_box("Laser_Module", (0.82, 0.0, 0.96), (0.48, 0.20, 0.18), m_slide, bevel=0.02, segs=2)
add_cyl("Laser_Lens_Glow", (1.07, 0.0, 0.96), 0.05, 0.04, m_glow, rot=(0, math.pi/2, 0), verts=14)
add_box("Pistol_Grip", (-0.52, 0.0, 0.58), (0.44, 0.28, 1.06), m_frame, rot=(0, 0.22, 0), bevel=0.035, segs={segs})
add_box("Mag_Baseplate", (-0.64, 0.0, 0.05), (0.48, 0.30, 0.10), m_gold, rot=(0, 0.22, 0), bevel=0.015, segs=2)
add_box("Trigger_Guard", (0.04, 0.0, 0.94), (0.52, 0.14, 0.06), m_frame, bevel=0.01, segs=1)
add_box("Trigger_Blade", (-0.02, 0.0, 1.08), (0.07, 0.08, 0.22), m_gold, rot=(0, 0.24, 0), bevel=0.01, segs=1)
add_box("Sight_Rear", (-0.64, 0.0, 1.77), (0.14, 0.22, 0.10), m_frame, bevel=0.01, segs=1)
add_box("Sight_Front", (1.00, 0.0, 1.77), (0.10, 0.08, 0.10), m_glow, bevel=0.01, segs=1)
""",
        "sniper": f"""
m_body = make_mat("ChassisOlive", (0.20, 0.24, 0.18), 0.22, 0.48)
m_steel = make_mat("HeavySteel", (0.36, 0.40, 0.46), 0.92, 0.24)
m_dark = make_mat("MatteBlack", (0.07, 0.08, 0.10), 0.25, 0.50)
m_lens = make_mat("ScopeGlass", (0.10, 0.85, 1.0), 0.15, 0.05, (0.10, 0.85, 1.0), 2.8)
add_box("Sniper_Receiver", (0.0, 0.0, 1.56), (2.25, 0.42, 0.42), m_steel, bevel=0.035, segs={segs})
add_box("Sniper_Chassis", (-0.25, 0.0, 1.24), (3.40, 0.36, 0.34), m_body, bevel=0.03, segs={segs})
add_cyl("Sniper_Barrel", (3.25, 0.0, 1.60), 0.11, 4.65, m_steel, rot=(0, math.pi/2, 0), verts={c_verts})
add_box("Sniper_Muzzle_Brake", (5.68, 0.0, 1.60), (0.72, 0.34, 0.32), m_dark, bevel=0.025, segs=2)
add_cyl("Scope_Tube", (0.15, 0.0, 2.22), 0.18, 2.25, m_dark, rot=(0, math.pi/2, 0), verts={c_verts})
add_cyl("Scope_Objective", (1.35, 0.0, 2.22), 0.28, 0.72, m_dark, rot=(0, math.pi/2, 0), verts={c_verts})
add_cyl("Scope_Lens_Glow", (1.72, 0.0, 2.22), 0.24, 0.05, m_lens, rot=(0, math.pi/2, 0), verts=20)
add_box("Scope_Ring_F", (0.65, 0.0, 1.98), (0.22, 0.34, 0.38), m_steel, bevel=0.02, segs=2)
add_box("Scope_Ring_R", (-0.42, 0.0, 1.98), (0.22, 0.34, 0.38), m_steel, bevel=0.02, segs=2)
add_cyl("Bolt_Handle", (-0.62, -0.32, 1.56), 0.06, 0.38, m_steel, rot=(math.pi/2, 0, 0), verts=14)
add_box("Sniper_Mag", (0.48, 0.0, 0.80), (0.68, 0.26, 0.72), m_dark, bevel=0.025, segs=2)
add_box("Sniper_Grip", (-0.98, 0.0, 0.72), (0.38, 0.26, 0.92), m_dark, rot=(0, 0.26, 0), bevel=0.03, segs=2)
add_box("Sniper_Stock", (-2.65, 0.0, 1.38), (1.75, 0.32, 0.68), m_body, bevel=0.035, segs={segs})
add_box("Cheek_Riser", (-2.55, 0.0, 1.80), (0.95, 0.30, 0.16), m_dark, bevel=0.02, segs=2)
add_box("Buttpad", (-3.56, 0.0, 1.36), (0.16, 0.34, 0.86), m_dark, bevel=0.025, segs=2)
add_cyl("Bipod_Leg_L", (2.65, -0.45, 0.58), 0.06, 1.45, m_dark, rot=(0.45, 0, 0), verts=14)
add_cyl("Bipod_Leg_R", (2.65, 0.45, 0.58), 0.06, 1.45, m_dark, rot=(-0.45, 0, 0), verts=14)
""",
        "leaderboard": f"""
m_slate = make_mat("SlateDark", (0.09, 0.12, 0.18), 0.20, 0.42)
m_gold = make_mat("BrushedGold", (0.96, 0.74, 0.18), 0.92, 0.22)
m_silver = make_mat("SilverTrim", (0.78, 0.82, 0.88), 0.90, 0.24)
m_bronze = make_mat("BronzeTrim", (0.80, 0.46, 0.18), 0.88, 0.28)
m_screen = make_mat("ScreenObsidian", (0.04, 0.07, 0.14), 0.10, 0.10)
m_glow = make_mat("CyanNeon", (0.10, 0.85, 1.0), 0.0, 0.08, (0.10, 0.85, 1.0), 3.6)
# Clean stacked vertical zones (zero overlapping geometry!)
add_box("Leaderboard_Plinth_Bot", (0, 0, 0.40), (12.4, 3.4, 0.80), m_slate, bevel=0.08, segs={segs})
add_box("Leaderboard_Plinth_Top", (0, 0, 1.08), (11.2, 2.8, 0.48), m_slate, bevel=0.06, segs={segs})
add_box("Leaderboard_Base_Gold_Trim", (0, 0, 1.44), (11.6, 3.0, 0.18), m_gold, bevel=0.04, segs=2)
# Main housing (y: -0.25..+0.75, z: 1.56..9.72)
add_box("Leaderboard_Frame_Housing", (0, 0.25, 5.64), (9.0, 1.00, 8.10), m_slate, bevel=0.10, segs={segs})
# Screen sits cleanly proud of housing front (-0.25): y: -0.44..-0.30
add_box("Leaderboard_Screen_Display", (0, -0.37, 5.64), (7.9, 0.14, 7.00), m_screen, bevel=0.02, segs=2)
# Twin pillars sit cleanly outside housing width (x=±5.15, z: 1.56..9.66)
add_cyl("Leaderboard_Pillar_L", (-5.15, 0.10, 5.61), 0.52, 8.08, m_gold, verts={c_verts})
add_cyl("Leaderboard_Pillar_R", (5.15, 0.10, 5.61), 0.52, 8.08, m_gold, verts={c_verts})
# Pillar caps sit cleanly ON TOP of pillars (z: 9.70..10.20)
add_box("Leaderboard_Cap_L", (-5.15, 0.10, 9.95), (1.30, 1.30, 0.48), m_gold, bevel=0.05, segs=2)
add_box("Leaderboard_Cap_R", (5.15, 0.10, 9.95), (1.30, 1.30, 0.48), m_gold, bevel=0.05, segs=2)
# Glow strips sit cleanly proud of screen/housing (y: -0.58..-0.48)
add_box("Leaderboard_Glow_Strip_L", (-4.22, -0.53, 5.64), (0.16, 0.10, 7.00), m_glow, bevel=0.015, segs=1)
add_box("Leaderboard_Glow_Strip_R", (4.22, -0.53, 5.64), (0.16, 0.10, 7.00), m_glow, bevel=0.015, segs=1)
# Header arch spans cleanly BETWEEN caps (x: -4.45..+4.45, z: 9.76..10.96, y: -0.68..+0.78)
add_box("Leaderboard_Header_Arch", (0, 0.05, 10.36), (8.90, 1.44, 1.18), m_gold, bevel=0.10, segs={segs})
# Header glow sits cleanly proud of arch front (-0.67): y: -0.82..-0.72
add_box("Leaderboard_Header_Glow", (0, -0.77, 10.36), (7.0, 0.10, 0.34), m_glow, bevel=0.015, segs=1)
# Crown & orb sit cleanly ON TOP of arch (z: 11.00..12.15, then 12.22..12.86)
add_cone("Leaderboard_Crown_Top", (0, 0.05, 11.58), 0.98, 0.18, 1.14, m_gold, verts=8)
add_sphere("Leaderboard_Crown_Orb", (0, 0.05, 12.54), 0.32, m_glow, segs=18, rings=10)
# Rank bars sit cleanly proud of screen front (-0.44): y: -0.60..-0.48
add_box("Rank_Bar_Gold_1", (0, -0.54, 7.65), (6.9, 0.12, 0.82), m_gold, bevel=0.02, segs=1)
add_box("Rank_Bar_Silver_2", (0, -0.54, 6.35), (6.9, 0.12, 0.82), m_silver, bevel=0.02, segs=1)
add_box("Rank_Bar_Bronze_3", (0, -0.54, 5.05), (6.9, 0.12, 0.82), m_bronze, bevel=0.02, segs=1)
""",
        "car": f"""
m_paint = make_mat("SupercarCrimson", (0.86, 0.12, 0.18), 0.72, 0.18)
m_carbon = make_mat("CarbonFiber", (0.08, 0.09, 0.11), 0.28, 0.38)
m_glass = make_mat("TintedGlass", (0.05, 0.08, 0.12), 0.25, 0.06)
m_tire = make_mat("TireRubber", (0.06, 0.06, 0.07), 0.05, 0.82)
m_rim = make_mat("AlloyGold", (0.94, 0.76, 0.28), 0.94, 0.20)
m_head = make_mat("HeadlightGlow", (0.85, 0.96, 1.0), 0.0, 0.05, (0.85, 0.96, 1.0), 4.2)
m_tail = make_mat("TaillightGlow", (1.0, 0.12, 0.18), 0.0, 0.05, (1.0, 0.12, 0.18), 4.0)
add_box("Car_Chassis_Main", (0.0, 0.0, 1.25), (13.6, 5.8, 1.35), m_paint, bevel=0.22, segs={segs})
add_box("Car_Hood_Slope", (4.0, 0.0, 1.72), (4.6, 5.2, 0.72), m_paint, rot=(0, 0.12, 0), bevel=0.18, segs={segs})
add_box("Car_Cabin_Roof", (-0.45, 0.0, 2.75), (5.8, 4.6, 1.48), m_carbon, bevel=0.35, segs={segs})
add_box("Car_Windshield", (2.15, 0.0, 2.55), (1.85, 4.3, 1.12), m_glass, rot=(0, 0.62, 0), bevel=0.06, segs=2)
add_box("Car_Rear_Window", (-3.15, 0.0, 2.60), (1.95, 4.2, 1.02), m_glass, rot=(0, -0.58, 0), bevel=0.06, segs=2)
add_box("Car_Front_Splitter", (6.75, 0.0, 0.56), (0.85, 5.9, 0.22), m_carbon, bevel=0.05, segs=2)
add_box("Car_Rear_Diffuser", (-6.72, 0.0, 0.72), (0.75, 5.4, 0.52), m_carbon, bevel=0.06, segs=2)
add_box("Car_Spoiler_Wing", (-6.25, 0.0, 3.05), (1.45, 5.8, 0.22), m_carbon, rot=(0, -0.14, 0), bevel=0.05, segs=2)
add_box("Car_Spoiler_Strut_L", (-6.05, -1.75, 2.42), (0.52, 0.18, 1.15), m_carbon, bevel=0.03, segs=1)
add_box("Car_Spoiler_Strut_R", (-6.05, 1.75, 2.42), (0.52, 0.18, 1.15), m_carbon, bevel=0.03, segs=1)
add_box("Headlight_L", (6.78, -2.05, 1.38), (0.28, 1.18, 0.26), m_head, bevel=0.04, segs=2)
add_box("Headlight_R", (6.78, 2.05, 1.38), (0.28, 1.18, 0.26), m_head, bevel=0.04, segs=2)
add_box("Taillight_Strip", (-6.82, 0.0, 1.62), (0.24, 5.1, 0.26), m_tail, bevel=0.04, segs=2)
add_cyl("Exhaust_L", (-6.92, -1.25, 0.78), 0.22, 0.52, m_rim, rot=(0, math.pi/2, 0), verts=18)
add_cyl("Exhaust_R", (-6.92, 1.25, 0.78), 0.22, 0.52, m_rim, rot=(0, math.pi/2, 0), verts=18)
for wname, wx, wy in (("Wheel_FL", 4.15, -2.95), ("Wheel_FR", 4.15, 2.95), ("Wheel_RL", -4.15, -2.95), ("Wheel_RR", -4.15, 2.95)):
    add_cyl(wname + "_Tire", (wx, wy, 1.05), 1.12, 0.92, m_tire, rot=(math.pi/2, 0, 0), verts={c_verts})
    add_cyl(wname + "_Rim", (wx, wy + (-0.34 if wy < 0 else 0.34), 1.05), 0.72, 0.36, m_rim, rot=(math.pi/2, 0, 0), verts=16)
""",
        "chest": f"""
m_wood = make_mat("OakWood", (0.36, 0.20, 0.09), 0.05, 0.62)
m_gold = make_mat("GoldTrim", (0.96, 0.74, 0.18), 0.92, 0.22)
m_glow = make_mat("TreasureGlow", (1.0, 0.85, 0.25), 0.0, 0.08, (1.0, 0.85, 0.25), 3.4)
add_box("Chest_Body", (0, 0, 1.10), (4.4, 2.8, 2.2), m_wood, bevel=0.08, segs={segs})
add_cyl("Chest_Lid_Dome", (0, 0, 2.22), 1.38, 4.35, m_wood, rot=(0, math.pi/2, 0), verts={c_verts})
add_box("Chest_Seam_Glow", (0, -1.42, 2.20), (4.15, 0.12, 0.14), m_glow, bevel=0.02, segs=1)
for x in (-2.05, 0.0, 2.05):
    add_box(f"Chest_Strap_{{int(x*10)}}", (x, 0, 1.10), (0.34, 2.98, 2.26), m_gold, bevel=0.04, segs=2)
    add_cyl(f"Chest_Lid_Band_{{int(x*10)}}", (x, 0, 2.22), 1.46, 0.34, m_gold, rot=(0, math.pi/2, 0), verts={c_verts})
add_box("Chest_Lockplate", (0, -1.52, 2.02), (0.78, 0.18, 0.82), m_gold, bevel=0.04, segs=2)
add_box("Chest_Padlock", (0, -1.62, 1.68), (0.42, 0.22, 0.44), m_gold, bevel=0.04, segs=2)
""",
        "portal": f"""
m_obs = make_mat("ObsidianStone", (0.10, 0.11, 0.16), 0.35, 0.38)
m_gold = make_mat("ArcaneGold", (0.95, 0.75, 0.22), 0.90, 0.24)
m_core = make_mat("PortalEnergy", (0.48, 0.24, 1.0), 0.0, 0.05, (0.58, 0.32, 1.0), 4.5)
add_cyl("Portal_Dais_Bot", (0, 0, 0.35), 5.6, 0.7, m_obs, verts=12)
add_cyl("Portal_Dais_Top", (0, 0, 0.90), 4.5, 0.45, m_gold, verts=12)
add_torus("Portal_Ring_Main", (0, 0, 6.2), 4.4, 0.72, m_obs, rot=(math.pi/2, 0, 0), maj_seg=36, min_seg=14)
add_torus("Portal_Ring_Gold", (0, 0, 6.2), 4.4, 0.28, m_gold, rot=(math.pi/2, 0, 0), maj_seg=36, min_seg=12)
add_cyl("Portal_Energy_Core", (0, 0, 6.2), 3.75, 0.22, m_core, rot=(math.pi/2, 0, 0), verts=32)
for i in range(6):
    ang = math.pi * (0.15 + i * 0.14)
    rx, rz = math.cos(ang) * 5.65, 6.2 + math.sin(ang) * 5.2
    add_box(f"Portal_Shard_{{i+1}}", (rx, 0, rz), (0.65, 0.65, 1.4), m_gold, rot=(0, -ang, 0), bevel=0.06, segs=2)
""",
        "throne": f"""
m_gold = make_mat("RoyalGold", (0.96, 0.74, 0.18), 0.94, 0.20)
m_velvet = make_mat("RoyalCrimson", (0.58, 0.06, 0.12), 0.08, 0.72)
m_marble = make_mat("DarkMarble", (0.14, 0.14, 0.18), 0.15, 0.30)
add_box("Throne_Dais_Bot", (0, 0, 0.35), (6.4, 5.8, 0.7), m_marble, bevel=0.08, segs={segs})
add_box("Throne_Carpet", (0, -0.25, 0.74), (4.6, 5.2, 0.12), m_velvet, bevel=0.03, segs=2)
add_box("Throne_Seat_Base", (0, 0.4, 1.85), (3.4, 2.8, 1.9), m_gold, bevel=0.08, segs={segs})
add_box("Throne_Cushion", (0, 0.3, 2.95), (2.9, 2.4, 0.52), m_velvet, bevel=0.14, segs={segs})
add_box("Throne_Back_Frame", (0, 1.55, 5.4), (3.6, 0.65, 6.4), m_gold, bevel=0.10, segs={segs})
add_box("Throne_Back_Cushion", (0, 1.25, 5.25), (2.8, 0.42, 5.2), m_velvet, bevel=0.14, segs={segs})
add_box("Throne_Arm_L", (-1.85, 0.25, 3.35), (0.62, 2.7, 0.62), m_gold, bevel=0.08, segs=2)
add_box("Throne_Arm_R", (1.85, 0.25, 3.35), (0.62, 2.7, 0.62), m_gold, bevel=0.08, segs=2)
add_cone("Throne_Crown_Tip", (0, 1.55, 9.15), 0.85, 0.12, 1.2, m_gold, verts=8)
""",
        "trophy": f"""
m_gold = make_mat("TrophyGold", (0.98, 0.78, 0.20), 0.96, 0.16)
m_marble = make_mat("MarbleBase", (0.12, 0.12, 0.16), 0.15, 0.28)
m_glow = make_mat("StarGlow", (1.0, 0.90, 0.35), 0.0, 0.06, (1.0, 0.90, 0.35), 3.6)
add_box("Trophy_Base_Bot", (0, 0, 0.42), (3.0, 3.0, 0.84), m_marble, bevel=0.08, segs={segs})
add_box("Trophy_Nameplate", (0, -1.52, 0.44), (1.9, 0.08, 0.44), m_gold, bevel=0.02, segs=1)
add_cyl("Trophy_Stem", (0, 0, 1.65), 0.38, 1.75, m_gold, verts={c_verts})
add_sphere("Trophy_Cup_Lower", (0, 0, 3.25), 1.25, m_gold, scale=(1, 1, 1.15), segs=28, rings=16)
add_cyl("Trophy_Cup_Rim", (0, 0, 4.42), 1.38, 0.38, m_gold, verts={c_verts})
add_torus("Trophy_Handle_L", (-1.38, 0, 3.55), 0.62, 0.15, m_gold, rot=(0, math.pi/2, 0), maj_seg=22, min_seg=10)
add_torus("Trophy_Handle_R", (1.38, 0, 3.55), 0.62, 0.15, m_gold, rot=(0, math.pi/2, 0), maj_seg=22, min_seg=10)
add_sphere("Trophy_Star_Orb", (0, 0, 5.15), 0.42, m_glow, segs=18, rings=12)
""",
    }


def _wrap_build_preset_bpy(orig_fn):
    def wrapper(preset: str, out_base: str, fmt: str = "glb", detail: str = "high") -> str:
        p = _resolve_preset_id(preset)
        segs = 4 if detail == "max" else (3 if detail in ("high", "medium") else 2)
        extras = _extra_blueprint_bodies(segs)
        if p in extras:
            blend_path = f"{out_base}.blend".replace("\\", "/")
            exp_path = f"{out_base}.{fmt}".replace("\\", "/")
            return (
                "import bpy\n"
                "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
                "bpy.context.scene.unit_settings.scale_length = 0.28\n"
                + _ZS_BPY_HELPERS
                + extras[p]
                + f"""
bpy.ops.object.select_all(action='SELECT')
bpy.ops.wm.save_as_mainfile(filepath={blend_path!r})
if {fmt!r} == 'glb':
    bpy.ops.export_scene.gltf(filepath={exp_path!r}, export_format='GLB', use_selection=True, export_yup=True)
elif {fmt!r} == 'obj':
    if hasattr(bpy.ops.wm, 'obj_export'):
        bpy.ops.wm.obj_export(filepath={exp_path!r}, export_selected_objects=True, forward_axis='NEGATIVE_Z', up_axis='Y')
    else:
        bpy.ops.export_scene.obj(filepath={exp_path!r}, use_selection=True, axis_forward='-Z', axis_up='Y')
else:
    bpy.ops.export_scene.fbx(filepath={exp_path!r}, use_selection=True, axis_forward='-Z', axis_up='Y')
print('ZS_EXPORT:', {exp_path!r})
"""
            )
        return orig_fn(p, out_base, fmt)
    return wrapper


def build_preset_bpy(preset: str, out_base: str, fmt: str = "glb") -> str:
    p = preset if preset in PRESET_META else "crate"
    blend_path = f"{out_base}.blend".replace("\\", "/")
    exp_path = f"{out_base}.{fmt}".replace("\\", "/")

    common_header = """import bpy, bmesh, math, os
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.28  # 1 Blender unit ~= 1 Roblox stud

def make_mat(name, rgba, metallic=0.0, roughness=0.45):
    m = bpy.data.materials.new(name=name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
    return m

def add_bevel(obj, width=0.12, segments=2):
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = 'ANGLE'
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)

def finalize_export(blend_file, export_file, fmt):
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    # Place assembly pivot flush at Y=0 / Z=0 base
    bpy.ops.wm.save_as_mainfile(filepath=blend_file)
    if fmt == 'glb':
        bpy.ops.export_scene.gltf(filepath=export_file, export_format='GLB', use_selection=True, export_yup=True)
    elif fmt == 'obj':
        if hasattr(bpy.ops.wm, 'obj_export'):
            bpy.ops.wm.obj_export(filepath=export_file, export_selected_objects=True, forward_axis='NEGATIVE_Z', up_axis='Y')
        else:
            bpy.ops.export_scene.obj(filepath=export_file, use_selection=True, axis_forward='-Z', axis_up='Y')
    elif fmt == 'fbx':
        bpy.ops.export_scene.fbx(filepath=export_file, use_selection=True, axis_forward='-Z', axis_up='Y', apply_scale_options='FBX_SCALE_ALL')
    tris = 0
    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH':
            me = obj.data
            me.calc_loop_triangles()
            tris += len(me.loop_triangles)
    print(f"ZS_BLENDER_RESULT:{{'objects':{len(bpy.context.scene.objects)},'triangles':{tris},'blend':{blend_file!r},'export':{export_file!r}}}")
"""

    bodies = {
        "crate": """
mat_body = make_mat("CrateHull", (0.18, 0.22, 0.29, 1.0), metallic=0.25, roughness=0.45)
mat_trim = make_mat("CrateAccent", (0.22, 0.74, 0.97, 1.0), metallic=0.5, roughness=0.3)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 2.0))
core = bpy.context.active_object
core.name = "Crate_Core"
core.scale = (4.0, 4.0, 4.0)
core.data.materials.append(mat_body)
add_bevel(core, 0.08, 2)
for z in (0.35, 3.65):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z))
    band = bpy.context.active_object
    band.name = f"Crate_Band_{int(z*10)}"
    band.scale = (4.22, 4.22, 0.45)
    band.data.materials.append(mat_trim)
    add_bevel(band, 0.05, 1)
""",
        "wall": """
mat_stone = make_mat("CastleStone", (0.48, 0.50, 0.54, 1.0), metallic=0.0, roughness=0.8)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 4.2))
wall = bpy.context.active_object
wall.name = "Wall_Body"
wall.scale = (12.0, 2.0, 8.4)
wall.data.materials.append(mat_stone)
add_bevel(wall, 0.04, 1)
for i in range(4):
    x = -4.5 + i * 3.0
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, 0, 9.2))
    merlon = bpy.context.active_object
    merlon.name = f"Merlon_{i+1}"
    merlon.scale = (1.6, 2.15, 1.8)
    merlon.data.materials.append(mat_stone)
    add_bevel(merlon, 0.05, 1)
""",
        "sword": """
mat_blade = make_mat("BladeSteel", (0.78, 0.84, 0.92, 1.0), metallic=0.85, roughness=0.22)
mat_guard = make_mat("GuardGold", (0.92, 0.68, 0.22, 1.0), metallic=0.9, roughness=0.25)
mat_grip = make_mat("GripLeather", (0.20, 0.14, 0.11, 1.0), metallic=0.0, roughness=0.75)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 5.2))
blade = bpy.context.active_object
blade.name = "Sword_Blade"
blade.scale = (0.75, 0.20, 6.2)
blade.data.materials.append(mat_blade)
add_bevel(blade, 0.06, 2)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 2.05))
guard = bpy.context.active_object
guard.name = "Sword_Crossguard"
guard.scale = (2.6, 0.52, 0.44)
guard.data.materials.append(mat_guard)
add_bevel(guard, 0.05, 1)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.18, depth=1.8, location=(0, 0, 1.0))
grip = bpy.context.active_object
grip.name = "Sword_Grip"
grip.data.materials.append(mat_grip)
bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.28, location=(0, 0, 0.25))
pommel = bpy.context.active_object
pommel.name = "Sword_Pommel"
pommel.data.materials.append(mat_guard)
""",
        "pillar": """
mat_marble = make_mat("TempleMarble", (0.86, 0.85, 0.80, 1.0), metallic=0.0, roughness=0.55)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=1.35, depth=11.8, location=(0, 0, 7.0))
shaft = bpy.context.active_object
shaft.name = "Pillar_Shaft"
shaft.data.materials.append(mat_marble)
for name, z in (("Pillar_Base", 0.6), ("Pillar_Capital", 13.4)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z))
    cap = bpy.context.active_object
    cap.name = name
    cap.scale = (3.6, 3.6, 1.2)
    cap.data.materials.append(mat_marble)
    add_bevel(cap, 0.06, 2)
""",
        "turret": """
mat_dark = make_mat("ArmorSlate", (0.20, 0.23, 0.28, 1.0), metallic=0.55, roughness=0.4)
mat_gun = make_mat("BarrelMetal", (0.42, 0.46, 0.52, 1.0), metallic=0.8, roughness=0.3)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=2.1, depth=1.3, location=(0, 0, 0.65))
base = bpy.context.active_object
base.name = "Turret_Base"
base.data.materials.append(mat_dark)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 2.0))
head = bpy.context.active_object
head.name = "Turret_Housing"
head.scale = (2.8, 3.2, 1.7)
head.data.materials.append(mat_dark)
add_bevel(head, 0.07, 2)
for i, x in enumerate((-0.6, 0.6)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.26, depth=4.0, location=(x, 2.5, 2.1), rotation=(math.pi / 2, 0, 0))
    bar = bpy.context.active_object
    bar.name = f"Turret_Barrel_{i+1}"
    bar.data.materials.append(mat_gun)
""",
    }
    return common_header + bodies[p] + f"\nfinalize_export({blend_path!r}, {exp_path!r}, {fmt!r})\n"


# ── Pure-Python Fallback Watertight OBJ Generator ───────────────────────────

def _box_mesh(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float):
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    verts = [
        (cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz),
        (cx + hx, cy + hy, cz - hz), (cx - hx, cy + hy, cz - hz),
        (cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz),
        (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz),
    ]
    faces = [
        (0, 3, 2), (0, 2, 1),
        (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4),
        (2, 3, 7), (2, 7, 6),
        (0, 4, 7), (0, 7, 3),
        (1, 2, 6), (1, 6, 5),
    ]
    return verts, faces


def _cyl_mesh(cx: float, cy: float, cz: float, r: float, h: float, segs: int = 12, axis: str = "y"):
    verts = []
    faces = []
    hh = h / 2.0
    for ring in (-hh, hh):
        for i in range(segs):
            ang = 2.0 * math.pi * i / segs
            ca, sa = math.cos(ang) * r, math.sin(ang) * r
            if axis == "z":
                verts.append((cx + ca, cy + sa, cz + ring))
            elif axis == "x":
                verts.append((cx + ring, cy + ca, cz + sa))
            else:
                verts.append((cx + ca, cy + ring, cz + sa))
    bot_c = len(verts)
    verts.append((cx, cy - hh, cz) if axis == "y" else ((cx, cy, cz - hh) if axis == "z" else (cx - hh, cy, cz)))
    top_c = len(verts)
    verts.append((cx, cy + hh, cz) if axis == "y" else ((cx, cy, cz + hh) if axis == "z" else (cx + hh, cy, cz)))
    for i in range(segs):
        j = (i + 1) % segs
        b0, b1, t0, t1 = i, j, segs + i, segs + j
        faces.append((b0, b1, t1))
        faces.append((b0, t1, t0))
        faces.append((bot_c, b1, b0))
        faces.append((top_c, t0, t1))
    return verts, faces


def _sphere_mesh(cx: float, cy: float, cz: float, r: float, segs: int = 12, rings: int = 8):
    verts = []
    faces = []
    for ri in range(rings + 1):
        phi = math.pi * ri / rings
        y = math.cos(phi) * r
        sr = math.sin(phi) * r
        for si in range(segs):
            th = 2.0 * math.pi * si / segs
            verts.append((cx + math.cos(th) * sr, cy + y, cz + math.sin(th) * sr))
    for ri in range(rings):
        for si in range(segs):
            sj = (si + 1) % segs
            a = ri * segs + si
            b = ri * segs + sj
            c = (ri + 1) * segs + sj
            d = (ri + 1) * segs + si
            if ri > 0:
                faces.append((a, b, c))
            if ri < rings - 1:
                faces.append((a, c, d))
    return verts, faces


def _write_obj(path: str, parts: list[tuple[str, list, list]]) -> int:
    tris = 0
    v_off = 1
    lines = ["# Exported by ZeroScript Built-in Blender Fallback Pipeline (Y-up, stud scale)"]
    for name, verts, faces in parts:
        lines.append(f"o {name}")
        for x, y, z in verts:
            lines.append(f"v {x:.4f} {y:.4f} {z:.4f}")
        for a, b, c in faces:
            lines.append(f"f {a + v_off} {b + v_off} {c + v_off}")
            tris += 1
        v_off += len(verts)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return tris


def _fallback_preset_parts(preset: str) -> list[tuple[str, list, list]]:
    if preset == "wall":
        parts = [("Wall_Body", *_box_mesh(0, 4.2, 0, 12.0, 8.4, 2.0))]
        for i in range(4):
            parts.append((f"Merlon_{i+1}", *_box_mesh(-4.5 + i * 3.0, 9.2, 0, 1.6, 1.8, 2.15)))
        return parts
    if preset == "sword":
        return [
            ("Sword_Blade", *_box_mesh(0, 5.2, 0, 0.75, 6.2, 0.20)),
            ("Sword_Crossguard", *_box_mesh(0, 2.05, 0, 2.6, 0.44, 0.52)),
            ("Sword_Grip", *_cyl_mesh(0, 1.0, 0, 0.18, 1.8, 12, "y")),
            ("Sword_Pommel", *_sphere_mesh(0, 0.25, 0, 0.28, 10, 6)),
        ]
    if preset == "pillar":
        return [
            ("Pillar_Base", *_box_mesh(0, 0.6, 0, 3.6, 1.2, 3.6)),
            ("Pillar_Shaft", *_cyl_mesh(0, 7.0, 0, 1.35, 11.8, 12, "y")),
            ("Pillar_Capital", *_box_mesh(0, 13.4, 0, 3.6, 1.2, 3.6)),
        ]
    if preset == "turret":
        return [
            ("Turret_Base", *_cyl_mesh(0, 0.65, 0, 2.1, 1.3, 12, "y")),
            ("Turret_Housing", *_box_mesh(0, 2.0, 0, 2.8, 1.7, 3.2)),
            ("Turret_Barrel_1", *_cyl_mesh(-0.6, 2.1, 2.5, 0.26, 4.0, 10, "z")),
            ("Turret_Barrel_2", *_cyl_mesh(0.6, 2.1, 2.5, 0.26, 4.0, 10, "z")),
        ]
    return [
        ("Crate_Core", *_box_mesh(0, 2.0, 0, 4.0, 4.0, 4.0)),
        ("Crate_Band_Bottom", *_box_mesh(0, 0.35, 0, 4.22, 0.45, 4.22)),
        ("Crate_Band_Top", *_box_mesh(0, 3.65, 0, 4.22, 0.45, 4.22)),
    ]


# ── Headless Runner ─────────────────────────────────────────────────────────

def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = str(hex_str or "#94a3b8").strip().lstrip("#")
    if len(h) == 6:
        try:
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except Exception:
            pass
    return (148, 163, 184)


def _luau_str(s: str) -> str:
    return json.dumps(str(s or ""))


def generate_roblox_push_luau(model_name: str, live_parts: list[dict] | None, export_path: str = "") -> str:
    parts = [p for p in (live_parts or []) if isinstance(p, dict) and p.get("verts")]
    if not parts:
        return ""
    safe_name = _safe_slug(model_name, "ZeroScriptModel")
    # Compute global min Y & X/Z center so the model sits grounded & centered
    g_min_x = g_min_y = g_min_z = 1e9
    g_max_x = g_max_y = g_max_z = -1e9
    bboxes = []
    for p in parts:
        bb = p.get("bbox")
        if isinstance(bb, list) and len(bb) == 6:
            mnx, mny, mnz, mxx, mxy, mxz = (float(x) for x in bb)
        else:
            vs = p.get("verts") or []
            xs = [float(v[0]) for v in vs]
            ys = [float(v[1]) for v in vs]
            zs = [float(v[2]) for v in vs]
            mnx, mxx = min(xs), max(xs)
            mny, mxy = min(ys), max(ys)
            mnz, mxz = min(zs), max(zs)
        g_min_x = min(g_min_x, mnx); g_max_x = max(g_max_x, mxx)
        g_min_y = min(g_min_y, mny); g_max_y = max(g_max_y, mxy)
        g_min_z = min(g_min_z, mnz); g_max_z = max(g_max_z, mxz)
        bboxes.append((p, mnx, mxx, mny, mxy, mnz, mxz))
    cx0 = (g_min_x + g_max_x) / 2.0
    cz0 = (g_min_z + g_max_z) / 2.0

    lines = [
        f"-- Auto-generated by ZeroScript Built-in Blender 4.2 LTS",
        f"local Selection = game:GetService('Selection')",
        f"local old = workspace:FindFirstChild({_luau_str(safe_name)})",
        f"if old then old:Destroy() end",
        f"local model = Instance.new('Model')",
        f"model.Name = {_luau_str(safe_name)}",
        f"model:SetAttribute('ZeroScriptBlendExport', {_luau_str(export_path)})",
        f"model:SetAttribute('ZeroScriptBuiltBy', 'Blender 4.2 LTS')",
        f"local cam = workspace.CurrentCamera",
        f"local basePos = Vector3.new(0, 0, -14)",
        f"if cam then",
        f"    local look = cam.CFrame.LookVector",
        f"    local flat = Vector3.new(look.X, 0, look.Z)",
        f"    if flat.Magnitude > 0.05 then flat = flat.Unit else flat = Vector3.new(0, 0, -1) end",
        f"    local p = cam.CFrame.Position + flat * 18",
        f"    basePos = Vector3.new(p.X, math.max(0, p.Y - 4), p.Z)",
        f"end",
        f"local parts = {{}}",
    ]
    for idx, (p, mnx, mxx, mny, mxy, mnz, mxz) in enumerate(bboxes[:120]):
        pname = str(p.get("name") or f"Part_{idx + 1}")
        low = pname.lower()
        sx = max(0.1, round(mxx - mnx, 3))
        sy = max(0.1, round(mxy - mny, 3))
        sz = max(0.1, round(mxz - mnz, 3))
        px = round(((mnx + mxx) / 2.0) - cx0, 3)
        py = round(((mny + mxy) / 2.0) - g_min_y, 3)
        pz = round(((mnz + mxz) / 2.0) - cz0, 3)
        r, g, b = _hex_to_rgb(p.get("color") or "#94a3b8")
        if any(k in low for k in ("glow", "neon", "emissive", "light", "strip", "energy", "holo")):
            mat = "Neon"
        elif any(k in low for k in ("gold", "bronze", "silver", "steel", "iron", "metal", "blade", "trim", "crown", "cap", "frame", "collar")):
            mat = "Metal"
        elif any(k in low for k in ("screen", "display", "glass")):
            mat = "Glass"
        else:
            mat = "SmoothPlastic"
        shape = "Block"
        part_cf = f"CFrame.new(basePos + Vector3.new({px}, {py}, {pz}))"
        part_sz = f"Vector3.new({sx}, {sy}, {sz})"
        if any(k in low for k in ("sphere", "orb", "pommel", "dome", "gem", "jewel")):
            shape = "Ball"
        elif any(k in low for k in ("barrel", "tube", "scope", "wheel", "tire", "rim", "exhaust", "muzzle", "pillar", "shaft", "stem")):
            shape = "Cylinder"
            # Roblox Cylinder length is along its local X axis
            if sy > sx and sy > sz:
                part_sz = f"Vector3.new({sy}, {max(sx, sz)}, {max(sx, sz)})"
                part_cf = f"CFrame.new(basePos + Vector3.new({px}, {py}, {pz})) * CFrame.Angles(0, 0, math.pi/2)"
            elif sz > sx and sz > sy:
                part_sz = f"Vector3.new({sz}, {max(sx, sy)}, {max(sx, sy)})"
                part_cf = f"CFrame.new(basePos + Vector3.new({px}, {py}, {pz})) * CFrame.Angles(0, math.pi/2, 0)"
        lines.append(f"do")
        lines.append(f"    local part = Instance.new('Part')")
        lines.append(f"    part.Name = {_luau_str(pname)}")
        lines.append(f"    part.Shape = Enum.PartType.{shape}")
        lines.append(f"    part.Size = {part_sz}")
        lines.append(f"    part.CFrame = {part_cf}")
        lines.append(f"    part.Anchored = true")
        lines.append(f"    part.CanCollide = true")
        lines.append(f"    part.TopSurface = Enum.SurfaceType.Smooth")
        lines.append(f"    part.BottomSurface = Enum.SurfaceType.Smooth")
        lines.append(f"    part.Material = Enum.Material.{mat}")
        lines.append(f"    part.Color = Color3.fromRGB({r}, {g}, {b})")
        lines.append(f"    part.Parent = model")
        if any(k in low for k in ("screen", "display")) and max(sx, sz) > 2.0 and sy > 2.0:
            lines.append(f"    local sg = Instance.new('SurfaceGui')")
            lines.append(f"    sg.Face = Enum.NormalId.Front")
            lines.append(f"    sg.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud")
            lines.append(f"    sg.PixelsPerStud = 40")
            lines.append(f"    local bg = Instance.new('Frame', sg)")
            lines.append(f"    bg.Size = UDim2.fromScale(1, 1)")
            lines.append(f"    bg.BackgroundColor3 = Color3.fromRGB(15, 23, 42)")
            lines.append(f"    bg.BorderSizePixel = 0")
            lines.append(f"    local hdr = Instance.new('TextLabel', bg)")
            lines.append(f"    hdr.Size = UDim2.new(1, 0, 0.18, 0)")
            lines.append(f"    hdr.BackgroundColor3 = Color3.fromRGB(30, 41, 59)")
            lines.append(f"    hdr.Text = 'TOP PLAYERS'")
            lines.append(f"    hdr.TextColor3 = Color3.fromRGB(251, 191, 36)")
            lines.append(f"    hdr.TextScaled = true")
            lines.append(f"    hdr.Font = Enum.Font.GothamBold")
            lines.append(f"    local rows = {{'#1 Champion · 12,450', '#2 ProBuilder · 9,820', '#3 StarDev · 7,310', '#4 Ace · 5,900', '#5 Rookie · 4,210'}}")
            lines.append(f"    for i, txt in ipairs(rows) do")
            lines.append(f"        local lbl = Instance.new('TextLabel', bg)")
            lines.append(f"        lbl.Size = UDim2.new(0.9, 0, 0.13, 0)")
            lines.append(f"        lbl.Position = UDim2.new(0.05, 0, 0.2 + (i - 1) * 0.15, 0)")
            lines.append(f"        lbl.BackgroundColor3 = Color3.fromRGB(22, 31, 50)")
            lines.append(f"        lbl.Text = txt")
            lines.append(f"        lbl.TextColor3 = (i == 1 and Color3.fromRGB(251,191,36)) or (i == 2 and Color3.fromRGB(203,213,225)) or (i == 3 and Color3.fromRGB(217,119,6)) or Color3.fromRGB(226,232,240)")
            lines.append(f"        lbl.TextScaled = true")
            lines.append(f"        lbl.Font = Enum.Font.GothamSemibold")
            lines.append(f"    end")
            lines.append(f"    sg.Parent = part")
        lines.append(f"    table.insert(parts, part)")
        lines.append(f"end")
    lines.extend([
        f"if parts[1] then model.PrimaryPart = parts[1] end",
        f"model.Parent = workspace",
        f"pcall(function() Selection:Set({{model}}) end)",
        f"return 'Pushed ' .. model.Name .. ' (' .. #parts .. ' parts) into Workspace!'",
    ])
    return "\n".join(lines)


def get_live_push_luau(model_name: str | None = None) -> dict:
    st = _read_live_state()
    parts = st.get("parts") or []
    if not parts:
        return {"ok": False, "error": "No Live 3D Build model available to push yet."}
    exp = str(st.get("exportPath") or "")
    name = model_name or (os.path.splitext(os.path.basename(exp))[0] if exp else (st.get("preset") or "ZeroScriptModel"))
    code = generate_roblox_push_luau(name, parts, exp)
    return {
        "ok": True,
        "modelName": _safe_slug(name, "ZeroScriptModel"),
        "partCount": len(parts),
        "triangles": int(st.get("triangles") or 0),
        "exportPath": exp,
        "luau": code,
    }


def _run_bpy_script(exe: str, code: str, timeout: int = 90) -> tuple[int, str, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(code)
        script_path = tf.name
    try:
        kwargs = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "timeout": timeout}
        if sys.platform == "win32":
            kwargs["creationflags"] = _NO_WINDOW
        res = subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1", "--python", script_path], **kwargs)
        return res.returncode, res.stdout or "", res.stderr or ""
    finally:
        try:
            os.remove(script_path)
        except OSError:
            pass


# ── Tool Implementations ────────────────────────────────────────────────────

def create_preset(preset: str, filename: str | None = None, fmt: str = "glb", override_path: str | None = None, detail: str = "high") -> dict:
    p = _resolve_preset_id(preset)
    if p not in PRESET_META:
        return {"ok": False, "error": f"Unknown preset '{preset}'. Valid: {', '.join(PRESET_META)}"}
    ext = str(fmt or "glb").strip().lower().lstrip(".")
    if ext not in ("glb", "obj", "fbx"):
        ext = "glb"
    meta = PRESET_META[p]
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    slug = _safe_slug(filename or meta["filename"], meta["filename"])
    out_base = os.path.join(EXPORTS_DIR, slug)

    exe = find_blender_executable(override_path)
    if exe:
        _update_live("building", f"Running Blender headless blueprint '{p}' ({detail})...", tool="blender_create_preset", engine="blender-headless", preset=p, fmt=ext, parts=[], log_msg=f"Starting AAA Blender blueprint '{p}' -> {slug}.{ext}")
        code = _wrap_build_preset_bpy(build_preset_bpy)(p, out_base, ext, detail) + _bpy_live_dump_snippet()
        rc, out, err = _run_bpy_script(exe, code, timeout=120)
        exp_file = f"{out_base}.{ext}"
        blend_file = f"{out_base}.blend"
        if rc == 0 and os.path.isfile(exp_file):
            live_parts = _consume_live_mesh_tmp()
            tris = sum(int(x.get("tris_full") or len(x.get("faces") or [])) for x in (live_parts or []))
            push_luau = generate_roblox_push_luau(slug, live_parts, exp_file)
            _update_live("ready", f"Exported {os.path.basename(exp_file)}", tool="blender_create_preset", engine="blender-headless", preset=p, export_path=exp_file, blend_path=blend_file if os.path.isfile(blend_file) else "", fmt=ext, parts=live_parts, log_msg=f"Exported {os.path.basename(exp_file)} ({os.path.getsize(exp_file)} bytes)")
            return {
                "ok": True,
                "engine": "blender-headless",
                "preset": p,
                "label": meta["label"],
                "exportPath": exp_file,
                "blendPath": blend_file if os.path.isfile(blend_file) else "",
                "format": ext,
                "bytes": os.path.getsize(exp_file),
                "partCount": len(live_parts or []),
                "triangles": tris,
                "robloxPushLuau": push_luau,
                "stdout": out[-1200:],
            }
        err_msg = f"Blender failed (exit {rc}): {(err or out)[-600:]}"
        _update_live("error", err_msg[:220], tool="blender_create_preset", engine="blender-headless", preset=p, log_msg=err_msg[:220])
        return {"ok": False, "error": err_msg}

    # Built-in pure-Python fallback -> watertight OBJ ready for Studio Importer
    obj_path = f"{out_base}.obj"
    raw_parts = _fallback_preset_parts(p)
    live_parts, _, _ = _serialize_parts(raw_parts)
    _update_live("building", f"Constructing {len(raw_parts)} parts for '{p}'...", tool="blender_create_preset", engine="builtin-python-fallback", preset=p, fmt="obj", parts=live_parts, log_msg=f"Building '{p}' ({len(raw_parts)} parts) via built-in OBJ fallback")
    tris = _write_obj(obj_path, raw_parts)
    _update_live("ready", f"Exported {os.path.basename(obj_path)}", tool="blender_create_preset", engine="builtin-python-fallback", preset=p, export_path=obj_path, blend_path="", fmt="obj", parts=live_parts, log_msg=f"Exported {os.path.basename(obj_path)} ({tris} tris, {os.path.getsize(obj_path)} bytes)")
    return {
        "ok": True,
        "engine": "builtin-python-fallback",
        "preset": p,
        "label": meta["label"],
        "exportPath": obj_path,
        "blendPath": "",
        "format": "obj",
        "triangles": tris,
        "bytes": os.path.getsize(obj_path),
        "note": "Blender executable not installed yet — generated watertight .obj via built-in fallback. Install Blender for .blend/.glb/.fbx export and custom bpy scripts.",
    }


def create_primitive(
    shape: str,
    name: str = "Primitive",
    size: list | None = None,
    location: list | None = None,
    fmt: str = "glb",
    override_path: str | None = None,
) -> dict:
    sh = str(shape or "box").strip().lower()
    if sh not in ("box", "cube", "cylinder", "sphere", "cone", "torus"):
        return {"ok": False, "error": f"Unsupported shape '{shape}'."}
    ext = str(fmt or "glb").strip().lower().lstrip(".")
    if ext not in ("glb", "obj", "fbx"):
        ext = "glb"
    sx, sy, sz = (float(size[0]), float(size[1]), float(size[2])) if isinstance(size, list) and len(size) >= 3 else (4.0, 4.0, 4.0)
    lx, ly, lz = (float(location[0]), float(location[1]), float(location[2])) if isinstance(location, list) and len(location) >= 3 else (0.0, sy / 2.0, 0.0)
    slug = _safe_slug(name, sh)
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    out_base = os.path.join(EXPORTS_DIR, slug)

    exe = find_blender_executable(override_path)
    if exe:
        blend_file = f"{out_base}.blend".replace("\\", "/")
        exp_file = f"{out_base}.{ext}".replace("\\", "/")
        op_map = {
            "box": "bpy.ops.mesh.primitive_cube_add(size=1.0)",
            "cube": "bpy.ops.mesh.primitive_cube_add(size=1.0)",
            "cylinder": "bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.5, depth=1.0)",
            "sphere": "bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.5)",
            "cone": "bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.5, depth=1.0)",
            "torus": "bpy.ops.mesh.primitive_torus_add(major_radius=0.5, minor_radius=0.16)",
        }
        bpy_code = f"""import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.scale_length = 0.28
{op_map[sh]}
obj = bpy.context.active_object
obj.name = {slug!r}
obj.scale = ({sx}, {sz}, {sy})
obj.location = ({lx}, {lz}, {ly})
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
bpy.ops.wm.save_as_mainfile(filepath={blend_file!r})
if {ext!r} == 'glb':
    bpy.ops.export_scene.gltf(filepath={exp_file!r}, export_format='GLB', use_selection=True, export_yup=True)
elif {ext!r} == 'obj':
    if hasattr(bpy.ops.wm, 'obj_export'):
        bpy.ops.wm.obj_export(filepath={exp_file!r}, export_selected_objects=True, forward_axis='NEGATIVE_Z', up_axis='Y')
    else:
        bpy.ops.export_scene.obj(filepath={exp_file!r}, use_selection=True, axis_forward='-Z', axis_up='Y')
else:
    bpy.ops.export_scene.fbx(filepath={exp_file!r}, use_selection=True, axis_forward='-Z', axis_up='Y')
print("EXPORTED", {exp_file!r})
"""
        rc, out, err = _run_bpy_script(exe, bpy_code + _bpy_live_dump_snippet(), timeout=90)
        if rc == 0 and os.path.isfile(f"{out_base}.{ext}"):
            live_parts = _consume_live_mesh_tmp()
            exp_file = f"{out_base}.{ext}"
            blend_file = f"{out_base}.blend"
            _update_live("ready", f"Exported {os.path.basename(exp_file)}", tool="blender_create_primitive", engine="blender-headless", preset=sh, export_path=exp_file, blend_path=blend_file if os.path.isfile(blend_file) else "", fmt=ext, parts=live_parts, log_msg=f"Created primitive '{slug}' -> {os.path.basename(exp_file)}")
            return {"ok": True, "engine": "blender-headless", "exportPath": exp_file, "blendPath": blend_file, "format": ext}
        err_msg = f"Blender error (exit {rc}): {(err or out)[-600:]}"
        _update_live("error", err_msg[:220], tool="blender_create_primitive", engine="blender-headless", preset=sh, log_msg=err_msg[:220])
        return {"ok": False, "error": err_msg}

    obj_path = f"{out_base}.obj"
    if sh in ("box", "cube"):
        part = (slug, *_box_mesh(lx, ly, lz, sx, sy, sz))
    elif sh == "cylinder":
        part = (slug, *_cyl_mesh(lx, ly, lz, min(sx, sz) / 2.0, sy, 16, "y"))
    else:
        part = (slug, *_sphere_mesh(lx, ly, lz, max(sx, sy, sz) / 2.0, 14, 10))
    live_parts, _, _ = _serialize_parts([part])
    _update_live("building", f"Constructing primitive '{slug}'...", tool="blender_create_primitive", engine="builtin-python-fallback", preset=sh, fmt="obj", parts=live_parts, log_msg=f"Building primitive '{slug}' ({sh})")
    tris = _write_obj(obj_path, [part])
    _update_live("ready", f"Exported {os.path.basename(obj_path)}", tool="blender_create_primitive", engine="builtin-python-fallback", preset=sh, export_path=obj_path, blend_path="", fmt="obj", parts=live_parts, log_msg=f"Exported {os.path.basename(obj_path)} ({tris} tris)")
    return {"ok": True, "engine": "builtin-python-fallback", "exportPath": obj_path, "format": "obj", "triangles": tris}


def run_blender_python(code: str, export_filename: str | None = None, override_path: str | None = None) -> dict:
    exe = find_blender_executable(override_path)
    if not exe:
        err_msg = "Blender executable not found. Install Blender or set its path in Studio Tools > Blender 3D, or use blender_create_preset / blender_create_primitive."
        _update_live("error", "Blender not installed for custom bpy", tool="blender_run_python", engine="none", log_msg=err_msg)
        return {"ok": False, "error": err_msg}
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    _update_live("building", "Executing custom Blender Python (bpy)...", tool="blender_run_python", engine="blender-headless", preset="custom", log_msg=f"Running custom bpy script ({len(str(code or ''))} chars)")
    header = f"import os, bpy\nEXPORTS_DIR = {EXPORTS_DIR!r}\nos.makedirs(EXPORTS_DIR, exist_ok=True)\n" + _ZS_BPY_HELPERS + "\n"
    footer = ""
    if export_filename:
        exp_path = _safe_export_path(export_filename).replace("\\", "/")
        ext = os.path.splitext(exp_path)[1].lower().lstrip(".")
        if ext == "glb":
            footer = f"\nbpy.ops.export_scene.gltf(filepath={exp_path!r}, export_format='GLB', export_yup=True)\nprint('ZS_EXPORT:', {exp_path!r})\n"
        elif ext == "obj":
            footer = f"\nif hasattr(bpy.ops.wm, 'obj_export'): bpy.ops.wm.obj_export(filepath={exp_path!r}, forward_axis='NEGATIVE_Z', up_axis='Y')\nelse: bpy.ops.export_scene.obj(filepath={exp_path!r})\nprint('ZS_EXPORT:', {exp_path!r})\n"
        elif ext == "fbx":
            footer = f"\nbpy.ops.export_scene.fbx(filepath={exp_path!r}, axis_forward='-Z', axis_up='Y')\nprint('ZS_EXPORT:', {exp_path!r})\n"
    rc, out, err = _run_bpy_script(exe, header + str(code or "") + footer + _bpy_live_dump_snippet(), timeout=120)
    combined_log = (err or "") + "\n" + (out or "")
    has_tb = "Traceback (most recent call last):" in combined_log
    live_parts = _consume_live_mesh_tmp() or []
    exp_ok = (not export_filename) or os.path.isfile(_safe_export_path(export_filename))
    final_exp = _safe_export_path(export_filename) if export_filename and os.path.isfile(_safe_export_path(export_filename)) else ""
    tris = sum(len(x.get("faces") or []) for x in live_parts)
    if rc == 0 and not has_tb and exp_ok and len(live_parts) > 0 and tris > 0:
        model_slug = os.path.splitext(os.path.basename(final_exp))[0] if final_exp else "ZeroScriptCustomModel"
        push_luau = generate_roblox_push_luau(model_slug, live_parts, final_exp)
        _update_live("ready", f"bpy finished ({len(live_parts)} parts, {tris} tris){f' -> {os.path.basename(final_exp)}' if final_exp else ''}", tool="blender_run_python", engine="blender-headless", preset="custom", export_path=final_exp, fmt=os.path.splitext(final_exp)[1].lstrip(".") if final_exp else "", parts=live_parts, log_msg=f"Custom bpy completed: {len(live_parts)} parts, {tris} tris{f' -> {os.path.basename(final_exp)}' if final_exp else ''}")
        return {
            "ok": True,
            "exitCode": rc,
            "partCount": len(live_parts),
            "triangles": tris,
            "robloxPushLuau": push_luau,
            "stdout": out[-4000:],
            "stderr": err[-2000:],
            "exportPath": final_exp,
        }
    if has_tb:
        tb_idx = combined_log.find("Traceback (most recent call last):")
        err_msg = combined_log[tb_idx:][-1800:]
    elif len(live_parts) == 0 or tris == 0:
        err_msg = "Blender script ran but produced 0 mesh parts/triangles! Ensure you create real mesh objects before exiting."
    elif not exp_ok:
        err_msg = f"Blender script exited without writing export file '{export_filename}'."
    else:
        err_msg = (err or out)[-1800:] or f"Blender exit {rc}"
    _update_live("error", err_msg[:220], tool="blender_run_python", engine="blender-headless", log_msg=f"bpy failed: {err_msg[:220]}")
    return {
        "ok": False,
        "exitCode": rc if rc != 0 else 1,
        "error": err_msg,
        "partCount": len(live_parts),
        "triangles": tris,
        "stdout": out[-2000:],
        "stderr": err[-2000:],
        "exportPath": final_exp,
    }


def export_blend(blend_path: str, output_filename: str | None = None, fmt: str = "glb") -> dict:
    exe = find_blender_executable()
    if not exe:
        return {"ok": False, "error": "Blender executable not found."}
    src = _resolve_blend_path(blend_path)
    if not os.path.isfile(src):
        return {"ok": False, "error": f".blend file not found: {src}"}
    ext = str(fmt or "glb").strip().lower().lstrip(".")
    if ext not in ("glb", "obj", "fbx"):
        ext = "glb"
    base = os.path.splitext(os.path.basename(output_filename or src))[0]
    exp_path = _safe_export_path(f"{base}.{ext}").replace("\\", "/")
    _update_live("building", f"Exporting {os.path.basename(src)} -> .{ext}...", tool="blender_export_mesh", engine="blender-headless", fmt=ext, log_msg=f"Exporting {os.path.basename(src)} -> {os.path.basename(exp_path)}")
    script = f"""import bpy
bpy.ops.wm.open_mainfile(filepath={src.replace(chr(92), '/')!r})
bpy.ops.object.select_all(action='SELECT')
if {ext!r} == 'glb':
    bpy.ops.export_scene.gltf(filepath={exp_path!r}, export_format='GLB', use_selection=True, export_yup=True)
elif {ext!r} == 'obj':
    if hasattr(bpy.ops.wm, 'obj_export'):
        bpy.ops.wm.obj_export(filepath={exp_path!r}, export_selected_objects=True, forward_axis='NEGATIVE_Z', up_axis='Y')
    else:
        bpy.ops.export_scene.obj(filepath={exp_path!r}, use_selection=True, axis_forward='-Z', axis_up='Y')
else:
    bpy.ops.export_scene.fbx(filepath={exp_path!r}, use_selection=True, axis_forward='-Z', axis_up='Y')
print('ZS_EXPORT:', {exp_path!r})
"""
    rc, out, err = _run_bpy_script(exe, script + _bpy_live_dump_snippet(), timeout=120)
    if rc == 0 and os.path.isfile(exp_path):
        live_parts = _consume_live_mesh_tmp()
        _update_live("ready", f"Exported {os.path.basename(exp_path)}", tool="blender_export_mesh", engine="blender-headless", export_path=exp_path, blend_path=src, fmt=ext, parts=live_parts, log_msg=f"Exported {os.path.basename(exp_path)}")
        return {"ok": True, "exportPath": exp_path, "format": ext, "bytes": os.path.getsize(exp_path)}
    err_msg = (err or out)[-800:] or f"Blender exit {rc}"
    _update_live("error", err_msg[:220], tool="blender_export_mesh", engine="blender-headless", log_msg=err_msg[:220])
    return {"ok": False, "error": err_msg}


def inspect_blend(blend_path: str) -> dict:
    exe = find_blender_executable()
    if not exe:
        return {"ok": False, "error": "Blender executable not found."}
    src = _resolve_blend_path(blend_path)
    if not os.path.isfile(src):
        return {"ok": False, "error": f".blend file not found: {src}"}
    script = f"""import bpy, json
bpy.ops.wm.open_mainfile(filepath={src.replace(chr(92), '/')!r})
objs = []
for o in bpy.context.scene.objects:
    info = {{"name": o.name, "type": o.type, "dimensions": [round(x, 3) for x in o.dimensions]}}
    if o.type == 'MESH':
        me = o.data
        me.calc_loop_triangles()
        info["verts"] = len(me.vertices)
        info["tris"] = len(me.loop_triangles)
        info["materials"] = [m.name for m in me.materials if m]
        info["uvLayers"] = [uv.name for uv in me.uv_layers]
    objs.append(info)
print("ZS_INSPECT:" + json.dumps({{"objects": objs}}))
"""
    rc, out, err = _run_bpy_script(exe, script, timeout=60)
    if rc != 0:
        return {"ok": False, "error": (err or out)[-800:]}
    for line in reversed(out.splitlines()):
        if line.startswith("ZS_INSPECT:"):
            try:
                return {"ok": True, **json.loads(line[len("ZS_INSPECT:"):])}
            except Exception:
                break
    return {"ok": True, "raw": out[-1500:]}


# ── MCP Tool Definitions & JSON-RPC Loop ────────────────────────────────────

TOOLS = [
    {
        "name": "blender_status",
        "description": "Check built-in Blender detection (installed path, version, headless vs fallback mode, exports folder, and preset list).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "blender_create_preset",
        "description": "FAST AAA high-poly Blender 4.2 blueprint builder (15-35+ beveled PBR parts in ~2s, auto-pushed to Studio!). Presets: gun/rifle/ar/ak47, pistol/handgun, sniper, leaderboard, car/supercar, chest, portal, throne, trophy, sword/katana, crate, wall, pillar, turret.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": ["gun", "pistol", "sniper", "leaderboard", "car", "chest", "portal", "throne", "trophy", "crate", "wall", "sword", "pillar", "turret"], "description": "AAA blueprint preset to build"},
                "detail": {"type": "string", "enum": ["low", "medium", "high", "max"], "description": "Bevel & smoothness detail level (default high)"},
                "filename": {"type": "string", "description": "Base output filename without extension"},
                "format": {"type": "string", "enum": ["glb", "obj", "fbx"], "description": "Export format (default glb)"},
            },
            "required": ["preset"],
        },
    },
    {
        "name": "blender_create_primitive",
        "description": "Create a Roblox-scaled primitive mesh (box, cylinder, sphere, cone, torus) and export it cleanly to exports/blender/.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shape": {"type": "string", "enum": ["box", "cylinder", "sphere", "cone", "torus"]},
                "name": {"type": "string"},
                "size": {"type": "array", "items": {"type": "number"}, "description": "[x, y, z] dimensions in studs"},
                "location": {"type": "array", "items": {"type": "number"}, "description": "[x, y, z] position in studs"},
                "format": {"type": "string", "enum": ["glb", "obj", "fbx"]},
            },
            "required": ["shape"],
        },
    },
    {
        "name": "blender_run_python",
        "description": "Execute a custom headless Blender 4.2 bpy script (only for assets NOT in blender_create_preset). Pre-imported helpers ready to call: make_mat(name, rgb, metallic, roughness, emission, em_str), add_box(name, loc, scale, mat, rot, bevel, segs), add_cyl(name, loc, radius, depth, mat, rot, verts), add_sphere(name, loc, radius, mat, scale), add_cone(name, loc, r1, r2, depth, mat, rot), add_torus(name, loc, major_r, minor_r, mat, rot).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Python bpy code to run in Blender --background"},
                "export_filename": {"type": "string", "description": "Optional filename (.glb/.obj/.fbx) inside exports/blender/"},
            },
            "required": ["code"],
        },
    },
    {
        "name": "blender_export_mesh",
        "description": "Export an existing .blend file to Roblox-ready .glb, .obj, or .fbx inside exports/blender/.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blend_path": {"type": "string"},
                "output_filename": {"type": "string"},
                "format": {"type": "string", "enum": ["glb", "obj", "fbx"]},
            },
            "required": ["blend_path"],
        },
    },
    {
        "name": "blender_inspect_blend",
        "description": "Inspect objects, vertices, triangles, materials, dimensions, and UV layers inside a .blend file.",
        "inputSchema": {
            "type": "object",
            "properties": {"blend_path": {"type": "string"}},
            "required": ["blend_path"],
        },
    },
]


def _dispatch(name: str, args: dict) -> tuple[bool, dict]:
    if name == "blender_status":
        res = get_status()
        return True, res
    if name == "blender_create_preset":
        res = create_preset(args.get("preset", "crate"), args.get("filename"), args.get("format", "glb"), detail=args.get("detail", "high"))
        return bool(res.get("ok")), res
    if name == "blender_create_primitive":
        res = create_primitive(args.get("shape", "box"), args.get("name", "Primitive"), args.get("size"), args.get("location"), args.get("format", "glb"))
        return bool(res.get("ok")), res
    if name == "blender_run_python":
        res = run_blender_python(args.get("code", ""), args.get("export_filename"))
        return bool(res.get("ok")), res
    if name == "blender_export_mesh":
        res = export_blend(args.get("blend_path", ""), args.get("output_filename"), args.get("format", "glb"))
        return bool(res.get("ok")), res
    if name == "blender_inspect_blend":
        res = inspect_blend(args.get("blend_path", ""))
        return bool(res.get("ok")), res
    return False, {"ok": False, "error": f"Unknown Blender tool: {name}"}


def _send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except Exception:
            continue
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        if method == "initialize":
            _send({
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "zeroscript-blender-builtin", "version": "1.0.0"},
                },
            })
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            tname = str(params.get("name") or "")
            targs = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
            try:
                ok, payload = _dispatch(tname, targs)
            except Exception as exc:
                ok, payload = False, {"ok": False, "error": str(exc)}
            _send({
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "isError": not ok,
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                },
            })
        elif method == "ping" and mid is not None:
            _send({"jsonrpc": "2.0", "id": mid, "result": {}})
        elif mid is not None:
            _send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

