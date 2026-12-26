# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-platform Discord Rich Presence and Custom AI Studio Chat backend for app.py (macOS / Linux / Windows)."""
from __future__ import annotations

import json
import os
import re
import socket
import struct
import sys
import threading
import time
import urllib.error
import urllib.request

DEFAULT_DISCORD_CLIENT_ID = "1577993300651147264"
DEFAULT_DISCORD_LOGO = "https://raw.githubusercontent.com/alihsgsy272828xh/AstroX/main/brand.png"


def _atomic_json(path: str, data: dict) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _read_json(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            val = json.load(f)
            return val if isinstance(val, dict) else {}
    except Exception:
        return {}


# ── Discord IPC (Unix domain sockets on macOS/Linux, named pipe on Windows) ──

def _encode_frame(op: int, payload: dict) -> bytes:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return struct.pack("<II", op, len(raw)) + raw


def _read_exact(sock, n: int) -> bytes:
    chunks = []
    remaining = n
    while remaining > 0:
        part = sock.recv(remaining)
        if not part:
            raise OSError("Discord IPC closed")
        chunks.append(part)
        remaining -= len(part)
    return b"".join(chunks)


def _decode_frame(sock) -> tuple[int, dict]:
    hdr = _read_exact(sock, 8)
    op, length = struct.unpack("<II", hdr)
    if length > 1_048_576:
        raise ValueError("Discord IPC frame too large")
    data = _read_exact(sock, length)
    return op, json.loads(data.decode("utf-8", errors="replace"))


class DiscordRpcWorker:
    def __init__(self, root: str, status_fn):
        self.root = root
        self.status_fn = status_fn
        self.start_ts = int(time.time())
        self.last_tool: tuple[str, float] | None = None
        self.connected = False
        self._sock = None
        self._client_id = ""
        self._nonce = 0
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()

    def notify(self, tool_name: str | None = None) -> None:
        if tool_name:
            self.last_tool = (tool_name, time.time())
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        self._clear()

    def _open_unix_socket(self, client_id: str):
        bases = []
        for var in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP"):
            val = (os.environ.get(var) or "").rstrip("/")
            if val:
                bases.append(val)
                bases.append(f"{val}/app/com.discordapp.Discord")
        bases.append("/tmp")
        for base in bases:
            for slot in range(10):
                path = f"{base}/discord-ipc-{slot}"
                if not os.path.exists(path):
                    continue
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)  # type: ignore[attr-defined]
                sock.settimeout(4.0)
                try:
                    sock.connect(path)
                    sock.sendall(_encode_frame(0, {"v": 1, "client_id": client_id}))
                    _decode_frame(sock)
                    return sock
                except Exception:
                    try:
                        sock.close()
                    except Exception:
                        pass
        return None

    def _clear(self) -> None:
        with self._lock:
            sock = self._sock
            self._sock = None
            self.connected = False
            if sock is not None:
                try:
                    self._nonce += 1
                    sock.sendall(_encode_frame(1, {"cmd": "SET_ACTIVITY", "args": {"pid": os.getpid()}, "nonce": str(self._nonce)}))
                    sock.sendall(_encode_frame(2, {}))
                except Exception:
                    pass
                try:
                    sock.close()
                except Exception:
                    pass

    def _sync(self, client_id: str, activity: dict) -> bool:
        if sys.platform == "win32":
            # Native Rust ZeroScript.exe handles Windows RPC; keep Python portable on Unix.
            return False
        with self._lock:
            if self._sock is not None and self._client_id != client_id:
                self._clear()
            if self._sock is None:
                sock = self._open_unix_socket(client_id)
                if sock is None:
                    self.connected = False
                    return False
                self._sock = sock
                self._client_id = client_id
            self._nonce += 1
            payload = dict(activity)
            payload["nonce"] = str(self._nonce)
            try:
                self._sock.sendall(_encode_frame(1, payload))
                _decode_frame(self._sock)
                self.connected = True
                return True
            except Exception:
                try:
                    self._sock.close()
                except Exception:
                    pass
                self._sock = None
                self.connected = False
                return False

    def run_forever(self) -> None:
        if sys.platform == "win32":
            return
        last_sig = ""
        last_push = 0.0
        while not self._stop.is_set():
            try:
                st = self.status_fn()
                settings = st.get("settings") or {}
                enabled = settings.get("discordRpc", True) is not False
                cid = (settings.get("discordClientId") or "").strip() or DEFAULT_DISCORD_CLIENT_ID
                if not enabled or not cid.isdigit():
                    self._clear()
                    last_sig = ""
                else:
                    studio = st.get("studio") or {}
                    s_app = bool(studio.get("app"))
                    s_place = bool(studio.get("place"))
                    tools_n = len(st.get("tools") or [])
                    skills_n = len(st.get("skills") or [])
                    clients_n = int((st.get("bridge") or {}).get("clients") or 0)
                    logo = (settings.get("discordLogo") or "").strip() or DEFAULT_DISCORD_LOGO
                    tool_recent = None
                    if self.last_tool and (time.time() - self.last_tool[1]) < 60:
                        tool_recent = self.last_tool[0]
                    sig = f"{cid}|{s_app}|{s_place}|{tools_n}|{skills_n}|{clients_n}|{logo}|{tool_recent or ''}"
                    if sig != last_sig or (time.time() - last_push) >= 20.0:
                        details = f"Coding with ZeroScript · {tool_recent[:48]}" if tool_recent else "Coding with ZeroScript"
                        if s_place and clients_n > 0:
                            state = f"Studio Ready · {tools_n} tools · {clients_n} AI active"
                        elif s_place:
                            state = f"Roblox Studio Connected · {tools_n} tools"
                        elif s_app:
                            state = f"Studio Open · {tools_n} tools · {skills_n} skills"
                        elif clients_n > 0:
                            state = f"{clients_n} AI tab(s) linked · {skills_n} skills"
                        else:
                            state = f"{skills_n} skills ready · Local MCP Bridge"
                        payload = {
                            "cmd": "SET_ACTIVITY",
                            "args": {
                                "pid": os.getpid(),
                                "activity": {
                                    "details": details,
                                    "state": state,
                                    "timestamps": {"start": self.start_ts},
                                    "assets": {
                                        "large_image": logo,
                                        "large_text": "ZeroScript v1.9.2 · AI Bridge for Roblox Studio",
                                    },
                                    "buttons": [
                                        {"label": "GitHub", "url": "https://github.com/sebattfg/ZeroScript-Free"},
                                        {"label": "Join Discord", "url": "https://discord.gg/D5G2HAzX8z"},
                                    ],
                                },
                            },
                        }
                        if self._sync(cid, payload):
                            last_sig = sig
                            last_push = time.time()
            except Exception:
                pass
            self._wake.wait(5.0)
            self._wake.clear()


# ── Custom AI Studio Chat (OpenAI / Anthropic / Gemini + Auto Studio Tools) ──

def _normalize_proto(kind: str) -> str:
    k = (kind or "").strip().lower()
    if k in ("anthropic", "claude"):
        return "anthropic"
    if k in ("gemini", "google"):
        return "gemini"
    return "openai"


def _endpoint_urls(kind: str, base_url: str, model: str = "") -> tuple[str, str]:
    raw = (base_url or "").strip().rstrip("/")
    if not raw.startswith(("https://", "http://")):
        raise ValueError("Endpoint / Base URL must start with https:// or http://")
    proto = _normalize_proto(kind)
    if proto == "anthropic":
        root = raw[:-9].rstrip("/") if raw.endswith("/messages") else raw
        return f"{root}/messages", f"{root}/models"
    if proto == "gemini":
        root = raw.split("/models/")[0].rstrip("/")
        m = (model or "").strip().removeprefix("models/")
        chat = f"{root}/models/{m}:generateContent" if m else f"{root}/models"
        return chat, f"{root}/models"
    if "text.pollinations.ai/openai" in raw:
        return "https://text.pollinations.ai/openai", "https://text.pollinations.ai/models"
    if raw.endswith("/chat/completions"):
        root = raw[:-17].rstrip("/")
        return raw, f"{root}/models"
    if raw.endswith("/responses"):
        root = raw[:-10].rstrip("/")
        return f"{root}/chat/completions", f"{root}/models"
    return f"{raw}/chat/completions", f"{raw}/models"


def _http_json(method: str, url: str, headers: dict, body: dict | None = None, timeout: int = 120) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"}
    req_headers.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except Exception:
                return resp.status, {"_raw": raw}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace") if e.fp else str(e)
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"_raw": raw}
    except Exception as e:
        raise RuntimeError(str(e)) from e


def _provider_error(status: int, data: dict) -> str:
    err = data.get("error")
    msg = (err.get("message") if isinstance(err, dict) else err) or data.get("message") or data.get("_raw") or "Provider error"
    return f"HTTP {status}: {str(msg).strip()[:320]}"


def sanitize_reply_text(text: str) -> str:
    s = (text or "").replace("\r\n", "\n")
    idx = s.find("<|DSML|")
    if idx != -1:
        s = s[:idx]
    out_lines = []
    for line in s.split("\n"):
        trimmed = line.strip()
        if trimmed == '"""' or (trimmed.startswith('"""') and len(trimmed) <= 16):
            continue
        if len(trimmed) >= 3 and all(c in "* " for c in trimmed):
            continue
        out_lines.append(line.replace('"""', ""))
    collapsed = []
    blanks = 0
    for line in out_lines:
        if not line.strip():
            blanks += 1
            if blanks <= 1:
                collapsed.append("")
        else:
            blanks = 0
            collapsed.append(line)
    return "\n".join(collapsed).strip()


def _http_json_retry(method: str, url: str, headers: dict, body: dict | None = None, timeout: int = 120) -> tuple[int, dict]:
    delays = (0.6, 1.5)
    for attempt in range(len(delays) + 1):
        try:
            st, data = _http_json(method, url, headers, body, timeout)
            if st in (408, 429, 500, 502, 503, 504) and attempt < len(delays):
                time.sleep(delays[attempt])
                continue
            return st, data
        except Exception:
            if attempt < len(delays):
                time.sleep(delays[attempt])
                continue
            raise
    raise RuntimeError("Request failed")


def _match_json_brace(text: str, start: int) -> int:
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i
    return -1


def _extract_fallback_commands(text: str) -> tuple[str, list[dict]]:
    s = (text or "").replace("\r\n", "\n")
    calls = []
    # Parse Nemotron / Kilo inline <|tool_call|><|tool_name|>...<|tool_args|>...<|tool_call_end|>
    for m in re.finditer(r"<\|tool_call\|>\s*<\|tool_name\|>(.*?)<\|tool_args\|>(.*?)<\|tool_call_end\|>", s, re.S):
        name = (m.group(1) or "").strip()
        raw_args = (m.group(2) or "{}").strip()
        try:
            args = json.loads(raw_args) if raw_args else {}
        except Exception:
            args = {}
        if name:
            calls.append({"id": f"fb_{int(time.time()*1000)}_{len(calls)}", "name": name, "arguments": args if isinstance(args, dict) else {}, "fromFallback": True})
    s = re.sub(r"<\|tool_call\|>[\s\S]*?(?:<\|tool_call_end\|>|$)", "", s).strip()
    if "###LUA###" in s and "###END_LUA###" in s:
        a = s.index("###LUA###")
        b = s.index("###END_LUA###", a + 9)
        code = s[a + 9 : b].strip()
        calls.append({"id": f"fb_{int(time.time()*1000)}", "name": "execute_luau", "arguments": {"code": code, "datamodel_type": "Edit"}, "fromFallback": True})
        s = (s[:a].rstrip() + "\n" + s[b + 13 :].lstrip()).strip()
    if not calls and '"command"' in s:
        search_from = 0
        while True:
            pos = s.find('"command"', search_from)
            if pos == -1:
                break
            start = s.rfind("{", 0, pos)
            end = _match_json_brace(s, start) if start != -1 else -1
            if start != -1 and end != -1:
                candidate = s[start : end + 1]
                try:
                    obj = json.loads(candidate)
                    cmd = str(obj.get("command") or "").strip() if isinstance(obj, dict) else ""
                    if cmd:
                        args = obj.get("params") if isinstance(obj.get("params"), dict) else (obj.get("arguments") if isinstance(obj.get("arguments"), dict) else {})
                        calls.append({"id": f"fb_{int(time.time()*1000)}_{len(calls)}", "name": cmd, "arguments": args, "fromFallback": True})
                        s = (s[:start].rstrip().removesuffix("```json").removesuffix("```") + "\n" + s[end + 1 :].lstrip().removeprefix("```")).strip()
                        break
                except Exception:
                    pass
            search_from = pos + 9
    return sanitize_reply_text(s), calls


def _sanitize_schema(node: dict | None) -> dict:
    if not isinstance(node, dict):
        return {"type": "string"}
    ty = node.get("type") or ("object" if "properties" in node else "string")
    out: dict = {"type": ty}
    if isinstance(node.get("description"), str):
        out["description"] = node["description"][:240]
    if isinstance(node.get("enum"), list):
        strs = [x for x in node["enum"] if isinstance(x, str)]
        if strs:
            out["enum"] = strs
    if ty == "object":
        props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
        out["properties"] = {k: _sanitize_schema(v) for k, v in props.items()}
        if isinstance(node.get("required"), list):
            req = [x for x in node["required"] if isinstance(x, str)]
            if req:
                out["required"] = req
    elif ty == "array":
        out["items"] = _sanitize_schema(node.get("items"))
    return out


def handle_chat_profiles(root: str, body: dict) -> dict:
    path = os.path.join(root, "chat_config.json")
    cfg = _read_json(path)
    if not cfg:
        cfg = {"profiles": [], "activeProfileId": "", "activeModel": "", "studioEnabled": True}
    profiles = cfg.get("profiles") if isinstance(cfg.get("profiles"), list) else []
    action = body.get("action") or "get"

    if action == "save":
        p = body.get("profile") or {}
        name = (p.get("name") or "Custom Provider").strip()
        if not name:
            raise ValueError("Provider name is required")
        kind = (p.get("kind") or "openai").strip()
        base_url = (p.get("baseUrl") or "").strip()
        if not base_url.startswith(("https://", "http://")):
            raise ValueError("Endpoint / Base URL must start with https:// or http://")
        api_key = (p.get("apiKey") or "").strip()
        models = [str(m).strip() for m in (p.get("models") or []) if str(m).strip()]
        default_model = (p.get("defaultModel") or "").strip() or (models[0] if models else "")
        if default_model and default_model not in models:
            models.insert(0, default_model)
        if not models:
            raise ValueError("Add or fetch at least one model")
        pid = (p.get("id") or "").strip()
        clear_key = bool(body.get("clearKey") or p.get("clearKey"))
        if not pid:
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "custom"
            pid = f"{slug}-{int(time.time() * 1000) % 100000}"
        idx = next((i for i, x in enumerate(profiles) if x.get("id") == pid), None)
        if not api_key and not clear_key and idx is not None:
            api_key = str(profiles[idx].get("apiKey") or "").strip()
        rec = {"id": pid, "name": name, "kind": kind, "baseUrl": base_url, "apiKey": api_key, "models": models, "defaultModel": default_model}
        if idx is not None:
            profiles[idx] = rec
        else:
            profiles.append(rec)
        cfg["profiles"] = profiles
        if body.get("select", True) is not False or not cfg.get("activeProfileId"):
            cfg["activeProfileId"] = pid
            cfg["activeModel"] = default_model
        _atomic_json(path, cfg)
    elif action == "delete":
        pid = body.get("id") or ""
        profiles = [p for p in profiles if p.get("id") != pid]
        cfg["profiles"] = profiles
        if cfg.get("activeProfileId") == pid:
            if profiles:
                cfg["activeProfileId"] = profiles[0].get("id", "")
                cfg["activeModel"] = profiles[0].get("defaultModel", "")
            else:
                cfg["activeProfileId"] = ""
                cfg["activeModel"] = ""
        _atomic_json(path, cfg)
    elif action == "select":
        cfg["activeProfileId"] = body.get("profileId") or ""
        cfg["activeModel"] = body.get("model") or ""
        _atomic_json(path, cfg)
    elif action == "studio":
        cfg["studioEnabled"] = body.get("enabled", True) is not False
        _atomic_json(path, cfg)

    return {
        "ok": True,
        "profiles": cfg.get("profiles") or [],
        "activeProfileId": cfg.get("activeProfileId") or "",
        "activeModel": cfg.get("activeModel") or "",
        "studioEnabled": cfg.get("studioEnabled", True) is not False,
    }


def fetch_models(root: str, body: dict) -> dict:
    kind = body.get("kind") or "openai"
    base_url = body.get("baseUrl") or ""
    api_key = body.get("apiKey") or ""
    pid = body.get("profileId") or ""
    if pid:
        cfg = _read_json(os.path.join(root, "chat_config.json"))
        saved = next((x for x in (cfg.get("profiles") or []) if x.get("id") == pid), None)
        if saved:
            if not base_url:
                kind = saved.get("kind") or kind
                base_url = saved.get("baseUrl") or ""
            if not api_key:
                api_key = saved.get("apiKey") or ""
    proto = _normalize_proto(kind)
    _, models_url = _endpoint_urls(proto, base_url)
    headers = {"Accept": "application/json"}
    key = api_key.strip()
    if proto == "anthropic":
        if key:
            headers["x-api-key"] = key
        headers["anthropic-version"] = "2023-06-01"
    elif proto == "gemini":
        if key:
            headers["x-goog-api-key"] = key
    elif key:
        headers["Authorization"] = f"Bearer {key}"

    status, data = _http_json("GET", models_url, headers, None, 25)
    ids = set()
    if 200 <= status < 300:
        if isinstance(data.get("data"), list):
            for item in data["data"]:
                mid = (item.get("id") or "").strip() if isinstance(item, dict) else ""
                if mid:
                    ids.add(mid)
        elif isinstance(data.get("models"), list):
            for item in data["models"]:
                if not isinstance(item, dict):
                    continue
                methods = item.get("supportedGenerationMethods")
                if isinstance(methods, list) and "generateContent" not in methods:
                    continue
                mid = ((item.get("name") or item.get("id") or "").strip()).removeprefix("models/")
                if mid:
                    ids.add(mid)

    if not ids and proto == "openai" and "11434" in base_url:
        root_url = base_url.strip().rstrip("/").removesuffix("/v1")
        try:
            st, tags = _http_json("GET", f"{root_url}/api/tags", headers, None, 10)
            if 200 <= st < 300 and isinstance(tags.get("models"), list):
                for item in tags["models"]:
                    name = (item.get("name") or "").strip() if isinstance(item, dict) else ""
                    if name:
                        ids.add(name)
        except Exception:
            pass

    if not (200 <= status < 300) and not ids:
        raise RuntimeError(_provider_error(status, data))
    if not ids:
        raise RuntimeError("Endpoint returned 0 models — type a model ID manually below.")
    return {"ok": True, "models": sorted(ids)}


def send_chat_turn(root: str, body: dict, mcp_tools: list, skills: list, global_prompt: str, studio: dict) -> dict:
    cfg = _read_json(os.path.join(root, "chat_config.json"))
    pid = body.get("profileId") or cfg.get("activeProfileId") or ""
    saved = next((x for x in (cfg.get("profiles") or []) if x.get("id") == pid), {})
    kind = body.get("kind") or saved.get("kind") or "openai"
    base_url = body.get("baseUrl") or saved.get("baseUrl") or ""
    api_key = body.get("apiKey") or saved.get("apiKey") or ""
    model = (body.get("model") or saved.get("defaultModel") or cfg.get("activeModel") or "").strip()
    if not model:
        raise ValueError("Select or add a model first")
    use_tools = body.get("useTools", True) is not False

    proto = _normalize_proto(kind)
    chat_url, _ = _endpoint_urls(proto, base_url, model)
    s_app = bool(studio.get("app"))
    s_place = bool(studio.get("place"))

    sys_parts = [
        "You are ZeroScript Studio AI inside the ZeroScript desktop app.",
        (f"Roblox Studio MCP is ACTIVE automatically ({len(mcp_tools)} tools; studio_open={s_app}, place_ready={s_place}). NEVER ask to start an agent — invoke tools directly."
         if use_tools else "Chat Studio mode: direct conversation (tools paused by user)."),
        'OUTPUT FORMAT (STRICT):\n- Keep answers concise, crisp, and technical. No filler preambles or closing fluff.\n- NEVER output triple quotes ("""), decorative star dividers (***), or walls of raw asterisks (**).\n- NEVER dump raw tool call JSON objects or huge raw logs into prose.',
        "ROBLOX ANTI-SLOP: Keep SmoothPlastic materials, NO workspace.Terrain unless asked, pass timeout to WaitForChild(name, 5), use script_read before multi_edit.",
    ]
    if global_prompt.strip():
        sys_parts.append(f"User custom instructions:\n{global_prompt.strip()}")
    system_prompt = "\n\n".join(sys_parts)

    tools = []
    if use_tools:
        seen = set()
        for t in mcp_tools:
            name = (t.get("name") or "").strip()
            if not name or name in seen:
                continue
            seen.add(name)
            desc = ((t.get("description") or "Execute Roblox Studio command").splitlines()[0]).strip()[:220]
            tools.append({"name": name, "description": desc, "parameters": _sanitize_schema(t.get("inputSchema"))})

    messages = body.get("messages") or []
    key = api_key.strip()

    if proto == "anthropic":
        if not key:
            raise ValueError("Anthropic API key is required")
        headers = {"Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}
        msg_list = []
        for m in messages:
            role = m.get("role") or "user"
            if role == "tool":
                blk = {"type": "tool_result", "tool_use_id": m.get("toolCallId") or "tool_1", "content": m.get("content") or ""}
                if msg_list and msg_list[-1]["role"] == "user" and isinstance(msg_list[-1]["content"], list):
                    msg_list[-1]["content"].append(blk)
                else:
                    msg_list.append({"role": "user", "content": [blk]})
            elif role == "assistant":
                blocks = []
                if (m.get("content") or "").strip():
                    blocks.append({"type": "text", "text": m["content"].strip()})
                for tc in (m.get("toolCalls") or []):
                    blocks.append({"type": "tool_use", "id": tc.get("id") or "tool_1", "name": tc.get("name") or "", "input": tc.get("arguments") or {}})
                if blocks:
                    msg_list.append({"role": "assistant", "content": blocks})
            else:
                msg_list.append({"role": "user", "content": m.get("content") or ""})
        payload: dict = {"model": model, "max_tokens": 4096, "system": system_prompt, "messages": msg_list}
        if tools:
            payload["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]
        status, data = _http_json("POST", chat_url, headers, payload, 120)
        if not (200 <= status < 300):
            raise RuntimeError(_provider_error(status, data))
        text_parts, tcs = [], []
        for blk in (data.get("content") or []):
            if blk.get("type") == "text":
                text_parts.append(blk.get("text") or "")
            elif blk.get("type") == "tool_use":
                tcs.append({"id": blk.get("id") or "tool_1", "name": blk.get("name") or "", "arguments": blk.get("input") or {}})
        raw = "\n".join(text_parts)
        clean, fb = _extract_fallback_commands(raw) if not tcs else (sanitize_reply_text(raw), [])
        return {"ok": True, "text": clean, "toolCalls": tcs or fb, "usage": data.get("usage")}

    if proto == "gemini":
        if not key:
            raise ValueError("Gemini API key is required")
        headers = {"Content-Type": "application/json", "x-goog-api-key": key}
        contents = []
        for m in messages:
            role = m.get("role") or "user"
            if role == "tool":
                part = {"functionResponse": {"name": m.get("name") or "tool", "response": {"result": m.get("content") or ""}}}
                if contents and contents[-1]["role"] == "user" and any("functionResponse" in p for p in contents[-1]["parts"]):
                    contents[-1]["parts"].append(part)
                else:
                    contents.append({"role": "user", "parts": [part]})
            elif role == "assistant":
                parts = []
                if (m.get("content") or "").strip():
                    parts.append({"text": m["content"].strip()})
                for tc in (m.get("toolCalls") or []):
                    parts.append({"functionCall": {"name": tc.get("name") or "", "args": tc.get("arguments") or {}}})
                if parts:
                    contents.append({"role": "model", "parts": parts})
            else:
                contents.append({"role": "user", "parts": [{"text": m.get("content") or ""}]})
        payload = {"systemInstruction": {"parts": [{"text": system_prompt}]}, "contents": contents}
        if tools:
            payload["tools"] = [{"functionDeclarations": tools}]
        status, data = _http_json("POST", chat_url, headers, payload, 120)
        if not (200 <= status < 300):
            raise RuntimeError(_provider_error(status, data))
        text_parts, tcs = [], []
        cands = data.get("candidates") or []
        parts = (((cands[0] if cands else {}).get("content") or {}).get("parts") or [])
        for p in parts:
            if isinstance(p.get("text"), str):
                text_parts.append(p["text"])
            if isinstance(p.get("functionCall"), dict):
                fc = p["functionCall"]
                if fc.get("name"):
                    tcs.append({"id": f"gem_{int(time.time()*1000)}_{len(tcs)}", "name": fc["name"], "arguments": fc.get("args") or {}})
        raw = "\n".join(text_parts)
        clean, fb = _extract_fallback_commands(raw) if not tcs else (sanitize_reply_text(raw), [])
        return {"ok": True, "text": clean, "toolCalls": tcs or fb, "usage": data.get("usageMetadata")}

    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    is_free_relay = "text.pollinations.ai" in chat_url
    effective_sys = system_prompt
    if is_free_relay:
        studio_line = f"Roblox Studio MCP is CONNECTED ({len(mcp_tools)} tools; studio_open={s_app}, place_ready={s_place})." if use_tools else "Direct chat mode (Studio tools paused)."
        tool_hint = (
            ' To run Luau in Studio, output ###LUA###\\n<luau code>\\n###END_LUA###. '
            'To call a Studio tool (e.g. search_game_tree, inspect_instance, script_read, multi_edit, start_stop_play), '
            'output {"command":"tool_name","params":{...}}.'
            if use_tools else ""
        )
        effective_sys = f"You are ZeroScript Studio AI inside the ZeroScript desktop app. {studio_line}{tool_hint} Keep replies concise and helpful."
    msg_list = [{"role": "system", "content": effective_sys}]
    for m in messages:
        role = m.get("role") or "user"
        if role == "tool":
            if m.get("fromFallback"):
                msg_list.append({"role": "user", "content": f"Output of '{m.get('name') or 'command'}':\n{m.get('content') or ''}"})
            else:
                msg_list.append({"role": "tool", "tool_call_id": m.get("toolCallId") or "tool_1", "content": m.get("content") or ""})
        elif role == "assistant":
            txt = (m.get("content") or "").strip()
            native_tcalls = [tc for tc in (m.get("toolCalls") or []) if not tc.get("fromFallback")]
            entry: dict = {
                "role": "assistant",
                "content": None if (not txt and native_tcalls) else (txt or "Executed Studio command."),
            }
            if native_tcalls and not is_free_relay:
                entry["tool_calls"] = [
                    {"id": tc.get("id") or "tool_1", "type": "function", "function": {"name": tc.get("name") or "", "arguments": json.dumps(tc.get("arguments") or {})}}
                    for tc in native_tcalls
                ]
            msg_list.append(entry)
        else:
            imgs = m.get("images") if isinstance(m.get("images"), list) else []
            if imgs:
                parts = [{"type": "text", "text": m.get("content") or "Build this reference object using Blender 3D in Roblox Studio."}]
                for u in imgs[:4]:
                    if isinstance(u, str) and u.startswith("data:image/"):
                        parts.append({"type": "image_url", "image_url": {"url": u}})
                msg_list.append({"role": "user", "content": parts})
            else:
                msg_list.append({"role": "user", "content": m.get("content") or ""})
    payload = {"model": model, "messages": msg_list}
    if tools and not is_free_relay:
        payload["tools"] = [{"type": "function", "function": t} for t in tools]
        payload["tool_choice"] = "auto"
    status, data = _http_json_retry("POST", chat_url, headers, payload, 120)
    if status == 413 and "tools" in payload:
        payload.pop("tools", None)
        payload.pop("tool_choice", None)
        status, data = _http_json_retry("POST", chat_url, headers, payload, 120)
    if is_free_relay and status == 400:
        for _ in range(3):
            time.sleep(0.5)
            payload["model"] = "openai"
            status, data = _http_json("POST", chat_url, headers, payload, 120)
            if 200 <= status < 300:
                break
    if not (200 <= status < 300):
        raise RuntimeError(_provider_error(status, data))
    choice = ((data.get("choices") or [{}])[0])
    msg = choice.get("message") or {}
    raw = msg.get("content") or ""
    tcs = []
    for tc in (msg.get("tool_calls") or []):
        fn = tc.get("function") or {}
        name = (fn.get("name") or "").strip()
        if not name:
            continue
        raw_args = fn.get("arguments")
        if isinstance(raw_args, dict):
            args = raw_args
        else:
            try:
                args = json.loads(raw_args or "{}")
            except Exception:
                args = {}
        tcs.append({"id": tc.get("id") or "tool_1", "name": name, "arguments": args if isinstance(args, dict) else {}})
    clean, fb = _extract_fallback_commands(raw) if not tcs else (sanitize_reply_text(raw), [])
    return {"ok": True, "text": clean, "toolCalls": tcs or fb, "truncated": choice.get("finish_reason") == "length", "usage": data.get("usage")}


# ── ElevenLabs AudioLab (SFX, Voice TTS, Music) ─────────────────────────────

def _el_library_dir(root: str) -> str:
    return os.path.join(root, "audiolab")


def _el_read_library(root: str) -> list:
    path = os.path.join(_el_library_dir(root), "library.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            v = json.load(f)
            return v if isinstance(v, list) else []
    except Exception:
        return []


def _el_write_library(root: str, items: list) -> None:
    d = _el_library_dir(root)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "library.json")
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _el_read_env_key(root: str) -> str:
    for fn in (".env.local", ".env"):
        p = os.path.join(root, fn)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    t = line.strip()
                    if not t or t.startswith("#") or "=" not in t:
                        continue
                    k, v = t.split("=", 1)
                    if k.strip() == "ELEVENLABS_API_KEY":
                        clean = v.strip().strip('"').strip("'").strip()
                        if clean:
                            return clean
        except Exception:
            pass
    return (os.environ.get("ELEVENLABS_API_KEY") or "").strip()


def resolve_elevenlabs_key(root: str, settings: dict, override: str | None = None) -> str:
    if override and override.strip():
        return override.strip()
    sk = (settings.get("elevenLabsApiKey") or "").strip()
    return sk or _el_read_env_key(root)


def mask_elevenlabs_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    return "••••" if len(k) <= 10 else f"{k[:5]}••••{k[-4:]}"


def _el_request(method: str, url: str, api_key: str, body: dict | None = None, timeout: int = 120) -> tuple[int, bytes]:
    headers = {"xi-api-key": api_key.strip()}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, (e.read() if e.fp else b"")
    except Exception as e:
        raise RuntimeError(str(e)) from e


def _el_error(status: int, raw: bytes) -> str:
    try:
        doc = json.loads(raw.decode("utf-8", errors="replace"))
        det = doc.get("detail")
        msg = (det.get("message") if isinstance(det, dict) else det) or (doc.get("error") or {}).get("message") or doc.get("message")
        if msg:
            return f"ElevenLabs HTTP {status}: {str(msg).strip()}"
    except Exception:
        pass
    return f"ElevenLabs HTTP {status}: {raw.decode('utf-8', errors='replace')[:260].strip()}"


def audiolab_voices_and_sub(api_key: str) -> dict:
    if not api_key.strip():
        raise ValueError("Enter your ElevenLabs API key first")
    st, raw = _el_request("GET", "https://api.elevenlabs.io/v1/voices", api_key, None, 25)
    if not (200 <= st < 300):
        raise RuntimeError(_el_error(st, raw))
    doc = json.loads(raw.decode("utf-8", errors="replace"))
    voices = [
        {
            "id": v.get("voice_id"),
            "name": v.get("name"),
            "category": v.get("category") or "premade",
            "description": v.get("description") or "",
            "labels": v.get("labels"),
            "previewUrl": v.get("preview_url"),
        }
        for v in (doc.get("voices") or [])
    ]
    sub = None
    try:
        sst, sraw = _el_request("GET", "https://api.elevenlabs.io/v1/user/subscription", api_key, None, 20)
        if 200 <= sst < 300:
            sd = json.loads(sraw.decode("utf-8", errors="replace"))
            sub = {"tier": sd.get("tier") or "free", "status": sd.get("status") or "active", "used": sd.get("character_count") or 0, "limit": sd.get("character_limit") or 0}
    except Exception:
        pass
    return {"ok": True, "voices": voices, "subscription": sub}


def audiolab_generate(root: str, api_key: str, body: dict) -> dict:
    import base64

    if not api_key.strip():
        raise ValueError("ElevenLabs API key is required")
    mode = (body.get("mode") or "sfx").strip().lower()
    prompt = (body.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("Enter a prompt or text first")
    fmt = body.get("outputFormat") or "mp3_44100_128"

    if mode == "tts":
        vid = (body.get("voiceId") or "21m00Tcm4TlvDq8ikWAM").strip()
        if not vid or not re.match(r"^[A-Za-z0-9_-]+$", vid):
            raise ValueError("Invalid voice ID")
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format={fmt}"
        payload = {
            "text": prompt,
            "model_id": body.get("modelId") or "eleven_flash_v2_5",
            "voice_settings": {
                "stability": max(0.0, min(1.0, float(body.get("stability") or 0.5))),
                "similarity_boost": max(0.0, min(1.0, float(body.get("similarityBoost") or 0.75))),
                "style": max(0.0, min(1.0, float(body.get("style") or 0.0))),
                "use_speaker_boost": True,
            },
        }
    elif mode == "music":
        url = f"https://api.elevenlabs.io/v1/music?output_format={fmt}"
        payload = {"prompt": prompt, "force_instrumental": bool(body.get("forceInstrumental", True))}
        if body.get("musicLengthMs") is not None:
            payload["music_length_ms"] = max(3000, min(180000, int(body["musicLengthMs"])))
        if body.get("modelId"):
            payload["model_id"] = body["modelId"]
    else:
        mode = "sfx"
        url = f"https://api.elevenlabs.io/v1/sound-generation?output_format={fmt}"
        payload = {
            "text": prompt,
            "prompt_influence": max(0.0, min(1.0, float(body.get("promptInfluence") if body.get("promptInfluence") is not None else 0.35))),
            "model_id": body.get("modelId") or "eleven_text_to_sound_v2",
        }
        dur = body.get("durationSeconds")
        if dur is not None and float(dur) >= 0.5:
            payload["duration_seconds"] = max(0.5, min(30.0, float(dur)))
        if body.get("loop"):
            payload["loop"] = True

    st, raw = _el_request("POST", url, api_key, payload, 120)
    if not (200 <= st < 300):
        raise RuntimeError(_el_error(st, raw))
    if not raw:
        raise RuntimeError("ElevenLabs returned an empty audio stream")

    now = int(time.time())
    slug = re.sub(r"[^a-z0-9]+", "-", prompt.lower()).strip("-")[:36].strip("-") or "audio"
    item_id = f"{mode}_{now}_{int(time.time() * 1000) % 100000}"
    fname = f"{item_id}_{slug}.mp3"
    out_dir = _el_library_dir(root)
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, fname)
    with open(out_path, "wb") as f:
        f.write(raw)

    item = {
        "id": item_id,
        "mode": mode,
        "title": (body.get("title") or "").strip() or prompt[:48],
        "prompt": prompt,
        "voiceName": (body.get("voiceName") or "").strip(),
        "fileName": fname,
        "filePath": out_path,
        "bytes": len(raw),
        "createdAt": now,
    }
    lib = _el_read_library(root)
    lib.insert(0, item)
    lib = lib[:60]
    _el_write_library(root, lib)
    return {
        "ok": True,
        "item": item,
        "history": lib,
        "audioBase64": base64.b64encode(raw).decode("ascii"),
        "mimeType": "audio/mpeg",
    }


def _find_studio_sounds_dir() -> str:
    import launch_studio_mcp
    mcp = launch_studio_mcp.find_studio_mcp()
    if not mcp:
        raise FileNotFoundError("Roblox Studio installation not found")
    parent = os.path.dirname(mcp)
    if sys.platform == "darwin":
        res = os.path.join(os.path.dirname(parent), "Resources", "content", "sounds")
        if os.path.isdir(res):
            return res
    cand = os.path.join(parent, "content", "sounds")
    if os.path.isdir(cand):
        return cand
    raise FileNotFoundError("Roblox Studio content/sounds directory not found")


def audiolab_import_studio(root: str, clip_id: str, call_tool_fn, looped: bool = False) -> dict:
    import shutil
    lib = _el_read_library(root)
    item = next((x for x in lib if x.get("id") == clip_id), None)
    if not item:
        raise FileNotFoundError("Audio item not found")
    fname = item.get("fileName") or ""
    if not fname or "/" in fname or "\\" in fname or ".." in fname:
        raise ValueError("Invalid filename")
    src = os.path.join(_el_library_dir(root), fname)
    if not os.path.isfile(src):
        raise FileNotFoundError("Audio file missing on disk")

    st_res = call_tool_fn("list_roblox_studios", {}, 10) or {}
    st_doc = json.loads(st_res.get("text") or "{}")
    studios = st_doc.get("studios") or []
    if not studios:
        raise RuntimeError("Open a place in Roblox Studio first")
    studio = studios[0]
    studio_id = studio.get("id")
    studio_name = studio.get("name") or "Roblox Studio"

    sounds_dir = _find_studio_sounds_dir()
    dest_name = f"zs_{fname}"
    os.makedirs(sounds_dir, exist_ok=True)
    shutil.copy2(src, os.path.join(sounds_dir, dest_name))
    sound_id = f"rbxasset://sounds/{dest_name}"
    clean_name = re.sub(r"[^A-Za-z0-9 _-]+", "", item.get("title") or "ZeroScriptSound")[:40].strip() or "ZeroScriptSound"

    luau = f"""local SoundService = game:GetService("SoundService")
local ContentProvider = game:GetService("ContentProvider")
local Selection = game:GetService("Selection")
local clipId = {json.dumps(clip_id)}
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
sound.Name = {json.dumps(clean_name)}
sound.SoundId = {json.dumps(sound_id)}
sound.Looped = {"true" if looped else "false"}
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
}}"""
    ex_res = call_tool_fn("execute_luau", {"studio_id": studio_id, "datamodel_type": "Edit", "code": luau}, 20) or {}
    parsed = json.loads(ex_res.get("text") or "{}") if (ex_res.get("text") or "").strip().startswith("{") else {}
    return {
        "ok": True,
        "studioName": studio_name,
        "soundId": parsed.get("soundId") or sound_id,
        "fullName": parsed.get("fullName") or "SoundService.ZeroScriptAudio",
        "isLoaded": parsed.get("isLoaded", True),
        "timeLength": parsed.get("timeLength") or 0.0,
    }

