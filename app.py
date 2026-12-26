# SPDX-License-Identifier: GPL-3.0-or-later
"""ZeroScript Desktop App - zero-console bridge, tray, and Gradient Glass dashboard."""
import asyncio
import json
import mimetypes
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# pythonw.exe starts with sys.stdout / sys.stderr set to None; redirect safely
# before importing bridge so print() / sys.stdout.reconfigure never crash.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="replace")
if sys.stderr is None:
    try:
        _logs_dir = os.path.join(HERE, "logs")
        os.makedirs(_logs_dir, exist_ok=True)
        sys.stderr = open(os.path.join(_logs_dir, "app_error.log"), "a", encoding="utf-8", errors="replace")
    except Exception:
        sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")

import bridge  # noqa: E402
import blender_mcp  # noqa: E402
import asset_vault  # noqa: E402
import macos_extras  # noqa: E402
import skills_manager  # noqa: E402
import zeroscript_kit  # noqa: E402

bridge.EMBEDDED_MODE = True

UI_DIR = os.path.join(HERE, "app_ui")
EXT_DIR = os.path.join(HERE, "zeroscript-extension")
ICON_PATH = os.path.join(HERE, "assets", "brand.png")

AI_PROVIDERS = [
    {"id": "claude", "name": "Claude", "url": "https://claude.ai/new", "tag": "New · Coding", "category": "Coding", "vision": True, "badge": "CL", "color": "#d97757", "desc": "Anthropic Claude for ultra-clean Luau architecture and multi-step UI edits."},
    {"id": "deepseek", "name": "DeepSeek", "url": "https://chat.deepseek.com/", "tag": "Recommended", "category": "Coding", "vision": True, "badge": "DS", "color": "#4f7cff", "desc": "Unified reasoning model with live screenshots and rock-solid command output."},
    {"id": "chatgpt", "name": "ChatGPT", "url": "https://chatgpt.com/", "tag": "Popular", "category": "Coding", "vision": False, "badge": "OA", "color": "#10a37f", "desc": "OpenAI GPT-5/o-series with CodeMirror reading, amnesia recovery, and persistence."},
    {"id": "gemini", "name": "Google Gemini", "url": "https://gemini.google.com/app", "tag": "Vision", "category": "Vision", "vision": True, "badge": "GM", "color": "#60a5fa", "desc": "Multimodal Gemini with Studio screenshots and automatic prompt refresh."},
    {"id": "aistudio", "name": "Google AI Studio", "url": "https://aistudio.google.com/prompts/new_chat", "tag": "New · Free Pro", "category": "Coding", "vision": True, "badge": "AS", "color": "#4285f4", "desc": "Free Gemini 2.5 Pro/Flash in Google AI Studio with huge context and Studio vision."},
    {"id": "grok", "name": "Grok", "url": "https://grok.com/", "tag": "New · Fast", "category": "Fast", "vision": True, "badge": "GK", "color": "#e5e7eb", "desc": "xAI Grok with fast streaming responses, vision screenshots, and Studio execution."},
    {"id": "mistral", "name": "Mistral Le Chat", "url": "https://chat.mistral.ai/", "tag": "New · Coding", "category": "Fast", "vision": True, "badge": "MS", "color": "#fb923c", "desc": "Fast Mistral coding & reasoning agent wired directly to Roblox Studio."},
    {"id": "kimi", "name": "Kimi", "url": "https://www.kimi.ai/", "tag": "Agentic", "category": "Coding", "vision": True, "badge": "KM", "color": "#38bdf8", "desc": "Moonshot AI with strong multi-step tool execution and vision support."},
    {"id": "glm", "name": "GLM (Z.ai)", "url": "https://chat.z.ai/", "tag": "Multimodal", "category": "Vision", "vision": True, "badge": "GL", "color": "#a78bfa", "desc": "Zhipu GLM with deep code understanding and vision capabilities."},
    {"id": "qwen", "name": "Qwen", "url": "https://chat.qwen.ai/", "tag": "Fast", "category": "Fast", "vision": True, "badge": "QW", "color": "#818cf8", "desc": "Alibaba Qwen with high-speed structured Luau & JSON tool output."},
    {"id": "arena", "name": "Arena", "url": "https://arena.ai/text/direct", "tag": "Multi-model", "category": "Multi-model", "vision": True, "badge": "AR", "color": "#f472b6", "desc": "Direct-mode access to top frontier models in one place (all Arena domains supported)."},
    {"id": "meta", "name": "Meta AI", "url": "https://www.meta.ai/", "tag": "Vision", "category": "Vision", "vision": True, "badge": "MA", "color": "#3b82f6", "desc": "Llama playground with image & Studio integration."},
    {"id": "hunyuan", "name": "Tencent Hunyuan", "url": "https://aistudio.tencent.ai/", "tag": "New · Hy4 Flash", "category": "Coding", "vision": True, "badge": "HY", "color": "#006eff", "desc": "Tencent Hy4 Flash with High reasoning mode and spacious Studio context."},
    {"id": "duckai", "name": "Duck.ai", "url": "https://duck.ai/", "tag": "Free · No Login", "category": "Multi-model", "vision": True, "badge": "DK", "color": "#de5833", "desc": "Zero-account anonymous access to GPT-6 Luna, Claude Haiku 5.5, Mistral Small 4 & Gemma 4."},
    {"id": "freebuff", "name": "Freebuff", "url": "https://freebuff.com/app", "tag": "Unlimited Coding", "category": "Coding", "vision": False, "badge": "FB", "color": "#14b8a6", "desc": "100% free coding workspace powered by DeepSeek V4.1 Flash with unlimited session usage."},
    {"id": "mimo", "name": "Xiaomi MiMo", "url": "https://aistudio.xiaomimimo.com/", "tag": "New · MiMo V2.6", "category": "Fast", "vision": False, "badge": "MM", "color": "#ff6900", "desc": "Xiaomi MiMo-V2.6-Pro & UltraSpeed chat studio with generous everyday capacity."},
    {"id": "deepai", "name": "DeepAI Chat", "url": "https://deepai.org/chat/deepseek-v4.1-flash", "tag": "DeepSeek", "category": "Fast", "vision": False, "badge": "DA", "color": "#34c791", "desc": "Open DeepSeek V4.1 Flash on DeepAI Chat."},
]

_bridge_loop = None
_bridge_ready = False
_http_server = None
_discord_rpc = None
_shutdown_requested = threading.Event()

_studio_cache = {"place": None, "placeName": None, "app": None, "proc": None, "ts": 0.0}
_studio_lock = threading.Lock()
_probe_done = threading.Condition(_studio_lock)
_probe_running = False

try:
    from PyQt6.QtCore import QTimer  # type: ignore
    from PyQt6.QtGui import QAction, QIcon  # type: ignore
    from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon  # type: ignore
    HAS_PYQT6 = True
except Exception:
    HAS_PYQT6 = False


def _run_studio_probe_sync(claimed=False):
    global _probe_running
    if not claimed:
        with _probe_done:
            if _probe_running:
                # A manual refresh can share a poll already in flight.
                _probe_done.wait_for(lambda: not _probe_running, timeout=25)
                return
            _probe_running = True
    try:
        st = bridge.probe_studio()
        proc = bridge._roblox_studio_app_running()
        with _studio_lock:
            _studio_cache["place"] = st.get("place")
            _studio_cache["app"] = st.get("app")
            _studio_cache["proc"] = proc
            _studio_cache["placeName"] = (st.get("placeName")
                if st.get("place") is True and st.get("app") is True and proc is not False else None)
            _studio_cache["ts"] = time.monotonic()
    except Exception:
        with _studio_lock:
            _studio_cache["placeName"] = None
    finally:
        with _probe_done:
            _probe_running = False
            _probe_done.notify_all()


def _maybe_refresh_studio_async():
    global _probe_running
    with _probe_done:
        ts = _studio_cache["ts"]
        if _probe_running or (ts and time.monotonic() - ts <= 4.0):
            return
        _probe_running = True
    try:
        threading.Thread(target=_run_studio_probe_sync, args=(True,), daemon=True).start()
    except RuntimeError:
        with _probe_done:
            _probe_running = False
            _probe_done.notify_all()


def _run_on_bridge_loop(coro, timeout=10.0):
    if _bridge_loop is None or not _bridge_loop.is_running():
        coro.close()
        return None
    try:
        fut = asyncio.run_coroutine_threadsafe(coro, _bridge_loop)
    except Exception:
        coro.close()
        return None
    try:
        return fut.result(timeout=timeout)
    except TimeoutError:
        fut.cancel()
        return None
    except Exception:
        return None


def _read_manifest_version():
    try:
        mpath = os.path.join(EXT_DIR, "manifest.json")
        if os.path.isfile(mpath):
            with open(mpath, "r", encoding="utf-8") as f:
                return str(json.load(f).get("version") or "")
    except Exception:
        pass
    return ""


def _build_diagnostics_payload():
    checks = []
    # 1. Local Bridge & WebSocket
    checks.append({
        "id": "bridge",
        "title": "Local WebSocket Bridge",
        "status": "ok" if _bridge_ready else "warn",
        "detail": f"Listening on ws://{bridge.HOST}:{bridge.PORT} ({len(bridge.clients)} connected browser tab(s))"
        if _bridge_ready else "Bridge thread starting up...",
    })

    # 2. Extension Version Match
    ext_ver = _read_manifest_version()
    ver_match = bool(ext_ver) and ext_ver == bridge.BRIDGE_VERSION
    checks.append({
        "id": "extension",
        "title": "Chrome Extension Folder",
        "status": "ok" if ver_match else "warn",
        "detail": f"zeroscript-extension v{ext_ver or '?'} matches bridge v{bridge.BRIDGE_VERSION}. Remember to click Reload (↻) in edge://extensions or chrome://extensions."
        if ver_match else f"Extension version ({ext_ver or 'missing'}) differs from bridge ({bridge.BRIDGE_VERSION}).",
    })

    # 3. StudioMCP.exe binary
    mcp_exe = bridge._current_studio_exe()
    checks.append({
        "id": "studiomcp",
        "title": "Roblox StudioMCP Binary",
        "status": "ok" if mcp_exe else "warn",
        "detail": str(mcp_exe) if mcp_exe else "StudioMCP.exe not found in default Roblox Versions directory.",
    })

    # 4. Port 13469 owner & Studio process
    proc_up = bridge._roblox_studio_app_running()
    owner = bridge._port_owner(bridge.STUDIO_MCP_PORT)
    if owner:
        pid, name, path = owner
        low_n = (name or "").lower()
        low_p = (path or "").lower()
        if "studiomcp" in low_n or "roblox" in low_n or "roblox" in low_p:
            checks.append({
                "id": "port13469",
                "title": f"Studio MCP Port ({bridge.STUDIO_MCP_PORT})",
                "status": "ok",
                "detail": f"Owned by {name} (PID {pid}). No port conflict detected.",
            })
        else:
            checks.append({
                "id": "port13469",
                "title": f"Studio MCP Port ({bridge.STUDIO_MCP_PORT})",
                "status": "fail",
                "detail": f"Conflict: port {bridge.STUDIO_MCP_PORT} is held by '{name}' (PID {pid}). Close that app or disable other Quick Connect clients.",
            })
    else:
        checks.append({
            "id": "port13469",
            "title": f"Studio MCP Port ({bridge.STUDIO_MCP_PORT})",
            "status": "warn",
            "detail": f"Port {bridge.STUDIO_MCP_PORT} is free (waiting for Studio / StudioMCP registration).",
        })

    # 5. Live Studio & Place status
    with _studio_lock:
        place = _studio_cache["place"]
        app_ok = _studio_cache["app"]
    tools_n = len(bridge.mgr.list_tools())
    if place is True and tools_n > 0:
        st_status = "ok"
        st_detail = f"Roblox Studio place attached and ready ({tools_n} live commands)."
    elif app_ok is True:
        st_status = "warn"
        st_detail = "Roblox Studio is connected, but no place is open."
    elif proc_up is True:
        st_status = "warn"
        st_detail = "Roblox Studio is running — open Assistant Settings > MCP Servers and toggle 'Enable Studio as MCP server'."
    else:
        st_status = "warn"
        st_detail = "Roblox Studio is not running yet."
    checks.append({
        "id": "studio",
        "title": "Roblox Studio Place Link",
        "status": st_status,
        "detail": st_detail,
    })

    # 6. Skills & Providers summary
    enabled_skills = sum(1 for sk in skills_manager.list_summary() if sk.get("enabled"))
    checks.append({
        "id": "skills",
        "title": "Agent Playbooks & Providers",
        "status": "ok" if enabled_skills > 0 else "warn",
        "detail": f"{enabled_skills} active skill playbook(s) synced across {len(AI_PROVIDERS)} AI providers.",
    })

    # 7. ZeroScript Toolkit summary
    mods_count = len(zeroscript_kit.list_modules())
    checks.append({
        "id": "toolkit",
        "title": "Luau 60-Gate Engine & Starter Modules",
        "status": "ok" if mods_count > 0 else "warn",
        "detail": f"{len(zeroscript_kit.GATES)} static gates, {mods_count} Luau modules, 12 genre style guides & {len(zeroscript_kit.memory_list())} memory record(s) ready.",
    })

    # 8. Built-in Blender 3D MCP
    bl = blender_mcp.get_status()
    checks.append({
        "id": "blender",
        "title": "Built-in Blender 3D MCP",
        "status": "ok" if bl.get("installed") else "warn",
        "detail": (
            f"{bl.get('version')} detected at {bl.get('path')} (headless .blend/.glb/.obj/.fbx export ready)."
            if bl.get("installed")
            else "Blender executable not detected yet — built-in pure-Python watertight .obj fallback generator is active."
        ),
    })

    return {
        "ok": True,
        "ts": time.strftime("%H:%M:%S"),
        "checks": checks,
    }


_MODEL_3D_RE = re.compile(
    r"\b(3d|model|mesh|prop|weapon|sword|crate|pillar|turret|statue|vehicle|car|gun|armor|helmet|shield|house|castle|tree|character|rig|blender|glb|obj|fbx|sculpt|asset|leaderboard|trophy|high[\s-]?poly|low[\s-]?poly|board|sign|booth|portal|pedestal|chest|furniture|chair|table|lamp|dragon|monster|boss|pet|npc|map|arena|lobby|island|shop|stand|kiosk|throne|arcade|machine)\b",
    re.I,
)


_SKILL_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "your", "have",
    "make", "create", "build", "use", "using", "need", "want", "please", "help",
    "roblox", "studio", "game", "new", "can", "will", "like", "just", "all",
    "high", "low", "very", "best", "good", "very", "give", "show", "some",
}


_ANIM_RE = re.compile(
    r"\b(anim|animate|animation|animations|animforge|slash|punch|kick|walk|run|idle|emote|rig|r6|r15|motor6d|keyframe|keyframesequence|moveset|combo|swing|attack|dash|flip|jump)\b",
    re.I,
)

_REASONING_PROFILES = {
    "instant": {
        "max_tokens": 2048,
        "temperature": 0.40,
        "effort": None,
        "max_skills": 2,
        "max_chars": 2400,
        "blender_goal": "FAST crisp build (prefer blender_create_preset if matching any AAA blueprint).",
    },
    "low": {
        "max_tokens": 3072,
        "temperature": 0.32,
        "effort": None,
        "max_skills": 3,
        "max_chars": 3400,
        "blender_goal": "Clean beveled multi-part build with PBR colors (use blender_create_preset when matching).",
    },
    "medium": {
        "max_tokens": 4096,
        "temperature": 0.28,
        "effort": "low",
        "max_skills": 4,
        "max_chars": 4800,
        "blender_goal": "Detailed hero build (12+ beveled parts, PBR materials, emissive trims — prefer blender_create_preset for instant AAA quality).",
    },
    "high": {
        "max_tokens": 6144,
        "temperature": 0.22,
        "effort": "medium",
        "max_skills": 5,
        "max_chars": 6800,
        "blender_goal": "HIGH-POLY AAA BUILD (16-30+ named parts, Bevel + smooth shading, recessed panels, metallic & emissive trims — use blender_create_preset(detail='high') when matching!).",
    },
    "max": {
        "max_tokens": 8192,
        "temperature": 0.18,
        "effort": "high",
        "max_skills": 6,
        "max_chars": 8800,
        "blender_goal": "MASTER-TIER AAA SHOWCASE BUILD (20-35+ layered named parts, Bevel + smooth shading, rich PBR + glowing accents — use blender_create_preset(detail='max') when matching!).",
    },
}


def _prompt_wants_animation(messages):
    for m in reversed(messages or []):
        if isinstance(m, dict) and m.get("role") == "user":
            txt = str(m.get("content") or "")
            return bool(_ANIM_RE.search(txt))
    return False


def _select_relevant_skills(user_text, skills_list, use_blender=False, max_skills=4, max_chars=4500):
    """Route the top relevant enabled skill playbooks into the AI prompt."""
    enabled = [s for s in (skills_list or []) if isinstance(s, dict) and s.get("enabled", True)]
    if not enabled:
        return "", []
    low_u = str(user_text or "").lower()
    wants_anim = bool(_ANIM_RE.search(low_u))
    wants_high = any(k in low_u for k in ("high poly", "high-poly", "detailed", "aaa", "pro ", "master", "leaderboard", "trophy"))
    tokens = {
        tok for tok in re.findall(r"[a-z0-9]{3,}", low_u)
        if tok not in _SKILL_STOPWORDS
    }
    scored = []
    for s in enabled:
        sid = str(s.get("id") or "")
        name = str(s.get("name") or "")
        tagline = str(s.get("tagline") or "")
        cat = str(s.get("category") or "")
        content = str(s.get("content") or "")
        hay = f"{sid} {name} {tagline} {cat}".lower()
        score = 0
        if sid == "game-asset-vault":
            if use_blender or any(k in low_u for k in ("asset", "model", "booth", "stand", "pet", "tree", "rock", "sign", "billboard", "portal", "pillar", "lamp", "prop", "map", "vault", "rbxl", "donate", "stone")):
                score += 130
        elif sid == "blender-3d-roblox-builds":
            if use_blender:
                score += 120
            else:
                continue
        elif sid == "animforge" and wants_anim:
            score += 120
        elif sid == "roblox-studio-master" and (use_blender or wants_anim or wants_high):
            score += 80
        elif s.get("mode") == "always":
            score += 6
        for tok in tokens:
            if tok in hay:
                score += 14 if tok in sid.lower() or tok in name.lower() else 6
            elif tok in content[:1200].lower():
                score += 2
        if use_blender and any(k in hay for k in ("blender", "3d", "mesh", "asset-pipeline", "world", "building")):
            score += 8
        if any(k in tokens for k in ("leaderboard", "gui", "hud", "menu", "ui")) and "ui" in hay:
            score += 10
        if score > 0 and content.strip():
            scored.append((score, s))
    scored.sort(key=lambda x: (-x[0], str(x[1].get("id") or "")))
    chosen = []
    seen_base = set()
    for _, s in scored:
        base = re.sub(r"^rsk-", "", str(s.get("id") or "").lower())
        if base in seen_base:
            continue
        seen_base.add(base)
        chosen.append(s)
        if len(chosen) >= max_skills:
            break
    if not chosen and use_blender:
        bl = [s for s in enabled if s.get("id") == "blender-3d-roblox-builds" and s.get("content")]
        chosen = bl[:1]
    blocks = []
    used_ids = []
    budget = max_chars
    for s in chosen:
        if budget < 300:
            break
        per_cap = min(budget, 1800 if s.get("id") == "blender-3d-roblox-builds" else 1100)
        body = str(s.get("content") or "").strip()[:per_cap]
        blocks.append(f"[Skill Playbook: {s.get('name') or s.get('id')}]\n{body}")
        used_ids.append(str(s.get("id") or ""))
        budget -= len(body)
    return "\n\n".join(blocks), used_ids


def _prompt_wants_3d_model(messages):
    for m in reversed(messages or []):
        if isinstance(m, dict) and m.get("role") == "user":
            txt = str(m.get("content") or "")
            return bool(_MODEL_3D_RE.search(txt))
    return False


# ── Token Usage Tracking & Token Saver (persistent token_usage.json) ────────
_token_lock = threading.Lock()
_TOKEN_USAGE_PATH = os.path.join(HERE, "token_usage.json")
_DEFAULT_TOKEN_CONFIG = {
    "tokenSaver": True,
    "dailyLimit": 250000,
    "weeklyLimit": 1500000,
    "monthlyLimit": 5000000,
    "enforceLimit": False,
}


def _estimate_tokens(text):
    if not text:
        return 0
    return max(1, (len(str(text)) + 3) // 4)


def _load_token_store():
    try:
        if os.path.isfile(_TOKEN_USAGE_PATH):
            with open(_TOKEN_USAGE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg = dict(_DEFAULT_TOKEN_CONFIG)
                if isinstance(data.get("config"), dict):
                    cfg.update(data["config"])
                entries = data.get("entries") if isinstance(data.get("entries"), list) else []
                return {"config": cfg, "entries": entries}
    except Exception:
        pass
    return {"config": dict(_DEFAULT_TOKEN_CONFIG), "entries": []}


def _save_token_store(store):
    store["entries"] = (store.get("entries") or [])[-5000:]
    tmp = _TOKEN_USAGE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2)
    os.replace(tmp, _TOKEN_USAGE_PATH)


def _get_token_summary(store=None):
    import datetime
    if store is None:
        with _token_lock:
            store = _load_token_store()
    cfg = dict(_DEFAULT_TOKEN_CONFIG)
    cfg.update(store.get("config") or {})
    entries = store.get("entries") or []
    now_dt = datetime.datetime.now()
    today_str = now_dt.strftime("%Y-%m-%d")
    today_date = now_dt.date()

    today_tokens = 0
    week_tokens = 0
    month_tokens = 0
    saved_total = 0

    daily_map = {}
    monthly_map = {}
    by_model = {}

    for e in entries:
        if not isinstance(e, dict):
            continue
        ds = str(e.get("date") or "")
        tot = int(e.get("totalTokens") or 0)
        pt = int(e.get("promptTokens") or 0)
        ct = int(e.get("completionTokens") or 0)
        sv = int(e.get("savedEstimate") or 0)
        saved_total += sv
        try:
            ed = datetime.date.fromisoformat(ds)
        except Exception:
            ed = None
        if ds == today_str:
            today_tokens += tot
        if ed is not None:
            delta = (today_date - ed).days
            if 0 <= delta < 7:
                week_tokens += tot
            if 0 <= delta < 30:
                month_tokens += tot
        if ds:
            d_b = daily_map.setdefault(ds, {"tokens": 0, "saved": 0})
            d_b["tokens"] += tot
            d_b["saved"] += sv
            ym = ds[:7]
            m_b = monthly_map.setdefault(ym, {"tokens": 0, "saved": 0})
            m_b["tokens"] += tot
            m_b["saved"] += sv
        prov = str(e.get("provider") or "unknown")
        mdl = str(e.get("model") or "default")
        mk = (prov, mdl)
        mb = by_model.setdefault(mk, {
            "provider": prov,
            "model": mdl,
            "requests": 0,
            "promptTokens": 0,
            "completionTokens": 0,
            "totalTokens": 0,
            "savedEstimate": 0,
        })
        mb["requests"] += 1
        mb["promptTokens"] += pt
        mb["completionTokens"] += ct
        mb["totalTokens"] += tot
        mb["savedEstimate"] += sv

    daily_series = []
    for i in range(13, -1, -1):
        d = today_date - datetime.timedelta(days=i)
        ds = d.isoformat()
        b = daily_map.get(ds, {"tokens": 0, "saved": 0})
        daily_series.append({"date": ds, "label": d.strftime("%b %d"), "tokens": b["tokens"], "saved": b["saved"]})

    weekly_series = []
    for w in range(7, -1, -1):
        end_d = today_date - datetime.timedelta(days=w * 7)
        start_d = end_d - datetime.timedelta(days=6)
        w_tok = 0
        w_sav = 0
        for cur_i in range(7):
            cds = (start_d + datetime.timedelta(days=cur_i)).isoformat()
            cb = daily_map.get(cds)
            if cb:
                w_tok += cb["tokens"]
                w_sav += cb["saved"]
        weekly_series.append({
            "label": f"{start_d.strftime('%b %d')}",
            "date": start_d.isoformat(),
            "tokens": w_tok,
            "saved": w_sav,
        })

    monthly_series = []
    cur_y, cur_m = today_date.year, today_date.month
    for off in range(5, -1, -1):
        m_total = (cur_y * 12 + (cur_m - 1)) - off
        yy, mm = divmod(m_total, 12)
        mm += 1
        ym = f"{yy:04d}-{mm:02d}"
        lbl = datetime.date(yy, mm, 1).strftime("%b %y")
        mb = monthly_map.get(ym, {"tokens": 0, "saved": 0})
        monthly_series.append({"month": ym, "label": lbl, "tokens": mb["tokens"], "saved": mb["saved"]})

    model_rows = sorted(by_model.values(), key=lambda x: x["totalTokens"], reverse=True)
    return {
        "ok": True,
        "config": cfg,
        "today": today_tokens,
        "week": week_tokens,
        "month": month_tokens,
        "savedTotal": saved_total,
        "totalRequests": len(entries),
        "dailySeries": daily_series,
        "weeklySeries": weekly_series,
        "monthlySeries": monthly_series,
        "byModel": model_rows,
    }


def _record_token_usage(provider, model, prompt_tokens, completion_tokens, total_tokens=0, saved_estimate=0):
    import datetime
    pt = max(0, int(prompt_tokens or 0))
    ct = max(0, int(completion_tokens or 0))
    tt = max(0, int(total_tokens or (pt + ct)))
    if tt == 0 and (pt or ct):
        tt = pt + ct
    sv = max(0, int(saved_estimate or 0))
    with _token_lock:
        store = _load_token_store()
        store["entries"].append({
            "ts": int(time.time()),
            "date": datetime.datetime.now().strftime("%Y-%m-%d"),
            "provider": str(provider or "unknown"),
            "model": str(model or "default"),
            "promptTokens": pt,
            "completionTokens": ct,
            "totalTokens": tt,
            "savedEstimate": sv,
        })
        _save_token_store(store)
        return _get_token_summary(store)


def _trim_messages_for_token_saver(raw_msgs, enabled=True):
    """Trim old turns & clip huge historical tool outputs. Returns (trimmed, saved_tokens_est)."""
    if not enabled:
        return list(raw_msgs), 0
    raw_chars = sum(len(str(m.get("content") or "")) for m in raw_msgs if isinstance(m, dict))
    # Keep last 10 messages (always preserve the latest user prompt)
    trimmed = [dict(m) for m in raw_msgs[-10:] if isinstance(m, dict)]
    for i, m in enumerate(trimmed):
        if m.get("role") == "tool" and i < len(trimmed) - 1:
            txt = str(m.get("content") or "")
            if len(txt) > 2500:
                m["content"] = txt[:1800] + "\n...[truncated for token savings]...\n" + txt[-500:]
    new_chars = sum(len(str(m.get("content") or "")) for m in trimmed)
    saved = max(0, (raw_chars - new_chars) // 4)
    return trimmed, saved


# ── Google Antigravity (`agy` CLI & MCP config) ─────────────────────────────
_ANTIGRAVITY_MODELS = [
    "Gemini Helium (High)",
    "Gemini Helium (Medium)",
    "Gemini Neon (High)",
    "Gemini Carbon (High)",
    "Gemini Hydrogen (High)",
    "Orchestrator (Neon)",
]


def _find_agy_binary():
    for name in ("agy", "agy.cmd", "agy.exe"):
        found = shutil.which(name)
        if found:
            return found
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
    appdata = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
    candidates = [
        os.path.join(local, "agy", "bin", "agy.exe"),
        os.path.join(local, "agy", "bin", "agy.cmd"),
        os.path.join(home, ".agy", "bin", "agy.exe"),
        os.path.join(home, ".agy", "bin", "agy"),
        os.path.join(local, "Programs", "Antigravity", "agy.exe"),
        os.path.join(local, "Programs", "Antigravity", "resources", "bin", "agy.exe"),
        os.path.join(home, ".local", "bin", "agy.exe"),
        os.path.join(home, ".local", "bin", "agy"),
        os.path.join(appdata, "npm", "agy.cmd"),
        os.path.join(home, ".gemini", "antigravity", "bin", "agy.exe"),
        os.path.join(home, ".gemini", "antigravity", "bin", "agy"),
        "/opt/homebrew/bin/agy",
        "/usr/local/bin/agy",
        "/Applications/Antigravity.app/Contents/MacOS/agy",
        "/Applications/Antigravity.app/Contents/Resources/bin/agy",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def _map_antigravity_cli_flags(model_name):
    trimmed = str(model_name or "").strip()
    if not trimmed:
        return None, None
    low = trimmed.lower()
    mapping = {
        "gemini helium (high)": ("gemini-helium", "high"),
        "gemini helium (medium)": ("gemini-helium", "medium"),
        "gemini helium (low)": ("gemini-helium", "low"),
        "gemini neon (high)": ("gemini-4-neon", "high"),
        "gemini carbon (high)": ("gemini-4-carbon", "high"),
        "gemini hydrogen (high)": ("gemini-4-hydrogen", "high"),
    }
    if low in mapping:
        return mapping[low]
    if "orchestrator" in low:
        return None, None
    if " " not in trimmed and "(" not in trimmed and ")" not in trimmed:
        return trimmed, None
    return None, None


def _agy_install_command():
    return (
        "irm https://antigravity.google/cli/install.ps1 | iex"
        if os.name == "nt"
        else "curl -fsSL https://antigravity.google/cli/install.sh | bash"
    )


def _resolve_gemini_fallback_key(explicit_key=""):
    ek = str(explicit_key or "").strip()
    if ek:
        return ek
    cfg_path = os.path.join(HERE, "chat_config.json")
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f) or {}
            for p in (cfg.get("profiles") or []):
                if not isinstance(p, dict):
                    continue
                if str(p.get("kind") or "").strip().lower() in ("gemini", "google"):
                    ak = str(p.get("apiKey") or "").strip()
                    if ak:
                        return ak
        except Exception:
            pass
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = str(os.environ.get(env_name) or "").strip()
        if val:
            return val
    return ""


def _antigravity_mcp_config_path():
    return os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "mcp_config.json")


def _get_antigravity_status():
    bin_path = _find_agy_binary()
    cfg_path = _antigravity_mcp_config_path()
    configured = False
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            srvs = (data or {}).get("mcpServers") or {}
            configured = bool("zeroscript-blender" in srvs or "zeroscript-roblox" in srvs)
        except Exception:
            configured = False
    return {
        "ok": True,
        "installed": bool(bin_path),
        "binaryPath": bin_path or "",
        "mcpConfigured": configured,
        "mcpConfigPath": cfg_path,
        "hasGeminiKey": bool(_resolve_gemini_fallback_key("")),
        "installCommand": _agy_install_command(),
        "models": list(_ANTIGRAVITY_MODELS),
    }


def _install_antigravity_mcp():
    cfg_path = _antigravity_mcp_config_path()
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    data = {}
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers
    py_exe = sys.executable or "python"
    blender_script = os.path.join(HERE, "blender_mcp.py")
    servers["zeroscript-blender"] = {
        "command": py_exe,
        "args": [blender_script],
    }
    bridge_script = os.path.join(HERE, "bridge.py")
    if os.path.isfile(bridge_script):
        servers["zeroscript-roblox"] = {
            "command": py_exe,
            "args": [bridge_script],
        }
    tmp = cfg_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, cfg_path)
    return _get_antigravity_status()


def _parse_agy_json_error(rc, out, err):
    try:
        parsed = json.loads(out)
        if isinstance(parsed, dict):
            if str(parsed.get("status") or "").lower() == "error" or str(parsed.get("error") or "").strip():
                return str(parsed.get("error") or err or "unknown error").strip()
    except Exception:
        pass
    if rc != 0 and not out:
        return err or f"exit code {rc}"
    return None


def _run_antigravity_turn(prompt_text, model_name, gemini_api_key="", max_tokens=2048):
    agy_bin = _find_agy_binary()
    if agy_bin:
        cli_model, cli_effort = _map_antigravity_cli_flags(model_name)
        def _exec(m, ef):
            cmd = [agy_bin, "-p", prompt_text, "--output-format", "json"]
            if m:
                cmd.extend(["--model", m])
            if ef:
                cmd.extend(["--effort", ef])
            kw = {
                "capture_output": True,
                "text": True,
                "timeout": 120,
                "encoding": "utf-8",
                "errors": "replace",
            }
            if os.name == "nt":
                kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            return subprocess.run(cmd, **kw)
        proc = _exec(cli_model, cli_effort)
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        err_msg = _parse_agy_json_error(proc.returncode, out, err)
        if err_msg and cli_model and any(k in err_msg.lower() for k in ("model", "invalid", "unknown", "unavailable", "plan")):
            proc = _exec(None, None)
            out = (proc.stdout or "").strip()
            err = (proc.stderr or "").strip()
            err_msg = _parse_agy_json_error(proc.returncode, out, err)
        if err_msg:
            if any(k in err_msg.lower() for k in ("auth", "sign in", "login", "credential")):
                return {"ok": False, "error": "Antigravity CLI needs sign-in. Open a terminal, run `agy`, sign in with Google once, then retry."}
            return {"ok": False, "error": f"Antigravity CLI error: {err_msg}"}
        text_out = out
        usage = {}
        try:
            parsed = json.loads(out)
            if isinstance(parsed, dict):
                text_out = str(
                    parsed.get("result")
                    or parsed.get("response")
                    or parsed.get("text")
                    or parsed.get("content")
                    or parsed.get("message")
                    or out
                )
                u = parsed.get("usage")
                if isinstance(u, dict):
                    pt = int(u.get("prompt_tokens") or u.get("input_tokens") or 0)
                    ct = int(u.get("completion_tokens") or u.get("output_tokens") or 0)
                    usage = {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": int(u.get("total_tokens") or (pt + ct))}
        except Exception:
            pass
        if not usage:
            pt = _estimate_tokens(prompt_text)
            ct = _estimate_tokens(text_out)
            usage = {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct}
        clean_text, fb_calls = macos_extras._extract_fallback_commands(text_out)
        return {
            "ok": True,
            "content": clean_text,
            "toolCalls": fb_calls,
            "model": model_name or "Gemini Helium (High)",
            "usage": usage,
        }
    resolved_key = _resolve_gemini_fallback_key(gemini_api_key)
    if resolved_key:
        gem_model = "gemini-2.5-pro" if any(k in (model_name or "").lower() for k in ("neon", "carbon", "orchestrator")) else "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{gem_model}:generateContent"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
            "generationConfig": {"maxOutputTokens": int(max_tokens or 2048)},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": resolved_key},
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        parts = (((data.get("candidates") or [{}])[0]).get("content") or {}).get("parts") or []
        raw_text = "\n".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text"))
        meta = data.get("usageMetadata") or {}
        pt = int(meta.get("promptTokenCount") or _estimate_tokens(prompt_text))
        ct = int(meta.get("candidatesTokenCount") or _estimate_tokens(raw_text))
        clean_text, fb_calls = macos_extras._extract_fallback_commands(raw_text)
        return {
            "ok": True,
            "content": clean_text,
            "toolCalls": fb_calls,
            "model": gem_model,
            "usage": {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": int(meta.get("totalTokenCount") or (pt + ct))},
        }
    install_cmd = _agy_install_command()
    shell_name = "PowerShell" if os.name == "nt" else "your terminal"
    return {
        "ok": False,
        "error": (
            f"Antigravity CLI (agy) isn't installed yet (the Antigravity Desktop App does not include the standalone agy CLI).\n\n"
            f"3 quick ways to fix:\n"
            f"1. Instant (zero setup): Click the model pill below and switch to ZeroScript · Free Auto — works with Roblox Studio & Blender immediately.\n"
            f"2. Use Antigravity CLI: Run `{install_cmd}` in {shell_name}, run `agy` once to sign in with Google, then retry.\n"
            f"3. Use a free Gemini API key: Click ✎ below, pick Google Gemini, paste your key from aistudio.google.com, and Save."
        ),
    }


def _blender_live_summary():
    st = blender_mcp._read_live_state()
    return {
        "status": st.get("status") or "idle",
        "step": st.get("step") or "",
        "preset": st.get("preset") or "",
        "updatedAt": st.get("updatedAt") or 0,
        "triangles": st.get("triangles") or 0,
    }


def _build_status_payload(force_probe=False):
    if force_probe:
        _run_studio_probe_sync()
    else:
        _maybe_refresh_studio_async()

    with _studio_lock:
        st_snap = {
            "place": _studio_cache["place"],
            "app": _studio_cache["app"],
            "proc": _studio_cache["proc"],
            "placeName": (_studio_cache["placeName"] if _bridge_ready and
                          time.monotonic() - _studio_cache["ts"] < 12 else None),
        }

    servers = []
    for sid, client in bridge.mgr.clients.copy().items():
        servers.append({
            "id": sid,
            "alive": client.is_alive(),
            "tools": len(client.tools_cache or []),
            "command": client.command or "",
            "args": list(client.args or []),
            "startError": client.start_error,
            "lastExit": client.last_exit,
        })

    tools = []
    for t in bridge.mgr.list_tools():
        tools.append({
            "name": t.get("name", ""),
            "server": t.get("server", "roblox"),
            "description": (t.get("description") or "").split("\n")[0].strip(),
        })

    settings_obj = skills_manager.load_settings()
    d_cid = (settings_obj.get("discordClientId") or "").strip() or macos_extras.DEFAULT_DISCORD_CLIENT_ID
    return {
        "ok": True,
        "bridge": {
            "online": _bridge_ready,
            "host": bridge.HOST,
            "port": bridge.PORT,
            "clients": len(bridge.clients),
            "version": bridge.BRIDGE_VERSION,
            "extensionVersion": _read_manifest_version(),
            "uptime": max(0, int(time.time() - bridge.START_TIME)),
        },
        "studio": st_snap,
        "discord": {
            "enabled": settings_obj.get("discordRpc", True) is not False,
            "configured": bool(d_cid and d_cid.isdigit()),
            "connected": bool(_discord_rpc and _discord_rpc.connected),
        },
        "servers": servers,
        "tools": tools,
        "skills": skills_manager.list_summary(),
        "presets": skills_manager.list_presets(),
        "starterPrompts": skills_manager.BUILTIN_STARTER_PROMPTS,
        "activityStats": bridge.get_activity().get("stats", {}),
        "blenderLive": _blender_live_summary(),
        "toolkit": {
            "gates": len(zeroscript_kit.GATES),
            "modules": len(zeroscript_kit.list_modules()),
            "genres": 12,
            "recovery": 12,
            "memoryCount": len(zeroscript_kit.memory_list()),
        },
        "providers": AI_PROVIDERS,
        "settings": settings_obj,
        "paths": {
            "root": HERE,
            "extension": EXT_DIR,
            "skills": skills_manager.SKILLS_DIR,
            "modules": os.path.join(HERE, "luau_modules"),
            "logs": bridge.LOGS_DIR,
        },
        "trayAvailable": HAS_PYQT6,
    }


def _find_app_browser():
    if sys.platform == "darwin":
        mac_apps = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            os.path.expanduser("~/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"),
            os.path.expanduser("~/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ]
        for path in mac_apps:
            if os.path.isfile(path):
                return path
        return None
    candidates = [
        shutil.which("msedge"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        shutil.which("chrome"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("LocalAppData", ""), "Google", "Chrome", "Application", "chrome.exe"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def open_app_window(url):
    browser = _find_app_browser()
    if browser:
        base_dir = (
            os.path.expanduser("~/Library/Application Support/ZeroScript")
            if sys.platform == "darwin"
            else (os.environ.get("LOCALAPPDATA") or HERE)
        )
        profile_dir = os.path.join(base_dir, "ZeroScriptAppProfile")
        os.makedirs(profile_dir, exist_ok=True)
        cmd = [
            browser,
            f"--app={url}",
            "--window-size=1360,860",
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
        ]
        try:
            subprocess.Popen(cmd, cwd=HERE)
            return True
        except Exception:
            pass
    try:
        webbrowser.open(url)
        return True
    except Exception:
        return False


def _open_folder(which):
    mapping = {
        "skills": skills_manager.SKILLS_DIR,
        "modules": os.path.join(HERE, "luau_modules"),
        "icons": os.path.join(HERE, "ui_icons"),
        "logs": bridge.LOGS_DIR,
        "extension": EXT_DIR,
        "audiolab": os.path.join(HERE, "audiolab"),
        "blender": blender_mcp.EXPORTS_DIR,
        "vault": asset_vault.GAME_ASSETS_DIR,
        "game_assets": asset_vault.GAME_ASSETS_DIR,
        "root": HERE,
    }
    target = mapping.get(which)
    if not target:
        return False, f"unknown folder '{which}'"
    os.makedirs(target, exist_ok=True)
    try:
        if sys.platform == "win32":
            os.startfile(target)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
        return True, None
    except Exception as e:
        return False, str(e)


def request_shutdown():
    _shutdown_requested.set()
    if _discord_rpc is not None:
        try:
            _discord_rpc.stop()
        except Exception:
            pass
    for c in list(bridge.mgr.clients.values()):
        try:
            c.stop()
        except Exception:
            pass
    if _http_server is not None:
        threading.Thread(target=_http_server.shutdown, daemon=True).start()


class AppHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        return  # Keep logs clean

    def _send_bytes(self, code, data, content_type):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(code, body, "application/json; charset=utf-8")

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = 0
        if length <= 0 or length > 2 * 1024 * 1024:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8", errors="replace"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _serve_file(self, path):
        if not os.path.isfile(path):
            self._send_json(404, {"ok": False, "error": "not found"})
            return
        ctype, _ = mimetypes.guess_type(path)
        if path.endswith(".js"):
            ctype = "application/javascript; charset=utf-8"
        elif path.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif path.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        elif path.endswith(".webp"):
            ctype = "image/webp"
        elif not ctype:
            ctype = "application/octet-stream"
        with open(path, "rb") as f:
            self._send_bytes(200, f.read(), ctype)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            return self._serve_file(os.path.join(UI_DIR, "index.html"))
        if path == "/styles.css":
            return self._serve_file(os.path.join(UI_DIR, "styles.css"))
        ui_assets = {"/workspace.js": "workspace.js", "/workspace.css": "workspace.css",
                     "/logos.js": "logos.js",
                     "/brand.png": "brand.png", "/ui-font.woff2": "ui-font.woff2",
                     "/doomsday-background.webp": "doomsday-background.webp",
                     "/tour.js": "tour.js", "/tour.css": "tour.css",
                     "/prompt-search.js": "prompt-search.js", "/prompt-search.css": "prompt-search.css"}
        if path in ui_assets:
            return self._serve_file(os.path.join(UI_DIR, ui_assets[path]))
        if path == "/app.js":
            return self._serve_file(os.path.join(UI_DIR, "app.js"))
        if path == "/vfx.js":
            return self._serve_file(os.path.join(UI_DIR, "vfx.js"))
        if path == "/icon.png":
            return self._serve_file(ICON_PATH)

        if path == "/api/status":
            return self._send_json(200, _build_status_payload(force_probe=False))

        if path == "/api/logs":
            with bridge.LOG_LOCK:
                logs_copy = list(bridge.LOG_BUFFER)
            return self._send_json(200, {"ok": True, "logs": logs_copy})

        if path == "/api/skills":
            return self._send_json(200, {"ok": True, "skills": skills_manager.list_skills(include_content=True)})

        if path == "/api/blender/status":
            return self._send_json(200, blender_mcp.get_status())

        if path == "/api/blender/live":
            return self._send_json(200, blender_mcp.get_live_state())

        if path == "/api/vault/status":
            return self._send_json(200, asset_vault.list_packs())

        if path == "/api/blender/install/status":
            return self._send_json(200, blender_mcp.get_install_state())

        if path == "/api/antigravity/status":
            return self._send_json(200, _get_antigravity_status())

        if path == "/api/tokens/usage":
            return self._send_json(200, _get_token_summary())

        if path == "/api/settings":
            return self._send_json(200, {"ok": True, "settings": skills_manager.load_settings()})

        if path == "/api/chat/profiles":
            try:
                return self._send_json(200, macos_extras.handle_chat_profiles(HERE, {"action": "get"}))
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

        if path == "/api/activity":
            return self._send_json(200, {"ok": True, **bridge.get_activity()})

        if path == "/api/diagnostics":
            return self._send_json(200, _build_diagnostics_payload())

        if path == "/api/auth/status":
            ap = os.path.join(HERE, "auth_profile.json")
            try:
                prof = json.load(open(ap, "r", encoding="utf-8"))
            except Exception:
                prof = {"signedIn": False, "provider": "", "name": "", "email": "", "picture": "", "clientId": ""}
            return self._send_json(200, {"ok": True, "profile": prof})

        if path == "/api/icons":
            cat_path = os.path.join(HERE, "ui_icons", "catalog.json")
            try:
                with open(cat_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                icons = data.get("icons") or []
                return self._send_json(200, {"ok": True, "total": len(icons), "icons": icons})
            except Exception:
                return self._send_json(200, {"ok": True, "total": 0, "icons": []})

        if path.startswith("/ui_icons/"):
            rel = path[len("/ui_icons/"):]
            if ".." in rel or rel.startswith("/"):
                return self._send_json(400, {"ok": False, "error": "invalid path"})
            return self._serve_file(os.path.join(HERE, "ui_icons", *rel.split("/")))

        if path == "/api/updater/check":
            try:
                req = urllib.request.Request(
                    "https://api.github.com/repos/developsfrosty-byte/ZeroScript-Free/releases/latest",
                    headers={"Accept": "application/vnd.github+json", "User-Agent": "ZeroScript-Updater/2.0"},
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    rel = json.loads(resp.read().decode("utf-8", errors="replace"))
                tag = str(rel.get("tag_name") or "")
                cur = "2.3.1"
                def _sv(v):
                    p = v.lstrip("vV").split("-", 1)[0].split(".")
                    return tuple(int(x) if x.isdigit() else 0 for x in (p + ["0", "0", "0"])[:3])
                return self._send_json(200, {
                    "ok": True,
                    "currentVersion": cur,
                    "latestVersion": tag,
                    "updateAvailable": bool(tag) and _sv(tag) > _sv(cur),
                    "releaseName": rel.get("name") or tag,
                    "htmlUrl": rel.get("html_url") or "https://github.com/developsfrosty-byte/ZeroScript-Free/releases",
                })
            except Exception as exc:
                return self._send_json(200, {"ok": False, "currentVersion": "2.3.1", "updateAvailable": False, "error": str(exc)})

        if path == "/api/toolkit/summary":
            sg = zeroscript_kit.get_style_guide()
            bug = zeroscript_kit.diagnose_bug("")
            return self._send_json(200, {
                "ok": True,
                "gates": zeroscript_kit.list_gates(),
                "demoLuau": zeroscript_kit.DEMO_BUGGY_LUAU,
                "modules": zeroscript_kit.list_modules(include_code=True),
                "styles": sg.get("vocabulary") or {},
                "genres": sg.get("genres") or [],
                "antiSlop": sg.get("antiSlop") or "",
                "recovery": bug.get("recovery") or [],
                "apiNotes": bug.get("apiNotes") or [],
                "memory": zeroscript_kit.memory_list(include_superseded=False),
            })

        if path == "/api/toolkit/modules":
            qs = urlparse(self.path).query
            mid = ""
            for part in qs.split("&"):
                if part.startswith("id="):
                    mid = part[3:]
                    break
            if mid:
                m = zeroscript_kit.get_module(mid)
                if not m:
                    return self._send_json(404, {"ok": False, "error": f"module '{mid}' not found"})
                return self._send_json(200, {"ok": True, "module": m})
            return self._send_json(200, {"ok": True, "modules": zeroscript_kit.list_modules(include_code=True)})

        if path == "/api/toolkit/memory":
            return self._send_json(200, {"ok": True, "records": zeroscript_kit.memory_list(include_superseded=False)})

        return self._send_json(404, {"ok": False, "error": f"unknown route: {path}"})

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json()

        if path == "/api/refresh":
            try:
                bridge.mgr.list_tools(True)
            except Exception as e:
                bridge.log(f"manual refresh error: {e}", "yl")
            _run_on_bridge_loop(bridge.broadcast_status(), timeout=8.0)
            return self._send_json(200, _build_status_payload(force_probe=True))

        if path == "/api/restart_mcp":
            sid = body.get("server")
            if sid is not None:
                if not isinstance(sid, str) or not sid.strip():
                    return self._send_json(400, {"ok": False, "error": "invalid server id"})
                sid = sid.strip()
            try:
                bridge.mgr.restart(sid)
                _run_on_bridge_loop(bridge.broadcast_status(), timeout=8.0)
                return self._send_json(200, {"ok": True, **_build_status_payload(force_probe=True)})
            except ValueError as e:
                return self._send_json(400, {"ok": False, "error": str(e)})
            except Exception as e:
                return self._send_json(500, {"ok": False, "error": str(e)})

        if path == "/api/servers/add":
            sid = body.get("server_id") or body.get("id")
            command = body.get("command")
            raw_args = body.get("args")
            if isinstance(raw_args, str):
                try:
                    args = shlex.split(raw_args, posix=(sys.platform != "win32"))
                except Exception:
                    args = raw_args.split()
            elif isinstance(raw_args, list):
                args = [str(a) for a in raw_args]
            else:
                args = []
            env = body.get("env") if isinstance(body.get("env"), dict) else None
            ok, err = bridge.config_add_server(sid, command, args, env)
            if not ok:
                return self._send_json(400, {"ok": False, "error": err})
            bridge.reload_servers()
            _run_on_bridge_loop(bridge.broadcast_status(), timeout=8.0)
            return self._send_json(200, {"ok": True, **_build_status_payload(force_probe=False)})

        if path == "/api/servers/remove":
            sid = body.get("server_id") or body.get("id")
            ok, err = bridge.config_remove_server(sid)
            if not ok:
                return self._send_json(400, {"ok": False, "error": err})
            bridge.reload_servers()
            _run_on_bridge_loop(bridge.broadcast_status(), timeout=8.0)
            return self._send_json(200, {"ok": True, **_build_status_payload(force_probe=False)})

        if path == "/api/skills/save":
            ok, res = skills_manager.save_skill(body)
            if not ok:
                return self._send_json(400, {"ok": False, "error": res})
            bridge.log(f"skill saved: {res['id']} ({res['mode']}, enabled={res['enabled']})", "cy")
            _run_on_bridge_loop(bridge.broadcast_status(), timeout=6.0)
            return self._send_json(200, {"ok": True, "skill": res, "skills": skills_manager.list_skills(include_content=True)})

        if path == "/api/skills/toggle":
            sid = body.get("id") or body.get("skill_id")
            ok, res = skills_manager.toggle_skill(sid, enabled=body.get("enabled"), mode=body.get("mode"))
            if not ok:
                return self._send_json(404, {"ok": False, "error": res})
            bridge.log(f"skill updated: {res['id']} (enabled={res['enabled']}, mode={res['mode']})", "cy")
            _run_on_bridge_loop(bridge.broadcast_status(), timeout=6.0)
            return self._send_json(200, {"ok": True, "skill": res, "skills": skills_manager.list_skills(include_content=True)})

        if path == "/api/skills/delete":
            sid = body.get("id") or body.get("skill_id")
            ok, err = skills_manager.delete_skill(sid)
            if not ok:
                return self._send_json(400, {"ok": False, "error": err})
            bridge.log(f"skill deleted: {sid}", "yl")
            _run_on_bridge_loop(bridge.broadcast_status(), timeout=6.0)
            return self._send_json(200, {"ok": True, "skills": skills_manager.list_skills(include_content=True)})

        if path == "/api/skills/preset":
            pid = body.get("preset") or body.get("id")
            ok, res = skills_manager.apply_preset(pid)
            if not ok:
                return self._send_json(400, {"ok": False, "error": res})
            bridge.log(f"skill preset applied: {res['id']}", "cy")
            _run_on_bridge_loop(bridge.broadcast_status(), timeout=6.0)
            return self._send_json(200, {"ok": True, "preset": res, "skills": skills_manager.list_skills(include_content=True)})

        if path == "/api/activity/clear":
            return self._send_json(200, {"ok": True, **bridge.clear_activity()})

        if path == "/api/toolkit/audit":
            directory = (body.get("directory") or "").strip()
            if directory:
                res = zeroscript_kit.audit_directory(directory)
            else:
                res = zeroscript_kit.audit_code(
                    body.get("code") or "",
                    filename=body.get("filename") or "Script.luau",
                    context=body.get("context") or "unknown",
                )
            code_num = 200 if res.get("ok") else 400
            return self._send_json(code_num, res)

        if path == "/api/toolkit/route":
            res = zeroscript_kit.route_skills(body.get("query") or "", limit=body.get("limit") or 4)
            return self._send_json(200 if res.get("ok") else 400, res)

        if path == "/api/toolkit/module":
            m = zeroscript_kit.get_module(body.get("id") or body.get("module_id") or "")
            if not m:
                return self._send_json(404, {"ok": False, "error": "module not found"})
            return self._send_json(200, {"ok": True, "module": m})

        if path == "/api/toolkit/memory/save":
            ok, entry_or_err = zeroscript_kit.memory_put(
                key=body.get("key"),
                value=body.get("value"),
                kind=body.get("kind") or "decision",
                project=body.get("project") or "default",
                state=body.get("state") or "observed",
            )
            if not ok:
                return self._send_json(400, {"ok": False, "error": str(entry_or_err)})
            return self._send_json(200, {"ok": True, "record": entry_or_err, "records": zeroscript_kit.memory_list()})

        if path == "/api/toolkit/memory/delete":
            if body.get("clear"):
                zeroscript_kit.memory_clear()
                return self._send_json(200, {"ok": True, "records": []})
            ok, err = zeroscript_kit.memory_delete(body.get("id") or body.get("key"))
            if not ok:
                return self._send_json(404, {"ok": False, "error": err})
            return self._send_json(200, {"ok": True, "records": zeroscript_kit.memory_list()})

        if path == "/api/prompts/save":
            ok, res = skills_manager.save_custom_prompt(body)
            if not ok:
                return self._send_json(400, {"ok": False, "error": res})
            return self._send_json(200, {"ok": True, "customPrompts": res, "settings": skills_manager.load_settings()})

        if path == "/api/prompts/delete":
            pid = body.get("id")
            ok, res = skills_manager.delete_custom_prompt(pid)
            if not ok:
                return self._send_json(404, {"ok": False, "error": res})
            return self._send_json(200, {"ok": True, "customPrompts": res, "settings": skills_manager.load_settings()})

        if path == "/api/blender/status":
            return self._send_json(200, blender_mcp.get_status(body.get("path")))

        if path == "/api/blender/set_path":
            raw_path = str(body.get("path") or "").strip().strip('"')
            if raw_path and not os.path.isfile(raw_path):
                return self._send_json(400, {"ok": False, "error": f"Blender executable not found at: {raw_path}"})
            skills_manager.save_settings({"blenderPath": raw_path})
            return self._send_json(200, blender_mcp.get_status(raw_path or None))

        if path == "/api/blender/generate":
            res = blender_mcp.create_preset(
                str(body.get("preset") or "crate"),
                filename=body.get("filename") or None,
                fmt=str(body.get("format") or "glb"),
            )
            return self._send_json(200 if res.get("ok") else 400, res)

        if path == "/api/blender/live":
            return self._send_json(200, blender_mcp.get_live_state())

        if path == "/api/vault/status":
            return self._send_json(200, asset_vault.list_packs())

        if path == "/api/blender/install/status":
            return self._send_json(200, blender_mcp.get_install_state())

        if path == "/api/antigravity/status":
            return self._send_json(200, _get_antigravity_status())

        if path == "/api/tokens/usage":
            return self._send_json(200, _get_token_summary())

        if path == "/api/blender/live/clear":
            return self._send_json(200, blender_mcp.clear_live_state())

        if path == "/api/vault/search":
            return self._send_json(200, asset_vault.search_assets(body.get("query", ""), body.get("pack"), body.get("limit", 48)))

        if path == "/api/vault/reindex":
            try:
                return self._send_json(200, asset_vault.rebuild_catalog())
            except Exception as e:
                return self._send_json(500, {"ok": False, "error": str(e)})

        if path == "/api/vault/insert":
            try:
                info = asset_vault.build_insert_luau(str(body.get("asset_id") or ""), body.get("name"))
                if not info.get("ok"):
                    return self._send_json(200, info)
                if getattr(bridge, "mgr", None):
                    exec_args = {"code": info["luau"]}
                    try:
                        ok_s, s_raw = bridge.mgr.call_tool("list_roblox_studios", {})
                        if ok_s:
                            s_obj = json.loads(s_raw) if isinstance(s_raw, str) else s_raw
                            studios = (s_obj or {}).get("studios") or []
                            if studios and studios[0].get("id"):
                                exec_args = {"studio_id": str(studios[0]["id"]), "datamodel_type": "Edit", "code": info["luau"]}
                    except Exception:
                        pass
                    ok_call, res_call = bridge.mgr.call_tool("execute_luau", exec_args)
                    return self._send_json(200, {
                        "ok": bool(ok_call),
                        "assetId": info["assetId"],
                        "name": info["name"],
                        "pack": info["pack"],
                        "partCount": info["partCount"],
                        "meshCount": info["meshCount"],
                        "result": str(res_call)[:400],
                        "error": "" if ok_call else (str(res_call)[:300] or "Open a place in Roblox Studio first."),
                    })
                return self._send_json(200, {"ok": False, "error": "Open Roblox Studio first to insert this asset."})
            except Exception as e:
                return self._send_json(500, {"ok": False, "error": str(e)})

        if path == "/api/blender/push_studio":
            try:
                info = blender_mcp.get_live_push_luau(body.get("modelName"))
                if not info.get("ok"):
                    return self._send_json(200, info)
                if getattr(bridge, "mgr", None):
                    exec_args = {"code": info["luau"]}
                    try:
                        ok_s, s_raw = bridge.mgr.call_tool("list_roblox_studios", {})
                        if ok_s:
                            s_obj = json.loads(s_raw) if isinstance(s_raw, str) else s_raw
                            studios = (s_obj or {}).get("studios") or []
                            if studios and studios[0].get("id"):
                                exec_args = {
                                    "studio_id": str(studios[0]["id"]),
                                    "datamodel_type": "Edit",
                                    "code": info["luau"],
                                }
                    except Exception:
                        pass
                    ok_call, res_call = bridge.mgr.call_tool("execute_luau", exec_args)
                    return self._send_json(200, {
                        "ok": bool(ok_call),
                        "modelName": info["modelName"],
                        "partCount": info["partCount"],
                        "triangles": info["triangles"],
                        "exportPath": info["exportPath"],
                        "result": str(res_call)[:600],
                        "error": "" if ok_call else (str(res_call)[:300] or "Open a place in Roblox Studio first."),
                    })
                return self._send_json(200, {"ok": False, "error": "Open Roblox Studio first so ZeroScript can push the model.", "luau": info["luau"]})
            except Exception as e:
                return self._send_json(500, {"ok": False, "error": str(e)})

        if path == "/api/blender/install":
            try:
                return self._send_json(200, blender_mcp.install_portable_blender(blocking=False))
            except Exception as e:
                return self._send_json(500, {"ok": False, "error": str(e)})

        if path == "/api/antigravity/install-mcp":
            try:
                return self._send_json(200, _install_antigravity_mcp())
            except Exception as e:
                return self._send_json(500, {"ok": False, "error": str(e)})

        if path == "/api/tokens/config":
            try:
                with _token_lock:
                    store = _load_token_store()
                    cfg = store["config"]
                    for k in ("tokenSaver", "enforceLimit"):
                        if k in body:
                            cfg[k] = bool(body[k])
                    for k in ("dailyLimit", "weeklyLimit", "monthlyLimit"):
                        if k in body:
                            try:
                                cfg[k] = max(1000, int(body[k]))
                            except Exception:
                                pass
                    _save_token_store(store)
                    return self._send_json(200, _get_token_summary(store))
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

        if path == "/api/tokens/reset":
            try:
                with _token_lock:
                    store = _load_token_store()
                    store["entries"] = []
                    _save_token_store(store)
                    return self._send_json(200, _get_token_summary(store))
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

        if path == "/api/icons/data":
            import base64
            rel = str(body.get("path") or body.get("file") or "").lstrip("/\\")
            if not rel or ".." in rel or "/" in rel.replace("\\", "/") and not rel.replace("\\", "/").startswith("ui_icons/"):
                if ".." in rel or os.path.isabs(rel):
                    return self._send_json(400, {"ok": False, "error": "invalid icon path"})
            if rel.startswith("ui_icons/"):
                rel = rel[len("ui_icons/"):]
            fpath = os.path.abspath(os.path.join(HERE, "ui_icons", *rel.replace("\\", "/").split("/")))
            icons_root = os.path.abspath(os.path.join(HERE, "ui_icons"))
            if not fpath.startswith(icons_root + os.sep) or not os.path.isfile(fpath):
                return self._send_json(404, {"ok": False, "error": "icon not found"})
            ctype, _ = mimetypes.guess_type(fpath)
            with open(fpath, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("ascii")
            return self._send_json(200, {"ok": True, "dataUrl": f"data:{ctype or 'image/png'};base64,{b64}"})

        if path == "/api/auth/local":
            ap = os.path.join(HERE, "auth_profile.json")
            existing = {}
            try:
                existing = json.load(open(ap, "r", encoding="utf-8"))
            except Exception:
                pass
            prof = {
                "signedIn": True,
                "provider": "local",
                "name": str(body.get("name") or "Builder").strip() or "Builder",
                "email": str(body.get("email") or "").strip(),
                "picture": "",
                "clientId": existing.get("clientId", ""),
            }
            with open(ap, "w", encoding="utf-8") as f:
                json.dump(prof, f, indent=2)
            return self._send_json(200, {"ok": True, "profile": prof})

        if path == "/api/auth/logout":
            ap = os.path.join(HERE, "auth_profile.json")
            existing = {}
            try:
                existing = json.load(open(ap, "r", encoding="utf-8"))
            except Exception:
                pass
            prof = {"signedIn": False, "provider": "", "name": "", "email": "", "picture": "", "clientId": existing.get("clientId", "")}
            with open(ap, "w", encoding="utf-8") as f:
                json.dump(prof, f, indent=2)
            return self._send_json(200, {"ok": True, "profile": prof})

        if path == "/api/auth/google":
            webbrowser.open("https://accounts.google.com/ServiceLogin")
            return self._send_json(200, {"ok": True, "opened": True})

        if path == "/api/settings":
            old_gp = skills_manager.load_settings().get("globalPrompt", "")
            cfg = skills_manager.save_settings(body)
            if _discord_rpc is not None:
                _discord_rpc.notify()
            if cfg.get("globalPrompt", "") != old_gp:
                bridge.log("global prompt updated and synced to extensions", "cy")
                _run_on_bridge_loop(bridge.broadcast_status(), timeout=6.0)
            return self._send_json(200, {"ok": True, "settings": cfg})

        if path == "/api/chat/profiles":
            try:
                return self._send_json(200, macos_extras.handle_chat_profiles(HERE, body))
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

        if path == "/api/chat/models":
            try:
                return self._send_json(200, macos_extras.fetch_models(HERE, body))
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

        if path == "/api/chat/turn":
            try:
                with _studio_lock:
                    st = {"place": _studio_cache["place"], "app": _studio_cache["app"]}
                settings_obj = skills_manager.load_settings()
                tok_summary = _get_token_summary()
                tok_cfg = tok_summary.get("config") or _DEFAULT_TOKEN_CONFIG
                token_saver = bool(tok_cfg.get("tokenSaver", True))
                if tok_cfg.get("enforceLimit") and int(tok_summary.get("today") or 0) >= int(tok_cfg.get("dailyLimit") or 250000):
                    return self._send_json(200, {
                        "ok": False,
                        "error": f"Daily token limit reached ({tok_summary['today']:,} / {tok_cfg['dailyLimit']:,}). Adjust your limit in the Token Usage tab.",
                        "tokenSummary": tok_summary,
                    })
                pid = str(body.get("profileId") or "zeroscript-free")
                kind = str(body.get("kind") or "").lower()
                base_url = str(body.get("baseUrl") or "").strip()
                if pid not in ("zeroscript-free", "antigravity"):
                    try:
                        chat_cfg_path = os.path.join(HERE, "chat_config.json")
                        if os.path.isfile(chat_cfg_path):
                            with open(chat_cfg_path, "r", encoding="utf-8") as cf:
                                chat_cfg = json.load(cf) or {}
                            saved_prof = next(
                                (p for p in (chat_cfg.get("profiles") or []) if isinstance(p, dict) and p.get("id") == pid),
                                None,
                            )
                            if saved_prof:
                                if not base_url:
                                    base_url = str(saved_prof.get("baseUrl") or "").strip()
                                if not kind:
                                    kind = str(saved_prof.get("kind") or "openai").strip().lower()
                                if not body.get("apiKey"):
                                    body = dict(body)
                                    body["apiKey"] = str(saved_prof.get("apiKey") or "").strip()
                                if not body.get("model") and saved_prof.get("defaultModel"):
                                    body = dict(body)
                                    body["model"] = str(saved_prof.get("defaultModel")).strip()
                    except Exception:
                        pass
                raw_msgs = [m for m in (body.get("messages") or []) if isinstance(m, dict)]
                trimmed_msgs, saved_est = _trim_messages_for_token_saver(raw_msgs, token_saver)
                concise_note = " Be concise. Avoid repeating unchanged code; use minimal targeted edits and brief explanations." if token_saver else ""

                if pid == "antigravity" or kind == "antigravity":
                    req_model = str(body.get("model") or "Gemini Helium (High)").strip()
                    has_images = any(bool(m.get("images")) for m in trimmed_msgs)
                    use_blender = bool(body.get("useBlender") or body.get("useSculta")) or has_images or _prompt_wants_3d_model(trimmed_msgs)
                    b_note = (
                        " MANDATORY BUILT-IN BLENDER 3D MODE: Use blender_create_preset / blender_create_primitive / blender_run_python / blender_export_mesh."
                        if use_blender else ""
                    )
                    prompt_lines = [
                        f"You are ZeroScript powered by Google Antigravity. Roblox Studio connected: {bool(st.get('place'))}.{concise_note}{b_note}",
                        "To run Luau in Studio emit ###LUA###\\n...\\n###END_LUA###. To invoke a Studio or Blender tool emit {\"command\":\"tool_name\",\"params\":{...}}.",
                    ]
                    if settings_obj.get("globalPrompt"):
                        prompt_lines.append(str(settings_obj.get("globalPrompt")))
                    for m in trimmed_msgs:
                        r_lbl = str(m.get("role") or "user").upper()
                        prompt_lines.append(f"[{r_lbl}]: {str(m.get('content') or '')}")
                    full_p = "\n\n".join(prompt_lines)
                    ag_key = _resolve_gemini_fallback_key(str(body.get("apiKey") or ""))
                    ag_res = _run_antigravity_turn(full_p, req_model, ag_key, 2048 if token_saver else 4096)
                    if ag_res.get("ok"):
                        u = ag_res.get("usage") or {}
                        ag_res["tokenSummary"] = _record_token_usage(
                            "antigravity",
                            ag_res.get("model") or req_model,
                            u.get("prompt_tokens") or 0,
                            u.get("completion_tokens") or 0,
                            u.get("total_tokens") or 0,
                            saved_est,
                        )
                    else:
                        ag_res["tokenSummary"] = tok_summary
                    return self._send_json(200, ag_res)

                if pid == "zeroscript-free" or not base_url:
                    tools_list = list(bridge.mgr.list_tools()) if getattr(bridge, "mgr", None) else []
                    existing_names = {str(t.get("name", "")) for t in tools_list}
                    for bt in blender_mcp.TOOLS:
                        if bt.get("name") not in existing_names:
                            bc = dict(bt)
                            bc["server"] = "blender"
                            tools_list.append(bc)
                    for vt in asset_vault.TOOLS:
                        if vt.get("name") not in existing_names:
                            vc = dict(vt)
                            vc["server"] = "vault"
                            tools_list.append(vc)
                    def _tool_rank(t):
                        nm = str(t.get("name", "")).lower()
                        if nm in ("vault_search_assets", "vault_insert_asset"):
                            return -4
                        if nm == "blender_create_preset":
                            return -3
                        if nm == "blender_run_python":
                            return -2
                        if nm == "vault_list_packs":
                            return -1
                        if nm in ("blender_create_preset", "blender_create_primitive", "blender_export_mesh", "blender_inspect_blend", "blender_status"):
                            return -1
                        if nm.startswith("blender_"):
                            return 0
                        if nm in ("execute_luau", "multi_edit", "search_game_tree", "inspect_instance", "script_read", "script_search", "script_grep", "get_console_output", "screen_capture", "start_stop_play", "list_place"):
                            return 1
                        return 2
                    tools_list = sorted(tools_list, key=_tool_rank)
                    if token_saver and len(tools_list) > 24:
                        saved_est += max(0, (len(tools_list) - 24) * 55)
                    raw_msgs = trimmed_msgs
                    has_images = any(bool(m.get("images")) for m in raw_msgs)
                    use_blender = bool(body.get("useBlender") or body.get("useSculta")) or has_images or _prompt_wants_3d_model(raw_msgs)
                    has_blender_result = any(
                        m.get("role") == "tool" and (
                            str(m.get("name") or "").startswith("blender_")
                            or str(m.get("name") or "") in ("vault_insert_asset", "vault_search_assets")
                        )
                        for m in raw_msgs
                    )
                    last_user_text = next(
                        (str(m.get("content") or "") for m in reversed(raw_msgs) if m.get("role") == "user"),
                        "",
                    )
                    r_lvl = str(body.get("reasoningLevel") or settings_obj.get("reasoningLevel") or "medium").lower()
                    rp = _REASONING_PROFILES.get(r_lvl) or _REASONING_PROFILES["medium"]
                    wants_anim = _prompt_wants_animation(raw_msgs)
                    all_skills_full = skills_manager.list_skills(include_content=True)
                    routed_text, routed_ids = _select_relevant_skills(last_user_text, all_skills_full, use_blender=use_blender, max_skills=rp["max_skills"], max_chars=rp["max_chars"])
                    mode = str(body.get("mode") or "agent").strip().lower()
                    skill_note = f" Routed active playbooks: {', '.join(routed_ids)}." if routed_ids else ""
                    plan_note = " PLAN MODE: Outline a concise, step-by-step plan first and avoid destructive edits until asked to execute." if mode == "plan" else ""
                    anim_note = (
                        " MANDATORY ANIMFORGE ANIMATION MODE: Follow the `animforge` & `roblox-studio-master` playbooks strictly — build complete R6/R15 KeyframeSequence/Motor6D animations with anticipation, follow-through, synced VFX (trails/sparks/shockwave/camera shake), and sound hooks."
                        if wants_anim else ""
                    )
                    blender_note = (
                        f"GAME ASSET VAULT FIRST: ZeroScript has 505 real high-poly Models & 7,830 real MeshParts installed from the user's game files (+1_stone_skipping.rbxl, Please_Donate_Fully_Scripted.rbxl). "
                        f"BEFORE building any booth, stand, pet, tree, rock, sign, billboard, pillar, portal, lamp, or prop, ALWAYS call `vault_search_assets(query=...)` first and `vault_insert_asset(asset_id=...)` if a real match exists! "
                        f"Only use `blender_create_preset` / `blender_run_python` for custom assets NOT in the vault (e.g., gun, sniper, car, sword, custom leaderboard). "
                        f"MANDATORY BUILT-IN BLENDER 4.2 LTS MODE: Real headless Blender 4.2 LTS is installed inside ZeroScript (`runtime/blender/blender.exe`). "
                        f"REASONING QUALITY TARGET ({r_lvl.upper()}): {rp['blender_goal']} "
                        f"FASTEST AAA PATH: If the user wants a gun/rifle/ak/m4/blaster, pistol/handgun, sniper, leaderboard, car/supercar, chest, portal, throne, trophy, sword/katana, crate, wall, pillar, or turret, "
                        f"call `blender_create_preset(preset='<name>', detail='{r_lvl if r_lvl in ('low','medium','high','max') else 'high'}', format='glb')` FIRST — it builds a 20-35+ part beveled PBR model in ~2 seconds! "
                        f"For any OTHER custom object, call `blender_run_python` using the pre-imported Blender 4.2 helpers (`make_mat`, `add_box`, `add_cyl`, `add_sphere`, `add_cone`, `add_torus`) and `export_filename=\"<slug>.glb\"`. "
                        f"NEVER use deprecated `mesh.use_auto_smooth`, `inputs['Specular']`, or `inputs['Emission']`. Finished models auto-stream to Live 3D Build AND auto-push into Roblox Studio!"
                        if use_blender else ""
                    )
                    sys_msg = (
                        f"You are ZeroScript Studio AI (senior Roblox engineer, animator & Blender 4.2 3D artist). "
                        f"Studio connected: {bool(st.get('place'))}. MCP tools available: {len(tools_list)}. "
                        f"Reasoning level: {r_lvl.upper()} (effort={rp['effort']}, temp={rp['temperature']})."
                        f"{skill_note}{plan_note}{concise_note}{anim_note} "
                        f"Execute tasks using MCP tools directly (never fabricate completion without calling a tool), then summarize concisely in 1-3 lines."
                        f"{blender_note}"
                        + (f"\n\n{routed_text}" if routed_text else "")
                        + (f"\n\n{settings_obj.get('globalPrompt')}" if settings_obj.get("globalPrompt") else "")
                    )
                    msgs = [{"role": "system", "content": sys_msg}]
                    for m in raw_msgs:
                        role = m.get("role", "user")
                        txt = str(m.get("content") or "")
                        imgs = m.get("images") if isinstance(m.get("images"), list) else []
                        if role == "assistant" and isinstance(m.get("toolCalls"), list) and m.get("toolCalls"):
                            msgs.append({
                                "role": "assistant",
                                "content": txt or None,
                                "tool_calls": [
                                    {
                                        "id": str(tc.get("id") or f"call_{idx + 1}"),
                                        "type": "function",
                                        "function": {
                                            "name": str(tc.get("name") or ""),
                                            "arguments": json.dumps(tc.get("arguments") or {}),
                                        },
                                    }
                                    for idx, tc in enumerate(m.get("toolCalls") or [])
                                    if isinstance(tc, dict) and tc.get("name")
                                ],
                            })
                        elif role == "tool":
                            if m.get("fromFallback"):
                                msgs.append({"role": "user", "content": f"Tool output for {m.get('name') or 'tool'}:\n{txt}"})
                            else:
                                msgs.append({
                                    "role": "tool",
                                    "tool_call_id": str(m.get("toolCallId") or "call_1"),
                                    "name": str(m.get("name") or ""),
                                    "content": txt,
                                })
                        elif role == "user" and imgs:
                            parts = [{"type": "text", "text": txt or "Build this reference object using Built-in Blender 3D for Roblox Studio."}]
                            for u in imgs[:4]:
                                if isinstance(u, str) and u.startswith("data:image/"):
                                    parts.append({"type": "image_url", "image_url": {"url": u}})
                            msgs.append({"role": "user", "content": parts})
                        else:
                            msgs.append({"role": role, "content": txt})
                    req_model = str(body.get("model") or "kilo-auto/free").strip()
                    if req_model in ("", "openai", "openai-fast"):
                        req_model = "kilo-auto/free"
                    if has_images and req_model == "kilo-auto/free":
                        req_model = "nvidia/nemotron-3.5-super-vl:free"
                    r_lvl = str(body.get("reasoningLevel") or settings_obj.get("reasoningLevel") or "medium").lower()
                    rp = _REASONING_PROFILES.get(r_lvl) or _REASONING_PROFILES["medium"]
                    payload = {
                        "model": req_model,
                        "messages": msgs,
                        "max_tokens": rp["max_tokens"],
                        "temperature": rp["temperature"],
                    }
                    if rp.get("effort"):
                        payload["reasoning"] = {"effort": rp["effort"]}
                    if body.get("useTools") is not False and tools_list:
                        tool_cap = 24 if token_saver else 48
                        desc_cap = 160 if token_saver else 280
                        payload["tools"] = [
                            {
                                "type": "function",
                                "function": {
                                    "name": t.get("name", ""),
                                    "description": (t.get("description") or "")[:desc_cap],
                                    "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
                                },
                            }
                            for t in tools_list[:tool_cap]
                            if t.get("name")
                        ]
                        payload["tool_choice"] = "required" if (use_blender and not has_blender_result) else "auto"
                    kilo_headers = {
                        "Content-Type": "application/json",
                        "Authorization": "Bearer anonymous",
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
                    }
                    def _kilo_post(p_obj):
                        req = urllib.request.Request(
                            "https://api.kilo.ai/api/gateway/chat/completions",
                            data=json.dumps(p_obj).encode("utf-8"),
                            headers=kilo_headers,
                        )
                        with urllib.request.urlopen(req, timeout=60) as resp:
                            return json.loads(resp.read().decode("utf-8", errors="replace"))
                    try:
                        data = _kilo_post(payload)
                    except urllib.error.HTTPError as he:
                        if he.code == 400 and ("reasoning" in payload or payload.get("tool_choice") == "required"):
                            payload.pop("reasoning", None)
                            if payload.get("tool_choice") == "required":
                                payload["tool_choice"] = "auto"
                            data = _kilo_post(payload)
                        elif he.code == 413 and "tools" in payload:
                            payload.pop("tools", None)
                            payload.pop("tool_choice", None)
                            data = _kilo_post(payload)
                        elif has_images and he.code in (400, 404, 502, 503):
                            # Try secondary vision model, then gracefully fall back to text+palette on kilo-auto/free
                            tried_ok = False
                            for alt_vis in ("openrouter/free",):
                                if payload["model"] != alt_vis:
                                    try:
                                        payload["model"] = alt_vis
                                        data = _kilo_post(payload)
                                        tried_ok = True
                                        break
                                    except Exception:
                                        pass
                            if not tried_ok:
                                text_msgs = []
                                for mm in payload["messages"]:
                                    if isinstance(mm.get("content"), list):
                                        joined = " ".join(p.get("text", "") for p in mm["content"] if isinstance(p, dict) and p.get("type") == "text")
                                        text_msgs.append({"role": mm["role"], "content": joined})
                                    else:
                                        text_msgs.append(mm)
                                payload["model"] = "kilo-auto/free"
                                payload["messages"] = text_msgs
                                data = _kilo_post(payload)
                        else:
                            raise
                    choice = (data.get("choices") or [{}])[0].get("message") or {}
                    tool_calls = []
                    for tc in choice.get("tool_calls") or []:
                        fn = tc.get("function") or {}
                        raw_args = fn.get("arguments") or "{}"
                        try:
                            parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                        except Exception:
                            parsed_args = {}
                        tool_calls.append({"id": tc.get("id") or "call_1", "name": fn.get("name") or "", "arguments": parsed_args})
                    raw_content = choice.get("content") or ""
                    if not raw_content and not tool_calls:
                        raw_reasoning = choice.get("reasoning_content") or choice.get("reasoning") or ""
                        if isinstance(raw_reasoning, str) and raw_reasoning.strip():
                            _, r_fb = macos_extras._extract_fallback_commands(raw_reasoning)
                            if body.get("useTools") is not False and r_fb:
                                tool_calls = r_fb
                            else:
                                raw_content = raw_reasoning
                    if not tool_calls:
                        clean_content, fb_calls = macos_extras._extract_fallback_commands(raw_content)
                        if body.get("useTools") is not False:
                            tool_calls = fb_calls
                    else:
                        clean_content = macos_extras.sanitize_reply_text(raw_content)
                    usage = data.get("usage") or {}
                    pt = int(usage.get("prompt_tokens") or _estimate_tokens(json.dumps(msgs)))
                    ct = int(usage.get("completion_tokens") or _estimate_tokens(clean_content))
                    tt = int(usage.get("total_tokens") or (pt + ct))
                    usage = {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": tt}
                    used_model = data.get("model") or payload["model"]
                    updated_tok = _record_token_usage("zeroscript-free", used_model, pt, ct, tt, saved_est)
                    return self._send_json(200, {
                        "ok": True,
                        "content": clean_content,
                        "toolCalls": tool_calls,
                        "model": used_model,
                        "usage": usage,
                        "tokenSummary": updated_tok,
                    })
                body_trimmed = dict(body)
                body_trimmed["messages"] = trimmed_msgs
                res = macos_extras.send_chat_turn(
                    HERE,
                    body_trimmed,
                    bridge.mgr.list_tools(),
                    skills_manager.list_skills(include_content=True),
                    (settings_obj.get("globalPrompt") or "") + concise_note,
                    st,
                )
                if isinstance(res, dict) and res.get("ok"):
                    u = res.get("usage") or {}
                    pt = int(u.get("prompt_tokens") or u.get("input_tokens") or _estimate_tokens(json.dumps(trimmed_msgs)))
                    ct = int(u.get("completion_tokens") or u.get("output_tokens") or _estimate_tokens(res.get("content") or res.get("text") or ""))
                    tt = int(u.get("total_tokens") or (pt + ct))
                    res["tokenSummary"] = _record_token_usage(pid, res.get("model") or body.get("model") or "custom", pt, ct, tt, saved_est)
                return self._send_json(200, res)
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

        if path == "/api/chat/tool":
            name = str(body.get("name") or body.get("tool") or "").strip()
            args = body.get("arguments") if isinstance(body.get("arguments"), dict) else {}
            try:
                if name.startswith("vault_"):
                    t0 = time.time()
                    ok, res = asset_vault._dispatch(name, args)
                    if ok and name == "vault_insert_asset" and isinstance(res, dict) and res.get("luau"):
                        inserted_msg = ""
                        if getattr(bridge, "mgr", None):
                            exec_args = {"code": res["luau"]}
                            try:
                                ok_s, s_raw = bridge.mgr.call_tool("list_roblox_studios", {})
                                if ok_s:
                                    s_obj = json.loads(s_raw) if isinstance(s_raw, str) else s_raw
                                    studios = (s_obj or {}).get("studios") or []
                                    if studios and studios[0].get("id"):
                                        exec_args = {"studio_id": str(studios[0]["id"]), "datamodel_type": "Edit", "code": res["luau"]}
                            except Exception:
                                pass
                            ok_e, r_e = bridge.mgr.call_tool("execute_luau", exec_args)
                            ok = bool(ok_e)
                            inserted_msg = str(r_e)[:400]
                        slim = {k: v for k, v in res.items() if k != "luau"}
                        slim["insertedInStudio"] = bool(ok)
                        slim["studioResult"] = inserted_msg
                        return self._send_json(200, {"ok": ok, "text": json.dumps(slim)[:18000], "elapsedMs": int((time.time() - t0) * 1000)})
                    return self._send_json(200, {"ok": ok, "text": json.dumps(res)[:18000], "elapsedMs": int((time.time() - t0) * 1000)})
                if name.startswith("blender_"):
                    t0 = time.time()
                    ok, res = blender_mcp._dispatch(name, args)
                    return self._send_json(200, {"ok": ok, "text": json.dumps(res)[:18000], "elapsedMs": int((time.time() - t0) * 1000)})
                if name in ("list_commands", "list_tools"):
                    items = [{"name": t.get("name"), "description": t.get("description")} for t in bridge.mgr.list_tools()]
                    return self._send_json(200, {"ok": True, "text": json.dumps(items)[:18000]})
                if name == "list_skills":
                    return self._send_json(200, {"ok": True, "text": json.dumps(skills_manager.list_summary())[:18000]})
                if name == "list_mcp_servers":
                    return self._send_json(200, {"ok": True, "text": json.dumps(bridge.mgr.health())[:18000]})
                if name in ("audit_luau", "analyze_luau"):
                    res = zeroscript_kit.audit_code(args.get("code") or "", filename=args.get("filename") or "Script.luau", context=args.get("context") or "unknown")
                    return self._send_json(200, {"ok": bool(res.get("ok", True)), "text": json.dumps(res)[:18000]})
                if name == "route_skills":
                    res = zeroscript_kit.route_skills(args.get("query") or "", limit=args.get("limit") or 4)
                    return self._send_json(200, {"ok": bool(res.get("ok", True)), "text": json.dumps(res)[:18000]})
                if name == "get_style_guide":
                    res = zeroscript_kit.get_style_guide(args.get("genre"))
                    return self._send_json(200, {"ok": bool(res.get("ok", True)), "text": json.dumps(res)[:18000]})
                if name == "diagnose_bug":
                    res = zeroscript_kit.diagnose_bug(args.get("query") or "")
                    return self._send_json(200, {"ok": bool(res.get("ok", True)), "text": json.dumps(res)[:18000]})
                if name == "read_skill":
                    sk = skills_manager.get_skill(args.get("skill_id") or args.get("name") or "")
                    return self._send_json(200, {"ok": bool(sk), "text": json.dumps(sk or {})[:18000], "error": None if sk else "Skill not found"})
                if name == "list_luau_modules":
                    return self._send_json(200, {"ok": True, "text": json.dumps(zeroscript_kit.list_modules(include_code=False))[:18000]})
                if name == "get_luau_module":
                    mod = zeroscript_kit.get_module(args.get("module_id") or args.get("id") or "")
                    return self._send_json(200, {"ok": bool(mod), "text": json.dumps(mod or {})[:18000], "error": None if mod else "Module not found"})
                if name == "memory_read":
                    return self._send_json(200, {"ok": True, "text": json.dumps(zeroscript_kit.memory_list())[:18000]})
                if name == "memory_write":
                    ok, entry = zeroscript_kit.memory_put(key=args.get("key"), value=args.get("value"))
                    return self._send_json(200, {"ok": ok, "text": json.dumps(entry)[:18000]})
                t0 = time.time()
                res = bridge.mgr.call(name, args, 120)
                if _discord_rpc is not None:
                    _discord_rpc.notify(name)
                text = (res or {}).get("text") or ""
                return self._send_json(200, {"ok": True, "text": str(text)[:18000], "change": (res or {}).get("change"), "elapsedMs": int((time.time() - t0) * 1000)})
            except Exception as e:
                return self._send_json(200, {"ok": False, "text": "", "error": str(e)})

        if path == "/api/toolkit/analyze":
            res = zeroscript_kit.audit_code(
                body.get("code") or "",
                filename=body.get("filename") or "Script.luau",
                context=body.get("context") or "unknown",
            )
            return self._send_json(200, res)

        if path == "/api/window":
            return self._send_json(200, {"ok": True, "maximized": False})

        if path == "/api/audiolab/config":
            settings_obj = skills_manager.load_settings()
            if body.get("action") == "save" or ("apiKey" in body and body.get("apiKey") is not None):
                settings_obj = skills_manager.save_settings({"elevenLabsApiKey": str(body.get("apiKey") or "").strip()})
            resolved = macos_extras.resolve_elevenlabs_key(HERE, settings_obj)
            return self._send_json(200, {
                "ok": True,
                "hasKey": bool(resolved),
                "maskedKey": macos_extras.mask_elevenlabs_key(resolved),
                "history": macos_extras._el_read_library(HERE),
                "outputDir": macos_extras._el_library_dir(HERE),
            })

        if path == "/api/audiolab/voices":
            try:
                settings_obj = skills_manager.load_settings()
                key = macos_extras.resolve_elevenlabs_key(HERE, settings_obj, body.get("apiKey"))
                return self._send_json(200, macos_extras.audiolab_voices_and_sub(key))
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

        if path == "/api/audiolab/generate":
            try:
                settings_obj = skills_manager.load_settings()
                key = macos_extras.resolve_elevenlabs_key(HERE, settings_obj, body.get("apiKey"))
                res = macos_extras.audiolab_generate(HERE, key, body)
                if _discord_rpc is not None:
                    _discord_rpc.notify(f"AudioLab {body.get('mode') or 'sfx'}")
                return self._send_json(200, res)
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

        if path == "/api/audiolab/read":
            import base64
            tid = body.get("id") or ""
            lib = macos_extras._el_read_library(HERE)
            item = next((x for x in lib if x.get("id") == tid), None)
            if not item:
                return self._send_json(404, {"ok": False, "error": "Audio item not found"})
            fname = item.get("fileName") or ""
            if "/" in fname or "\\" in fname or ".." in fname:
                return self._send_json(400, {"ok": False, "error": "Invalid filename"})
            fpath = os.path.join(macos_extras._el_library_dir(HERE), fname)
            if not os.path.isfile(fpath):
                return self._send_json(404, {"ok": False, "error": "Audio file missing on disk"})
            with open(fpath, "rb") as f:
                raw = f.read()
            return self._send_json(200, {"ok": True, "item": item, "audioBase64": base64.b64encode(raw).decode("ascii"), "mimeType": "audio/mpeg"})

        if path == "/api/audiolab/delete":
            tid = body.get("id") or ""
            lib = macos_extras._el_read_library(HERE)
            kept = []
            for x in lib:
                if x.get("id") == tid:
                    fname = x.get("fileName") or ""
                    if fname and "/" not in fname and "\\" not in fname and ".." not in fname:
                        try:
                            os.remove(os.path.join(macos_extras._el_library_dir(HERE), fname))
                        except Exception:
                            pass
                else:
                    kept.append(x)
            macos_extras._el_write_library(HERE, kept)
            return self._send_json(200, {"ok": True, "history": kept})

        if path == "/api/audiolab/open_folder":
            ok, err = _open_folder("audiolab")
            return self._send_json(200 if ok else 400, {"ok": ok, "error": err})

        if path == "/api/audiolab/import_studio":
            try:
                res = macos_extras.audiolab_import_studio(
                    HERE,
                    str(body.get("id") or ""),
                    bridge.mgr.call,
                    looped=bool(body.get("loop")),
                )
                return self._send_json(200, res)
            except Exception as e:
                return self._send_json(400, {"ok": False, "error": str(e)})

        if path == "/api/open_url":
            url = str(body.get("url") or "").strip()
            if not url.startswith("https://"):
                return self._send_json(400, {"ok": False, "error": "only https:// URLs are allowed"})
            try:
                webbrowser.open(url)
                return self._send_json(200, {"ok": True})
            except Exception as e:
                return self._send_json(500, {"ok": False, "error": str(e)})

        if path == "/api/open_folder":
            which = str(body.get("folder") or body.get("which") or "").strip().lower()
            ok, err = _open_folder(which)
            if not ok:
                return self._send_json(400, {"ok": False, "error": err})
            return self._send_json(200, {"ok": True})

        if path == "/api/quit":
            self._send_json(200, {"ok": True})
            request_shutdown()
            return

        return self._send_json(404, {"ok": False, "error": f"unknown route: {path}"})


class _SingleHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False


def create_http_server(host="127.0.0.1", port=17614):
    return _SingleHTTPServer((host, port), AppHandler)


_bridge_thread = None
_bridge_start_lock = threading.Lock()


def _start_bridge_thread():
    """Own one recoverable embedded bridge worker for either app launcher."""
    global _bridge_thread
    with _bridge_start_lock:
        if _bridge_thread is not None and _bridge_thread.is_alive():
            return

        def _worker():
            global _bridge_loop, _bridge_ready
            import socket
            while not _shutdown_requested.is_set():
                # Do not terminate or steal a standalone bridge's active session.
                with socket.socket() as probe:
                    probe.settimeout(0.5)
                    occupied = probe.connect_ex((bridge.HOST, bridge.PORT)) == 0
                if occupied:
                    _shutdown_requested.wait(2)
                    continue
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                _bridge_loop = loop
                def listening():
                    global _bridge_ready
                    _bridge_ready = True
                bridge.ON_LISTENING = listening
                try:
                    loop.run_until_complete(bridge.main())
                except Exception as exc:
                    bridge.log(f"embedded bridge retry: {exc}", "rd")
                finally:
                    _bridge_ready = False
                    for task in asyncio.all_tasks(loop):
                        task.cancel()
                    loop.run_until_complete(asyncio.gather(*asyncio.all_tasks(loop), return_exceptions=True))
                    loop.run_until_complete(loop.shutdown_asyncgens())
                    loop.close()
                    _bridge_loop = None
                _shutdown_requested.wait(2)

        _bridge_thread = threading.Thread(target=_worker, name="ZeroScript embedded bridge", daemon=True)
        _bridge_thread.start()


def _existing_instance_alive(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return bool(data and data.get("ok") and "bridge" in data)
    except Exception:
        return False


def _run_tray(app_url):
    qapp = QApplication(sys.argv)
    qapp.setQuitOnLastWindowClosed(False)
    icon = QIcon(ICON_PATH) if os.path.isfile(ICON_PATH) else QIcon()
    tray = QSystemTrayIcon(icon, qapp)
    tray.setToolTip(f"ZeroScript v{bridge.BRIDGE_VERSION} - Running")

    menu = QMenu()
    act_open = QAction("Open ZeroScript", menu)
    act_open.triggered.connect(lambda: open_app_window(app_url))
    menu.addAction(act_open)

    act_status = QAction("Status: Starting bridge...", menu)
    act_status.setEnabled(False)
    menu.addAction(act_status)

    menu.addSeparator()

    act_refresh = QAction("Refresh Connections", menu)
    act_refresh.triggered.connect(lambda: threading.Thread(
        target=lambda: (bridge.mgr.list_tools(True), _run_studio_probe_sync(), _run_on_bridge_loop(bridge.broadcast_status(), 6.0)),
        daemon=True,
    ).start())
    menu.addAction(act_refresh)

    act_restart = QAction("Restart Roblox MCP", menu)
    act_restart.triggered.connect(lambda: threading.Thread(
        target=lambda: (bridge.mgr.restart("roblox"), _run_studio_probe_sync(), _run_on_bridge_loop(bridge.broadcast_status(), 6.0)),
        daemon=True,
    ).start())
    menu.addAction(act_restart)

    act_ext = QAction("Open Extension Folder", menu)
    act_ext.triggered.connect(lambda: _open_folder("extension"))
    menu.addAction(act_ext)

    menu.addSeparator()

    act_quit = QAction("Quit ZeroScript", menu)
    act_quit.triggered.connect(lambda: (request_shutdown(), qapp.quit()))
    menu.addAction(act_quit)

    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: open_app_window(app_url)
                           if reason in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger)
                           else None)
    tray.show()

    def _sync_tray():
        if _shutdown_requested.is_set():
            qapp.quit()
            return
        with _studio_lock:
            place = _studio_cache["place"]
            app = _studio_cache["app"]
        total_tools = len(bridge.mgr.list_tools())
        if place is True:
            label = f"Studio ready ({total_tools} tools)"
        elif app is True:
            label = "Studio open (no place)"
        elif _bridge_ready:
            label = f"Bridge online ({total_tools} tools)"
        else:
            label = "Starting bridge..."
        act_status.setText(f"Status: {label}")
        tray.setToolTip(f"ZeroScript v{bridge.BRIDGE_VERSION} - {label}")

    timer = QTimer()
    timer.timeout.connect(_sync_tray)
    timer.start(1500)
    qapp.exec()


_INSTANCE_MUTEX = None


def _acquire_single_instance_mutex():
    global _INSTANCE_MUTEX
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        handle = k32.CreateMutexW(None, False, "Local\\ZeroScriptDesktopAppMutex")
        if handle and k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            k32.CloseHandle(handle)
            return False
        _INSTANCE_MUTEX = handle
    except Exception:
        pass
    return True


def main():
    global _http_server
    settings = skills_manager.load_settings()
    port = int(os.environ.get("ZS_APP_PORT") or settings.get("appPort") or 17614)
    app_url = f"http://127.0.0.1:{port}"

    if _existing_instance_alive(port) or not _acquire_single_instance_mutex():
        if "--no-window" not in sys.argv:
            open_app_window(app_url)
        return

    try:
        _http_server = create_http_server("127.0.0.1", port)
    except OSError:
        if _existing_instance_alive(port):
            if "--no-window" not in sys.argv:
                open_app_window(app_url)
            return
        raise

    _start_bridge_thread()
    threading.Thread(target=_http_server.serve_forever, daemon=True).start()
    if not blender_mcp.find_blender_executable():
        threading.Thread(target=lambda: blender_mcp.install_portable_blender(blocking=False), daemon=True).start()
    global _discord_rpc
    _discord_rpc = macos_extras.DiscordRpcWorker(HERE, lambda: _build_status_payload(force_probe=False))
    if sys.platform != "win32":
        threading.Thread(target=_discord_rpc.run_forever, name="ZeroScript Discord RPC", daemon=True).start()

    if settings.get("autoOpenWindow", True) and "--no-window" not in sys.argv:
        threading.Timer(0.35, lambda: open_app_window(app_url)).start()

    if HAS_PYQT6 and "--no-tray" not in sys.argv:
        _run_tray(app_url)
    else:
        try:
            while not _shutdown_requested.is_set():
                time.sleep(0.5)
        except KeyboardInterrupt:
            request_shutdown()


if __name__ == "__main__":
    main()
