use serde_json::{json, Value};
use std::{
    collections::{hash_map::DefaultHasher, HashMap},
    hash::{Hash, Hasher},
    path::{Path, PathBuf},
    sync::{Mutex, OnceLock},
    time::{Duration, Instant},
};
use tauri::{
    webview::{PageLoadEvent, WebviewBuilder},
    AppHandle, LogicalPosition, LogicalSize, Manager, Webview, WebviewUrl,
};

const USER_AGENT: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36 Edg/134.0.0.0";

pub struct WorkspaceState {
    pub root: PathBuf,
    pub active: Mutex<Option<String>>,
    pub open: Mutex<Vec<String>>,
    pub storage_lock: Mutex<()>,
}

impl WorkspaceState {
    pub fn new(root: PathBuf) -> Self {
        Self {
            root,
            active: Mutex::new(None),
            open: Mutex::new(Vec::new()),
            storage_lock: Mutex::new(()),
        }
    }
}

struct ProviderSpec {
    id: &'static str,
    url: &'static str,
    hosts: &'static [&'static str],
    script: &'static str,
    main_world: Option<&'static str>,
    extra_css: Option<&'static str>,
}

const PROVIDERS: &[ProviderSpec] = &[
    ProviderSpec {
        id: "claude",
        url: "https://claude.ai/new",
        hosts: &["claude.ai"],
        script: "providers/claude.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "deepseek",
        url: "https://chat.deepseek.com/",
        hosts: &["chat.deepseek.com", "deepseek.com"],
        script: "providers/deepseek.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "chatgpt",
        url: "https://chatgpt.com/",
        hosts: &["chatgpt.com", "www.chatgpt.com", "chat.openai.com"],
        script: "providers/chatgpt.js",
        main_world: Some("providers/chatgpt-cm.js"),
        extra_css: None,
    },
    ProviderSpec {
        id: "gemini",
        url: "https://gemini.google.com/app",
        hosts: &["gemini.google.com"],
        script: "providers/gemini.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "aistudio",
        url: "https://aistudio.google.com/prompts/new_chat",
        hosts: &["aistudio.google.com"],
        script: "providers/aistudio.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "grok",
        url: "https://grok.com/",
        hosts: &["grok.com", "x.com"],
        script: "providers/grok.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "mistral",
        url: "https://chat.mistral.ai/",
        hosts: &["chat.mistral.ai"],
        script: "providers/mistral.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "kimi",
        url: "https://www.kimi.ai/",
        hosts: &["www.kimi.ai", "kimi.ai", "www.kimi.com", "kimi.com", "kimi.moonshot.cn"],
        script: "providers/kimi.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "glm",
        url: "https://chat.z.ai/",
        hosts: &["chat.z.ai", "z.ai"],
        script: "providers/glm.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "qwen",
        url: "https://chat.qwen.ai/",
        hosts: &["chat.qwen.ai", "qwen.ai"],
        script: "providers/qwen.js",
        main_world: Some("providers/qwen-net.js"),
        extra_css: None,
    },
    ProviderSpec {
        id: "arena",
        url: "https://arena.ai/text/direct",
        hosts: &["arena.ai", "www.arena.ai", "lmarena.ai", "www.lmarena.ai", "beta.lmarena.ai", "chat.lmsys.org"],
        script: "providers/arena.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "meta",
        url: "https://www.meta.ai/",
        hosts: &["www.meta.ai", "meta.ai"],
        script: "providers/meta.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "hunyuan",
        url: "https://aistudio.tencent.ai/",
        hosts: &["aistudio.tencent.ai", "yuanbao.tencent.com"],
        script: "providers/hunyuan.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "duckai",
        url: "https://duck.ai/",
        hosts: &["duck.ai", "duckduckgo.com"],
        script: "providers/duckai.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "freebuff",
        url: "https://freebuff.com/app",
        hosts: &["freebuff.com"],
        script: "providers/freebuff.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "mimo",
        url: "https://aistudio.xiaomimimo.com/",
        hosts: &["aistudio.xiaomimimo.com"],
        script: "providers/mimo.js",
        main_world: None,
        extra_css: None,
    },
    ProviderSpec {
        id: "deepai",
        url: "https://deepai.org/chat/deepseek-v4.1-flash",
        hosts: &["deepai.org", "www.deepai.org"],
        script: "providers/deepai.js",
        main_world: None,
        extra_css: Some("providers/deepai.css"),
    },
];

fn find_spec(id: &str) -> Option<&'static ProviderSpec> {
    PROVIDERS.iter().find(|p| p.id == id)
}

fn label_for(tab_id: &str) -> String {
    let clean: String = tab_id
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == '-' || *c == '_')
        .take(40)
        .collect();
    format!("ai-{}", if clean.is_empty() { "default".to_string() } else { clean })
}

fn read_ext_file(root: &Path, rel: &str) -> String {
    std::fs::read_to_string(root.join("zeroscript-extension").join(rel)).unwrap_or_default()
}

fn read_ext_data_url(root: &Path, rel: &str, mime: &str) -> String {
    let Ok(bytes) = std::fs::read(root.join("zeroscript-extension").join(rel)) else {
        return String::new();
    };
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity((bytes.len() + 2) / 3 * 4 + mime.len() + 16);
    out.push_str("data:");
    out.push_str(mime);
    out.push_str(";base64,");
    let mut i = 0;
    while i < bytes.len() {
        let b0 = bytes[i] as u32;
        let b1 = if i + 1 < bytes.len() { bytes[i + 1] as u32 } else { 0 };
        let b2 = if i + 2 < bytes.len() { bytes[i + 2] as u32 } else { 0 };
        let n = (b0 << 16) | (b1 << 8) | b2;
        out.push(TABLE[((n >> 18) & 63) as usize] as char);
        out.push(TABLE[((n >> 12) & 63) as usize] as char);
        out.push(if i + 1 < bytes.len() { TABLE[((n >> 6) & 63) as usize] as char } else { '=' });
        out.push(if i + 2 < bytes.len() { TABLE[(n & 63) as usize] as char } else { '=' });
        i += 3;
    }
    out
}

fn build_init_script(root: &Path, spec: &ProviderSpec) -> String {
    let brand_png = read_ext_data_url(root, "ui/brand.png", "image/png");
    let brand_json = serde_json::to_string(&brand_png).unwrap_or_else(|_| "\"\"".into());
    let doom_webp = read_ext_data_url(root, "ui/doomsday-mini.webp", "image/webp");
    let doom_json = serde_json::to_string(&doom_webp).unwrap_or_else(|_| "\"\"".into());
    let main_world_code = spec
        .main_world
        .map(|rel| read_ext_file(root, rel))
        .unwrap_or_default();
    let hosts_json = serde_json::to_string(spec.hosts).unwrap_or_else(|_| "[]".into());

    format!(
        r#"(function() {{
  if (window.top !== window) return;
  if (window.__ZS_INAPP_SHIM__) return;
  window.__ZS_INAPP_SHIM__ = true;

  if (!globalThis.__zsSetHTML) {{
    let policy = null;
    const SVG_NS = 'http://www.w3.org/2000/svg';
    const VOID_TAGS = new Set(['area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr']);
    const NAMED = {{ amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: '\u00a0', rarr: '\u2192', larr: '\u2190', hellip: '\u2026', middot: '\u00b7', copy: '\u00a9', times: '\u00d7' }};
    function decodeEntities(s) {{
      return String(s).replace(/&(#x[0-9a-fA-F]+|#[0-9]+|[a-zA-Z]+);/g, (m, code) => {{
        if (code[0] === '#') {{
          const n = code[1] === 'x' || code[1] === 'X' ? parseInt(code.slice(2), 16) : parseInt(code.slice(1), 10);
          return Number.isFinite(n) ? String.fromCodePoint(n) : m;
        }}
        return Object.prototype.hasOwnProperty.call(NAMED, code) ? NAMED[code] : m;
      }});
    }}
    function setSafeDOM(el, html) {{
      if (!el) return;
      el.textContent = '';
      const str = String(html == null ? '' : html);
      const stack = [{{ node: el, svg: el.namespaceURI === SVG_NS }}];
      const tagRe = /<!--[\s\S]*?-->|<\/?([a-zA-Z][a-zA-Z0-9:-]*)((?:\s+[^\s=/>]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*)\s*(\/?)>/g;
      let last = 0, match;
      while ((match = tagRe.exec(str))) {{
        if (match.index > last) {{
          stack[stack.length - 1].node.appendChild(document.createTextNode(decodeEntities(str.slice(last, match.index))));
        }}
        last = tagRe.lastIndex;
        const full = match[0];
        if (full.startsWith('<!--')) continue;
        const isClose = full[1] === '/';
        const rawTag = match[1];
        const tag = rawTag.toLowerCase();
        if (isClose) {{
          for (let i = stack.length - 1; i > 0; i--) {{
            if (stack[i].node.localName === tag) {{ stack.length = i; break; }}
          }}
          continue;
        }}
        const parent = stack[stack.length - 1];
        const inSvg = parent.svg || tag === 'svg';
        const node = inSvg ? document.createElementNS(SVG_NS, tag === 'svg' ? 'svg' : rawTag) : document.createElement(tag);
        const attrStr = match[2] || '';
        const attrRe = /([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;
        let am;
        while ((am = attrRe.exec(attrStr))) {{
          const k = am[1];
          const v = am[2] !== undefined ? am[2] : am[3] !== undefined ? am[3] : am[4] !== undefined ? am[4] : '';
          try {{ node.setAttribute(k, decodeEntities(v)); }} catch {{}}
        }}
        parent.node.appendChild(node);
        const selfClose = !!match[3] || (!inSvg && VOID_TAGS.has(tag));
        if (!selfClose) stack.push({{ node, svg: inSvg }});
      }}
      if (last < str.length) {{
        stack[stack.length - 1].node.appendChild(document.createTextNode(decodeEntities(str.slice(last))));
      }}
    }}
    globalThis.__zsSetHTML = function(el, html) {{
      if (!el) return;
      const str = String(html == null ? '' : html);
      if (globalThis.trustedTypes && typeof globalThis.trustedTypes.createPolicy === 'function') {{
        try {{
          if (!policy) policy = globalThis.trustedTypes.createPolicy('zeroscript', {{ createHTML: s => s }});
          if (policy) {{ el.innerHTML = policy.createHTML(str); return; }}
        }} catch {{}}
        setSafeDOM(el, str);
        return;
      }}
      try {{ el.innerHTML = str; return; }} catch {{}}
      setSafeDOM(el, str);
    }};
  }}

  const ALLOWED_HOSTS = {hosts_json};
  function hostAllowed() {{
    const h = String(location.hostname || '').toLowerCase();
    return ALLOWED_HOSTS.some(a => h === a || h.endsWith('.' + a));
  }}

  const BRAND_DATA = {brand_json};
  const DOOM_DATA = {doom_json};
  const listeners = new Set();
  const WS_PORTS = [17613, 17614, 17615, 17616, 17617, 17618];
  let wsConn = null;
  let wsReady = false;
  let wsPortIdx = 0;
  let wsSeq = 1;
  let wsConnectPromise = null;
  const wsPending = new Map();
  let wsStatusCache = null;

  window.__zsBridgeInfo = {{ lastError: '', mode: 'init' }};
  window.__zsLatestStatus = window.__zsLatestStatus || null;
  window.__zsLatestStatusAt = window.__zsLatestStatusAt || 0;
  window.__zsLatestTools = window.__zsLatestTools || [];
  window.__zsDiagBridge = function() {{
    const t = window.__TAURI_INTERNALS__ || (window.__TAURI__ && window.__TAURI__.core);
    return {{
      mode: window.__zsBridgeInfo.mode,
      lastError: window.__zsBridgeInfo.lastError,
      hasTauri: !!(t && typeof t.invoke === 'function'),
      connected: !!(window.__zsLatestStatus && window.__zsLatestStatus.connected),
      toolsCount: Array.isArray(window.__zsLatestTools) ? window.__zsLatestTools.length : 0,
      booted: !!window.__ZS_BOOTED__,
      hasBar: !!document.getElementById('zs-root')
    }};
  }};

  function cacheStatus(msg) {{
    if (msg && msg.type === 'zs-status' && msg.connected === true) {{
      window.__zsLatestStatus = msg;
      window.__zsLatestStatusAt = Date.now();
      if (Array.isArray(msg.toolList) && msg.toolList.length) {{
        window.__zsLatestTools = msg.toolList;
      }}
    }}
  }}

  function hasFreshStatus() {{
    return !!(window.__zsLatestStatus && Date.now() - window.__zsLatestStatusAt < 15000);
  }}

  function tauriInvoke(cmd, args, timeoutMs) {{
    const t = window.__TAURI_INTERNALS__ || (window.__TAURI__ && window.__TAURI__.core);
    if (t && typeof t.invoke === 'function') {{
      const ms = timeoutMs || 6000;
      return new Promise((resolve, reject) => {{
        let settled = false;
        const timer = setTimeout(() => {{
          if (settled) return;
          settled = true;
          reject(new Error('tauriInvoke timeout after ' + ms + 'ms for ' + cmd));
        }}, ms);
        Promise.resolve()
          .then(() => t.invoke(cmd, args || {{}}))
          .then(res => {{
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            window.__zsBridgeInfo.mode = 'tauri-ipc';
            window.__zsBridgeInfo.lastError = '';
            resolve(res);
          }}, err => {{
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            reject(err);
          }});
      }});
    }}
    return Promise.reject(new Error('TAURI_INTERNALS unavailable on remote webview'));
  }}

  function wsStatusFromFrame(frame) {{
    const toolsArr = Array.isArray(frame.tools) ? frame.tools : [];
    const toolsCount = toolsArr.length || (frame.tools || 0);
    if (toolsArr.length) window.__zsLatestTools = toolsArr;
    const prev = window.__zsLatestStatus || {{}};
    const ev = {{
      ok: true,
      type: 'zs-status',
      connected: true,
      mcpAlive: typeof frame.mcp_alive === 'boolean' ? frame.mcp_alive : (typeof frame.alive === 'boolean' ? frame.alive : !!prev.mcpAlive),
      studio: 'studio' in frame ? frame.studio : prev.studio,
      studioApp: 'studio_app' in frame ? frame.studio_app : prev.studioApp,
      studioProc: 'studio_proc' in frame ? frame.studio_proc : prev.studioProc,
      placeName: typeof frame.placeName === 'string' ? frame.placeName : (prev.placeName || ''),
      tools: toolsCount || prev.tools || 0,
      toolList: toolsArr.length ? toolsArr : window.__zsLatestTools,
      servers: Array.isArray(frame.servers) ? frame.servers : (prev.servers || []),
      skills: Array.isArray(frame.skills) ? frame.skills : (prev.skills || []),
      globalPrompt: typeof frame.globalPrompt === 'string' ? frame.globalPrompt : (prev.globalPrompt || '')
    }};
    wsStatusCache = ev;
    cacheStatus(ev);
    return ev;
  }}

  function wsEnsureConnected() {{
    if (wsReady && wsConn && wsConn.readyState === 1) return Promise.resolve(true);
    if (wsConnectPromise) return wsConnectPromise;
    wsConnectPromise = new Promise(resolve => {{
      let tried = 0;
      const tryNext = () => {{
        if (tried >= WS_PORTS.length) {{
          wsConnectPromise = null;
          resolve(false);
          return;
        }}
        const port = WS_PORTS[(wsPortIdx + tried) % WS_PORTS.length];
        tried++;
        let sock;
        let settled = false;
        const waitMs = port === 17613 ? 2000 : 500;
        let timer = setTimeout(() => {{
          if (!settled) {{
            settled = true;
            try {{ sock && sock.close(); }} catch (e) {{}}
            tryNext();
          }}
        }}, waitMs);
        try {{
          sock = new WebSocket('ws://127.0.0.1:' + port);
        }} catch (e) {{
          clearTimeout(timer);
          wsConnectPromise = null;
          resolve(false);
          return;
        }}
        sock.onmessage = ev => {{
          let data;
          try {{ data = JSON.parse(ev.data); }} catch (e) {{ return; }}
          if (data && data.type === 'connected') {{
            wsConn = sock;
            wsReady = true;
            wsPortIdx = WS_PORTS.indexOf(port);
            window.__zsBridgeInfo.mode = 'ws-loopback';
            const st = wsStatusFromFrame(data);
            for (const fn of Array.from(listeners)) {{
              try {{ fn(st, {{}}, function() {{}}); }} catch (e) {{}}
            }}
            if (!settled) {{
              settled = true;
              clearTimeout(timer);
              wsConnectPromise = null;
              resolve(true);
            }}
            return;
          }}
          if (data && (data.type === 'mcp_status' || data.type === 'studio_status' || data.type === 'tools')) {{
            const st = wsStatusFromFrame(data);
            for (const fn of Array.from(listeners)) {{
              try {{ fn(st, {{}}, function() {{}}); }} catch (e) {{}}
            }}
          }}
          if (data && data.id != null && wsPending.has(data.id)) {{
            const entry = wsPending.get(data.id);
            wsPending.delete(data.id);
            clearTimeout(entry.timer);
            let out = data;
            if (data.type === 'tools') {{
              out = {{ ok: true, tools: Array.isArray(data.tools) ? data.tools : window.__zsLatestTools }};
            }} else if (data.type === 'tool_result') {{
              out = data.ok ? {{ ok: true, text: data.text, images: data.images || [], change: data.change }} : {{ ok: false, kind: data.kind, error: data.error }};
            }} else if (data.type === 'skill_content') {{
              out = data.ok ? {{ ok: true, skill: data.skill }} : {{ ok: false, error: data.error }};
            }} else if (data.type === 'zs_kit_result') {{
              out = data.ok ? {{ ok: true, text: data.text, data: data.data }} : {{ ok: false, error: data.error }};
            }}
            entry.resolve(out);
          }}
        }};
        sock.onerror = () => {{
          if (!settled) {{
            settled = true;
            clearTimeout(timer);
            try {{ sock.close(); }} catch (e) {{}}
            tryNext();
          }}
        }};
        sock.onclose = () => {{
          if (wsConn === sock) {{
            wsConn = null;
            wsReady = false;
            for (const [, entry] of wsPending) {{
              clearTimeout(entry.timer);
              entry.resolve({{ ok: false, error: 'bridge closed' }});
            }}
            wsPending.clear();
          }}
        }};
      }};
      tryNext();
    }});
    return wsConnectPromise;
  }}

  function wsSend(msg) {{
    return wsEnsureConnected().then(ok => {{
      if (!ok || !wsConn || wsConn.readyState !== 1) return {{ ok: false, error: 'ws unavailable' }};
      if (msg.type === 'status') {{
        return wsStatusCache || (hasFreshStatus() ? window.__zsLatestStatus : {{ ok: false, error: 'no status' }});
      }}
      if (msg.type === 'reconnect') return {{ ok: true }};
      return new Promise(resolve => {{
        const id = wsSeq++;
        const timeoutMs = (msg.timeout || 120000) + 10000;
        const timer = setTimeout(() => {{
          if (wsPending.has(id)) {{
            wsPending.delete(id);
            resolve({{ ok: false, error: 'bridge timeout' }});
          }}
        }}, timeoutMs);
        wsPending.set(id, {{ resolve, timer }});
        try {{
          wsConn.send(JSON.stringify(Object.assign({{}}, msg, {{ id }})));
        }} catch (e) {{
          clearTimeout(timer);
          wsPending.delete(id);
          resolve({{ ok: false, error: String(e) }});
        }}
      }});
    }});
  }}

  window.__zsDispatchBg = function(msg) {{
    cacheStatus(msg);
    for (const fn of Array.from(listeners)) {{
      try {{ fn(msg, {{}}, function() {{}}); }} catch (e) {{}}
    }}
  }};

  const LS_PREFIX = '__zs_ls_';
  function lsGet(keys) {{
    const out = {{}};
    try {{
      if (keys == null) {{
        for (let i = 0; i < localStorage.length; i++) {{
          const rk = localStorage.key(i);
          if (rk && rk.startsWith(LS_PREFIX)) {{
            out[rk.slice(LS_PREFIX.length)] = JSON.parse(localStorage.getItem(rk));
          }}
        }}
      }} else if (typeof keys === 'string') {{
        const raw = localStorage.getItem(LS_PREFIX + keys);
        if (raw !== null) out[keys] = JSON.parse(raw);
      }} else if (Array.isArray(keys)) {{
        for (const k of keys) {{
          const raw = localStorage.getItem(LS_PREFIX + k);
          if (raw !== null) out[k] = JSON.parse(raw);
        }}
      }} else if (typeof keys === 'object') {{
        for (const k of Object.keys(keys)) {{
          const raw = localStorage.getItem(LS_PREFIX + k);
          out[k] = raw !== null ? JSON.parse(raw) : keys[k];
        }}
      }}
    }} catch (e) {{}}
    return out;
  }}
  function lsSet(items) {{
    try {{
      if (items && typeof items === 'object') {{
        for (const k of Object.keys(items)) {{
          localStorage.setItem(LS_PREFIX + k, JSON.stringify(items[k]));
        }}
      }}
    }} catch (e) {{}}
  }}
  function lsRemove(keys) {{
    try {{
      if (typeof keys === 'string') localStorage.removeItem(LS_PREFIX + keys);
      else if (Array.isArray(keys)) for (const k of keys) localStorage.removeItem(LS_PREFIX + k);
    }} catch (e) {{}}
  }}

  const storageLocal = {{
    get(keys, cb) {{
      const p = tauriInvoke('provider_storage', {{ op: 'get', keys: keys == null ? null : keys }}, 4000).catch(() => lsGet(keys));
      if (typeof cb === 'function') p.then(res => {{ try {{ cb(res || {{}}); }} catch (e) {{}} }});
      return p;
    }},
    set(items, cb) {{
      lsSet(items);
      const p = tauriInvoke('provider_storage', {{ op: 'set', items: items || {{}} }}, 4000).catch(() => ({{ ok: true }}));
      if (typeof cb === 'function') p.then(() => {{ try {{ cb(); }} catch (e) {{}} }});
      return p;
    }},
    remove(keys, cb) {{
      lsRemove(keys);
      const p = tauriInvoke('provider_storage', {{ op: 'remove', keys: keys }}, 4000).catch(() => ({{ ok: true }}));
      if (typeof cb === 'function') p.then(() => {{ try {{ cb(); }} catch (e) {{}} }});
      return p;
    }}
  }};

  const storageOnChanged = {{
    addListener() {{}},
    removeListener() {{}},
    hasListener() {{ return false; }}
  }};

  const runtime = {{
    id: 'zeroscript-inapp',
    lastError: null,
    getManifest() {{ return {{ version: '1.9.5', name: 'ZeroScript In-App' }}; }},
    getURL(path) {{
      if (path && path.indexOf('brand.png') !== -1) return BRAND_DATA;
      if (path && path.indexOf('doomsday-mini.webp') !== -1) return DOOM_DATA;
      return '';
    }},
    sendMessage(msg, cb) {{
      const payload = msg || {{}};
      const invokeTimeout = payload.type === 'call_tool' ? ((payload.timeout || 120000) + 15000) : 5000;
      const p = tauriInvoke('provider_bridge', {{ payload }}, invokeTimeout)
        .catch(err => {{
          window.__zsBridgeInfo.lastError = String(err);
          return wsSend(payload);
        }})
        .then(res => {{
          if (payload.type === 'status') {{
            if (res && res.connected === true) {{
              cacheStatus(res);
              return res;
            }}
            if (hasFreshStatus()) return window.__zsLatestStatus;
          }}
          if (payload.type === 'list_tools') {{
            if (res && Array.isArray(res.tools) && res.tools.length) {{
              window.__zsLatestTools = res.tools;
              return res;
            }}
            if (Array.isArray(window.__zsLatestTools) && window.__zsLatestTools.length) {{
              return {{ ok: true, tools: window.__zsLatestTools }};
            }}
          }}
          if (res && res.ok !== false) return res;
          if (payload.type !== 'status') return res || {{ ok: false, error: 'In-app bridge unavailable' }};
          return hasFreshStatus() ? window.__zsLatestStatus : {{ ok: false, error: window.__zsBridgeInfo.lastError || 'In-app bridge unavailable' }};
        }});
      if (typeof cb === 'function') p.then(res => {{ try {{ cb(res); }} catch (e) {{}} }});
      return p;
    }},
    onMessage: {{
      addListener(fn) {{ if (typeof fn === 'function') listeners.add(fn); }},
      removeListener(fn) {{ listeners.delete(fn); }},
      hasListener(fn) {{ return listeners.has(fn); }}
    }}
  }};

  try {{
    const existingChrome = window.chrome && typeof window.chrome === 'object' ? window.chrome : null;
    const nativeWebview = existingChrome ? existingChrome.webview : undefined;
    const prevRt = existingChrome && existingChrome.runtime && typeof existingChrome.runtime === 'object' ? existingChrome.runtime : {{}};
    const prevSt = existingChrome && existingChrome.storage && typeof existingChrome.storage === 'object' ? existingChrome.storage : {{}};
    const newRuntime = Object.assign({{}}, prevRt, runtime);
    const newStorage = Object.assign({{}}, prevSt, {{ local: storageLocal, onChanged: storageOnChanged }});
    let installedInPlace = false;
    if (existingChrome && Object.isExtensible(existingChrome)) {{
      try {{
        Object.defineProperty(existingChrome, 'runtime', {{ value: newRuntime, writable: true, configurable: true }});
        Object.defineProperty(existingChrome, 'storage', {{ value: newStorage, writable: true, configurable: true }});
        installedInPlace = true;
      }} catch {{}}
    }}
    if (!installedInPlace) {{
      const newChrome = existingChrome ? Object.create(existingChrome) : {{}};
      if (nativeWebview !== undefined) {{
        try {{
          Object.defineProperty(newChrome, 'webview', {{ value: nativeWebview, writable: true, configurable: true }});
        }} catch {{
          try {{ newChrome.webview = nativeWebview; }} catch {{}}
        }}
      }}
      Object.defineProperty(newChrome, 'runtime', {{ value: newRuntime, writable: true, configurable: true }});
      Object.defineProperty(newChrome, 'storage', {{ value: newStorage, writable: true, configurable: true }});
      try {{
        Object.defineProperty(window, 'chrome', {{ value: newChrome, writable: true, configurable: true }});
      }} catch {{
        window.chrome = newChrome;
      }}
    }}
  }} catch (e) {{}}

  if (hostAllowed()) {{
    try {{
{main_world_code}
    }} catch (e) {{}}
  }}
}})();
"#
    )
}

fn build_inject_bundle(root: &Path, spec: &ProviderSpec) -> String {
    let mut css = read_ext_file(root, "overlay.css");
    css.push('\n');
    css.push_str(&read_ext_file(root, "ui/composer-refined.css"));
    if let Some(extra) = spec.extra_css {
        css.push('\n');
        css.push_str(&read_ext_file(root, extra));
    }
    let css_json = serde_json::to_string(&css).unwrap_or_else(|_| "\"\"".into());

    let config_js = read_ext_file(root, "core/config.js");
    let parser_js = read_ext_file(root, "core/parser.js");
    let provider_js = read_ext_file(root, spec.script);
    let theme_js = read_ext_file(root, "ui/theme.js");
    let composer_js = read_ext_file(root, "ui/composer.js");
    let main_js = read_ext_file(root, "core/main.js");
    let missing_assets = config_js.is_empty()
        || parser_js.is_empty()
        || provider_js.is_empty()
        || composer_js.is_empty()
        || main_js.is_empty();

    format!(
        r#"(function() {{
  if (window.__ZS_BOOTED__ && document.getElementById('zs-root')) return;
  if ({missing_assets}) {{
    console.error('[ZS] Missing embedded provider scripts in zeroscript-extension/');
    return;
  }}
  window.__ZS_BOOTED__ = true;

  try {{
    if (!document.getElementById('zs-inapp-style')) {{
      const st = document.createElement('style');
      st.id = 'zs-inapp-style';
      st.textContent = {css_json};
      (document.head || document.documentElement).appendChild(st);
    }}
  }} catch (e) {{}}

  // Keep config, parser, provider, theme, composer, and main in ONE shared lexical
  // scope (matching a Chrome content-script isolated world). Separate try{{}}
  // blocks would block-scope `const ZS`, `const ZSParse`, and `const ZSProvider`
  // and cause ReferenceError when main.js boots.
  try {{
{config_js}
;
{parser_js}
;
{provider_js}
;
globalThis.ZS = ZS;
globalThis.ZSParse = ZSParse;
globalThis.ZSProvider = ZSProvider;
{theme_js}
;
{composer_js}
;
{main_js}
;
  }} catch (e) {{
    window.__ZS_BOOTED__ = false;
    console.error('[ZS] in-app bootstrap failed', e);
  }}
}})();"#
    )
}

fn host_matches(spec: &ProviderSpec, host: &str) -> bool {
    let h = host.to_ascii_lowercase();
    spec.hosts
        .iter()
        .any(|allowed| h == *allowed || h.ends_with(&format!(".{allowed}")))
}

fn inject_into_webview(webview: &Webview, root: &Path, spec: &'static ProviderSpec) {
    let Ok(url) = webview.url() else {
        return;
    };
    let Some(host) = url.host_str() else {
        return;
    };
    if !host_matches(spec, host) {
        return;
    }
    let init_js = build_init_script(root, spec);
    let bundle = build_inject_bundle(root, spec);
    let combined = format!("{init_js}\n;\n{bundle}");
    let _ = webview.eval(&combined);
}

fn hide_all_providers(app: &AppHandle, state: &WorkspaceState) {
    let open = state.open.lock().expect("open lock poisoned").clone();
    for tab in open {
        if let Some(wv) = app.get_webview(&label_for(&tab)) {
            let _ = wv.hide();
        }
    }
    for p in PROVIDERS {
        if let Some(wv) = app.get_webview(&label_for(p.id)) {
            let _ = wv.hide();
        }
    }
}

pub fn broadcast_status_to_providers(app: &AppHandle, status: &Value) {
    static LAST_SENT: OnceLock<Mutex<HashMap<String, (u64, Instant)>>> = OnceLock::new();
    let Ok(json_str) = serde_json::to_string(status) else {
        return;
    };
    let mut hasher = DefaultHasher::new();
    json_str.hash(&mut hasher);
    let digest = hasher.finish();
    let now = Instant::now();
    let script = format!("window.__zsDispatchBg && window.__zsDispatchBg({json_str});");
    let cache = LAST_SENT.get_or_init(|| Mutex::new(HashMap::new()));
    let webviews = app.webviews();
    let mut map = cache.lock().expect("broadcast cache lock poisoned");
    map.retain(|label, _| webviews.contains_key(label));
    for (label, wv) in webviews {
        if label.starts_with("ai-") {
            if let Some((prev_digest, prev_at)) = map.get(&label) {
                if *prev_digest == digest && now.duration_since(*prev_at) < Duration::from_secs(12) {
                    continue;
                }
            }
            map.insert(label, (digest, now));
            let _ = wv.eval(&script);
        }
    }
}

#[tauri::command]
pub async fn workspace_open(
    app: AppHandle,
    state: tauri::State<'_, WorkspaceState>,
    service: tauri::State<'_, std::sync::Arc<crate::service::Service>>,
    id: String,
    tab_id: Option<String>,
    url: Option<String>,
    x: f64,
    y: f64,
    width: f64,
    height: f64,
) -> Result<Value, String> {
    let Some(spec) = find_spec(&id) else {
        return Err(format!("Unknown provider: {id}"));
    };
    let Some(main_win) = app.get_window("main") else {
        return Err("Main window unavailable".into());
    };
    let slot = tab_id.unwrap_or_else(|| spec.id.to_string());
    let label = label_for(&slot);
    let pos = LogicalPosition::new(x.max(0.0), y.max(0.0));
    let size = LogicalSize::new(width.max(320.0), height.max(240.0));

    hide_all_providers(&app, &state);

    if let Some(existing) = app.get_webview(&label) {
        let _ = existing.set_position(pos);
        let _ = existing.set_size(size);
        let _ = existing.show();
        let _ = existing.set_focus();
        inject_into_webview(&existing, &state.root, spec);
    } else {
        let target_url_str = url.as_deref().unwrap_or(spec.url);
        let parsed = url::Url::parse(target_url_str).map_err(|e| e.to_string())?;
        let root = state.root.clone();
        let profile_dir = root.join("webview_profile");
        let _ = std::fs::create_dir_all(&profile_dir);
        let init_js = build_init_script(&root, spec);
        let load_root = root.clone();
        let load_app = app.clone();
        let load_svc = service.inner().clone();
        let load_label = label.clone();

        let builder = WebviewBuilder::new(&label, WebviewUrl::External(parsed))
            .data_directory(profile_dir)
            .user_agent(USER_AGENT)
            .initialization_script(&init_js)
            .on_page_load(move |wv, payload| {
                if matches!(payload.event(), PageLoadEvent::Finished) {
                    inject_into_webview(&wv, &load_root, spec);
                    let status_app = load_app.clone();
                    let status_svc = load_svc.clone();
                    let status_label = load_label.clone();
                    let retry_root = load_root.clone();
                    tauri::async_runtime::spawn(async move {
                        let ev = status_svc.provider_status_event().await;
                        if let Ok(json_str) = serde_json::to_string(&ev) {
                            let script = format!("window.__zsDispatchBg && window.__zsDispatchBg({json_str});");
                            if let Some(target_wv) = status_app.get_webview(&status_label) {
                                let _ = target_wv.eval(&script);
                            }
                        }
                        for delay_ms in [900u64, 2400u64, 5500u64, 10000u64] {
                            tokio::time::sleep(std::time::Duration::from_millis(delay_ms)).await;
                            let Some(target_wv) = status_app.get_webview(&status_label) else {
                                break;
                            };
                            inject_into_webview(&target_wv, &retry_root, spec);
                            let ev2 = status_svc.provider_status_event().await;
                            if let Ok(json_str) = serde_json::to_string(&ev2) {
                                let script = format!("window.__zsDispatchBg && window.__zsDispatchBg({json_str});");
                                let _ = target_wv.eval(&script);
                            }
                        }
                    });
                }
            });

        match main_win.add_child(builder, pos, size) {
            Ok(wv) => {
                let _ = wv.set_focus();
                let mut open = state.open.lock().expect("open lock poisoned");
                if !open.iter().any(|item| item == &slot) {
                    open.push(slot.clone());
                }
            }
            Err(e) => {
                if let Some(existing) = app.get_webview(&label) {
                    let _ = existing.set_position(pos);
                    let _ = existing.set_size(size);
                    let _ = existing.show();
                    let _ = existing.set_focus();
                    inject_into_webview(&existing, &state.root, spec);
                } else {
                    return Err(e.to_string());
                }
            }
        }
    }

    *state.active.lock().expect("active lock poisoned") = Some(slot.clone());
    let ev = service.provider_status_event().await;
    broadcast_status_to_providers(&app, &ev);
    let open_list = state.open.lock().expect("open lock poisoned").clone();
    Ok(json!({ "ok": true, "active": slot, "open": open_list }))
}

#[tauri::command]
pub async fn workspace_bounds(
    app: AppHandle,
    state: tauri::State<'_, WorkspaceState>,
    x: f64,
    y: f64,
    width: f64,
    height: f64,
) -> Result<Value, String> {
    let active = state.active.lock().expect("active lock poisoned").clone();
    if let Some(slot) = active {
        if let Some(wv) = app.get_webview(&label_for(&slot)) {
            let _ = wv.set_position(LogicalPosition::new(x.max(0.0), y.max(0.0)));
            let _ = wv.set_size(LogicalSize::new(width.max(320.0), height.max(240.0)));
        }
    }
    Ok(json!({ "ok": true }))
}

#[tauri::command]
pub async fn workspace_hide_all(
    app: AppHandle,
    state: tauri::State<'_, WorkspaceState>,
) -> Result<Value, String> {
    hide_all_providers(&app, &state);
    *state.active.lock().expect("active lock poisoned") = None;
    Ok(json!({ "ok": true }))
}

#[tauri::command]
pub async fn workspace_reload(
    app: AppHandle,
    state: tauri::State<'_, WorkspaceState>,
    id: String,
) -> Result<Value, String> {
    if let Some(wv) = app.get_webview(&label_for(&id)) {
        let _ = wv.eval("window.__ZS_BOOTED__ = false; location.reload();");
        let _ = state.root.clone();
    }
    Ok(json!({ "ok": true }))
}

#[tauri::command]
pub async fn workspace_navigate(
    app: AppHandle,
    id: String,
    url: String,
) -> Result<Value, String> {
    if let Some(wv) = app.get_webview(&label_for(&id)) {
        let parsed = url::Url::parse(&url).map_err(|e| e.to_string())?;
        wv.navigate(parsed).map_err(|e| e.to_string())?;
    }
    Ok(json!({ "ok": true }))
}

#[tauri::command]
pub async fn workspace_reinject(
    app: AppHandle,
    state: tauri::State<'_, WorkspaceState>,
    service: tauri::State<'_, std::sync::Arc<crate::service::Service>>,
    id: String,
    provider: Option<String>,
) -> Result<Value, String> {
    let prov_id = provider.as_deref().unwrap_or(&id);
    let Some(spec) = find_spec(prov_id) else {
        return Err(format!("Unknown provider: {prov_id}"));
    };
    if let Some(wv) = app.get_webview(&label_for(&id)) {
        let _ = wv.eval("window.__ZS_BOOTED__ = false;");
        inject_into_webview(&wv, &state.root, spec);
        let ev = service.provider_status_event().await;
        broadcast_status_to_providers(&app, &ev);
    }
    Ok(json!({ "ok": true }))
}

#[tauri::command]
pub async fn workspace_close(
    app: AppHandle,
    state: tauri::State<'_, WorkspaceState>,
    id: String,
) -> Result<Value, String> {
    if let Some(wv) = app.get_webview(&label_for(&id)) {
        let _ = wv.close();
    }
    {
        let mut open = state.open.lock().expect("open lock poisoned");
        open.retain(|item| item != &id);
    }
    {
        let mut active = state.active.lock().expect("active lock poisoned");
        if active.as_deref() == Some(id.as_str()) {
            *active = None;
        }
    }
    let open_list = state.open.lock().expect("open lock poisoned").clone();
    Ok(json!({ "ok": true, "open": open_list }))
}

#[tauri::command]
pub async fn workspace_list(
    state: tauri::State<'_, WorkspaceState>,
) -> Result<Value, String> {
    let open = state.open.lock().expect("open lock poisoned").clone();
    let active = state.active.lock().expect("active lock poisoned").clone();
    Ok(json!({ "ok": true, "open": open, "active": active }))
}

#[tauri::command]
pub async fn provider_storage(
    state: tauri::State<'_, WorkspaceState>,
    op: String,
    keys: Option<Value>,
    items: Option<Value>,
) -> Result<Value, String> {
    let _guard = state.storage_lock.lock().expect("storage lock poisoned");
    let path = state.root.join("provider_storage.json");
    let mut map: HashMap<String, Value> = std::fs::read_to_string(&path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();

    match op.as_str() {
        "get" => {
            let mut out = serde_json::Map::new();
            match keys {
                None | Some(Value::Null) => {
                    for (k, v) in map {
                        out.insert(k, v);
                    }
                }
                Some(Value::String(k)) => {
                    if let Some(v) = map.get(&k) {
                        out.insert(k, v.clone());
                    }
                }
                Some(Value::Array(arr)) => {
                    for item in arr {
                        if let Some(k) = item.as_str() {
                            if let Some(v) = map.get(k) {
                                out.insert(k.to_string(), v.clone());
                            }
                        }
                    }
                }
                Some(Value::Object(defaults)) => {
                    for (k, def) in defaults {
                        let val = map.get(&k).cloned().unwrap_or(def);
                        out.insert(k, val);
                    }
                }
                _ => {}
            }
            Ok(Value::Object(out))
        }
        "set" => {
            if let Some(Value::Object(obj)) = items {
                for (k, v) in obj {
                    map.insert(k, v);
                }
                let raw = serde_json::to_string_pretty(&map).map_err(|e| e.to_string())?;
                let tmp = path.with_extension("json.tmp");
                std::fs::write(&tmp, raw).map_err(|e| e.to_string())?;
                let _ = std::fs::rename(&tmp, &path);
            }
            Ok(json!({ "ok": true }))
        }
        "remove" => {
            match keys {
                Some(Value::String(k)) => {
                    map.remove(&k);
                }
                Some(Value::Array(arr)) => {
                    for item in arr {
                        if let Some(k) = item.as_str() {
                            map.remove(k);
                        }
                    }
                }
                _ => {}
            }
            let raw = serde_json::to_string_pretty(&map).map_err(|e| e.to_string())?;
            let tmp = path.with_extension("json.tmp");
            std::fs::write(&tmp, raw).map_err(|e| e.to_string())?;
            let _ = std::fs::rename(&tmp, &path);
            Ok(json!({ "ok": true }))
        }
        _ => Ok(json!({})),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn repo_root() -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .expect("native parent dir")
            .to_path_buf()
    }

    #[test]
    fn all_17_providers_build_valid_init_and_inject_bundles() {
        let root = repo_root();
        assert_eq!(PROVIDERS.len(), 17);
        for spec in PROVIDERS {
            let script_path = root.join("zeroscript-extension").join(spec.script);
            assert!(script_path.is_file(), "Missing script for {}: {:?}", spec.id, script_path);

            let init_js = build_init_script(&root, spec);
            assert!(init_js.contains("if (window.top !== window) return;"), "Missing top-frame guard for {}", spec.id);
            assert!(init_js.contains("globalThis.__zsSetHTML"), "Missing __zsSetHTML for {}", spec.id);
            assert!(init_js.contains("__zsDiagBridge"), "Missing __zsDiagBridge for {}", spec.id);
            assert!(init_js.contains("LS_PREFIX"), "Missing localStorage fallback for {}", spec.id);
            assert!(init_js.contains("nativeWebview"), "Missing window.chrome.webview preservation for {}", spec.id);
            assert!(init_js.contains("tauriInvoke timeout after"), "Missing tauriInvoke timeout guard for {}", spec.id);

            let bundle = build_inject_bundle(&root, spec);
            assert!(!bundle.is_empty(), "Empty inject bundle for {}", spec.id);
            assert!(bundle.contains("zs-theme"), "Missing ui/theme.js in bundle for {}", spec.id);
            assert!(bundle.contains("document.getElementById('zs-root')"), "Missing #zs-root re-boot guard for {}", spec.id);
            assert!(bundle.contains("__zsSetHTML"), "Missing __zsSetHTML in bundle for {}", spec.id);
        }
    }

    #[test]
    fn host_matches_includes_provider_redirects() {
        let check = |id: &str, host: &str| {
            let spec = find_spec(id).expect("provider exists");
            assert!(host_matches(spec, host), "{id} should match {host}");
        };
        check("duckai", "duck.ai");
        check("duckai", "duckduckgo.com");
        check("kimi", "kimi.ai");
        check("kimi", "kimi.com");
        check("kimi", "kimi.moonshot.cn");
        check("qwen", "qwen.ai");
        check("glm", "z.ai");
        check("grok", "x.com");
        check("deepseek", "chat.deepseek.com");
        check("gemini", "gemini.google.com");
        check("aistudio", "aistudio.google.com");
        check("chatgpt", "chat.openai.com");
        check("claude", "claude.ai");
        assert!(!host_matches(find_spec("deepseek").unwrap(), "evil-deepseek.com"));
    }

    #[test]
    fn capabilities_json_valid_and_matches_build_rs_commands() {
        let native_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        let expected_cmds = [
            "allow-request",
            "allow-window-control",
            "allow-auth-complete-google",
            "allow-provider-bridge",
            "allow-workspace-open",
            "allow-workspace-bounds",
            "allow-workspace-hide-all",
            "allow-workspace-reload",
            "allow-workspace-navigate",
            "allow-workspace-reinject",
            "allow-workspace-close",
            "allow-workspace-list",
            "allow-provider-storage",
        ];

        for file in ["default.json", "providers.json", "auth.json"] {
            let p = native_dir.join("capabilities").join(file);
            let raw = std::fs::read_to_string(&p).expect("read capability file");
            let val: Value = serde_json::from_str(&raw).expect("valid capability json");
            let perms = val["permissions"].as_array().expect("permissions array");
            assert!(perms.iter().any(|x| x == "core:default"), "{file} missing core:default");
            for perm in perms {
                let s = perm.as_str().unwrap_or("");
                if s != "core:default" {
                    assert!(expected_cmds.contains(&s), "{file} has unexpected permission {s}");
                }
            }
        }

        let def: Value = serde_json::from_str(&std::fs::read_to_string(native_dir.join("capabilities/default.json")).unwrap()).unwrap();
        assert_eq!(def["local"], true);
        assert!(def.get("remote").is_none(), "default.json must stay local-only");
        assert_eq!(def["webviews"], json!(["ui"]));

        let prov: Value = serde_json::from_str(&std::fs::read_to_string(native_dir.join("capabilities/providers.json")).unwrap()).unwrap();
        assert_eq!(prov["local"], false);
        assert_eq!(prov["webviews"], json!(["ai-*"]));
        let p_perms = prov["permissions"].as_array().unwrap();
        assert!(p_perms.iter().any(|x| x == "allow-provider-bridge"));
        assert!(p_perms.iter().any(|x| x == "allow-provider-storage"));
    }
}

