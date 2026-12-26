(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const IS_TAURI = !!(window.__TAURI_INTERNALS__ && typeof window.__TAURI_INTERNALS__.invoke === "function");

  async function tauriInvoke(cmd, args = {}) {
    if (!IS_TAURI) throw new Error("Native runtime unavailable");
    return window.__TAURI_INTERNALS__.invoke(cmd, args);
  }

  async function api(path, body = null) {
    if (IS_TAURI) {
      return tauriInvoke("request", { action: "api", params: { path, body: body || {} } });
    }
    const opts = body
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : { method: "GET" };
    const r = await fetch(path, opts);
    return r.json();
  }

  const PROVIDERS = [
    { id: "swarm", name: "Unlimited Agents (Swarm)", url: "", tag: "Unlimited ∞", category: "Swarm", vision: true, badge: "∞", color: "#10b981", desc: "Spawn unlimited parallel Roblox Studio AI agents (Architect, Scripter, UI, 3D, QA) using any free engine." },
    { id: "deepseek", name: "DeepSeek", url: "https://chat.deepseek.com/", tag: "Recommended", category: "Coding", vision: true, badge: "DS", color: "#4f7cff", desc: "Unified reasoning model with live Studio screenshots and clean command output." },
    { id: "claude", name: "Claude", url: "https://claude.ai/new", tag: "Top Coding", category: "Coding", vision: true, badge: "CL", color: "#d97757", desc: "Anthropic Claude for ultra-clean Luau architecture and multi-step UI edits." },
    { id: "chatgpt", name: "ChatGPT", url: "https://chatgpt.com/", tag: "Popular", category: "Coding", vision: false, badge: "OA", color: "#10a37f", desc: "OpenAI GPT with CodeMirror reading, amnesia recovery, and persistence." },
    { id: "gemini", name: "Google Gemini", url: "https://gemini.google.com/app", tag: "Vision", category: "Vision", vision: true, badge: "GM", color: "#3b82f6", desc: "Multimodal Gemini with Studio screenshots and automatic error recovery." },
    { id: "aistudio", name: "Google AI Studio", url: "https://aistudio.google.com/prompts/new_chat", tag: "Free Pro", category: "Coding", vision: true, badge: "AS", color: "#4285f4", desc: "Free Gemini Pro/Flash in Google AI Studio with huge context and vision." },
    { id: "grok", name: "Grok", url: "https://grok.com/", tag: "Fast", category: "Fast", vision: true, badge: "GK", color: "#52525b", desc: "xAI Grok with fast streaming responses, vision screenshots, and execution." },
    { id: "mistral", name: "Mistral Le Chat", url: "https://chat.mistral.ai/", tag: "Fast Coding", category: "Fast", vision: true, badge: "MS", color: "#f97316", desc: "Fast Mistral coding & reasoning agent wired directly to Roblox Studio." },
    { id: "kimi", name: "Kimi", url: "https://www.kimi.ai/", tag: "Agentic", category: "Coding", vision: true, badge: "KM", color: "#0ea5e9", desc: "Moonshot AI with strong multi-step tool execution and vision support." },
    { id: "glm", name: "GLM (Z.ai)", url: "https://chat.z.ai/", tag: "Multimodal", category: "Vision", vision: true, badge: "GL", color: "#8b5cf6", desc: "Zhipu GLM with deep code understanding and vision capabilities." },
    { id: "qwen", name: "Qwen", url: "https://chat.qwen.ai/", tag: "Fast", category: "Fast", vision: true, badge: "QW", color: "#6366f1", desc: "Alibaba Qwen with high-speed structured Luau & JSON tool output." },
    { id: "arena", name: "Arena", url: "https://arena.ai/text/direct", tag: "Multi-model", category: "Multi-model", vision: true, badge: "AR", color: "#ec4899", desc: "Direct-mode access to top frontier models in one place." },
    { id: "meta", name: "Meta AI", url: "https://www.meta.ai/", tag: "Vision", category: "Vision", vision: true, badge: "MA", color: "#2563eb", desc: "Llama playground with image & Roblox Studio integration." },
    { id: "hunyuan", name: "Tencent Hunyuan", url: "https://aistudio.tencent.ai/", tag: "Hy4 Flash", category: "Coding", vision: true, badge: "HY", color: "#006eff", desc: "Tencent Hy4 Flash with High reasoning mode and spacious context." },
    { id: "duckai", name: "Duck.ai", url: "https://duck.ai/", tag: "No Login", category: "Multi-model", vision: true, badge: "DK", color: "#de5833", desc: "Zero-account anonymous access to GPT, Claude, Mistral & Gemma models." },
    { id: "freebuff", name: "Freebuff", url: "https://freebuff.com/app", tag: "Unlimited", category: "Coding", vision: false, badge: "FB", color: "#14b8a6", desc: "Free coding workspace powered by DeepSeek with unlimited sessions." },
    { id: "mimo", name: "Xiaomi MiMo", url: "https://aistudio.xiaomimimo.com/", tag: "MiMo V2.6", category: "Fast", vision: false, badge: "MM", color: "#ff6900", desc: "Xiaomi MiMo-V2.6-Pro & UltraSpeed chat studio." },
    { id: "deepai", name: "DeepAI", url: "https://deepai.org/chat/deepseek-v4.1-flash", tag: "No Login", category: "Fast", vision: false, badge: "DA", color: "#7c3aed", desc: "Instant no-login DeepSeek chat wired directly to Roblox Studio." },
  ];

  const state = {
    view: "chat",
    openTabs: [],
    activeTab: null,
    fullAutonomy: true,
    blenderMode: false,
    chatRefImages: [],
    chatBusy: false,
    provFilter: "all",
    provQuery: "",
    skills: [],
    skillCat: "All",
    skillQuery: "",
    editingSkillId: null,
    modules: [],
    activeModule: null,
    chatProfiles: [],
    chatSelectedProfile: "",
    chatMessages: [],
    settings: {},
    status: null,
    modalDepth: 0,
    updateInfo: null,
    tokenSummary: null,
    tokenPeriod: "daily",
    antigravityStatus: null,
    prevNonXmasTheme: "obsidian",
    vaultPack: "",
    vaultCat: "",
    vaultQuery: "",
    vaultPacks: [],
    icons: [],
    iconPack: "all",
    iconQuery: "",
    iconLimit: 60,
    selectedIcon: null,
    iconCache: {},
    reasoningLevel: "medium",
    tabMeta: {},
    swarmSeq: 1,
  };

  function toast(msg) {
    const host = $("#toast-host");
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    host.appendChild(el);
    setTimeout(() => el.remove(), 2600);
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function providerById(id) {
    return PROVIDERS.find((p) => p.id === id);
  }

  function providerLogoUrl(id) {
    return (window.ZS_LOGOS && window.ZS_LOGOS[id]) || "";
  }

  function providerIconHtml(p, size = 36) {
    const logo = providerLogoUrl(p.id);
    const darkInvert = (p.id === "chatgpt" || p.id === "grok" || p.id === "mimo") && document.documentElement.dataset.theme === "light";
    if (logo) {
      return `<span class="prov-badge" style="width:${size}px;height:${size}px;background:${p.color}22;border-color:${p.color}55;"><img src="${logo}" alt="${esc(p.name)}" style="width:${Math.round(size * 0.62)}px;height:${Math.round(size * 0.62)}px;${darkInvert ? "filter:invert(1);" : ""}" /></span>`;
    }
    return `<span class="prov-badge" style="width:${size}px;height:${size}px;background:${p.color}">${esc(p.badge)}</span>`;
  }

  // ── Window Controls & Drag ──────────────────────────────────────────
  function initWindowChrome() {
    if (!IS_TAURI) {
      $("#win-controls").classList.add("hidden");
      return;
    }
    // Tauri handles title-bar dragging and double-click maximize through the
    // data-tauri-drag-region attributes in index.html. Do not also start a
    // drag through IPC here, or Windows WebView2 can receive duplicate requests.
    $("#win-min").addEventListener("click", () => tauriInvoke("window_control", { action: "minimize" }).catch(() => {}));
    $("#win-max").addEventListener("click", () => tauriInvoke("window_control", { action: "toggle_maximize" }).catch(() => {}));
    $("#win-close").addEventListener("click", () => tauriInvoke("window_control", { action: "close" }).catch(() => {}));
  }

  // ── Embedded In-App AI Workspace ────────────────────────────────────
  function getViewportBounds() {
    const vp = $("#ai-viewport");
    const r = vp.getBoundingClientRect();
    return {
      x: Math.round(r.left),
      y: Math.round(r.top),
      width: Math.max(320, Math.round(r.width)),
      height: Math.max(240, Math.round(r.height)),
    };
  }

  async function syncWorkspaceBounds() {
    if (!IS_TAURI || state.view !== "workspace" || !state.activeTab || state.modalDepth > 0) return;
    const b = getViewportBounds();
    if (b.width < 100 || b.height < 100) return;
    await tauriInvoke("workspace_bounds", b).catch(() => {});
  }

  async function hideEmbeddedWebviews() {
    if (!IS_TAURI) return;
    await tauriInvoke("workspace_hide_all").catch(() => {});
  }

  async function openProviderInApp(id, opts = {}) {
    if (id === "swarm") {
      switchView("swarm");
      return;
    }
    const prov = providerById(id);
    if (!prov) return;
    const tabId = opts.tabId || id;
    const label = opts.label || prov.name;
    state.tabMeta[tabId] = {
      tabId,
      providerId: prov.id,
      label,
      role: opts.role || "",
      reasoning: opts.reasoning || state.reasoningLevel,
    };

    if (!IS_TAURI) {
      api("/api/open_url", { url: prov.url }).catch(() => window.open(prov.url, "_blank"));
      toast(`Opened ${label} in browser (use ZeroScript.exe for in-app mode)`);
      renderSwarmList();
      return;
    }

    state.activeTab = tabId;
    if (!state.openTabs.includes(tabId)) state.openTabs.push(tabId);

    switchView("workspace", { keepActiveTab: true, skipOpen: true });
    $("#ws-launcher").classList.add("hidden");
    $("#ws-browser").classList.remove("hidden");
    $("#ws-active-name").textContent = label;
    const logo = providerLogoUrl(prov.id);
    $("#ws-active-icon").innerHTML = logo
      ? `<img src="${logo}" alt="${esc(label)}" />`
      : `<span class="tb-tab-dot" style="background:${prov.color}"></span>`;
    renderTitlebarTabs();
    renderSwarmList();

    requestAnimationFrame(async () => {
      let b = getViewportBounds();
      if (b.width < 100 || b.height < 100) {
        await new Promise((r) => setTimeout(r, 60));
        b = getViewportBounds();
      }
      try {
        await tauriInvoke("workspace_open", { id: prov.id, tabId, url: prov.url, ...b });
      } catch (e) {
        toast(`Failed to open ${label}: ${e}`);
      }
    });
  }

  async function showProviderPicker() {
    state.activeTab = null;
    await hideEmbeddedWebviews();
    $("#ws-browser").classList.add("hidden");
    $("#ws-launcher").classList.remove("hidden");
    renderTitlebarTabs();
  }

  async function closeProviderTab(id) {
    if (IS_TAURI) {
      await tauriInvoke("workspace_close", { id }).catch(() => {});
    }
    state.openTabs = state.openTabs.filter((t) => t !== id);
    if (state.activeTab === id) {
      delete state.tabMeta[id];
      const next = state.openTabs[state.openTabs.length - 1] || null;
      if (next) {
        const nm = state.tabMeta[next] || { providerId: next };
        await openProviderInApp(nm.providerId, nm);
      } else {
        await showProviderPicker();
      }
    } else {
      delete state.tabMeta[id];
      renderTitlebarTabs();
    }
    renderSwarmList();
  }

  function renderTitlebarTabs() {
    const host = $("#tb-tabs");
    host.innerHTML = "";
    for (const tabId of state.openTabs) {
      const meta = state.tabMeta[tabId] || { providerId: tabId, label: providerById(tabId)?.name || tabId };
      const p = providerById(meta.providerId);
      if (!p) continue;
      const btn = document.createElement("div");
      btn.className = "tb-tab" + (state.view === "workspace" && state.activeTab === tabId ? " active" : "");
      const logo = providerLogoUrl(p.id);
      const iconPart = logo ? `<img class="tb-tab-logo" src="${logo}" alt="" />` : `<span class="tb-tab-dot" style="background:${p.color}"></span>`;
      btn.innerHTML = `${iconPart}<span>${esc(meta.label)}</span><span class="tb-tab-x" data-close="${esc(tabId)}" title="Close tab">×</span>`;
      btn.addEventListener("click", (e) => {
        if (e.target.dataset.close) {
          e.stopPropagation();
          closeProviderTab(e.target.dataset.close);
          return;
        }
        openProviderInApp(meta.providerId, meta);
      });
      host.appendChild(btn);
    }
    const add = document.createElement("button");
    add.className = "tb-tab-add";
    add.type = "button";
    add.title = "Open an AI provider in-app";
    add.textContent = "+";
    add.addEventListener("click", () => {
      switchView("workspace", { keepActiveTab: false });
      showProviderPicker();
    });
    host.appendChild(add);
    renderSidebarSessions();
  }

  function renderSidebarSessions() {
    const box = $("#sidebar-sessions-list");
    if (!box) return;
    const q = ($("#session-search") ? $("#session-search").value : "").trim().toLowerCase();
    const list = state.openTabs.length ? state.openTabs : ["deepseek", "claude", "chatgpt"];
    const rows = list
      .map((tabId) => {
        const meta = state.tabMeta[tabId] || { tabId, providerId: tabId };
        const p = providerById(meta.providerId);
        return p ? { tabId, meta, p, label: meta.label || p.name } : null;
      })
      .filter((item) => item && (!q || item.label.toLowerCase().includes(q) || item.p.name.toLowerCase().includes(q)));
    box.innerHTML = rows
      .map(({ tabId, p, label }) => {
        const isOpen = state.openTabs.includes(tabId);
        const isActive = state.view === "workspace" && state.activeTab === tabId;
        const logo = providerLogoUrl(p.id);
        const ico = logo ? `<img class="tb-tab-logo" src="${logo}" alt="" />` : `<span class="tb-tab-dot" style="background:${p.color}"></span>`;
        return `<button class="session-row${isActive ? " active" : ""}" data-sess="${esc(tabId)}" type="button"><span class="session-row-left">${ico}<span class="session-row-name">${esc(label)}</span></span><span class="session-row-tag">${isOpen ? "live" : "open"}</span></button>`;
      })
      .join("");
    $$("[data-sess]", box).forEach((b) =>
      b.addEventListener("click", () => {
        const tid = b.dataset.sess;
        const meta = state.tabMeta[tid] || { providerId: tid };
        openProviderInApp(meta.providerId, meta);
      })
    );
  }

  function renderProviderGrid() {
    const q = state.provQuery.trim().toLowerCase();
    const list = PROVIDERS.filter((p) => {
      if (state.provFilter !== "all" && p.category !== state.provFilter) return false;
      if (!q) return true;
      return (p.name + " " + p.tag + " " + p.desc + " " + p.category).toLowerCase().includes(q);
    });
    const grid = $("#provider-grid");
    grid.innerHTML = list
      .map(
        (p) => `
      <div class="prov-card" data-prov="${p.id}">
        <div class="prov-top">
          ${providerIconHtml(p, 36)}
          <div class="prov-meta">
            <div class="prov-name">${esc(p.name)}</div>
            <div class="prov-tag">${esc(p.tag)}${p.tag.toLowerCase() === "vision" ? "" : (p.vision ? " · Vision" : " · Text")}</div>
          </div>
        </div>
        <div class="prov-desc">${esc(p.desc)}</div>
        <div class="prov-foot">
          <span>${esc(p.category)}</span>
          <span class="prov-open-pill">${state.openTabs.includes(p.id) ? "Switch to Tab →" : "Launch In-App →"}</span>
        </div>
      </div>`
      )
      .join("");
    $$(".prov-card", grid).forEach((card) => {
      card.addEventListener("click", () => openProviderInApp(card.dataset.prov));
    });
  }

  // ── Navigation ──────────────────────────────────────────────────────
  async function switchView(view, opts = {}) {
    state.view = view;
    $$(".rail-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    $$(".view").forEach((s) => s.classList.toggle("active", s.id === `view-${view}`));

    if (view !== "workspace") {
      await hideEmbeddedWebviews();
    } else if (opts.keepActiveTab !== false && state.activeTab && state.modalDepth === 0) {
      $("#ws-launcher").classList.add("hidden");
      $("#ws-browser").classList.remove("hidden");
      if (!opts.skipOpen) {
        requestAnimationFrame(() => {
          const b = getViewportBounds();
          const meta = state.tabMeta[state.activeTab] || { providerId: state.activeTab, tabId: state.activeTab };
          tauriInvoke("workspace_open", { id: meta.providerId, tabId: meta.tabId, ...b }).catch(() => {});
        });
      }
    } else {
      await hideEmbeddedWebviews();
    }

    renderTitlebarTabs();

    if (view === "skills") loadSkills();
    if (view === "swarm") renderSwarmList();
    if (view === "toolkit") { loadIcons(); loadModules(); loadMemory(); renderVfxCode(); renderBlenderCode(); syncBlenderStatus(); }
    if (view === "blender-live") { initLive3dCanvas(); startLive3dPolling(); }
    else { stopLive3dPolling(); }
    if (view === "vault") { loadVaultStatus(); loadVaultAssets(); }
    if (view === "tokens") loadTokenUsage();
    if (view === "audiolab") loadAudioLab();
    if (view === "activity") loadActivityAndLogs();
    if (view === "connections") { loadConnections(); loadAntigravityStatus(); }
    if (view === "chat") loadChatProfiles();
    if (view === "settings") { loadSettings(); renderSavedApiProfiles(); }
  }

  // ── Status & Overview ───────────────────────────────────────────────
  async function refreshStatus() {
    try {
      const data = await api("/api/status");
      state.status = data;
      const dot = $("#header-dot");
      const txt = $("#header-pill-txt");
      const studioObj = data.studio && typeof data.studio === "object" ? data.studio : {};
      const studioApp = studioObj.app === true;
      const studioProc = studioObj.proc === true || data.studioProc === true;
      const studioPlace =
        data.studio === true ||
        studioObj.place === true ||
        data.studioPlace === true ||
        (studioApp && studioObj.place !== false);
      const placeName = data.placeName || studioObj.placeName || "";
      const bridgeObj = data.bridge && typeof data.bridge === "object" ? data.bridge : {};
      const online = bridgeObj.online !== false && data.online !== false && data.bridgeOnline !== false;

      dot.className = "status-dot " + (studioPlace ? "on" : online ? "warn" : "off");
      txt.textContent = studioPlace
        ? `Roblox Studio ready${placeName ? " · " + placeName : ""}`
        : studioApp
          ? "Studio open · Open a place"
          : studioProc
            ? "Studio open · Enable MCP Server"
            : online
              ? "Bridge ready · Open Studio"
              : "Bridge offline";
      if ($("#sb-dot")) $("#sb-dot").className = "status-dot " + (online ? "on" : "off");
      if ($("#sb-bridge-txt")) $("#sb-bridge-txt").textContent = online ? "Bridge ready" : "Bridge offline";
      if ($("#sb-studio-txt")) {
        $("#sb-studio-txt").textContent = studioPlace
          ? (placeName || "Roblox Studio ready")
          : studioApp
            ? "Studio open · Open a place"
            : studioProc
              ? "Studio open · Enable MCP"
              : "Waiting for Studio";
      }

      $("#kpi-studio").textContent = studioPlace ? "Connected" : (studioApp || studioProc ? "Enable MCP" : "Waiting");
      $("#kpi-studio-sub").textContent = studioPlace
        ? (placeName || "Active Place linked via MCP")
        : studioApp
          ? "Open a place in Roblox Studio"
          : studioProc
            ? "In Studio: Assistant Settings → MCP Servers → Studio as MCP Server"
            : "Open Studio & Enable MCP Server";

      const toolsCount = Array.isArray(data.tools) ? data.tools.length : Number(data.toolsCount || data.tools || 0);
      const servers = Array.isArray(data.servers) ? data.servers : [];
      const aliveServers = servers.filter((s) => s.alive).length;
      $("#kpi-tools").textContent = String(toolsCount);
      $("#kpi-servers-sub").textContent = `${aliveServers}/${servers.length || 1} MCP servers online`;

      const skillsArr = Array.isArray(data.skills) ? data.skills : [];
      const skillsCount = Number(
        data.enabledSkills ??
          data.skillsCount ??
          skillsArr.filter((s) => s && s.enabled !== false).length
      );
      $("#kpi-skills").textContent = String(skillsCount);
      $("#nav-skills-badge").textContent = String(skillsCount);

      const act = Array.isArray(data.activity) ? data.activity : [];
      const totalCalls = Number(
        (data.activityStats && data.activityStats.total) ?? data.activityCount ?? act.length
      );
      $("#kpi-calls").textContent = String(totalCalls);
      $("#nav-activity-badge").textContent = String(totalCalls);

      renderOverviewMiniActivity(act.slice(-5).reverse());
      syncTutorialLiveStatus();
      syncBlenderStatus(servers);
      if (data.blenderLive && $("#nav-live3d-badge")) {
        const blStatus = data.blenderLive.status || "idle";
        const badge = $("#nav-live3d-badge");
        const isLive = blStatus === "building" || (blStatus === "ready" && data.blenderLive.updatedAt && Date.now() - data.blenderLive.updatedAt < 15000);
        badge.classList.toggle("live", !!isLive);
        badge.textContent = blStatus === "building" ? "LIVE" : (isLive ? "NEW" : "3D");
      }
    } catch (e) {
      $("#header-dot").className = "status-dot off";
      $("#header-pill-txt").textContent = "Bridge Offline";
    }
  }

  function renderOverviewQuickAI() {
    const top = ["deepseek", "claude", "chatgpt", "gemini", "aistudio", "duckai"];
    $("#overview-ai-list").innerHTML = top
      .map((id) => providerById(id))
      .filter(Boolean)
      .map(
        (p) => `
      <button class="quick-ai-btn" data-launch="${p.id}" type="button">
        ${providerIconHtml(p, 30)}
        <div>
          <div style="font-weight:600;font-size:12.5px;">${esc(p.name)}</div>
          <div style="font-size:11px;color:var(--text-3);">${esc(p.tag)}</div>
        </div>
      </button>`
      )
      .join("");
    $$("[data-launch]", $("#overview-ai-list")).forEach((b) =>
      b.addEventListener("click", () => openProviderInApp(b.dataset.launch))
    );
  }

  function renderOverviewMiniActivity(items) {
    const box = $("#overview-activity");
    if (!items.length) {
      box.innerHTML = `<div class="muted">No tool calls yet. Launch an AI in AI Workspace and click Start Roblox agent.</div>`;
      return;
    }
    box.innerHTML = items
      .map(
        (a) => `
      <div class="act-row">
        <div>
          <strong style="font-family:var(--mono);font-size:12px;">${esc(a.name || "tool")}</strong>
          <span class="muted" style="margin-left:8px;">${a.durationMs ? a.durationMs + "ms" : ""}</span>
        </div>
        <span class="${a.ok ? "act-ok" : "act-err"}">${a.ok ? "OK" : "ERR"}</span>
      </div>`
      )
      .join("");
  }

  // ── Skills ──────────────────────────────────────────────────────────
  async function loadSkills() {
    try {
      const res = await api("/api/skills");
      state.skills = Array.isArray(res.skills) ? res.skills : Array.isArray(res) ? res : [];
      const cats = ["All", ...Array.from(new Set(state.skills.map((s) => s.category || "Custom"))).sort()];
      const bar = $("#skill-cats");
      bar.innerHTML = cats
        .slice(0, 8)
        .map((c) => `<button class="pill${state.skillCat === c ? " active" : ""}" data-sc="${esc(c)}" type="button">${esc(c)}</button>`)
        .join("");
      $$("[data-sc]", bar).forEach((b) =>
        b.addEventListener("click", () => {
          state.skillCat = b.dataset.sc;
          loadSkills();
        })
      );
      renderSkillsGrid();
    } catch (e) {
      toast("Could not load skills");
    }
  }

  function renderSkillsGrid() {
    const q = state.skillQuery.trim().toLowerCase();
    const list = state.skills.filter((s) => {
      if (state.skillCat !== "All" && (s.category || "Custom") !== state.skillCat) return false;
      if (!q) return true;
      return ((s.name || "") + " " + (s.id || "") + " " + (s.category || "") + " " + (s.tagline || "")).toLowerCase().includes(q);
    });
    const grid = $("#skills-grid");
    if (!list.length) {
      grid.innerHTML = `<div class="card" style="grid-column:1/-1;"><div class="muted">${state.skills.length ? "No skills match your search filter." : "No skills found in the current folder. Keep ZeroScript.exe inside your ZeroScript-Free folder next to the skills/ folder."}</div></div>`;
      return;
    }
    grid.innerHTML = list
      .map(
        (s) => `
      <div class="skill-card">
        <div class="skill-top">
          <div>
            <div class="skill-title">${esc(s.name || s.id)}</div>
            <span class="skill-cat">${esc(s.category || "General")}</span>
          </div>
          <input type="checkbox" class="sk-toggle" data-id="${esc(s.id)}" ${s.enabled !== false ? "checked" : ""} />
        </div>
        <div class="muted">${esc((s.tagline || "").slice(0, 110))}</div>
        <div class="skill-foot">
          <span class="muted">${s.chars ? Math.round(s.chars / 100) / 10 + "k chars" : ""}</span>
          <button class="btn small sk-edit" data-id="${esc(s.id)}" type="button">Edit</button>
        </div>
      </div>`
      )
      .join("");
    $$(".sk-toggle", grid).forEach((cb) =>
      cb.addEventListener("change", async () => {
        await api("/api/skills/toggle", { id: cb.dataset.id, enabled: cb.checked });
        refreshStatus();
      })
    );
    $$(".sk-edit", grid).forEach((btn) =>
      btn.addEventListener("click", () => {
        const sk = state.skills.find((x) => x.id === btn.dataset.id);
        if (sk) openSkillModal(sk);
      })
    );
  }

  async function openModal(el) {
    state.modalDepth++;
    await hideEmbeddedWebviews();
    el.classList.remove("hidden");
  }

  async function closeModal(el) {
    el.classList.add("hidden");
    state.modalDepth = Math.max(0, state.modalDepth - 1);
    if (state.modalDepth === 0 && state.view === "workspace" && state.activeTab && IS_TAURI) {
      const b = getViewportBounds();
      const meta = state.tabMeta[state.activeTab] || { providerId: state.activeTab, tabId: state.activeTab };
      tauriInvoke("workspace_open", { id: meta.providerId, tabId: meta.tabId, ...b }).catch(() => {});
    }
  }

  function openSkillModal(skill) {
    state.editingSkillId = skill ? skill.id : null;
    $("#skill-modal-title").textContent = skill ? `Edit: ${skill.name}` : "New Custom Skill";
    $("#sk-name").value = skill ? skill.name || skill.id : "";
    $("#sk-cat").value = skill ? skill.category || "Custom" : "Custom";
    $("#sk-content").value = skill ? skill.content || "" : "# New Skill\n\n- Rules and patterns here.\n";
    $("#btn-delete-skill").classList.toggle("hidden", !skill || skill.builtin);
    openModal($("#skill-modal"));
  }

  // ── Unlimited Agents Swarm & Reasoning Levels ───────────────────────
  const REASON_LEVELS = ["instant", "low", "medium", "high", "max"];
  const REASON_LABELS = { instant: "Instant", low: "Low", medium: "Medium", high: "High", max: "Max" };

  function syncReasoningUi(lvl) {
    const idx = Math.max(0, REASON_LEVELS.indexOf(lvl));
    const pct = (idx / (REASON_LEVELS.length - 1)) * 100;
    const provId = ($("#fc-provider-pick") && $("#fc-provider-pick").value) || "deepseek";
    const provName = providerById(provId)?.name || "DeepSeek";
    const label = REASON_LABELS[lvl] || "Medium";

    if ($("#fc-reason-pill-txt")) $("#fc-reason-pill-txt").textContent = `${provName} ${label}`;
    if ($("#rp-model-name")) $("#rp-model-name").textContent = provName;
    const titleEl = $("#rp-level-title");
    if (titleEl) {
      titleEl.textContent = label;
      titleEl.classList.remove("bump");
      void titleEl.offsetWidth;
      titleEl.classList.add("bump");
      setTimeout(() => titleEl.classList.remove("bump"), 190);
    }
    if ($("#rp-fill")) $("#rp-fill").style.width = `${Math.max(10, pct)}%`;
    if ($("#rp-thumb")) $("#rp-thumb").style.left = `${Math.min(95, Math.max(5, pct))}%`;
    if ($("#crp-level-title")) $("#crp-level-title").textContent = label;
    if ($("#crp-fill")) $("#crp-fill").style.width = `${Math.max(10, pct)}%`;
    if ($("#crp-thumb")) $("#crp-thumb").style.left = `${Math.min(95, Math.max(5, pct))}%`;
    if ($("#chat-think-lbl")) $("#chat-think-lbl").textContent = label;
    if ($("#chat-think-fill")) $("#chat-think-fill").style.width = `${Math.max(15, pct)}%`;
    if ($("#chat-think-thumb")) $("#chat-think-thumb").style.left = `${Math.min(95, Math.max(8, pct))}%`;
    if ($("#chat-reasoning-pick")) $("#chat-reasoning-pick").value = lvl;
    $$("[data-reason-val]").forEach((b) => b.classList.toggle("active", b.dataset.reasonVal === lvl));
  }

  async function setReasoningLevel(level, persist = true) {
    const lvl = REASON_LEVELS.includes(level) ? level : "medium";
    state.reasoningLevel = lvl;
    localStorage.setItem("zs_reasoning", lvl);
    syncReasoningUi(lvl);
    if (persist) {
      api("/api/settings", { reasoningLevel: lvl }).catch(() => {});
      toast(`Reasoning level: ${REASON_LABELS[lvl]}`);
    }
  }

  // ── Christmas Falling Snow Engine ───────────────────────────────────
  let snowRaf = null;
  let snowflakes = [];
  function buildChristmasLights() {
    const strip = $("#xmas-lights");
    if (!strip || strip.dataset.built === "1") return;
    strip.dataset.built = "1";
    const colors = ["red", "gold", "green", "ice"];
    const count = Math.max(18, Math.min(44, Math.floor(window.innerWidth / 34)));
    strip.innerHTML = Array.from({ length: count }, (_, i) => {
      const c = colors[i % colors.length];
      const delay = ((i * 0.27) % 2.2).toFixed(2);
      const dur = (1.7 + (i % 5) * 0.28).toFixed(2);
      return `<span class="xmas-bulb ${c}" style="animation-delay:${delay}s;animation-duration:${dur}s"></span>`;
    }).join("");
  }

  function syncChristmasSnow(theme) {
    const canvas = $("#snow-canvas");
    const xBtn = $("#btn-xmas-toggle");
    if (xBtn) xBtn.classList.toggle("active", theme === "christmas");
    if (theme === "christmas") {
      buildChristmasLights();
    } else if (theme) {
      state.prevNonXmasTheme = theme;
    }
    if (!canvas) return;
    if (theme !== "christmas") {
      if (snowRaf) { cancelAnimationFrame(snowRaf); snowRaf = null; }
      return;
    }
    const ctx = canvas.getContext("2d");
    const resize = () => {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
    };
    resize();
    if (!snowflakes.length) {
      snowflakes = Array.from({ length: 85 }, () => {
        const spark = Math.random() < 0.18;
        return {
          x: Math.random() * canvas.width,
          y: Math.random() * canvas.height,
          r: spark ? (1.8 + Math.random() * 2.2) : (1.1 + Math.random() * 2.8),
          vy: 0.45 + Math.random() * 1.15,
          vx: (Math.random() - 0.5) * 0.45,
          a: 0.35 + Math.random() * 0.55,
          phase: Math.random() * Math.PI * 2,
          tint: spark ? (Math.random() < 0.5 ? "255,223,128" : "186,230,253") : "255,255,255",
        };
      });
    }
    if (snowRaf) return;
    const tick = () => {
      if (document.documentElement.dataset.theme !== "christmas") {
        snowRaf = null;
        return;
      }
      if (canvas.width !== window.innerWidth || canvas.height !== window.innerHeight) resize();
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const f of snowflakes) {
        f.y += f.vy;
        f.phase += 0.014;
        f.x += f.vx + Math.sin(f.phase) * 0.38;
        if (f.y > canvas.height + 8) { f.y = -8; f.x = Math.random() * canvas.width; }
        if (f.x < -8) f.x = canvas.width + 8;
        if (f.x > canvas.width + 8) f.x = -8;
        ctx.save();
        ctx.beginPath();
        ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${f.tint},${f.a})`;
        if (f.r > 2.2 || f.tint !== "255,255,255") {
          ctx.shadowBlur = 7;
          ctx.shadowColor = `rgba(${f.tint},0.7)`;
        }
        ctx.fill();
        ctx.restore();
      }
      snowRaf = requestAnimationFrame(tick);
    };
    snowRaf = requestAnimationFrame(tick);
  }

  // ── Google Account Auth ─────────────────────────────────────────────
  function renderAuthProfile(prof) {
    const signed = !!(prof && prof.signedIn);
    const chip = $("#rail-avatar-chip");
    const lg = $("#auth-avatar-lg");
    const initial = ((prof && prof.name) || "G").trim().charAt(0).toUpperCase() || "G";
    const imgHtml = prof && prof.picture ? `<img src="${esc(prof.picture)}" alt="" />` : esc(initial);
    if (chip) chip.innerHTML = signed ? imgHtml : "G";
    if (lg) lg.innerHTML = imgHtml;
    if ($("#auth-user-name")) $("#auth-user-name").textContent = (prof && prof.name) || "Builder";
    if ($("#auth-user-email")) $("#auth-user-email").textContent = (prof && prof.email) || "Local Profile";
    if ($("#auth-provider-badge")) $("#auth-provider-badge").textContent = prof && prof.provider === "google" ? "Google Account" : "Local Profile";
    if ($("#auth-google-cid") && prof && prof.clientId && !$("#auth-google-cid").value) {
      $("#auth-google-cid").value = prof.clientId;
    }
    if ($("#auth-signed-in-view")) $("#auth-signed-in-view").classList.toggle("hidden", !signed);
    if ($("#auth-signed-out-view")) $("#auth-signed-out-view").classList.toggle("hidden", signed);
  }

  async function loadAuthStatus() {
    try {
      const r = await api("/api/auth/status");
      if (r && r.profile) renderAuthProfile(r.profile);
    } catch {}
  }

  function renderSwarmList() {
    const box = $("#swarm-agent-list");
    const agents = Object.values(state.tabMeta).filter((m) => String(m.tabId).startsWith("swarm-"));
    if ($("#swarm-active-count")) $("#swarm-active-count").textContent = `${agents.length} active`;
    if ($("#nav-swarm-badge")) $("#nav-swarm-badge").textContent = agents.length ? String(agents.length) : "∞";
    if (!box) return;
    if (!agents.length) {
      box.innerHTML = `<div class="muted">No swarm agents running yet. Spawn one on the left or click "Spawn 3-Agent Starter Team".</div>`;
      return;
    }
    box.innerHTML = agents
      .map((a) => {
        const p = providerById(a.providerId);
        return `
        <div class="server-item">
          <div>
            <strong>${esc(a.label)}</strong>
            <div class="muted">${esc(p ? p.name : a.providerId)} · Reasoning: ${esc((a.reasoning || "medium").toUpperCase())}</div>
          </div>
          <div class="inline-row">
            <button class="btn small sw-open" data-tid="${esc(a.tabId)}" type="button">Open Tab</button>
            <button class="btn small danger sw-close" data-tid="${esc(a.tabId)}" type="button">Close</button>
          </div>
        </div>`;
      })
      .join("");
    $$(".sw-open", box).forEach((b) =>
      b.addEventListener("click", () => {
        const m = state.tabMeta[b.dataset.tid];
        if (m) openProviderInApp(m.providerId, m);
      })
    );
    $$(".sw-close", box).forEach((b) => b.addEventListener("click", () => closeProviderTab(b.dataset.tid)));
  }

  async function spawnSwarmAgent(name, providerId, reasoning, brief = "") {
    const seq = state.swarmSeq++;
    const tabId = `swarm-${seq}`;
    const label = (name || `Agent #${seq}`).trim();
    await setReasoningLevel(reasoning || state.reasoningLevel, true);
    if (brief) {
      const fullBrief = `[AGENT ROLE: ${label} | REASONING: ${(reasoning || state.reasoningLevel).toUpperCase()}]\n${brief}`;
      navigator.clipboard.writeText(fullBrief).catch(() => {});
      toast(`Spawned ${label} — role brief copied to clipboard!`);
    } else {
      toast(`Spawned ${label} (${providerById(providerId)?.name || providerId})`);
    }
    await openProviderInApp(providerId, { tabId, label, role: label, reasoning });
  }

  // ── UI Icons Library & Style Remixer ────────────────────────────────
  async function loadIcons() {
    if (state.icons.length) {
      renderIconsGrid();
      return;
    }
    try {
      const r = await api("/api/icons");
      state.icons = Array.isArray(r.icons) ? r.icons : [];
      renderIconsGrid();
    } catch {
      $("#icons-count-lbl").textContent = "Could not load ui_icons/catalog.json";
    }
  }

  async function resolveIconSrc(file) {
    if (!IS_TAURI) return `/ui_icons/${file}`;
    if (state.iconCache[file]) return state.iconCache[file];
    try {
      const r = await api("/api/icons/data", { file });
      if (r && r.dataUrl) {
        state.iconCache[file] = r.dataUrl;
        return r.dataUrl;
      }
    } catch {}
    return "";
  }

  function renderIconsGrid() {
    const q = state.iconQuery.trim().toLowerCase();
    const filtered = state.icons.filter((ic) => {
      if (state.iconPack === "tintable") {
        if (!ic.tintable) return false;
      } else if (state.iconPack !== "all" && ic.pack !== state.iconPack) {
        return false;
      }
      if (!q) return true;
      return (ic.name + " " + ic.category + " " + ic.packLabel + " " + ic.style).toLowerCase().includes(q);
    });
    const slice = filtered.slice(0, state.iconLimit);
    const grid = $("#icons-grid");
    grid.innerHTML = slice
      .map(
        (ic) => `
      <button class="icon-tile${state.selectedIcon && state.selectedIcon.id === ic.id ? " selected" : ""}" data-icid="${esc(ic.id)}" type="button" title="${esc(ic.name)} (${esc(ic.packLabel)} · ${esc(ic.style)})">
        <img data-icon-file="${esc(ic.file)}" alt="${esc(ic.name)}" />
        <span class="icon-tile-name">${esc(ic.name)}</span>
      </button>`
      )
      .join("");

    $("#icons-count-lbl").textContent = `Showing ${slice.length} of ${filtered.length} icons`;
    $("#btn-icons-more").classList.toggle("hidden", slice.length >= filtered.length);

    $$("img[data-icon-file]", grid).forEach(async (img) => {
      const src = await resolveIconSrc(img.dataset.iconFile);
      if (src) img.src = src;
    });

    $$(".icon-tile", grid).forEach((btn) =>
      btn.addEventListener("click", async () => {
        const ic = state.icons.find((x) => x.id === btn.dataset.icid);
        if (!ic) return;
        state.selectedIcon = ic;
        $$(".icon-tile", grid).forEach((x) => x.classList.toggle("selected", x.dataset.icid === ic.id));
        const bar = $("#icon-selected-bar");
        bar.classList.remove("hidden");
        $("#icon-sel-name").textContent = ic.name;
        $("#icon-sel-meta").textContent = `${ic.packLabel} · ${ic.style} · ui_icons/${ic.file}`;
        const src = await resolveIconSrc(ic.file);
        $("#icon-sel-preview").innerHTML = src ? `<img src="${src}" alt="${esc(ic.name)}" />` : "";
      })
    );
  }

  // ── Built-in Blender 3D Engine (Headless bpy + Pure-Python Fallback) ─
  const BLENDER_RECIPES = {
    crate: `# Low-Poly Sci-Fi Supply Crate (~4x4x4 Roblox studs)
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.scale_length = 0.28
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 2.0))
core = bpy.context.active_object
core.name = "Crate_Core"
core.scale = (4.0, 4.0, 4.0)
for z in (0.35, 3.65):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z))
    band = bpy.context.active_object
    band.scale = (4.22, 4.22, 0.45)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.transform_apply(rotation=True, scale=True)
bpy.ops.export_scene.gltf(filepath="exports/blender/scifi_crate.glb", export_format='GLB', export_yup=True)`,
    wall: `# Modular Castle Battlement Wall (12w x 10h x 2d studs)
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.scale_length = 0.28
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 4.2))
wall = bpy.context.active_object
wall.name = "Wall_Body"
wall.scale = (12.0, 2.0, 8.4)
for i in range(4):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-4.5 + i * 3.0, 0, 9.2))
    m = bpy.context.active_object
    m.scale = (1.6, 2.15, 1.8)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.transform_apply(rotation=True, scale=True)
bpy.ops.export_scene.gltf(filepath="exports/blender/castle_wall.glb", export_format='GLB', export_yup=True)`,
    sword: `# Stylized Fantasy Greatsword
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.scale_length = 0.28
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 5.2))
bpy.context.active_object.scale = (0.75, 0.20, 6.2)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 2.05))
bpy.context.active_object.scale = (2.6, 0.52, 0.44)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.18, depth=1.8, location=(0, 0, 1.0))
bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.28, location=(0, 0, 0.25))
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.transform_apply(rotation=True, scale=True)
bpy.ops.export_scene.gltf(filepath="exports/blender/greatsword.glb", export_format='GLB', export_yup=True)`,
    pillar: `# Architectural Temple Pillar (base + shaft + capital)
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.scale_length = 0.28
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=1.35, depth=11.8, location=(0, 0, 7.0))
for z in (0.6, 13.4):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z))
    bpy.context.active_object.scale = (3.6, 3.6, 1.2)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.transform_apply(rotation=True, scale=True)
bpy.ops.export_scene.gltf(filepath="exports/blender/temple_pillar.glb", export_format='GLB', export_yup=True)`,
    turret: `# Heavy Mech Defense Turret
import bpy, math
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.scale_length = 0.28
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=2.1, depth=1.3, location=(0, 0, 0.65))
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 2.0))
bpy.context.active_object.scale = (2.8, 3.2, 1.7)
for x in (-0.6, 0.6):
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.26, depth=4.0, location=(x, 2.5, 2.1), rotation=(math.pi / 2, 0, 0))
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.transform_apply(rotation=True, scale=True)
bpy.ops.export_scene.gltf(filepath="exports/blender/mech_turret.glb", export_format='GLB', export_yup=True)`,
  };

  function renderBlenderCode() {
    const sel = $("#blender-preset");
    if (!sel) return;
    const fmt = ($("#blender-format") && $("#blender-format").value) || "glb";
    const base = BLENDER_RECIPES[sel.value] || BLENDER_RECIPES.crate;
    $("#blender-code").textContent = fmt === "glb" ? base : base.replace(/\.glb/g, `.${fmt}`);
  }

  async function syncBlenderStatus(serversList) {
    const servers = serversList || (state.status && state.status.servers) || [];
    const blSrv = servers.find((s) => s.id === "blender");
    const badge = $("#blender-status-badge");
    const detail = $("#blender-detect-detail");
    const pathInput = $("#blender-path-input");
    const btnConn = $("#btn-blender-connect");
    const btnRm = $("#btn-blender-remove");
    if (!badge) return;

    let info = null;
    try {
      info = await api("/api/blender/status");
    } catch {}

    const cliInstalled = info ? (info.blenderCliInstalled !== undefined ? !!info.blenderCliInstalled : !!info.installed) : false;
    const bundled = !!(info && info.bundled);
    const inst = info && info.installState ? info.installState : null;
    const mcpAlive = !!(blSrv && blSrv.alive);
    const btnInst = $("#btn-blender-install");
    const progEl = $("#blender-install-progress");
    if (cliInstalled) {
      badge.textContent = bundled ? `BLENDER 4.2 BUILT-IN (${blSrv?.tools || 6} tools)` : `BLENDER READY (${blSrv?.tools || 6} tools)`;
      badge.style.color = "var(--green)";
      if (btnInst) { btnInst.textContent = "Blender 4.2 Installed"; btnInst.disabled = true; }
      if (progEl) progEl.textContent = "";
    } else if (inst && (inst.status === "downloading" || inst.status === "extracting")) {
      badge.textContent = `INSTALLING ${inst.progress || 0}%`;
      badge.style.color = "var(--amber)";
      if (btnInst) { btnInst.textContent = `Installing (${inst.progress || 0}%)…`; btnInst.disabled = true; }
      if (progEl) progEl.textContent = inst.message || "Installing built-in Blender 4.2 LTS...";
    } else {
      badge.textContent = mcpAlive ? `3D ENGINE READY (${blSrv.tools || 6} tools)` : "3D ENGINE READY";
      badge.style.color = "var(--amber)";
      if (btnInst) { btnInst.textContent = "Install Built-in Blender 4.2"; btnInst.disabled = false; }
      if (progEl && inst && inst.status === "error") progEl.textContent = inst.message || "";
    }
    if (detail && info) {
      detail.textContent = cliInstalled
        ? `${info.version}${bundled ? " (bundled)" : ""} · ${info.path}`
        : `Full Blender 4.2 LTS runtime not yet downloaded — click Install Built-in Blender 4.2 (or wait for auto-install).`;
    }
    if (pathInput && !pathInput.matches(":focus") && info && info.path && !pathInput.value) {
      pathInput.value = info.path;
    }
    if (btnConn) btnConn.textContent = mcpAlive ? "Reconnect Blender MCP" : "Enable Blender MCP";
    if (btnRm) btnRm.classList.toggle("hidden", !blSrv);
  }

  async function connectBlenderMcp() {
    toast("Connecting Built-in Blender 3D MCP…");
    const r = await api("/api/servers/add", {
      id: "blender",
      command: "blender_mcp.py",
      args: [],
    });
    if (r.ok || (r.error && String(r.error).includes("exists"))) {
      toast("Built-in Blender 3D MCP enabled!");
    } else {
      toast(r.error || "Could not enable Blender MCP");
    }
    refreshStatus();
    loadConnections();
  }

  async function saveBlenderPath() {
    const p = ($("#blender-path-input") ? $("#blender-path-input").value : "").trim();
    const r = await api("/api/blender/set_path", { path: p });
    if (r && r.ok) {
      toast(r.installed ? `Saved Blender: ${r.version}` : "Cleared custom path (auto-detect + fallback active)");
      syncBlenderStatus();
    } else {
      toast((r && r.error) || "Invalid Blender executable path");
    }
  }

  async function generateBlenderPreset() {
    const preset = ($("#blender-preset") && $("#blender-preset").value) || "crate";
    const format = ($("#blender-format") && $("#blender-format").value) || "glb";
    const outEl = $("#blender-gen-result");
    if (outEl) outEl.textContent = "Generating asset…";
    try {
      const r = await api("/api/blender/generate", { preset, format });
      if (r && r.ok) {
        const msg = `Generated (${r.engine}): ${r.exportPath}${r.triangles ? ` · ${r.triangles} tris` : ""}`;
        if (outEl) outEl.textContent = msg;
        toast(r.engine === "blender-headless" ? "Blender exported asset!" : "Generated fallback .obj asset!");
      } else {
        if (outEl) outEl.textContent = (r && r.error) || "Generation failed";
        toast((r && r.error) || "Generation failed");
      }
    } catch (e) {
      if (outEl) outEl.textContent = String(e);
      toast("Generation failed");
    }
  }

  // ── Live 3D Build Viewport (Pure HTML5 Canvas Software Renderer) ────
  const live3d = {
    inited: false,
    canvas: null,
    ctx: null,
    raf: 0,
    pollTimer: 0,
    lastUpdatedAt: 0,
    yaw: 0.72,
    pitch: 0.42,
    dist: 1.0,
    autoRotate: true,
    wireframe: false,
    dragging: false,
    dragX: 0,
    dragY: 0,
    parts: [],
    center: [0, 2, 0],
    radius: 4,
    buildProgress: 1.0,
    buildStartAt: 0,
    buildDuration: 1400,
    totalFaces: 0,
  };

  function computeLive3dBounds(parts) {
    let minX = Infinity, minY = Infinity, minZ = Infinity;
    let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
    let totalFaces = 0;
    for (const p of parts) {
      totalFaces += (p.faces || []).length;
      for (const v of (p.verts || [])) {
        if (v[0] < minX) minX = v[0]; if (v[0] > maxX) maxX = v[0];
        if (v[1] < minY) minY = v[1]; if (v[1] > maxY) maxY = v[1];
        if (v[2] < minZ) minZ = v[2]; if (v[2] > maxZ) maxZ = v[2];
      }
    }
    if (!Number.isFinite(minX)) {
      live3d.center = [0, 0, 0];
      live3d.radius = 4;
      live3d.totalFaces = 0;
      return;
    }
    live3d.center = [(minX + maxX) / 2, (minY + maxY) / 2, (minZ + maxZ) / 2];
    const span = Math.max(maxX - minX, maxY - minY, maxZ - minZ, 1);
    live3d.radius = span * 0.75;
    live3d.totalFaces = totalFaces;
  }

  function hexToRgbArr(hex) {
    const c = String(hex || "#94a3b8").replace("#", "");
    if (c.length < 6) return [148, 163, 184];
    return [parseInt(c.slice(0, 2), 16) || 148, parseInt(c.slice(2, 4), 16) || 163, parseInt(c.slice(4, 6), 16) || 184];
  }

  function triggerLive3dReplay() {
    if (!live3d.parts.length) return;
    live3d.buildProgress = 0;
    live3d.buildStartAt = performance.now();
  }

  function renderLive3dFrame(now) {
    if (state.view !== "blender-live") { live3d.raf = 0; return; }
    live3d.raf = requestAnimationFrame(renderLive3dFrame);
    const canvas = live3d.canvas;
    const ctx = live3d.ctx;
    if (!canvas || !ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = Math.max(200, Math.floor(rect.width));
    const h = Math.max(200, Math.floor(rect.height));
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    if (live3d.autoRotate && !live3d.dragging) {
      live3d.yaw += 0.008;
    }
    if (live3d.buildProgress < 1) {
      const elapsed = now - live3d.buildStartAt;
      live3d.buildProgress = Math.min(1, Math.max(0, elapsed / live3d.buildDuration));
      const pEl = $("#live3d-progress");
      if (pEl) {
        if (live3d.buildProgress < 1) {
          pEl.classList.remove("hidden");
          pEl.textContent = `Assembling ${Math.round(live3d.buildProgress * 100)}%`;
        } else {
          pEl.classList.add("hidden");
        }
      }
    }

    const cy = Math.cos(live3d.yaw), sy = Math.sin(live3d.yaw);
    const cp = Math.cos(live3d.pitch), sp = Math.sin(live3d.pitch);
    const camDist = live3d.radius * 3.1 * live3d.dist;
    const focal = Math.min(w, h) * 0.92;
    const [cx0, cy0, cz0] = live3d.center;

    const project = (vx, vy, vz) => {
      const x = vx - cx0;
      const y = vy - cy0;
      const z = vz - cz0;
      const rx = x * cy - z * sy;
      const rz0 = x * sy + z * cy;
      const ry = y * cp - rz0 * sp;
      const rz = y * sp + rz0 * cp + camDist;
      if (rz <= 0.1) return null;
      const scale = focal / rz;
      return [w / 2 + rx * scale, h / 2 - ry * scale, rz, rx, ry];
    };

    // Draw stud floor grid at Y = 0
    ctx.lineWidth = 1;
    const gridHalf = Math.max(6, Math.ceil(live3d.radius * 1.4));
    const step = gridHalf > 10 ? 2 : 1;
    for (let g = -gridHalf; g <= gridHalf; g += step) {
      ctx.strokeStyle = g === 0 ? "rgba(56, 189, 248, 0.35)" : "rgba(148, 163, 184, 0.14)";
      const a = project(g + cx0 * 0, 0, -gridHalf);
      const b = project(g + cx0 * 0, 0, gridHalf);
      if (a && b) { ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke(); }
      const c = project(-gridHalf, 0, g);
      const d = project(gridHalf, 0, g);
      if (c && d) { ctx.beginPath(); ctx.moveTo(c[0], c[1]); ctx.lineTo(d[0], d[1]); ctx.stroke(); }
    }

    if (!live3d.parts.length) {
      ctx.fillStyle = "rgba(148, 163, 184, 0.72)";
      ctx.font = "500 13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("Ask any AI to make a 3D model, or click a Quick Live Build preset below.", w / 2, h / 2);
    } else {
      const trisToDraw = [];
      const total = live3d.totalFaces || 1;
      const cutoff = Math.ceil(total * live3d.buildProgress);
      const frontierStart = Math.max(0, cutoff - Math.max(8, Math.ceil(total * 0.12)));
      let faceIdx = 0;

      // Directional light vector
      const lx = 0.45, ly = 0.8, lz = -0.39;

      for (const part of live3d.parts) {
        const verts = part.verts || [];
        const faces = part.faces || [];
        const baseRgb = hexToRgbArr(part.color);
        for (let fi = 0; fi < faces.length; fi++, faceIdx++) {
          if (faceIdx >= cutoff) continue;
          const f = faces[fi];
          const v0 = verts[f[0]], v1 = verts[f[1]], v2 = verts[f[2]];
          if (!v0 || !v1 || !v2) continue;
          const p0 = project(v0[0], v0[1], v0[2]);
          const p1 = project(v1[0], v1[1], v1[2]);
          const p2 = project(v2[0], v2[1], v2[2]);
          if (!p0 || !p1 || !p2) continue;

          // World normal for lighting
          const ux = v1[0] - v0[0], uy = v1[1] - v0[1], uz = v1[2] - v0[2];
          const vx = v2[0] - v0[0], vy = v2[1] - v0[1], vz = v2[2] - v0[2];
          let nx = uy * vz - uz * vy;
          let ny = uz * vx - ux * vz;
          let nz = ux * vy - uy * vx;
          const nlen = Math.hypot(nx, ny, nz) || 1;
          nx /= nlen; ny /= nlen; nz /= nlen;

          // Rotate normal into view space for true backface culling (no z-fighting/overlap slashes!)
          const nrx = nx * cy - nz * sy;
          const nrz0 = nx * sy + nz * cy;
          const nrz = ny * sp + nrz0 * cp;
          if (nrz > 0.08) continue;

          const cross = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0]);
          if (Math.abs(cross) < 0.05) continue;
          const shade = 0.36 + 0.64 * Math.max(0.15, Math.abs(nx * lx + ny * ly + nz * lz));
          const isFrontier = live3d.buildProgress < 1 && faceIdx >= frontierStart;
          const zMax = Math.max(p0[2], p1[2], p2[2]);
          const zAvg = (p0[2] + p1[2] + p2[2]) / 3;
          trisToDraw.push({
            p0, p1, p2,
            z: zAvg * 0.72 + zMax * 0.28,
            r: Math.min(255, Math.round(baseRgb[0] * shade)),
            g: Math.min(255, Math.round(baseRgb[1] * shade)),
            b: Math.min(255, Math.round(baseRgb[2] * shade)),
            frontier: isFrontier,
          });
        }
      }

      trisToDraw.sort((a, b) => b.z - a.z);
      for (const t of trisToDraw) {
        ctx.beginPath();
        ctx.moveTo(t.p0[0], t.p0[1]);
        ctx.lineTo(t.p1[0], t.p1[1]);
        ctx.lineTo(t.p2[0], t.p2[1]);
        ctx.closePath();
        if (t.frontier) {
          ctx.fillStyle = "rgba(249, 115, 22, 0.28)";
          ctx.fill();
          ctx.strokeStyle = "rgba(253, 186, 116, 0.95)";
          ctx.lineWidth = 1;
          ctx.stroke();
        } else if (live3d.wireframe) {
          ctx.strokeStyle = `rgba(${Math.min(255, t.r + 40)}, ${Math.min(255, t.g + 40)}, ${Math.min(255, t.b + 40)}, 0.85)`;
          ctx.lineWidth = 0.85;
          ctx.stroke();
        } else {
          ctx.fillStyle = `rgb(${t.r}, ${t.g}, ${t.b})`;
          ctx.fill();
          ctx.strokeStyle = "rgba(15, 23, 42, 0.16)";
          ctx.lineWidth = 0.5;
          ctx.stroke();
        }
      }
    }

    // Compact XYZ axis gizmo (bottom-right)
    const ox = w - 38, oy = h - 38, axLen = 22;
    const drawAxis = (dx, dy, dz, col, lbl) => {
      const rx = dx * cy - dz * sy;
      const rz0 = dx * sy + dz * cy;
      const ry = dy * cp - rz0 * sp;
      ctx.strokeStyle = col;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(ox, oy);
      ctx.lineTo(ox + rx * axLen, oy - ry * axLen);
      ctx.stroke();
      ctx.fillStyle = col;
      ctx.font = "700 9px sans-serif";
      ctx.fillText(lbl, ox + rx * (axLen + 7), oy - ry * (axLen + 7) + 3);
    };
    drawAxis(1, 0, 0, "#f87171", "X");
    drawAxis(0, 1, 0, "#4ade80", "Y");
    drawAxis(0, 0, 1, "#60a5fa", "Z");
  }

  function initLive3dCanvas() {
    const canvas = $("#live3d-canvas");
    if (!canvas) return;
    live3d.canvas = canvas;
    live3d.ctx = canvas.getContext("2d");
    if (!live3d.inited) {
      live3d.inited = true;
      const stage = $("#live3d-stage");
      stage.addEventListener("pointerdown", (e) => {
        live3d.dragging = true;
        live3d.dragX = e.clientX;
        live3d.dragY = e.clientY;
        stage.setPointerCapture(e.pointerId);
      });
      stage.addEventListener("pointermove", (e) => {
        if (!live3d.dragging) return;
        const dx = e.clientX - live3d.dragX;
        const dy = e.clientY - live3d.dragY;
        live3d.dragX = e.clientX;
        live3d.dragY = e.clientY;
        live3d.yaw += dx * 0.012;
        live3d.pitch = Math.max(-1.25, Math.min(1.25, live3d.pitch + dy * 0.01));
      });
      stage.addEventListener("pointerup", () => { live3d.dragging = false; });
      stage.addEventListener("wheel", (e) => {
        e.preventDefault();
        live3d.dist = Math.max(0.45, Math.min(3.5, live3d.dist + (e.deltaY > 0 ? 0.12 : -0.12)));
      }, { passive: false });
    }
    if (!live3d.raf) live3d.raf = requestAnimationFrame(renderLive3dFrame);
  }

  async function loadLive3dState() {
    try {
      const r = await api("/api/blender/live");
      if (!r || r.ok === false) return;
      const pill = $("#live3d-status-pill");
      const st = r.status || "idle";
      if (pill) {
        pill.className = `live3d-pill ${st}`;
        pill.textContent = st.toUpperCase();
      }
      if ($("#live3d-step")) $("#live3d-step").textContent = r.step || "Waiting for AI 3D build...";
      if ($("#live3d-engine")) $("#live3d-engine").textContent = r.engine || "—";
      const parts = Array.isArray(r.parts) ? r.parts : [];
      if ($("#live3d-stats")) {
        $("#live3d-stats").textContent = `${parts.length} parts · ${r.vertices || 0} verts · ${r.triangles || 0} tris`;
      }
      if ($("#live3d-parts")) {
        $("#live3d-parts").innerHTML = parts.length
          ? parts.map((p) => `<div class="live3d-part-row"><span class="live3d-part-left"><span class="live3d-swatch" style="background:${esc(p.color || "#94a3b8")}"></span><span>${esc(p.name)}</span></span><span class="muted">${(p.faces || []).length} tris</span></div>`).join("")
          : `<div class="muted">No parts yet.</div>`;
      }
      if ($("#live3d-log")) {
        const logs = Array.isArray(r.log) ? r.log : [];
        $("#live3d-log").textContent = logs.length ? logs.join("\n") : "Ready — ask any AI to build a 3D model or click a Quick Live Build preset.";
        $("#live3d-log").scrollTop = $("#live3d-log").scrollHeight;
      }
      if ($("#live3d-exports")) {
        const exps = Array.isArray(r.exports) ? r.exports : [];
        $("#live3d-exports").innerHTML = exps.length
          ? exps.slice(0, 12).map((ex) => `<div class="live3d-part-row"><span>${esc(ex.name)}</span><span class="muted">${Math.max(1, Math.round((ex.bytes || 0) / 1024))} KB</span></div>`).join("")
          : `<div class="muted">No exports yet.</div>`;
      }

      if (r.updatedAt && r.updatedAt !== live3d.lastUpdatedAt) {
        const hadParts = live3d.parts.length > 0;
        live3d.lastUpdatedAt = r.updatedAt;
        live3d.parts = parts;
        computeLive3dBounds(parts);
        if (parts.length && (st === "building" || st === "ready" || !hadParts)) {
          triggerLive3dReplay();
        }
      }
    } catch {}
  }

  function startLive3dPolling() {
    loadLive3dState();
    if (live3d.pollTimer) clearInterval(live3d.pollTimer);
    live3d.pollTimer = setInterval(loadLive3dState, 1000);
  }

  function stopLive3dPolling() {
    if (live3d.pollTimer) { clearInterval(live3d.pollTimer); live3d.pollTimer = 0; }
  }

  // ── Toolkit & VFX ───────────────────────────────────────────────────
  async function loadModules() {
    if (state.modules.length) return;
    try {
      const res = await api("/api/toolkit/modules");
      state.modules = Array.isArray(res.modules) ? res.modules : [];
      const list = $("#modules-list");
      list.innerHTML = state.modules
        .map((m) => `<button class="mod-item" data-mod="${esc(m.name)}" type="button">${esc(m.name)}</button>`)
        .join("");
      $$(".mod-item", list).forEach((b) =>
        b.addEventListener("click", () => {
          $$(".mod-item", list).forEach((x) => x.classList.remove("active"));
          b.classList.add("active");
          const mod = state.modules.find((m) => m.name === b.dataset.mod);
          if (mod) {
            state.activeModule = mod;
            $("#mod-title").textContent = mod.name;
            $("#mod-code").textContent = mod.code || mod.content || "";
          }
        })
      );
    } catch {}
  }

  function hexToRgb3(hex) {
    const c = hex.replace("#", "");
    const r = parseInt(c.slice(0, 2), 16) || 99;
    const g = parseInt(c.slice(2, 4), 16) || 102;
    const b = parseInt(c.slice(4, 6), 16) || 241;
    return `Color3.fromRGB(${r}, ${g}, ${b})`;
  }

  function renderVfxCode() {
    const preset = $("#vfx-preset").value;
    const color = hexToRgb3($("#vfx-color").value);
    const scale = Number($("#vfx-scale").value || 1.5);
    const life = Number($("#vfx-life").value || 2.5);
    const code = `-- ZeroScript VFX Preset: ${preset}
local Debris = game:GetService("Debris")
local TweenService = game:GetService("TweenService")
local Selection = game:GetService("Selection")

local origin = CFrame.new(0, 6, 0)
local sel = Selection:Get()[1]
if sel then
  if sel:IsA("BasePart") then origin = sel.CFrame
  elseif sel:IsA("Model") then origin = sel:GetPivot() end
end

local root = Instance.new("Part")
root.Name = "ZeroScriptVFX_${preset}"
root.Anchored = true
root.CanCollide = false
root.Transparency = 1
root.Size = Vector3.new(1, 1, 1) * ${scale}
root.CFrame = origin
root.Parent = workspace

local ring = Instance.new("Part")
ring.Shape = Enum.PartType.Ball
ring.Material = Enum.Material.Neon
ring.Color = ${color}
ring.Anchored = true
ring.CanCollide = false
ring.Size = Vector3.new(0.8, 0.8, 0.8) * ${scale}
ring.CFrame = origin
ring.Parent = root

local emitter = Instance.new("ParticleEmitter")
emitter.Color = ColorSequence.new(${color}, Color3.new(1, 1, 1))
emitter.LightEmission = 1
emitter.Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, ${scale}), NumberSequenceKeypoint.new(1, 0) })
emitter.Lifetime = NumberRange.new(${(life * 0.35).toFixed(2)}, ${(life * 0.7).toFixed(2)})
emitter.Speed = NumberRange.new(${(8 * scale).toFixed(1)}, ${(18 * scale).toFixed(1)})
emitter.SpreadAngle = Vector2.new(180, 180)
emitter.Rate = 0
emitter.Parent = root
emitter:Emit(42)

TweenService:Create(ring, TweenInfo.new(${(life * 0.45).toFixed(2)}, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), {
  Size = Vector3.new(6, 6, 6) * ${scale},
  Transparency = 1,
}):Play()

Debris:AddItem(root, ${life.toFixed(2)})`;
    $("#vfx-code").textContent = code;
  }

  async function loadMemory() {
    try {
      const res = await api("/api/toolkit/memory");
      const box = $("#mem-list");
      let rows = [];
      if (Array.isArray(res.records)) {
        rows = res.records;
      } else {
        const entries = res.entries || res.memory || {};
        rows = Object.keys(entries).map((k) => ({ id: k, key: k, value: entries[k] }));
      }
      if (!rows.length) {
        box.innerHTML = `<div class="muted" style="margin-top:10px;">No saved memory entries yet.</div>`;
        return;
      }
      box.innerHTML = rows
        .map(
          (r) => `
        <div class="mem-row" style="margin-top:8px;">
          <div><strong>${esc(r.key || r.id)}</strong><div class="muted">${esc(typeof r.value === "string" ? r.value : JSON.stringify(r.value))}</div></div>
          <button class="btn small danger mem-del" data-id="${esc(r.id || r.key)}" data-k="${esc(r.key || "")}" type="button">Delete</button>
        </div>`
        )
        .join("");
      $$(".mem-del", box).forEach((b) =>
        b.addEventListener("click", async () => {
          await api("/api/toolkit/memory/delete", { id: b.dataset.id, key: b.dataset.k });
          loadMemory();
        })
      );
    } catch {}
  }

  // ── AudioLab ────────────────────────────────────────────────────────
  async function loadAudioLab() {
    try {
      const cfg = await api("/api/audiolab/config");
      $("#audio-key-status").textContent = cfg.hasKey ? `Configured (${cfg.maskedKey || "saved"})` : "Not configured";
      const items = Array.isArray(cfg.history) ? cfg.history : (Array.isArray(cfg.items) ? cfg.items : []);
      const box = $("#audio-list");
      if (!items.length) {
        box.innerHTML = `<div class="muted">No generated audio clips yet.</div>`;
        return;
      }
      box.innerHTML = items
        .map(
          (it) => `
        <div class="audio-row">
          <div>
            <strong>${esc(it.title || it.name || it.id)}</strong>
            <div class="muted">${esc((it.prompt || "").slice(0, 70))}</div>
          </div>
          <div class="inline-row">
            <button class="btn small audio-imp" data-id="${esc(it.id)}" type="button">Import Studio</button>
            <button class="btn small danger audio-del" data-id="${esc(it.id)}" type="button">Delete</button>
          </div>
        </div>`
        )
        .join("");
      $$(".audio-imp", box).forEach((b) =>
        b.addEventListener("click", async () => {
          const r = await api("/api/audiolab/import_studio", { id: b.dataset.id });
          toast(r.ok ? "Imported to Roblox Studio SoundService" : r.error || "Import failed");
        })
      );
      $$(".audio-del", box).forEach((b) =>
        b.addEventListener("click", async () => {
          await api("/api/audiolab/delete", { id: b.dataset.id });
          loadAudioLab();
        })
      );
    } catch {}
  }

  // ── Activity & Connections ──────────────────────────────────────────
  async function loadActivityAndLogs() {
    try {
      const [actRes, logRes] = await Promise.all([api("/api/activity"), api("/api/logs")]);
      const items = (actRes.activity || actRes.items || []).slice().reverse();
      $("#activity-list").innerHTML = items.length
        ? items
            .map(
              (a) => `
          <div class="act-row">
            <div><strong style="font-family:var(--mono);font-size:12px;">${esc(a.name)}</strong><div class="muted">${a.durationMs ? a.durationMs + "ms" : ""}</div></div>
            <span class="${a.ok ? "act-ok" : "act-err"}">${a.ok ? "OK" : "ERR"}</span>
          </div>`
            )
            .join("")
        : `<div class="muted">No activity recorded yet.</div>`;
      const rawLogs = logRes.logs ?? logRes.text ?? logRes.lines ?? "";
      $("#logs-output").textContent = Array.isArray(rawLogs)
        ? rawLogs.map((l) => (typeof l === "string" ? l : `[${l.ts || ""}] ${l.msg || JSON.stringify(l)}`)).join("\n")
        : String(rawLogs || "No logs yet.");
    } catch {}
  }

  async function loadConnections() {
    try {
      const [st, diag] = await Promise.all([api("/api/status"), api("/api/diagnostics")]);
      const servers = st.servers || [];
      $("#server-list").innerHTML = servers
        .map(
          (s) => `
        <div class="server-item">
          <div>
            <strong>${esc(s.id)}</strong> <span class="muted">(${s.tools || 0} tools)</span>
            <div class="muted">${esc(s.command || "")}</div>
          </div>
          <div class="inline-row">
            <span class="${s.alive ? "act-ok" : "act-err"}">${s.alive ? "ONLINE" : "DOWN"}</span>
            ${s.id !== "roblox" ? `<button class="btn small danger srv-rm" data-id="${esc(s.id)}" type="button">Remove</button>` : ""}
          </div>
        </div>`
        )
        .join("");
      $$(".srv-rm", $("#server-list")).forEach((b) =>
        b.addEventListener("click", async () => {
          await api("/api/servers/remove", { id: b.dataset.id });
          loadConnections();
          refreshStatus();
        })
      );

      const checks = diag.checks || [];
      $("#doctor-list").innerHTML = checks
        .map(
          (c) => `
        <div class="doctor-item">
          <div><strong>${esc(c.name || c.title)}</strong><div class="muted">${esc(c.detail || "")}</div></div>
          <span class="${c.status === "ok" ? "act-ok" : "act-err"}">${esc((c.status || "ok").toUpperCase())}</span>
        </div>`
        )
        .join("");
    } catch {}
  }

  // ── Native In-App Chat (Zero-Key + Full Autonomy Studio MCP Loop) ───
  const FREE_PROFILE = {
    id: "zeroscript-free",
    name: "ZeroScript Free",
    models: [
      "kilo-auto/free",
      "nvidia/nemotron-3.5-super-vl:free",
      "nvidia/nemotron-3-ultra-550b-a55b:free",
      "scaledown/toolcall-fast:free",
      "prime-intellect/intellect-4:free",
    ],
  };

  const ANTIGRAVITY_PROFILE = {
    id: "antigravity",
    name: "Antigravity",
    kind: "antigravity",
    models: [
      "Gemini Helium (High)",
      "Gemini Helium (Medium)",
      "Gemini Neon (High)",
      "Gemini Carbon (High)",
      "Gemini Hydrogen (High)",
      "Orchestrator (Neon)",
    ],
  };

  function shortModelLabel(model) {
    const m = String(model || "").trim();
    if (!m) return "Default";
    return m.replace(":free", "").replace("kilo-auto/free", "Free Auto").replace("Gemini ", "").split("/").pop();
  }

  function syncQuickModelPill() {
    const pSel = $("#chat-profile-select");
    const mSel = $("#chat-model-select");
    const pid = (pSel && pSel.value) || "zeroscript-free";
    const prof = state.chatProfiles.find((p) => p.id === pid) || FREE_PROFILE;
    const mdl = (mSel && mSel.value) || (prof.models && prof.models[0]) || "kilo-auto/free";
    const pEl = $("#qms-provider");
    const mEl = $("#qms-model");
    if (pEl) pEl.textContent = String(prof.name || "AI").replace("ZeroScript Free", "ZeroScript");
    if (mEl) mEl.textContent = shortModelLabel(mdl);
    if ($("#crp-model-name")) $("#crp-model-name").textContent = `${prof.name} · ${shortModelLabel(mdl)}`;
  }

  function renderQuickModelSwitcher() {
    const pop = $("#quick-model-popover");
    if (!pop) return;
    const curPid = ($("#chat-profile-select") && $("#chat-profile-select").value) || "zeroscript-free";
    const curModel = ($("#chat-model-select") && $("#chat-model-select").value) || "";
    const parts = [];
    for (const p of state.chatProfiles) {
      const badge = p.id === "antigravity"
        ? (state.antigravityStatus && state.antigravityStatus.installed
            ? "CLI Ready"
            : (state.antigravityStatus && state.antigravityStatus.hasGeminiKey ? "Gemini Key" : "Needs agy CLI"))
        : p.id === "zeroscript-free" ? "Free" : "API";
      parts.push(`<div class="qms-group-lbl">${esc(p.name)} · ${esc(badge)}</div>`);
      const ms = (p.models && p.models.length) ? p.models : ["default"];
      for (const m of ms) {
        const active = p.id === curPid && m === curModel;
        parts.push(
          `<button type="button" class="qms-item ${active ? "active" : ""}" data-qms-pid="${esc(p.id)}" data-qms-model="${esc(m)}">` +
          `<span>${esc(shortModelLabel(m))}</span>` +
          `<span class="qms-item-sub">${active ? "Active" : ""}</span>` +
          `</button>`
        );
      }
    }
    const quickWeb = ["gemini", "chatgpt", "claude", "deepseek", "grok", "aistudio"];
    parts.push(`<div class="qms-group-lbl">Open Web Provider In-App</div>`);
    for (const wid of quickWeb) {
      const wp = PROVIDERS.find((x) => x.id === wid);
      if (!wp) continue;
      parts.push(
        `<button type="button" class="qms-item" data-qms-web="${esc(wp.id)}">` +
        `<span>${esc(wp.name)}</span><span class="qms-item-sub">Open ↗</span></button>`
      );
    }
    parts.push(`<button type="button" class="qms-manage-btn" id="btn-qms-manage-keys">+ Add / Manage API Keys…</button>`);
    pop.innerHTML = parts.join("");
    const mngBtn = $("#btn-qms-manage-keys", pop);
    if (mngBtn) {
      mngBtn.addEventListener("click", () => {
        pop.classList.add("hidden");
        openApiKeyEditor(null);
      });
    }
    pop.querySelectorAll("[data-qms-pid]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pid = btn.dataset.qmsPid;
        const mdl = btn.dataset.qmsModel;
        state.chatSelectedProfile = pid;
        const pSel = $("#chat-profile-select");
        if (pSel) pSel.value = pid;
        syncChatModels();
        const mSel = $("#chat-model-select");
        if (mSel) mSel.value = mdl;
        syncQuickModelPill();
        api("/api/chat/profiles", { action: "select", profileId: pid, model: mdl }).catch(() => {});
        pop.classList.add("hidden");
        toast(`Switched to ${shortModelLabel(mdl)}`);
      });
    });
    pop.querySelectorAll("[data-qms-web]").forEach((btn) => {
      btn.addEventListener("click", () => {
        pop.classList.add("hidden");
        openProviderInApp(btn.dataset.qmsWeb);
      });
    });
  }

  async function loadAntigravityStatus() {
    try {
      const st = await api("/api/antigravity/status");
      state.antigravityStatus = st;
      const el = $("#ag-mcp-status");
      const btn = $("#btn-conn-add-antigravity");
      if (el) {
        if (st && st.installed) {
          el.textContent = st.mcpConfigured
            ? "agy CLI detected · MCP connected to ZeroScript"
            : "agy CLI detected · Click to connect Roblox & Blender MCP";
        } else {
          const ic = st && st.installCommand ? st.installCommand : "irm https://antigravity.google/cli/install.ps1 | iex";
          if (st && st.hasGeminiKey) {
            el.textContent = st.mcpConfigured
              ? "MCP configured · Gemini API key ready for Studio Chat"
              : "Gemini API key ready · Click Connect to register MCP config";
          } else {
            el.textContent = st && st.mcpConfigured
              ? `MCP configured · Install agy CLI (${ic}) or add Gemini key`
              : `agy CLI not installed (run: ${ic})`;
          }
        }
      }
      if (btn) btn.textContent = st && st.mcpConfigured ? "Reconnect MCP" : "Connect Antigravity";
      renderQuickModelSwitcher();
    } catch {}
  }

  function fmtTokens(n) {
    const v = Number(n || 0);
    if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(1)}M`;
    if (v >= 1_000) return `${(v / 1_000).toFixed(1)}k`;
    return String(Math.round(v));
  }

  function syncComposerTokenPill(summary) {
    if (!summary) return;
    const cfg = summary.config || {};
    const today = Number(summary.today || 0);
    const limit = Math.max(1000, Number(cfg.dailyLimit || 250000));
    const pct = Math.min(999, Math.round((today / limit) * 100));
    const txt = $("#composer-tok-txt");
    const fill = $("#composer-tok-fill");
    const saver = $("#composer-saver-tag");
    const badge = $("#nav-tokens-badge");
    if (txt) txt.textContent = `${fmtTokens(today)} / ${fmtTokens(limit)} · ${pct}%`;
    if (fill) {
      fill.style.width = `${Math.min(100, pct)}%`;
      fill.className = "tok-mini-fill" + (pct >= 95 ? " crit" : pct >= 75 ? " warn" : "");
    }
    if (saver) {
      const on = cfg.tokenSaver !== false;
      saver.textContent = on ? "⚡ Saver" : "Saver OFF";
      saver.classList.toggle("off", !on);
    }
    if (badge) badge.textContent = `${pct}%`;
  }

  function renderTokenUsage() {
    const s = state.tokenSummary;
    if (!s) return;
    const cfg = s.config || {};
    const dLim = Math.max(1000, Number(cfg.dailyLimit || 250000));
    const wLim = Math.max(1000, Number(cfg.weeklyLimit || 1500000));
    const mLim = Math.max(1000, Number(cfg.monthlyLimit || 5000000));
    const setKpi = (valId, subId, barId, used, lim) => {
      const pct = Math.min(100, Math.round((used / lim) * 100));
      if ($(valId)) $(valId).textContent = fmtTokens(used);
      if ($(subId)) $(subId).textContent = `of ${fmtTokens(lim)} limit (${pct}%)`;
      const bar = $(barId);
      if (bar) {
        bar.style.width = `${pct}%`;
        bar.className = "tok-progress-fill" + (pct >= 95 ? " crit" : pct >= 75 ? " warn" : "");
      }
    };
    setKpi("#tok-today-val", "#tok-today-sub", "#tok-today-bar", Number(s.today || 0), dLim);
    setKpi("#tok-week-val", "#tok-week-sub", "#tok-week-bar", Number(s.week || 0), wLim);
    setKpi("#tok-month-val", "#tok-month-sub", "#tok-month-bar", Number(s.month || 0), mLim);
    if ($("#tok-saved-val")) $("#tok-saved-val").textContent = fmtTokens(s.savedTotal || 0);
    if ($("#tok-req-count")) $("#tok-req-count").textContent = `${s.totalRequests || 0} requests`;
    if ($("#tok-saver-toggle")) $("#tok-saver-toggle").checked = cfg.tokenSaver !== false;
    if ($("#tok-enforce-toggle")) $("#tok-enforce-toggle").checked = !!cfg.enforceLimit;
    if ($("#tok-daily-limit")) $("#tok-daily-limit").value = String(dLim);
    if ($("#tok-weekly-limit")) $("#tok-weekly-limit").value = String(wLim);
    if ($("#tok-monthly-limit")) $("#tok-monthly-limit").value = String(mLim);

    const period = state.tokenPeriod || "daily";
    const series = period === "weekly" ? (s.weeklySeries || []) : period === "monthly" ? (s.monthlySeries || []) : (s.dailySeries || []);
    const title = period === "weekly" ? "Weekly Usage (Last 8 Weeks)" : period === "monthly" ? "Monthly Usage (Last 6 Months)" : "Daily Usage (Last 14 Days)";
    if ($("#tok-chart-title")) $("#tok-chart-title").textContent = title;
    const sumSer = series.reduce((a, b) => a + Number(b.tokens || 0), 0);
    if ($("#tok-chart-total")) $("#tok-chart-total").textContent = `${fmtTokens(sumSer)} tokens`;
    const maxVal = Math.max(1, ...series.map((x) => Number(x.tokens || 0)));
    const chartEl = $("#tokens-chart");
    if (chartEl) {
      chartEl.innerHTML = series.map((item) => {
        const tok = Number(item.tokens || 0);
        const h = tok > 0 ? Math.max(4, Math.round((tok / maxVal) * 100)) : 2;
        return `<div class="tok-bar-col" title="${esc(item.label)}: ${tok.toLocaleString()} tokens (${Number(item.saved || 0).toLocaleString()} saved)">` +
          `<div class="tok-bar-val">${tok > 0 ? fmtTokens(tok) : ""}</div>` +
          `<div class="tok-bar-track"><div class="tok-bar-fill" style="height:${h}%"></div></div>` +
          `<div class="tok-bar-lbl">${esc(item.label || "")}</div></div>`;
      }).join("");
    }

    const tbody = $("#tokens-model-table");
    const rows = s.byModel || [];
    const grand = Math.max(1, rows.reduce((a, r) => a + Number(r.totalTokens || 0), 0));
    if (tbody) {
      if (!rows.length) {
        tbody.innerHTML = `<tr><td colspan="4" class="muted" style="text-align:center;padding:18px;">No token usage recorded yet. Start chatting in Studio Chat!</td></tr>`;
      } else {
        tbody.innerHTML = rows.map((r) => {
          const share = Math.round((Number(r.totalTokens || 0) / grand) * 100);
          return `<tr><td><strong>${esc(shortModelLabel(r.model))}</strong><div class="muted" style="font-size:10.5px;">${esc(r.provider)}</div></td>` +
            `<td>${r.requests || 0}</td><td>${fmtTokens(r.totalTokens || 0)}</td><td>${share}%</td></tr>`;
        }).join("");
      }
    }
    syncComposerTokenPill(s);
  }

  async function loadVaultStatus() {
    try {
      const res = await api("/api/vault/status");
      if (!res || res.ok === false) return;
      state.vaultPacks = Array.isArray(res.packs) ? res.packs : [];
      if ($("#nav-vault-badge")) $("#nav-vault-badge").textContent = String(res.totalAssets || 0);
      const row = $("#vault-packs-row");
      if (row) {
        if (!state.vaultPacks.length) {
          row.innerHTML = `<div class="muted">No .rbxl packs indexed yet. Drop .rbxl files in <code>game_assets/</code> and click Re-index.</div>`;
        } else {
          const allActive = !state.vaultPack ? "active" : "";
          row.innerHTML =
            `<button type="button" class="vault-pack-card ${allActive}" data-vault-pack="">` +
            `<span class="vault-pack-name">All Game Packs</span>` +
            `<span class="vault-pack-stats">${res.totalAssets || 0} real assets</span></button>` +
            state.vaultPacks.map((p) => {
              const act = state.vaultPack === p.id ? "active" : "";
              return `<button type="button" class="vault-pack-card ${act}" data-vault-pack="${esc(p.id)}">` +
                `<span class="vault-pack-name">${esc(p.name)}</span>` +
                `<span class="vault-pack-stats">${p.modelCount || 0} models · ${p.meshCount || 0} MeshParts</span></button>`;
            }).join("");
          row.querySelectorAll("[data-vault-pack]").forEach((btn) => {
            btn.addEventListener("click", () => {
              state.vaultPack = btn.dataset.vaultPack || "";
              loadVaultStatus();
              loadVaultAssets();
            });
          });
        }
      }
    } catch {}
  }

  async function loadVaultAssets() {
    const grid = $("#vault-grid");
    if (!grid) return;
    const q = (state.vaultQuery || state.vaultCat || "").trim();
    try {
      const res = await api("/api/vault/search", { query: q, pack: state.vaultPack || undefined, limit: 60 });
      const items = (res && Array.isArray(res.assets)) ? res.assets : [];
      if (!items.length) {
        grid.innerHTML = `<div class="muted" style="grid-column:1 / -1;text-align:center;padding:30px;">No matching assets found. Try another keyword or click Re-index .rbxl.</div>`;
        return;
      }
      grid.innerHTML = items.map((a) => {
        const sz = Array.isArray(a.size) ? `${a.size[0]}×${a.size[1]}×${a.size[2]}` : "";
        const tags = (a.tags || []).slice(0, 4).map((t) => `<span class="vault-tag">${esc(t)}</span>`).join("");
        return `<div class="vault-card">` +
          `<div class="vault-card-head"><div class="vault-card-title">${esc(a.name)}</div>` +
          `<span class="vault-mesh-badge">${a.meshCount || 0} Mesh</span></div>` +
          `<div class="vault-meta"><span>${esc(a.pack)}</span><span>${a.partCount || 0} parts</span>${sz ? `<span>${esc(sz)}</span>` : ""}</div>` +
          `<div class="vault-tags">${tags}</div>` +
          `<button type="button" class="btn primary small" data-vault-insert="${esc(a.id)}" style="margin-top:auto;">Insert in Studio</button>` +
          `</div>`;
      }).join("");
      grid.querySelectorAll("[data-vault-insert]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.dataset.vaultInsert;
          btn.disabled = true;
          btn.textContent = "Inserting…";
          try {
            const ins = await api("/api/vault/insert", { asset_id: id });
            if (ins && ins.ok) {
              toast(`Inserted real asset ${ins.name} (${ins.meshCount || 0} MeshParts) into Roblox Studio!`);
            } else {
              toast((ins && ins.error) || "Open Roblox Studio first to insert this asset.");
            }
          } catch {
            toast("Could not insert vault asset.");
          } finally {
            btn.disabled = false;
            btn.textContent = "Insert in Studio";
          }
        });
      });
    } catch {
      grid.innerHTML = `<div class="muted" style="grid-column:1 / -1;">Failed to load Asset Vault.</div>`;
    }
  }

  async function loadTokenUsage() {
    try {
      const res = await api("/api/tokens/usage");
      if (res && res.ok !== false) {
        state.tokenSummary = res;
        renderTokenUsage();
      }
    } catch {}
  }

  const API_PRESETS = {
    openai: { name: "OpenAI", kind: "openai", baseUrl: "https://api.openai.com/v1", models: "gpt-4.1, gpt-4o, gpt-4o-mini, o3-mini", keyPlaceholder: "sk-..." },
    anthropic: { name: "Anthropic Claude", kind: "anthropic", baseUrl: "https://api.anthropic.com/v1", models: "claude-sonnet-4-20250514, claude-3-7-sonnet-latest, claude-3-5-haiku-latest", keyPlaceholder: "sk-ant-..." },
    gemini: { name: "Google Gemini", kind: "gemini", baseUrl: "https://generativelanguage.googleapis.com/v1beta", models: "gemini-2.5-flash, gemini-2.5-pro", keyPlaceholder: "AIza..." },
    deepseek: { name: "DeepSeek", kind: "openai", baseUrl: "https://api.deepseek.com/v1", models: "deepseek-chat, deepseek-reasoner", keyPlaceholder: "sk-..." },
    openrouter: { name: "OpenRouter", kind: "openai", baseUrl: "https://openrouter.ai/api/v1", models: "openai/gpt-4o-mini, anthropic/claude-3.5-sonnet, deepseek/deepseek-chat, google/gemini-2.5-flash", keyPlaceholder: "sk-or-..." },
    groq: { name: "Groq", kind: "openai", baseUrl: "https://api.groq.com/openai/v1", models: "llama-3.3-70b-versatile, llama-3.1-8b-instant, mixtral-8x7b-32768", keyPlaceholder: "gsk_..." },
    xai: { name: "xAI Grok", kind: "openai", baseUrl: "https://api.x.ai/v1", models: "grok-3, grok-3-mini", keyPlaceholder: "xai-..." },
    ollama: { name: "Ollama (Local)", kind: "openai", baseUrl: "http://127.0.0.1:11434/v1", models: "qwen2.5-coder:7b, llama3.2", keyPlaceholder: "Optional (not needed locally)" },
    custom: { name: "", kind: "openai", baseUrl: "", models: "", keyPlaceholder: "Paste API key (optional for local)" },
  };

  function applyApiPreset(presetId) {
    const p = API_PRESETS[presetId];
    if (!p) return;
    if ($("#cfg-chat-edit-id")) $("#cfg-chat-edit-id").value = "";
    if ($("#cfg-chat-name")) $("#cfg-chat-name").value = p.name;
    if ($("#cfg-chat-kind")) $("#cfg-chat-kind").value = p.kind;
    if ($("#cfg-chat-url")) $("#cfg-chat-url").value = p.baseUrl;
    if ($("#cfg-chat-models")) $("#cfg-chat-models").value = p.models;
    if ($("#cfg-chat-key")) {
      $("#cfg-chat-key").value = "";
      $("#cfg-chat-key").placeholder = p.keyPlaceholder;
    }
    $$(".api-preset-pill").forEach((b) => b.classList.toggle("active", b.dataset.apiPreset === presetId));
  }

  function resetApiKeyForm() {
    if ($("#cfg-chat-edit-id")) $("#cfg-chat-edit-id").value = "";
    if ($("#cfg-chat-name")) $("#cfg-chat-name").value = "";
    if ($("#cfg-chat-kind")) $("#cfg-chat-kind").value = "openai";
    if ($("#cfg-chat-url")) $("#cfg-chat-url").value = "";
    if ($("#cfg-chat-key")) {
      $("#cfg-chat-key").value = "";
      $("#cfg-chat-key").type = "password";
      $("#cfg-chat-key").placeholder = "sk-... (optional for local)";
    }
    if ($("#btn-chat-toggle-key")) $("#btn-chat-toggle-key").textContent = "Show";
    if ($("#cfg-chat-models")) $("#cfg-chat-models").value = "";
    $$(".api-preset-pill").forEach((b) => b.classList.remove("active"));
  }

  function openApiKeyEditor(profileToEdit = null) {
    if (state.view !== "chat") switchView("chat");
    const panel = $("#chat-config-panel");
    if (!panel) return;
    panel.classList.remove("hidden");
    if (profileToEdit) {
      if ($("#cfg-chat-edit-id")) $("#cfg-chat-edit-id").value = profileToEdit.id || "";
      if ($("#cfg-chat-name")) $("#cfg-chat-name").value = profileToEdit.name || "";
      if ($("#cfg-chat-kind")) $("#cfg-chat-kind").value = profileToEdit.kind || "openai";
      if ($("#cfg-chat-url")) $("#cfg-chat-url").value = profileToEdit.baseUrl || "";
      if ($("#cfg-chat-models")) {
        $("#cfg-chat-models").value = Array.isArray(profileToEdit.models) ? profileToEdit.models.join(", ") : "";
      }
      if ($("#cfg-chat-key")) {
        $("#cfg-chat-key").value = "";
        $("#cfg-chat-key").type = "password";
        $("#cfg-chat-key").placeholder = profileToEdit.apiKey ? "Leave blank to keep saved key" : "Paste API key (optional for local)";
      }
      if ($("#btn-chat-toggle-key")) $("#btn-chat-toggle-key").textContent = "Show";
      $$(".api-preset-pill").forEach((b) => b.classList.remove("active"));
    } else {
      resetApiKeyForm();
    }
    renderSavedApiProfiles();
    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderSavedApiProfiles() {
    const custom = state.chatProfiles.filter((p) => p.id !== "zeroscript-free" && p.id !== "antigravity");
    const curPid = ($("#chat-profile-select") && $("#chat-profile-select").value) || state.chatSelectedProfile || "zeroscript-free";
    const html = custom.length
      ? custom
          .map((p) => {
            const active = p.id === curPid;
            const hasKey = !!(p.apiKey && String(p.apiKey).trim());
            const mCount = Array.isArray(p.models) ? p.models.length : 0;
            const proto = String(p.kind || "openai").toUpperCase();
            return `<div class="api-profile-row${active ? " active" : ""}">
              <div class="api-profile-meta">
                <div class="api-profile-name">
                  <span>${esc(p.name || p.id)}</span>
                  <span class="api-profile-badge">${esc(proto)}</span>
                  <span class="api-profile-badge${hasKey ? " ok" : ""}">${hasKey ? "Key saved ✓" : "Local / No key"}</span>
                </div>
                <div class="api-profile-sub">${esc(p.baseUrl || "")} · ${mCount} model${mCount === 1 ? "" : "s"}</div>
              </div>
              <div class="api-profile-actions">
                <button class="btn small" type="button" data-api-use="${esc(p.id)}">${active ? "Active" : "Use"}</button>
                <button class="btn small" type="button" data-api-edit="${esc(p.id)}">Edit</button>
                <button class="btn small danger" type="button" data-api-del="${esc(p.id)}">Delete</button>
              </div>
            </div>`;
          })
          .join("")
      : `<div class="muted" style="font-size:11.5px;padding:6px 0;">No custom API profiles yet. Pick a preset above to add OpenAI, Claude, Gemini, DeepSeek, OpenRouter, Groq, or Ollama.</div>`;

    for (const sel of ["#chat-saved-profiles", "#settings-api-profiles"]) {
      const box = $(sel);
      if (!box) continue;
      box.innerHTML = html;
      $$("[data-api-use]", box).forEach((btn) =>
        btn.addEventListener("click", () => {
          const prof = custom.find((x) => x.id === btn.dataset.apiUse);
          if (!prof) return;
          const defModel = prof.defaultModel || (prof.models && prof.models[0]) || "";
          state.chatSelectedProfile = prof.id;
          const pSel = $("#chat-profile-select");
          if (pSel) pSel.value = prof.id;
          syncChatModels();
          const mSel = $("#chat-model-select");
          if (mSel && defModel) mSel.value = defModel;
          syncQuickModelPill();
          api("/api/chat/profiles", { action: "select", profileId: prof.id, model: defModel }).catch(() => {});
          renderSavedApiProfiles();
          if (state.view !== "chat") switchView("chat");
          toast(`Switched to ${prof.name}`);
        })
      );
      $$("[data-api-edit]", box).forEach((btn) =>
        btn.addEventListener("click", () => {
          const prof = custom.find((x) => x.id === btn.dataset.apiEdit);
          if (prof) openApiKeyEditor(prof);
        })
      );
      $$("[data-api-del]", box).forEach((btn) =>
        btn.addEventListener("click", async () => {
          const id = btn.dataset.apiDel;
          const r = await api("/api/chat/profiles", { action: "delete", id });
          toast(r && r.ok ? "Removed API profile" : ((r && r.error) || "Delete failed"));
          if (state.chatSelectedProfile === id) state.chatSelectedProfile = "zeroscript-free";
          await loadChatProfiles();
          loadAntigravityStatus();
        })
      );
    }
  }

  async function loadChatProfiles() {
    let custom = [];
    let activeId = "";
    let activeModel = "";
    try {
      const res = await api("/api/chat/profiles");
      custom = Array.isArray(res.profiles) ? res.profiles : [];
      activeId = res.activeProfileId || "";
      activeModel = res.activeModel || "";
    } catch {}
    state.chatProfiles = [FREE_PROFILE, ANTIGRAVITY_PROFILE, ...custom];
    const hasCurrent = state.chatSelectedProfile && state.chatProfiles.some((p) => p.id === state.chatSelectedProfile);
    if (!hasCurrent) {
      state.chatSelectedProfile = (activeId && state.chatProfiles.some((p) => p.id === activeId))
        ? activeId
        : "zeroscript-free";
    }
    const sel = $("#chat-profile-select");
    if (sel) {
      sel.innerHTML = state.chatProfiles
        .map((p) => `<option value="${esc(p.id)}" ${p.id === state.chatSelectedProfile ? "selected" : ""}>${esc(p.name)}</option>`)
        .join("");
    }
    syncChatModels();
    const mSel = $("#chat-model-select");
    if (mSel && activeModel && state.chatSelectedProfile === activeId && [...mSel.options].some((o) => o.value === activeModel)) {
      mSel.value = activeModel;
    }
    syncQuickModelPill();
    renderQuickModelSwitcher();
    renderSavedApiProfiles();
  }

  function syncChatModels() {
    const sel = $("#chat-profile-select");
    const prof = state.chatProfiles.find((p) => p.id === (sel ? sel.value : "zeroscript-free")) || FREE_PROFILE;
    const mSel = $("#chat-model-select");
    const models = (prof && prof.models && prof.models.length) ? prof.models : ["openai"];
    if (mSel) {
      mSel.innerHTML = models.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
    }
    syncQuickModelPill();
  }

  function setBlenderMode(on) {
    state.blenderMode = !!on;
    const btn = $("#btn-blender-mode");
    const dot = $("#blender-dot");
    if (btn) btn.classList.toggle("blender-on", state.blenderMode);
    if (dot) dot.className = "status-dot " + (state.blenderMode ? "on" : "off");
  }

  function compressRefImage(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("Could not read image"));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => resolve({ dataUrl: String(reader.result || ""), summary: "" });
        img.onload = () => {
          const maxSide = 768;
          let w = img.width || 512;
          let h = img.height || 512;
          if (w > maxSide || h > maxSide) {
            const scale = maxSide / Math.max(w, h);
            w = Math.max(1, Math.round(w * scale));
            h = Math.max(1, Math.round(h * scale));
          }
          const canvas = document.createElement("canvas");
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext("2d");
          ctx.drawImage(img, 0, 0, w, h);
          let summary = `Reference image (${w}x${h})`;
          try {
            const small = document.createElement("canvas");
            small.width = 24;
            small.height = 24;
            const sctx = small.getContext("2d");
            sctx.drawImage(img, 0, 0, 24, 24);
            const data = sctx.getImageData(0, 0, 24, 24).data;
            const buckets = new Map();
            for (let i = 0; i < data.length; i += 4) {
              const r = Math.round(data[i] / 32) * 32;
              const g = Math.round(data[i + 1] / 32) * 32;
              const b = Math.round(data[i + 2] / 32) * 32;
              const hex = "#" + [r, g, b].map((v) => Math.min(255, v).toString(16).padStart(2, "0")).join("");
              buckets.set(hex, (buckets.get(hex) || 0) + 1);
            }
            const topColors = Array.from(buckets.entries())
              .sort((a, b) => b[1] - a[1])
              .slice(0, 6)
              .map(([hex]) => hex);
            summary = `Reference image (${w}x${h}), dominant color palette: ${topColors.join(", ")}`;
          } catch {}
          resolve({ dataUrl: canvas.toDataURL("image/jpeg", 0.82), summary });
        };
        img.src = String(reader.result || "");
      };
      reader.readAsDataURL(file);
    });
  }

  function renderRefStrip() {
    const strip = $("#chat-ref-strip");
    if (!strip) return;
    if (!state.chatRefImages.length) {
      strip.classList.add("hidden");
      strip.innerHTML = "";
      return;
    }
    strip.classList.remove("hidden");
    strip.innerHTML =
      state.chatRefImages
        .map(
          (img, idx) => `
        <div class="ref-thumb-card" title="${esc(img.name || "Reference image")}">
          <img src="${img.dataUrl}" alt="Reference" />
          <button class="ref-thumb-rm" data-rm-ref="${idx}" type="button" title="Remove">×</button>
        </div>`
        )
        .join("") +
      `<span class="ref-blender-tag">Blender 3D Reference Active</span>`;
    $$("[data-rm-ref]", strip).forEach((b) =>
      b.addEventListener("click", () => {
        state.chatRefImages.splice(Number(b.dataset.rmRef), 1);
        renderRefStrip();
      })
    );
  }

  async function addRefImageFiles(files) {
    const list = Array.from(files || []).filter((f) => f && f.type && f.type.startsWith("image/"));
    if (!list.length) return;
    for (const file of list) {
      if (state.chatRefImages.length >= 4) {
        toast("Max 4 reference images per prompt");
        break;
      }
      try {
        const info = await compressRefImage(file);
        state.chatRefImages.push({ name: file.name || "reference.jpg", dataUrl: info.dataUrl, summary: info.summary || "" });
      } catch {}
    }
    if (state.chatRefImages.length) {
      setBlenderMode(true);
      const modeSel = $("#chat-mode-select");
      if (modeSel && modeSel.value === "ask") modeSel.value = "build";
      toast("Reference image attached — Blender 3D mode enabled");
    }
    renderRefStrip();
  }

  function renderChatFeed() {
    const feed = $("#chat-feed");
    if (!state.chatMessages.length) {
      feed.innerHTML = `<div class="empty-state"><div style="font-size:18px;font-weight:700;color:var(--text);margin-bottom:6px;">ZeroScript Studio Agent</div><div>Ask anything to build, edit, or inspect directly in Roblox Studio — or attach a reference picture to generate 3D assets with Built-in Blender 3D.</div></div>`;
      return;
    }
    feed.innerHTML = state.chatMessages
      .map((m, idx) => {
        if (m.role === "user") {
          const imgsHtml = (m.images || []).length
            ? `<div class="chat-ref-gallery">${m.images.map((u) => `<img src="${u}" alt="Reference" />`).join("")}</div>`
            : "";
          return `<div class="chat-row user">${imgsHtml}<div class="chat-msg user">${esc(m.content)}</div></div>`;
        }
        const toolsHtml = (m.tools || [])
          .map((t) => `<div class="chat-tool-chip ${t.ok ? "ok" : "err"}">${t.ok ? "✓" : "✕"} ${esc(t.name)}</div>`)
          .join("");
        const okCount = (m.tools || []).filter((t) => t.ok).length;
        const doneBanner = m.completed
          ? `<div class="chat-completed-banner">✓ Task Completed${okCount ? ` · ${okCount} Studio action${okCount === 1 ? "" : "s"} ran` : ""}</div>`
          : "";
        const tok = m.tokens ? ` · ~${m.tokens} tokens` : "";
        return `
          <div class="chat-row assistant">
            <div class="chat-ai-head">[Z]</div>
            ${toolsHtml}
            ${doneBanner}
            <div class="chat-msg assistant">${esc(m.content || (m.pending ? "Thinking…" : ""))}</div>
            ${!m.pending ? `
              <div class="chat-meta-bar">
                <span class="chat-meta-model">${esc(m.model || "kilo-auto/free")}</span>
                <span>${esc(tok)}</span>
              </div>
              <div class="chat-actions">
                <button class="chat-act-btn" data-copy-msg="${idx}" type="button">Copy reply</button>
                <button class="chat-act-btn" data-quote-msg="${idx}" type="button">Quote</button>
              </div>` : ""}
          </div>`;
      })
      .join("");
    $$("[data-copy-msg]", feed).forEach((b) =>
      b.addEventListener("click", () => {
        const msg = state.chatMessages[Number(b.dataset.copyMsg)];
        if (msg) { navigator.clipboard.writeText(msg.content || ""); toast("Copied reply"); }
      })
    );
    $$("[data-quote-msg]", feed).forEach((b) =>
      b.addEventListener("click", () => {
        const msg = state.chatMessages[Number(b.dataset.quoteMsg)];
        if (msg) {
          $("#chat-input").value = `> ${(msg.content || "").slice(0, 140)}\n\n`;
          $("#chat-input").focus();
        }
      })
    );
    feed.scrollTop = feed.scrollHeight;
  }

  async function sendNativeChatTurn() {
    if (state.chatBusy) return;
    const input = $("#chat-input");
    let text = (input.value || "").trim();
    const attached = state.chatRefImages.map((x) => x.dataUrl);
    if (!text && !attached.length) return;
    if (!text && attached.length) {
      text = "Build this 3D object/asset from the attached reference picture using Built-in Blender 3D and place it in Roblox Studio Workspace.";
    }

    // Built-in slash commands
    if (text === "/clear") { state.chatMessages = []; state.chatRefImages = []; renderRefStrip(); input.value = ""; renderChatFeed(); return; }
    if (text === "/icons") { input.value = ""; switchView("toolkit"); return; }
    if (text === "/skills") { input.value = ""; switchView("skills"); return; }
    if (text === "/blender" || text === "/sculta") { input.value = ""; switchView("toolkit"); const b = $('[data-tab="blender"]'); if (b) b.click(); return; }

    input.value = "";
    const imageMeta = state.chatRefImages.map((x) => x.summary).filter(Boolean).join(" | ");
    state.chatRefImages = [];
    renderRefStrip();
    const wants3d = /\b(3d|model|mesh|prop|weapon|sword|crate|pillar|turret|statue|vehicle|car|gun|armor|helmet|shield|house|castle|tree|character|rig|blender|glb|obj|fbx|sculpt|asset|leaderboard|trophy|high[\s-]?poly|low[\s-]?poly|board|sign|booth|portal|pedestal|chest|furniture|chair|table|lamp|dragon|monster|boss|pet|npc|map|arena|lobby|island|shop|stand|kiosk|throne|arcade|machine)\b/i.test(text);
    const useBlender = state.blenderMode || attached.length > 0 || wants3d;
    if (wants3d && !state.blenderMode) {
      setBlenderMode(true);
    }

    state.chatMessages.push({ role: "user", content: text, images: attached, imageMeta });
    const aiMsg = { role: "assistant", content: "", tools: [], model: $("#chat-model-select")?.value || "kilo-auto/free", pending: true, completed: false };
    state.chatMessages.push(aiMsg);
    renderChatFeed();

    state.chatBusy = true;
    const chatStartAt = Date.now();
    const busyTimer = setInterval(() => {
      if (!state.chatBusy) { clearInterval(busyTimer); return; }
      const secs = Math.floor((Date.now() - chatStartAt) / 1000);
      const pendingEl = document.querySelector("#chat-feed .chat-row.assistant:last-child .chat-msg.assistant");
      if (pendingEl && !aiMsg.content && !aiMsg.tools.length) {
        pendingEl.textContent = useBlender ? `Building in Blender 4.2… ${secs}s` : `Thinking… ${secs}s`;
      }
    }, 1000);
    const mode = $("#chat-mode-select")?.value || "build";
    const nonPending = state.chatMessages.filter((m) => !m.pending);
    const apiMessages = nonPending.map((m, i) => {
      const isLatestUser = i === nonPending.length - 1 && m.role === "user";
      const out = {
        role: m.role,
        content: m.imageMeta ? `${m.content}\n[${m.imageMeta}]` : m.content,
      };
      if (isLatestUser && m.images && m.images.length) out.images = m.images;
      return out;
    });

    const stepCapByLevel = { instant: 4, low: 6, medium: 8, high: 12, max: 16 };
    const maxSteps = stepCapByLevel[String(state.reasoningLevel || "medium").toLowerCase()] || 8;
    let finishedCleanly = false;
    let nudgedEmpty = false;
    let nudgedBlender = false;
    let nudgedIncomplete = false;
    const insertedVaultIds = new Set();
    try {
      for (let step = 0; step < maxSteps; step++) {
        const selPid = $("#chat-profile-select")?.value || "zeroscript-free";
        const isFree = selPid === "zeroscript-free";
        const isAg = selPid === "antigravity";
        const useModel = (nudgedEmpty && isFree) ? "scaledown/toolcall-fast:free" : ($("#chat-model-select")?.value || (isAg ? "Gemini Helium (High)" : "kilo-auto/free"));
        const r = await api("/api/chat/turn", {
          profileId: selPid,
          baseUrl: isFree ? "https://api.kilo.ai/api/gateway" : undefined,
          apiKey: isFree ? "anonymous" : undefined,
          kind: isAg ? "antigravity" : isFree ? "openai" : undefined,
          model: useModel,
          mode,
          useTools: state.fullAutonomy && mode !== "ask",
          useBlender,
          reasoningLevel: state.reasoningLevel,
          messages: apiMessages,
        });
        if (r && r.tokenSummary) {
          state.tokenSummary = r.tokenSummary;
          syncComposerTokenPill(r.tokenSummary);
          if (state.view === "tokens") renderTokenUsage();
        }
        if (!r || r.ok === false) {
          const rawErr = String((r && r.error) || "");
          if (/Daily token limit reached/i.test(rawErr)) {
            aiMsg.content = rawErr;
          } else if (/FREE_LIMIT|402|429|rate.?limit/i.test(rawErr)) {
            aiMsg.content = "Free relay cooldown. Wait a moment and retry, or click ✎ below to add a free API key (Groq / OpenRouter / Gemini), or use Web Providers in the sidebar.";
          } else {
            aiMsg.content = rawErr || "Could not reach AI endpoint. Check internet or configure a custom API key (✎).";
          }
          finishedCleanly = true;
          break;
        }
        aiMsg.model = r.model || aiMsg.model;
        if (r.usage && r.usage.total_tokens) aiMsg.tokens = r.usage.total_tokens;
        const replyText = (r.content || r.text || r.reply || "").trim();
        const calls = Array.isArray(r.toolCalls) ? r.toolCalls : [];

        if (!calls.length && state.fullAutonomy && mode !== "ask") {
          if (useBlender && !aiMsg.tools.length && !nudgedBlender) {
            nudgedBlender = true;
            apiMessages.push({
              role: "user",
              content: "STOP: You did not call a Blender tool yet. Real Blender 4.2 LTS is installed inside ZeroScript. Call `blender_run_python` NOW with a complete multi-part high-poly bpy script (Bevel + Subdivision Surface, Principled BSDF PBR materials, and export_filename ending in .glb).",
            });
            continue;
          }
          if (!replyText && !aiMsg.tools.length && !nudgedEmpty) {
            nudgedEmpty = true;
            continue;
          }
        }

        if (!calls.length || !state.fullAutonomy) {
          if (replyText) {
            aiMsg.content = replyText;
          } else if (aiMsg.tools.length > 0) {
            aiMsg.content = "Completed requested tool actions. Check Live 3D Build / Roblox Studio for the result.";
          } else {
            aiMsg.content = "⚠️ The model returned an empty response without calling any tools. Try switching to another model in the pill below (e.g. `toolcall-fast`, `Nemotron`, or `Antigravity`).";
          }
          finishedCleanly = true;
          break;
        }

        if (replyText) aiMsg.content = replyText;
        apiMessages.push({
          role: "assistant",
          content: replyText || "",
          toolCalls: calls,
        });

        for (const tc of calls) {
          const tName = String(tc.name || "");
          if (tName === "vault_insert_asset") {
            const vid = String((tc.arguments && (tc.arguments.asset_id || tc.arguments.id)) || "");
            if (vid && insertedVaultIds.has(vid)) {
              aiMsg.tools.push({ name: "vault_insert_asset (skipped duplicate)", ok: true });
              renderChatFeed();
              apiMessages.push({
                role: "tool",
                toolCallId: tc.id || `call_${step + 1}`,
                name: tc.name,
                fromFallback: !!tc.fromFallback,
                content: "ALREADY_INSERTED: This exact asset is already in Roblox Studio Workspace. Stop calling vault_insert_asset and summarize your result to the user in 1-2 short sentences.",
              });
              continue;
            }
          }
          const toolRes = await api("/api/chat/tool", { name: tc.name, arguments: tc.arguments || {} });
          aiMsg.tools.push({ name: tc.name, ok: !!(toolRes && toolRes.ok) });
          renderChatFeed();
          if (tName === "vault_insert_asset" && toolRes && toolRes.ok) {
            const vid = String((tc.arguments && (tc.arguments.asset_id || tc.arguments.id)) || "");
            if (vid) insertedVaultIds.add(vid);
          }
          let toolText = (toolRes && (toolRes.text || toolRes.error)) || "";
          if (tName.startsWith("blender_")) {
            loadLive3dState();
            if (toolRes && toolRes.ok && (tName === "blender_run_python" || tName === "blender_create_preset" || tName === "blender_create_primitive")) {
              let parsedBl = null;
              try { parsedBl = JSON.parse(toolText); } catch {}
              const pCount = parsedBl ? Number(parsedBl.partCount || 0) : 0;
              const isHighLvl = state.reasoningLevel === "high" || state.reasoningLevel === "max";
              if (tName === "blender_run_python" && isHighLvl && pCount > 0 && pCount < 6 && !nudgedIncomplete) {
                nudgedIncomplete = true;
                toast(`Model only has ${pCount} parts — asking AI to finish details...`);
                apiMessages.push({
                  role: "tool",
                  toolCallId: tc.id || `call_${step + 1}`,
                  name: tc.name,
                  fromFallback: !!tc.fromFallback,
                  content: `PARTIAL (${pCount} parts only). Because reasoning level is ${state.reasoningLevel.toUpperCase()}, rebuild in ONE complete blender_run_python script with 12-20+ named parts (do NOT stop at just base + poles — add the main body, recessed display/screen, header arch, trim, emblem, glowing accents).`,
                });
                continue;
              }
              // Auto-push finished model straight into the active Roblox Studio place (via backend studio_id lookup!)
              let pushedOk = false;
              let pushErr = "";
              try {
                const pushRes = await api("/api/blender/push_studio", {});
                pushedOk = !!(pushRes && pushRes.ok);
                pushErr = (pushRes && pushRes.error) || "";
                aiMsg.tools.push({ name: "auto_push_roblox_studio", ok: pushedOk });
                renderChatFeed();
                if (pushedOk) {
                  toast(`Pushed ${pushRes.modelName || "model"} (${pushRes.partCount || 0} parts) into Roblox Studio!`);
                } else {
                  toast(pushErr || "Blender model ready in Live 3D Build (open Studio to auto-push).");
                }
              } catch (pe) {
                aiMsg.tools.push({ name: "auto_push_roblox_studio", ok: false });
              }
              // Keep Roblox push Luau out of the LLM context to save tokens!
              if (parsedBl && parsedBl.robloxPushLuau) {
                const slim = { ...parsedBl };
                delete slim.robloxPushLuau;
                slim.autoPushedToStudio = pushedOk;
                toolText = JSON.stringify(slim);
              }
            } else if (toolRes && !toolRes.ok) {
              toast("Blender error detected — AI is fixing and retrying...");
            }
          }
          apiMessages.push({
            role: "tool",
            toolCallId: tc.id || `call_${step + 1}`,
            name: tc.name,
            fromFallback: !!tc.fromFallback,
            content: `${toolRes && toolRes.ok ? "OK" : "ERROR"}: ${toolText}`,
          });
        }
      }

      // If tools ran and we hit the step cap or ended mid-thought, generate a crisp Task Completed summary
      if (aiMsg.tools.length > 0) {
        const needsSummary = !finishedCleanly || !aiMsg.content || /:\s*$/.test(aiMsg.content.trim());
        if (needsSummary) {
          try {
            const selPid = $("#chat-profile-select")?.value || "zeroscript-free";
            const isFree = selPid === "zeroscript-free";
            const isAg = selPid === "antigravity";
            apiMessages.push({
              role: "user",
              content: "Summarize what you just built/changed in Roblox Studio in 1-2 short sentences as a final completion confirmation. Do not call any more tools.",
            });
            const sumRes = await api("/api/chat/turn", {
              profileId: selPid,
              baseUrl: isFree ? "https://api.kilo.ai/api/gateway" : undefined,
              apiKey: isFree ? "anonymous" : undefined,
              kind: isAg ? "antigravity" : isFree ? "openai" : undefined,
              model: $("#chat-model-select")?.value || (isAg ? "Gemini Helium (High)" : "kilo-auto/free"),
              mode: "ask",
              useTools: false,
              useBlender,
              reasoningLevel: "low",
              messages: apiMessages,
            });
            const sumText = sumRes && (sumRes.content || sumRes.text || sumRes.reply);
            if (sumText) aiMsg.content = sumText;
            else aiMsg.content = `Completed ${aiMsg.tools.filter((t) => t.ok).length} Roblox Studio action(s). Check your Workspace in Studio!`;
          } catch {
            aiMsg.content = `Completed ${aiMsg.tools.filter((t) => t.ok).length} Roblox Studio action(s). Check your Workspace in Studio!`;
          }
        }
        aiMsg.completed = true;
      }
    } catch (e) {
      aiMsg.content = "Chat error: " + String(e);
    } finally {
      clearInterval(busyTimer);
      aiMsg.pending = false;
      state.chatBusy = false;
      renderChatFeed();
      refreshStatus();
    }
  }

  // ── Settings ────────────────────────────────────────────────────────
  function applyTheme(theme, accent) {
    if (theme) {
      document.documentElement.dataset.theme = theme;
      syncChristmasSnow(theme);
      renderProviderGrid();
      renderOverviewQuickAI();
    }
    if (accent) document.documentElement.dataset.accent = accent;
    $$("[data-theme-val]").forEach((b) => b.classList.toggle("active", b.dataset.themeVal === document.documentElement.dataset.theme));
    $$("[data-accent-val]").forEach((b) => b.classList.toggle("active", b.dataset.accentVal === document.documentElement.dataset.accent));
  }

  async function loadSettings() {
    try {
      const res = await api("/api/settings");
      const s = res.settings || res || {};
      state.settings = s;
      applyTheme(s.uiTheme || localStorage.getItem("zs_theme") || "obsidian", s.accent || localStorage.getItem("zs_accent") || "indigo");
      $("#set-tray").checked = s.minimizeToTray !== false;
      $("#set-discord").checked = s.discordRpc !== false;
      if ($("#set-autoupdate")) $("#set-autoupdate").checked = s.autoUpdate !== false;
      setReasoningLevel(s.reasoningLevel || localStorage.getItem("zs_reasoning") || "medium", false);
      $("#set-global-prompt").value = s.globalPrompt || "";
    } catch {}
  }

  // ── Welcome Tutorial (First Run + Replay) ───────────────────────────
  const TUTORIAL_TOTAL = 5;
  let tutorialStep = 0;

  function syncTutorialLiveStatus() {
    const dot = $("#tut-studio-dot");
    const txt = $("#tut-studio-txt");
    if (!dot || !txt) return;
    const data = state.status;
    if (!data) {
      dot.className = "status-dot";
      txt.textContent = "Checking Studio connection…";
      return;
    }
    const studioObj = data.studio && typeof data.studio === "object" ? data.studio : {};
    const studioApp = studioObj.app === true;
    const studioProc = studioObj.proc === true || data.studioProc === true;
    const studioPlace =
      data.studio === true ||
      studioObj.place === true ||
      data.studioPlace === true ||
      (studioApp && studioObj.place !== false);
    const placeName = data.placeName || studioObj.placeName || "";
    const toolsCount = Array.isArray(data.tools) ? data.tools.length : Number(data.toolsCount || data.tools || 0);
    dot.className = "status-dot " + (studioPlace ? "on" : "warn");
    txt.textContent = studioPlace
      ? `Connected to ${placeName || "Roblox Studio"} (${toolsCount} tools ready)`
      : studioApp
        ? `Studio open — open a place (${toolsCount} tools ready)`
        : studioProc
          ? "Studio open — enable 'Studio as MCP Server' in Assistant Settings"
          : `Waiting for Roblox Studio (${toolsCount} built-in tools ready)`;
  }

  function renderTutorialStep() {
    const steps = $$(".tut-step", $("#tutorial-modal"));
    tutorialStep = Math.max(0, Math.min(TUTORIAL_TOTAL - 1, tutorialStep));
    steps.forEach((el, idx) => el.classList.toggle("active", idx === tutorialStep));
    if ($("#tut-step-counter")) $("#tut-step-counter").textContent = `Step ${tutorialStep + 1} of ${TUTORIAL_TOTAL}`;
    if ($("#tut-progress-fill")) $("#tut-progress-fill").style.width = `${((tutorialStep + 1) / TUTORIAL_TOTAL) * 100}%`;
    if ($("#btn-tut-back")) $("#btn-tut-back").disabled = tutorialStep === 0;
    if ($("#btn-tut-next")) $("#btn-tut-next").textContent = tutorialStep === TUTORIAL_TOTAL - 1 ? "Start Building!" : "Next";
    const dots = $("#tut-dots");
    if (dots) {
      dots.innerHTML = Array.from({ length: TUTORIAL_TOTAL }, (_, i) =>
        `<button type="button" class="tut-dot${i === tutorialStep ? " active" : ""}" data-tut-dot="${i}" aria-label="Go to step ${i + 1}"></button>`
      ).join("");
      $$("[data-tut-dot]", dots).forEach((b) =>
        b.addEventListener("click", () => {
          tutorialStep = Number(b.dataset.tutDot || 0);
          renderTutorialStep();
        })
      );
    }
    if (tutorialStep === 1) syncTutorialLiveStatus();
  }

  async function openTutorial(step = 0) {
    const modal = $("#tutorial-modal");
    if (!modal) return;
    tutorialStep = step;
    if ($("#tut-dont-show")) {
      $("#tut-dont-show").checked = localStorage.getItem("zs_tutorial_seen_v1") === "1" || state.settings.tutorialSeen === true;
    }
    renderTutorialStep();
    syncTutorialLiveStatus();
    if (modal.classList.contains("hidden")) {
      await openModal(modal);
    }
  }

  async function closeTutorial(markSeen = false) {
    const modal = $("#tutorial-modal");
    if (!modal || modal.classList.contains("hidden")) return;
    const dontShow = !!($("#tut-dont-show") && $("#tut-dont-show").checked);
    if (markSeen || dontShow) {
      localStorage.setItem("zs_tutorial_seen_v1", "1");
      state.settings.tutorialSeen = true;
      api("/api/settings", { tutorialSeen: true }).catch(() => {});
    }
    await closeModal(modal);
  }

  // ── Auto-Updater (GitHub Releases) ──────────────────────────────────
  let _updating = false;
  async function checkForUpdates(opts = {}) {
    const manual = !!opts.manual;
    const statusEl = $("#update-status-txt");
    if (manual && statusEl) statusEl.textContent = "Checking GitHub Releases…";
    try {
      const info = await api("/api/updater/check");
      state.updateInfo = info;
      if (!info || !info.ok) {
        if (manual && statusEl) statusEl.textContent = info?.error || "Could not check for updates";
        return;
      }
      if (info.updateAvailable) {
        const ver = info.latestVersion || "new version";
        $("#tb-update-txt").textContent = `Install ${ver}`;
        $("#btn-tb-update").classList.remove("hidden");
        if (statusEl) statusEl.textContent = `Update ${ver} available!`;
        const autoOn = state.settings.autoUpdate !== false;
        if (!manual && autoOn && IS_TAURI && info.downloadUrl && info.canAutoInstall !== false) {
          toast(`New release ${ver} found — updating automatically…`);
          await applyUpdate();
        } else if (manual) {
          toast(`Update ${ver} is available! Click Install ${ver} in the titlebar.`);
        }
      } else {
        $("#btn-tb-update").classList.add("hidden");
        if (statusEl) statusEl.textContent = `v${info.currentVersion || "2.3.1"} · Up to date`;
        if (manual) toast("ZeroScript is already up to date!");
      }
    } catch (e) {
      if (manual && statusEl) statusEl.textContent = "Update check unavailable";
    }
  }

  async function applyUpdate() {
    if (_updating) return;
    const info = state.updateInfo;
    if (!IS_TAURI || info?.canAutoInstall === false) {
      if (info && info.htmlUrl) {
        toast("Opening GitHub Releases to download the latest update…");
        api("/api/open_url", { url: info.htmlUrl });
      } else {
        toast("Please download the latest update from GitHub Releases.");
      }
      return;
    }
    _updating = true;
    let restarting = false;
    toast("Downloading & installing update… ZeroScript will restart automatically.");
    try {
      const r = await api("/api/updater/apply", {
        downloadUrl: info?.downloadUrl || "",
        assetName: info?.assetName || "",
      });
      if (r && r.restarting) {
        restarting = true;
      } else if (!r || !r.ok) {
        toast((r && r.error) || "Update failed");
      }
    } catch (e) {
      toast("Update failed: " + e);
    } finally {
      if (!restarting) _updating = false;
    }
  }

  // ── Command Palette ─────────────────────────────────────────────────
  function renderPalette(query) {
    const q = query.trim().toLowerCase();
    const items = [
      ...PROVIDERS.map((p) => ({ title: `Launch ${p.name}`, sub: `In-App AI · ${p.tag}`, run: () => openProviderInApp(p.id) })),
      { title: "Go to AI Workspace", sub: "17 Web Providers + Swarm", run: () => switchView("workspace") },
      { title: "Built-in Blender 3D", sub: "Headless bpy & OBJ Generator", run: () => { switchView("toolkit"); const b = $('[data-tab="blender"]'); if (b) b.click(); } },
      { title: "Live 3D Build", sub: "Watch AI Build Models in Real Time", run: () => switchView("blender-live") },
      { title: "Go to Overview", sub: "Studio Telemetry", run: () => switchView("home") },
      { title: "Go to Skills", sub: "Agent Playbooks", run: () => switchView("skills") },
      { title: "Go to Toolkit & VFX", sub: "Luau Auditor, Modules, VFX", run: () => switchView("toolkit") },
      { title: "Go to AudioLab", sub: "ElevenLabs SFX Studio", run: () => switchView("audiolab") },
      { title: "Go to Settings", sub: "Theme & Global Prompt", run: () => switchView("settings") },
      { title: "Restart Roblox MCP", sub: "Action", run: async () => { await api("/api/restart_mcp", {}); toast("Restarted MCP"); refreshStatus(); } },
    ].filter((it) => !q || (it.title + " " + it.sub).toLowerCase().includes(q));

    const box = $("#palette-results");
    box.innerHTML = items
      .slice(0, 12)
      .map((it, idx) => `<button class="pal-item" data-idx="${idx}" type="button"><span>${esc(it.title)}</span><span class="pal-sub">${esc(it.sub)}</span></button>`)
      .join("");
    $$(".pal-item", box).forEach((b) =>
      b.addEventListener("click", async () => {
        const it = items[Number(b.dataset.idx)];
        await closeModal($("#palette-modal"));
        if (it) it.run();
      })
    );
  }

  // ── Wire All Events ─────────────────────────────────────────────────
  function bindEvents() {
    initWindowChrome();

    $$(".rail-item[data-view], .rail-ico[data-view]").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
    if ($("#seg-sessions")) {
      $("#seg-sessions").addEventListener("click", () => {
        $("#seg-sessions").classList.add("active");
        $("#seg-studio").classList.remove("active");
        switchView("workspace");
      });
      $("#seg-studio").addEventListener("click", () => {
        $("#seg-studio").classList.add("active");
        $("#seg-sessions").classList.remove("active");
        switchView("toolkit");
      });
    }
    if ($("#btn-new-session")) {
      $("#btn-new-session").addEventListener("click", () => {
        switchView("workspace", { keepActiveTab: false });
        showProviderPicker();
      });
    }
    if ($("#btn-foot-new")) $("#btn-foot-new").addEventListener("click", () => { switchView("workspace", { keepActiveTab: false }); showProviderPicker(); });
    if ($("#btn-foot-refresh")) $("#btn-foot-refresh").addEventListener("click", () => { refreshStatus(); toast("Refreshed Studio & Bridge"); });
    if ($("#session-search")) $("#session-search").addEventListener("input", renderSidebarSessions);

    // Floating Task Composer & Reasoning Selector
    const fcPick = $("#fc-provider-pick");
    if (fcPick) {
      fcPick.innerHTML = PROVIDERS.filter((p) => p.id !== "swarm")
        .map((p) => `<option value="${p.id}">${esc(p.name)}</option>`)
        .join("");
      const launchFromComposer = () => {
        const task = ($("#fc-task-input").value || "").trim();
        const pid = fcPick.value || "deepseek";
        if (task) {
          navigator.clipboard.writeText(task).catch(() => {});
          toast(`Task copied — launching ${providerById(pid)?.name || pid} (${state.reasoningLevel.toUpperCase()})…`);
          $("#fc-task-input").value = "";
        }
        openProviderInApp(pid);
      };
      $("#fc-send-btn").addEventListener("click", launchFromComposer);
      $("#fc-task-input").addEventListener("keydown", (e) => { if (e.key === "Enter") launchFromComposer(); });
      $("#fc-btn-icons").addEventListener("click", () => switchView("toolkit"));
      $("#fc-btn-blender").addEventListener("click", () => {
        switchView("toolkit");
        const blBtn = $('[data-tab="blender"]');
        if (blBtn) blBtn.click();
      });
      $("#fc-btn-api-chat").addEventListener("click", () => switchView("chat"));
    }

    // Animated Reasoning Slider Popover (Click + Drag)
    const rpPop = $("#reason-popover");
    const rpTrack = $("#rp-track");
    if ($("#btn-reason-pill") && rpPop && rpTrack) {
      $("#btn-reason-pill").addEventListener("click", (e) => {
        e.stopPropagation();
        rpPop.classList.toggle("hidden");
        syncReasoningUi(state.reasoningLevel);
      });
      document.addEventListener("click", (e) => {
        if (!rpPop.classList.contains("hidden") && !e.target.closest(".reason-anchor")) {
          rpPop.classList.add("hidden");
        }
      });
      if ($("#rp-model-btn")) {
        $("#rp-model-btn").addEventListener("click", () => {
          rpPop.classList.add("hidden");
          if ($("#fc-provider-pick")) $("#fc-provider-pick").focus();
        });
      }
      if ($("#fc-provider-pick")) {
        $("#fc-provider-pick").addEventListener("change", () => syncReasoningUi(state.reasoningLevel));
      }
      let dragging = false;
      const pickFromClientX = (clientX, persist) => {
        const rect = rpTrack.getBoundingClientRect();
        const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
        const idx = Math.round(ratio * (REASON_LEVELS.length - 1));
        const lvl = REASON_LEVELS[idx] || "medium";
        if (lvl !== state.reasoningLevel || persist) {
          setReasoningLevel(lvl, persist);
        }
      };
      rpTrack.addEventListener("pointerdown", (e) => {
        dragging = true;
        rpTrack.setPointerCapture(e.pointerId);
        pickFromClientX(e.clientX, false);
      });
      rpTrack.addEventListener("pointermove", (e) => {
        if (dragging) pickFromClientX(e.clientX, false);
      });
      rpTrack.addEventListener("pointerup", (e) => {
        if (!dragging) return;
        dragging = false;
        pickFromClientX(e.clientX, true);
      });
    }

    // Google Account Auth Modal
    if ($("#btn-account-open")) {
      $("#btn-account-open").addEventListener("click", async () => {
        await loadAuthStatus();
        openModal($("#auth-modal"));
      });
    }
    if ($("#btn-close-auth-modal")) $("#btn-close-auth-modal").addEventListener("click", () => closeModal($("#auth-modal")));
    if ($("#auth-modal")) $("#auth-modal").addEventListener("click", (e) => { if (e.target === $("#auth-modal")) closeModal($("#auth-modal")); });
    window.__zsAuthUpdated = (profile) => {
      renderAuthProfile(profile);
      if ($("#auth-modal") && !$("#auth-modal").classList.contains("hidden")) {
        closeModal($("#auth-modal"));
      }
      toast(`Signed in with Google as ${profile.name || "Google User"}!`);
    };

    if ($("#btn-auth-google")) {
      $("#btn-auth-google").addEventListener("click", async () => {
        toast("Opening Google Sign-In…");
        const r = await api("/api/auth/google", {});
        if (r && r.ok && r.profile) {
          renderAuthProfile(r.profile);
          await closeModal($("#auth-modal"));
          toast(`Signed in as ${r.profile.name}`);
        } else if (r && r.ok && r.opened) {
          toast("Finish signing in with Google — ZeroScript will save automatically!");
        } else {
          toast((r && r.error) || "Google Sign-In failed");
        }
      });
    }
    if ($("#btn-auth-local")) {
      $("#btn-auth-local").addEventListener("click", async () => {
        const name = ($("#auth-local-name").value || "").trim() || "Builder";
        const email = ($("#auth-local-email").value || "").trim();
        const r = await api("/api/auth/local", { name, email });
        if (r && r.ok && r.profile) {
          renderAuthProfile(r.profile);
          toast(`Signed in as ${r.profile.name}`);
        }
      });
    }
    if ($("#btn-auth-logout")) {
      $("#btn-auth-logout").addEventListener("click", async () => {
        const r = await api("/api/auth/logout", {});
        if (r && r.profile) renderAuthProfile(r.profile);
        toast("Signed out");
      });
    }

    if ($("#chat-reasoning-pick")) $("#chat-reasoning-pick").addEventListener("change", (e) => setReasoningLevel(e.target.value, true));
    $$("[data-reason-val]").forEach((b) => b.addEventListener("click", () => setReasoningLevel(b.dataset.reasonVal, true)));

    // Unlimited Agents Swarm controls
    const swEng = $("#swarm-engine-pick");
    if (swEng) {
      swEng.innerHTML = PROVIDERS.filter((p) => p.id !== "swarm")
        .map((p) => `<option value="${p.id}">${esc(p.name)} (${esc(p.tag)})</option>`)
        .join("");
    }
    if ($("#btn-swarm-spawn")) {
      $("#btn-swarm-spawn").addEventListener("click", () => {
        const name = $("#swarm-agent-name").value.trim() || $("#swarm-role-preset").value;
        const eng = $("#swarm-engine-pick").value || "deepseek";
        const reason = $("#swarm-reasoning-pick").value || "high";
        const brief = $("#swarm-agent-brief").value.trim();
        spawnSwarmAgent(name, eng, reason, brief);
      });
    }
    if ($("#btn-swarm-spawn-team")) {
      $("#btn-swarm-spawn-team").addEventListener("click", async () => {
        const eng = $("#swarm-engine-pick").value || "deepseek";
        await spawnSwarmAgent("Architect Agent", eng, "max", "Plan the Roblox game architecture and write key decisions to project memory.");
        await spawnSwarmAgent("Luau Scripter", eng, "high", "Implement clean server-authoritative Luau scripts in ServerScriptService & ReplicatedStorage.");
        await spawnSwarmAgent("UI & Icons Designer", eng, "high", "Design polished StarterGui screens using ZeroScript's 983 UI icons.");
      });
    }
    if ($("#btn-swarm-close-all")) {
      $("#btn-swarm-close-all").addEventListener("click", async () => {
        const tids = Object.keys(state.tabMeta).filter((k) => k.startsWith("swarm-"));
        for (const t of tids) await closeProviderTab(t);
        toast("Closed all swarm agents");
      });
    }

    $("#btn-toggle-rail").addEventListener("click", () => {
      $("#sidebar").classList.toggle("collapsed");
      setTimeout(syncWorkspaceBounds, 180);
    });
    const shutdownApp = async () => {
      toast("Shutting down ZeroScript…");
      if (IS_TAURI) {
        await tauriInvoke("window_control", { action: "quit" }).catch(() => {});
      } else {
        await api("/api/quit", {}).catch(() => {});
        setTimeout(() => { try { window.close(); } catch {} }, 250);
      }
    };
    $("#btn-quit-app").addEventListener("click", shutdownApp);
    if ($("#btn-tb-shutdown")) $("#btn-tb-shutdown").addEventListener("click", shutdownApp);

    $("#header-pill").addEventListener("click", () => { refreshStatus(); toast("Refreshed Studio status"); });
    $("#btn-refresh-overview").addEventListener("click", () => { refreshStatus(); toast("Refreshed"); });
    $("#btn-restart-mcp").addEventListener("click", async () => { await api("/api/restart_mcp", {}); toast("Restarted MCP proxy"); refreshStatus(); });
    $("#btn-go-workspace").addEventListener("click", () => switchView("workspace"));
    $("#btn-see-all-ai").addEventListener("click", () => { switchView("workspace", { keepActiveTab: false }); showProviderPicker(); });
    $("#btn-view-all-activity").addEventListener("click", () => switchView("activity"));
    $("#btn-open-ext-folder").addEventListener("click", () => api("/api/open_folder", { folder: "extension" }));

    $$("[data-ext-url]").forEach((b) => b.addEventListener("click", () => api("/api/open_url", { url: b.dataset.extUrl })));

    // Workspace quick buttons & filters
    if ($("#btn-quick-deepseek")) $("#btn-quick-deepseek").addEventListener("click", () => openProviderInApp("deepseek"));
    if ($("#btn-quick-claude")) $("#btn-quick-claude").addEventListener("click", () => openProviderInApp("claude"));
    if ($("#btn-quick-chatgpt")) $("#btn-quick-chatgpt").addEventListener("click", () => openProviderInApp("chatgpt"));
    $("#prov-search").addEventListener("input", (e) => { state.provQuery = e.target.value; renderProviderGrid(); });
    $$("[data-cat]", $("#prov-filters")).forEach((b) =>
      b.addEventListener("click", () => {
        $$("[data-cat]", $("#prov-filters")).forEach((x) => x.classList.remove("active"));
        b.classList.add("active");
        state.provFilter = b.dataset.cat;
        renderProviderGrid();
      })
    );

    // Embedded AI browser toolbar
    $("#ws-btn-reload").addEventListener("click", () => state.activeTab && tauriInvoke("workspace_reload", { id: state.activeTab }).catch(() => {}));
    $("#ws-btn-newchat").addEventListener("click", () => {
      if (!state.activeTab) return;
      const meta = state.tabMeta[state.activeTab] || { providerId: state.activeTab };
      const p = providerById(meta.providerId);
      if (p && p.url) tauriInvoke("workspace_navigate", { id: state.activeTab, url: p.url }).catch(() => {});
    });
    $("#ws-btn-reinject").addEventListener("click", async () => {
      if (!state.activeTab) return;
      const meta = state.tabMeta[state.activeTab] || { providerId: state.activeTab };
      await tauriInvoke("workspace_reinject", { id: state.activeTab, provider: meta.providerId }).catch(() => {});
      toast("Re-injected ZeroScript bar");
    });
    $("#ws-btn-external").addEventListener("click", () => {
      if (!state.activeTab) return;
      const meta = state.tabMeta[state.activeTab] || { providerId: state.activeTab };
      const p = providerById(meta.providerId);
      if (p && p.url) api("/api/open_url", { url: p.url });
    });
    $("#ws-btn-picker").addEventListener("click", () => showProviderPicker());
    $("#ws-btn-close").addEventListener("click", () => state.activeTab && closeProviderTab(state.activeTab));

    // ResizeObserver for embedded AI viewport
    const ro = new ResizeObserver(() => syncWorkspaceBounds());
    ro.observe($("#ai-viewport"));
    window.addEventListener("resize", () => syncWorkspaceBounds());

    // Skills
    $("#skill-search").addEventListener("input", (e) => { state.skillQuery = e.target.value; renderSkillsGrid(); });
    $("#btn-open-skills-dir").addEventListener("click", () => api("/api/open_folder", { folder: "skills" }));
    $("#btn-new-skill").addEventListener("click", () => openSkillModal(null));
    $("#btn-close-skill-modal").addEventListener("click", () => closeModal($("#skill-modal")));
    $("#btn-save-skill").addEventListener("click", async () => {
      const name = $("#sk-name").value.trim();
      if (!name) return toast("Skill name required");
      await api("/api/skills/save", {
        id: state.editingSkillId || name.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
        name,
        category: $("#sk-cat").value.trim() || "Custom",
        content: $("#sk-content").value,
      });
      await closeModal($("#skill-modal"));
      toast("Skill saved");
      loadSkills();
    });
    $("#btn-delete-skill").addEventListener("click", async () => {
      if (!state.editingSkillId) return;
      await api("/api/skills/delete", { id: state.editingSkillId });
      await closeModal($("#skill-modal"));
      toast("Skill deleted");
      loadSkills();
    });

    // UI Icons Library
    $("#btn-open-icons-dir").addEventListener("click", () => api("/api/open_folder", { folder: "icons" }));
    $("#icon-search").addEventListener("input", (e) => {
      state.iconQuery = e.target.value;
      state.iconLimit = 60;
      renderIconsGrid();
    });
    $$("[data-pack]", $("#icon-pack-filters")).forEach((b) =>
      b.addEventListener("click", () => {
        $$("[data-pack]", $("#icon-pack-filters")).forEach((x) => x.classList.remove("active"));
        b.classList.add("active");
        state.iconPack = b.dataset.pack;
        state.iconLimit = 60;
        renderIconsGrid();
      })
    );
    $("#btn-icons-more").addEventListener("click", () => {
      state.iconLimit += 80;
      renderIconsGrid();
    });
    $("#btn-icon-copy-prompt").addEventListener("click", () => {
      const ic = state.selectedIcon;
      if (!ic) return toast("Select an icon first");
      const style = $("#icon-style-preset").value;
      const tint = $("#icon-tint-color").value;
      const prompt = `Build a polished Roblox Studio UI element in the "${style}" style using the ZeroScript UI icon "${ic.name}" (local file: ui_icons/${ic.file}, style: ${ic.style}, accent tint: ${tint}). Register it cleanly in ReplicatedStorage/Shared/IconRegistry.luau with an rbxassetid:// placeholder and comment referencing ui_icons/${ic.file}, and style the button/frame with UICorner, UIStroke, UIGradient, and responsive hover animations.`;
      navigator.clipboard.writeText(prompt);
      toast(`Copied AI prompt for "${ic.name}" (${style})!`);
    });
    $("#btn-icon-copy-luau").addEventListener("click", () => {
      const ic = state.selectedIcon;
      if (!ic) return toast("Select an icon first");
      const style = $("#icon-style-preset").value;
      const color = hexToRgb3($("#icon-tint-color").value);
      const tintExpr = ic.tintable ? color : "Color3.fromRGB(255, 255, 255)";
      const code = `-- ZeroScript UI Icon (${style}): ui_icons/${ic.file}
-- Bulk-import ui_icons/${ic.file} via Roblox Studio Asset Manager and paste the rbxassetid below
local btn = Instance.new("ImageButton")
btn.Name = "${ic.name.replace(/[^a-zA-Z0-9_]/g, "")}Button"
btn.Size = UDim2.fromOffset(64, 64)
btn.BackgroundColor3 = ${color}
btn.AutoButtonColor = true

local corner = Instance.new("UICorner")
corner.CornerRadius = UDim.new(0, 12)
corner.Parent = btn

local stroke = Instance.new("UIStroke")
stroke.Thickness = 2.5
stroke.Color = Color3.fromRGB(15, 23, 42)
stroke.Parent = btn

local icon = Instance.new("ImageLabel")
icon.Name = "Icon"
icon.AnchorPoint = Vector2.new(0.5, 0.5)
icon.Position = UDim2.fromScale(0.5, 0.5)
icon.Size = UDim2.fromScale(0.72, 0.72)
icon.BackgroundTransparency = 1
icon.ScaleType = Enum.ScaleType.Fit
icon.ImageColor3 = ${tintExpr}
icon.Image = "rbxassetid://0" -- TODO: import ui_icons/${ic.file}
icon.Parent = btn`;
      navigator.clipboard.writeText(code);
      toast(`Copied styled Luau for "${ic.name}"!`);
    });

    // Built-in Blender 3D MCP
    $("#blender-preset").addEventListener("change", renderBlenderCode);
    if ($("#blender-format")) $("#blender-format").addEventListener("change", renderBlenderCode);
    $("#btn-blender-connect").addEventListener("click", connectBlenderMcp);
    if ($("#btn-conn-add-blender")) $("#btn-conn-add-blender").addEventListener("click", connectBlenderMcp);
    if ($("#btn-conn-add-antigravity")) {
      $("#btn-conn-add-antigravity").addEventListener("click", async () => {
        try {
          const res = await api("/api/antigravity/install-mcp", {});
          state.antigravityStatus = res;
          toast(res && res.ok ? "Connected ZeroScript MCP to Google Antigravity!" : ((res && res.error) || "Could not configure Antigravity MCP"));
          loadAntigravityStatus();
        } catch (e) {
          toast("Antigravity setup failed");
        }
      });
    }
    if ($("#btn-xmas-toggle")) {
      $("#btn-xmas-toggle").addEventListener("click", () => {
        const cur = document.documentElement.dataset.theme;
        const next = cur === "christmas" ? (state.prevNonXmasTheme || "obsidian") : "christmas";
        applyTheme(next);
        localStorage.setItem("zs_theme", next);
        toast(next === "christmas" ? "🎄 Christmas theme enabled!" : "Christmas theme turned off");
      });
    }
    if ($("#btn-quick-model-switch")) {
      $("#btn-quick-model-switch").addEventListener("click", (e) => {
        e.stopPropagation();
        const pop = $("#quick-model-popover");
        if (!pop) return;
        renderQuickModelSwitcher();
        pop.classList.toggle("hidden");
      });
      document.addEventListener("click", (e) => {
        const pop = $("#quick-model-popover");
        if (pop && !pop.classList.contains("hidden") && !e.target.closest(".qms-anchor")) {
          pop.classList.add("hidden");
        }
      });
    }
    if ($("#composer-token-pill")) {
      $("#composer-token-pill").addEventListener("click", () => switchView("tokens"));
    }
    $$("[data-tok-period]").forEach((b) => {
      b.addEventListener("click", () => {
        state.tokenPeriod = b.dataset.tokPeriod;
        $$("[data-tok-period]").forEach((x) => x.classList.toggle("active", x === b));
        renderTokenUsage();
      });
    });
    if ($("#btn-tok-refresh")) $("#btn-tok-refresh").addEventListener("click", loadTokenUsage);
    let vaultDebounce = 0;
    if ($("#vault-search")) {
      $("#vault-search").addEventListener("input", () => {
        state.vaultQuery = $("#vault-search").value.trim();
        clearTimeout(vaultDebounce);
        vaultDebounce = setTimeout(loadVaultAssets, 160);
      });
    }
    $$("[data-vault-cat]").forEach((b) => {
      b.addEventListener("click", () => {
        state.vaultCat = b.dataset.vaultCat || "";
        $$("[data-vault-cat]").forEach((x) => x.classList.toggle("active", x === b));
        if ($("#vault-search")) $("#vault-search").value = state.vaultCat;
        state.vaultQuery = state.vaultCat;
        loadVaultAssets();
      });
    });
    if ($("#btn-vault-open-dir")) {
      $("#btn-vault-open-dir").addEventListener("click", () => api("/api/open_folder", { folder: "vault" }));
    }
    if ($("#btn-vault-reindex")) {
      $("#btn-vault-reindex").addEventListener("click", async () => {
        const btn = $("#btn-vault-reindex");
        if (btn) { btn.disabled = true; btn.textContent = "Indexing…"; }
        try {
          const res = await api("/api/vault/reindex", {});
          if (res && res.ok) {
            toast(`Indexed ${res.totalAssets || 0} real assets from .rbxl files!`);
            await loadVaultStatus();
            await loadVaultAssets();
          } else {
            toast((res && res.error) || "Re-index failed.");
          }
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = "Re-index .rbxl"; }
        }
      });
    }
    if ($("#btn-tok-save")) {
      $("#btn-tok-save").addEventListener("click", async () => {
        const res = await api("/api/tokens/config", {
          tokenSaver: !!($("#tok-saver-toggle") && $("#tok-saver-toggle").checked),
          enforceLimit: !!($("#tok-enforce-toggle") && $("#tok-enforce-toggle").checked),
          dailyLimit: Number($("#tok-daily-limit")?.value || 250000),
          weeklyLimit: Number($("#tok-weekly-limit")?.value || 1500000),
          monthlyLimit: Number($("#tok-monthly-limit")?.value || 5000000),
        });
        if (res && res.ok !== false) {
          state.tokenSummary = res;
          renderTokenUsage();
          toast("Token Saver & limits saved");
        }
      });
    }
    if ($("#tok-saver-toggle")) {
      $("#tok-saver-toggle").addEventListener("change", async () => {
        const res = await api("/api/tokens/config", { tokenSaver: $("#tok-saver-toggle").checked });
        if (res && res.ok !== false) {
          state.tokenSummary = res;
          syncComposerTokenPill(res);
          toast($("#tok-saver-toggle").checked ? "⚡ Token Saver ON" : "Token Saver OFF");
        }
      });
    }
    if ($("#btn-tok-reset")) {
      $("#btn-tok-reset").addEventListener("click", async () => {
        const res = await api("/api/tokens/reset", {});
        if (res && res.ok !== false) {
          state.tokenSummary = res;
          renderTokenUsage();
          toast("Token usage history cleared");
        }
      });
    }
    $("#btn-blender-remove").addEventListener("click", async () => {
      await api("/api/servers/remove", { id: "blender" });
      toast("Disabled Blender 3D MCP");
      refreshStatus();
      loadConnections();
    });
    if ($("#btn-blender-save-path")) $("#btn-blender-save-path").addEventListener("click", saveBlenderPath);
    if ($("#btn-blender-install")) {
      $("#btn-blender-install").addEventListener("click", async () => {
        const btn = $("#btn-blender-install");
        const prog = $("#blender-install-progress");
        if (btn) { btn.disabled = true; btn.textContent = "Starting install…"; }
        if (prog) prog.textContent = "Downloading portable Blender 4.2 LTS into ZeroScript runtime...";
        try {
          await api("/api/blender/install", {});
          const poll = setInterval(async () => {
            try {
              const st = await api("/api/blender/install/status");
              if (prog && st.message) prog.textContent = st.message;
              if (btn && (st.status === "downloading" || st.status === "extracting")) {
                btn.textContent = `Installing (${st.progress || 0}%)…`;
              }
              if (st.status === "ready" || st.status === "error") {
                clearInterval(poll);
                await syncBlenderStatus();
                toast(st.status === "ready" ? "Built-in Blender 4.2 LTS installed!" : (st.message || "Install failed"));
              }
            } catch {
              clearInterval(poll);
            }
          }, 1200);
        } catch (e) {
          if (btn) { btn.disabled = false; btn.textContent = "Install Built-in Blender 4.2"; }
          if (prog) prog.textContent = "Could not start Blender download.";
        }
      });
    }
    if ($("#btn-blender-open-exports")) $("#btn-blender-open-exports").addEventListener("click", () => api("/api/open_folder", { folder: "blender" }));
    if ($("#btn-blender-generate")) $("#btn-blender-generate").addEventListener("click", generateBlenderPreset);
    if ($("#btn-blender-open-live")) $("#btn-blender-open-live").addEventListener("click", () => switchView("blender-live"));
    if ($("#btn-live3d-push")) {
      $("#btn-live3d-push").addEventListener("click", async () => {
        const btn = $("#btn-live3d-push");
        if (btn) { btn.disabled = true; btn.textContent = "Pushing…"; }
        try {
          const res = await api("/api/blender/push_studio", {});
          if (res && res.ok) {
            toast(`Pushed ${res.modelName || "model"} (${res.partCount || 0} parts) to Roblox Studio!`);
          } else {
            toast((res && res.error) || "Open Roblox Studio first to push the model.");
          }
        } catch {
          toast("Could not push model to Studio.");
        } finally {
          if (btn) { btn.disabled = false; btn.textContent = "Push to Studio"; }
        }
      });
    }
    if ($("#btn-live3d-wire")) {
      $("#btn-live3d-wire").addEventListener("click", () => {
        live3d.wireframe = !live3d.wireframe;
        $("#btn-live3d-wire").textContent = live3d.wireframe ? "Solid" : "Wireframe";
      });
    }
    if ($("#btn-live3d-spin")) {
      $("#btn-live3d-spin").addEventListener("click", () => {
        live3d.autoRotate = !live3d.autoRotate;
        $("#btn-live3d-spin").textContent = `Auto-Rotate: ${live3d.autoRotate ? "ON" : "OFF"}`;
      });
    }
    if ($("#btn-live3d-replay")) $("#btn-live3d-replay").addEventListener("click", triggerLive3dReplay);
    if ($("#btn-live3d-reset")) {
      $("#btn-live3d-reset").addEventListener("click", () => { live3d.yaw = 0.72; live3d.pitch = 0.42; live3d.dist = 1.0; });
    }
    if ($("#btn-live3d-exports")) $("#btn-live3d-exports").addEventListener("click", () => api("/api/open_folder", { folder: "blender" }));
    if ($("#btn-live3d-clear")) {
      $("#btn-live3d-clear").addEventListener("click", async () => {
        await api("/api/blender/live/clear", {});
        live3d.parts = [];
        live3d.lastUpdatedAt = 0;
        loadLive3dState();
      });
    }
    $$(".live3d-quick").forEach((b) =>
      b.addEventListener("click", async () => {
        const preset = b.dataset.preset || "crate";
        toast(`Building ${preset} in Built-in Blender…`);
        await api("/api/blender/generate", { preset, format: "obj" });
        loadLive3dState();
      })
    );
    $("#btn-blender-copy-bpy").addEventListener("click", () => {
      navigator.clipboard.writeText($("#blender-code").textContent || "");
      toast("Copied Blender bpy script");
    });
    $("#btn-blender-copy-prompt").addEventListener("click", () => {
      const name = $("#blender-preset").selectedOptions[0].textContent;
      const fmt = ($("#blender-format") && $("#blender-format").value) || "glb";
      const script = $("#blender-code").textContent || "";
      const prompt = `Use the built-in Blender 3D MCP server (blender_create_preset / blender_run_python) to build a clean, watertight Roblox-ready 3D mesh for "${name}", export it as .${fmt} inside exports/blender/, and provide the Roblox Studio MeshPart setup:\n\n\`\`\`python\n${script}\n\`\`\``;
      navigator.clipboard.writeText(prompt);
      toast("Copied AI build prompt — paste into any AI tab!");
    });

    // Toolkit tabs
    $$("[data-tab]", $("#toolkit-tabs")).forEach((b) =>
      b.addEventListener("click", () => {
        $$("[data-tab]", $("#toolkit-tabs")).forEach((x) => x.classList.remove("active"));
        b.classList.add("active");
        $$(".tk-panel").forEach((p) => p.classList.toggle("active", p.id === `tk-${b.dataset.tab}`));
      })
    );
    $("#btn-run-audit").addEventListener("click", async () => {
      const code = $("#audit-code").value;
      if (!code.trim()) return toast("Paste Luau code first");
      const r = await api("/api/toolkit/audit", { code, filename: "Script.luau" });
      $("#audit-output").textContent = JSON.stringify(r, null, 2);
    });
    $("#btn-copy-mod").addEventListener("click", () => {
      navigator.clipboard.writeText($("#mod-code").textContent || "");
      toast("Copied Luau module");
    });
    ["#vfx-preset", "#vfx-color", "#vfx-scale", "#vfx-life"].forEach((s) => $(s).addEventListener("input", renderVfxCode));
    $("#btn-vfx-copy").addEventListener("click", () => {
      navigator.clipboard.writeText($("#vfx-code").textContent || "");
      toast("Copied VFX Luau");
    });
    $("#btn-vfx-run").addEventListener("click", async () => {
      const code = $("#vfx-code").textContent || "";
      const r = IS_TAURI
        ? await tauriInvoke("request", { action: "call_tool", params: { name: "execute_luau", arguments: { code } } })
        : await api("/api/chat/tool", { name: "execute_luau", arguments: { code } });
      toast(r.ok ? "Executed VFX in Roblox Studio!" : r.error || "Studio not connected");
    });
    $("#btn-mem-save").addEventListener("click", async () => {
      const key = $("#mem-key").value.trim();
      const value = $("#mem-val").value.trim();
      if (!key || !value) return toast("Key and value required");
      await api("/api/toolkit/memory/save", { key, value });
      $("#mem-key").value = "";
      $("#mem-val").value = "";
      toast("Saved to project memory");
      loadMemory();
    });

    // AudioLab
    $("#btn-audio-folder").addEventListener("click", () => api("/api/audiolab/open_folder", {}));
    $("#btn-audio-save-key").addEventListener("click", async () => {
      await api("/api/audiolab/config", { action: "save", apiKey: $("#audio-api-key").value.trim() });
      $("#audio-api-key").value = "";
      toast("ElevenLabs key saved");
      loadAudioLab();
    });
    $("#btn-audio-gen").addEventListener("click", async () => {
      const prompt = $("#audio-prompt").value.trim();
      if (!prompt) return toast("Enter an audio prompt");
      toast("Generating audio…");
      const r = await api("/api/audiolab/generate", { prompt, mode: "sfx", durationSeconds: Number($("#audio-duration").value || 2.5) });
      toast(r.ok ? "Audio generated!" : r.error || "Generation failed");
      loadAudioLab();
    });

    // Activity & Connections
    $("#btn-refresh-logs").addEventListener("click", loadActivityAndLogs);
    $("#btn-clear-activity").addEventListener("click", async () => { await api("/api/activity/clear", {}); loadActivityAndLogs(); refreshStatus(); });
    $("#btn-run-doctor").addEventListener("click", () => { loadConnections(); toast("Health check updated"); });
    $("#btn-add-server").addEventListener("click", async () => {
      const id = $("#srv-id").value.trim();
      const command = $("#srv-cmd").value.trim();
      const args = $("#srv-args").value.trim() ? $("#srv-args").value.trim().split(/\s+/) : [];
      if (!id || !command) return toast("Server ID and command required");
      const r = await api("/api/servers/add", { id, command, args });
      toast(r.ok ? `Added ${id}` : r.error || "Failed to add server");
      loadConnections();
    });

    // Direct / Native In-App Chat
    $("#btn-chat-config").addEventListener("click", () => {
      const panel = $("#chat-config-panel");
      if (!panel) return;
      const opening = panel.classList.contains("hidden");
      panel.classList.toggle("hidden");
      if (opening) renderSavedApiProfiles();
    });
    if ($("#btn-settings-add-api")) {
      $("#btn-settings-add-api").addEventListener("click", () => openApiKeyEditor(null));
    }
    if ($("#btn-chat-close-cfg")) $("#btn-chat-close-cfg").addEventListener("click", () => $("#chat-config-panel").classList.add("hidden"));
    if ($("#btn-chat-reset-profile")) $("#btn-chat-reset-profile").addEventListener("click", resetApiKeyForm);
    if ($("#btn-chat-toggle-key") && $("#cfg-chat-key")) {
      $("#btn-chat-toggle-key").addEventListener("click", () => {
        const inp = $("#cfg-chat-key");
        const show = inp.type === "password";
        inp.type = show ? "text" : "password";
        $("#btn-chat-toggle-key").textContent = show ? "Hide" : "Show";
      });
    }
    $$(".api-preset-pill").forEach((btn) =>
      btn.addEventListener("click", () => applyApiPreset(btn.dataset.apiPreset))
    );
    $("#chat-profile-select").addEventListener("change", () => {
      state.chatSelectedProfile = $("#chat-profile-select").value;
      syncChatModels();
      const mdl = ($("#chat-model-select") && $("#chat-model-select").value) || "";
      api("/api/chat/profiles", { action: "select", profileId: state.chatSelectedProfile, model: mdl }).catch(() => {});
      renderSavedApiProfiles();
    });
    $("#btn-chat-clear").addEventListener("click", () => { state.chatMessages = []; state.chatRefImages = []; renderRefStrip(); renderChatFeed(); toast("Started fresh chat"); });
    if ($("#btn-full-autonomy")) {
      $("#btn-full-autonomy").addEventListener("click", () => {
        state.fullAutonomy = !state.fullAutonomy;
        $("#btn-full-autonomy").classList.toggle("active", state.fullAutonomy);
        if ($("#auto-dot")) $("#auto-dot").className = "status-dot " + (state.fullAutonomy ? "on" : "off");
        toast(state.fullAutonomy ? "Full Autonomy ON (auto-runs Roblox Studio tools)" : "Full Autonomy OFF");
      });
    }
    if ($("#btn-blender-mode")) {
      $("#btn-blender-mode").addEventListener("click", () => {
        setBlenderMode(!state.blenderMode);
        toast(state.blenderMode ? "Blender 3D Mode ON — AI will build assets using Built-in Blender 3D" : "Blender 3D Mode OFF");
      });
    }
    if ($("#btn-chat-attach") && $("#chat-file-input")) {
      $("#btn-chat-attach").addEventListener("click", () => $("#chat-file-input").click());
      $("#chat-file-input").addEventListener("change", async (e) => {
        await addRefImageFiles(e.target.files);
        e.target.value = "";
      });
    }
    if ($("#chat-input")) {
      $("#chat-input").addEventListener("paste", async (e) => {
        const items = e.clipboardData && e.clipboardData.items ? Array.from(e.clipboardData.items) : [];
        const imgs = items.filter((it) => it.type && it.type.startsWith("image/")).map((it) => it.getAsFile()).filter(Boolean);
        if (imgs.length) {
          e.preventDefault();
          await addRefImageFiles(imgs);
        }
      });
    }
    const astroComp = $("#astro-composer");
    if (astroComp) {
      astroComp.addEventListener("dragover", (e) => { e.preventDefault(); astroComp.classList.add("drag-over"); });
      astroComp.addEventListener("dragleave", () => astroComp.classList.remove("drag-over"));
      astroComp.addEventListener("drop", async (e) => {
        e.preventDefault();
        astroComp.classList.remove("drag-over");
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
          await addRefImageFiles(e.dataTransfer.files);
        }
      });
    }
    // Inline Think Reasoning Popover in Native Chat
    const crp = $("#chat-reason-popover");
    const crpTrack = $("#crp-track");
    if ($("#btn-chat-think") && crp && crpTrack) {
      $("#btn-chat-think").addEventListener("click", (e) => {
        e.stopPropagation();
        crp.classList.toggle("hidden");
        syncReasoningUi(state.reasoningLevel);
      });
      document.addEventListener("click", (e) => {
        if (!crp.classList.contains("hidden") && !e.target.closest(".reason-anchor")) crp.classList.add("hidden");
      });
      let cDrag = false;
      const pickChatReason = (clientX, persist) => {
        const rect = crpTrack.getBoundingClientRect();
        const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
        const idx = Math.round(ratio * (REASON_LEVELS.length - 1));
        setReasoningLevel(REASON_LEVELS[idx] || "medium", persist);
      };
      crpTrack.addEventListener("pointerdown", (e) => { cDrag = true; crpTrack.setPointerCapture(e.pointerId); pickChatReason(e.clientX, false); });
      crpTrack.addEventListener("pointermove", (e) => { if (cDrag) pickChatReason(e.clientX, false); });
      crpTrack.addEventListener("pointerup", (e) => { if (!cDrag) return; cDrag = false; pickChatReason(e.clientX, true); });
    }
    $("#btn-chat-send").addEventListener("click", sendNativeChatTurn);
    $("#chat-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendNativeChatTurn();
      }
    });
    // Auto-fill endpoint defaults when switching protocol in custom profile panel
    if ($("#cfg-chat-kind")) {
      $("#cfg-chat-kind").addEventListener("change", () => {
        const k = $("#cfg-chat-kind").value;
        const urlEl = $("#cfg-chat-url");
        const nameEl = $("#cfg-chat-name");
        const mdlEl = $("#cfg-chat-models");
        if (k === "gemini") {
          if (urlEl) urlEl.value = "https://generativelanguage.googleapis.com/v1beta";
          if (nameEl && !nameEl.value.trim()) nameEl.value = "Google Gemini";
          if (mdlEl && !mdlEl.value.trim()) mdlEl.value = "gemini-2.5-flash, gemini-2.5-pro";
        } else if (k === "anthropic") {
          if (urlEl && (!urlEl.value.trim() || urlEl.value.includes("googleapis.com"))) {
            urlEl.value = "https://api.anthropic.com/v1";
          }
        }
      });
    }
    // Save/Fetch custom chat profile
    $("#btn-chat-save-profile").addEventListener("click", async () => {
      const editId = ($("#cfg-chat-edit-id") && $("#cfg-chat-edit-id").value.trim()) || "";
      const name = $("#cfg-chat-name").value.trim();
      const kind = ($("#cfg-chat-kind") && $("#cfg-chat-kind").value) || "openai";
      const baseUrl = $("#cfg-chat-url").value.trim();
      const apiKey = $("#cfg-chat-key").value.trim();
      const models = $("#cfg-chat-models").value.split(",").map((s) => s.trim()).filter(Boolean);
      const profile = { name, kind, baseUrl, apiKey, models };
      if (editId) profile.id = editId;
      const r = await api("/api/chat/profiles", { action: "save", select: true, profile });
      toast(r && r.ok ? `Saved & switched to ${name}` : ((r && r.error) || "Save failed"));
      if (r && r.ok) {
        state.chatSelectedProfile = r.activeProfileId || state.chatSelectedProfile;
        resetApiKeyForm();
        $("#chat-config-panel").classList.add("hidden");
        await loadChatProfiles();
        loadAntigravityStatus();
      }
    });
    $("#btn-chat-fetch-models").addEventListener("click", async () => {
      const editId = ($("#cfg-chat-edit-id") && $("#cfg-chat-edit-id").value.trim()) || "";
      const kind = ($("#cfg-chat-kind") && $("#cfg-chat-kind").value) || "openai";
      const r = await api("/api/chat/models", {
        profileId: editId || undefined,
        kind,
        baseUrl: $("#cfg-chat-url").value.trim(),
        apiKey: $("#cfg-chat-key").value.trim(),
      });
      if (r && r.ok && Array.isArray(r.models)) {
        $("#cfg-chat-models").value = r.models.slice(0, 12).join(", ");
        toast(`Connected! Fetched ${r.models.length} models`);
      } else {
        toast((r && r.error) || "Could not fetch models");
      }
    });

    // Settings
    $$("[data-theme-val]").forEach((b) =>
      b.addEventListener("click", () => {
        applyTheme(b.dataset.themeVal, null);
        localStorage.setItem("zs_theme", b.dataset.themeVal);
      })
    );
    $$("[data-accent-val]").forEach((b) =>
      b.addEventListener("click", () => {
        applyTheme(null, b.dataset.accentVal);
        localStorage.setItem("zs_accent", b.dataset.accentVal);
      })
    );
    $("#btn-save-settings").addEventListener("click", async () => {
      await api("/api/settings", {
        uiTheme: document.documentElement.dataset.theme,
        accent: document.documentElement.dataset.accent,
        minimizeToTray: $("#set-tray").checked,
        discordRpc: $("#set-discord").checked,
        autoUpdate: $("#set-autoupdate") ? $("#set-autoupdate").checked : true,
        reasoningLevel: state.reasoningLevel,
        globalPrompt: $("#set-global-prompt").value,
      });
      toast("Settings saved");
    });
    $("#btn-check-updates").addEventListener("click", () => checkForUpdates({ manual: true }));
    if ($("#btn-open-tutorial")) $("#btn-open-tutorial").addEventListener("click", () => openTutorial(0));
    if ($("#btn-overview-tutorial")) $("#btn-overview-tutorial").addEventListener("click", () => openTutorial(0));
    if ($("#btn-replay-tutorial")) $("#btn-replay-tutorial").addEventListener("click", () => openTutorial(0));
    if ($("#btn-tut-skip")) $("#btn-tut-skip").addEventListener("click", () => closeTutorial(false));
    if ($("#btn-tut-back")) $("#btn-tut-back").addEventListener("click", () => { tutorialStep--; renderTutorialStep(); });
    if ($("#btn-tut-next")) {
      $("#btn-tut-next").addEventListener("click", () => {
        if (tutorialStep >= TUTORIAL_TOTAL - 1) {
          closeTutorial(true);
        } else {
          tutorialStep++;
          renderTutorialStep();
        }
      });
    }
    if ($("#btn-tut-refresh")) $("#btn-tut-refresh").addEventListener("click", async () => { await refreshStatus(); syncTutorialLiveStatus(); toast("Checked Roblox Studio connection"); });
    if ($("#btn-tut-go-chat")) $("#btn-tut-go-chat").addEventListener("click", async () => { await closeTutorial(true); switchView("chat"); $("#chat-input")?.focus(); });
    if ($("#btn-tut-go-providers")) $("#btn-tut-go-providers").addEventListener("click", async () => { await closeTutorial(true); switchView("workspace", { keepActiveTab: false }); showProviderPicker(); });
    if ($("#tutorial-modal")) $("#tutorial-modal").addEventListener("click", (e) => { if (e.target === $("#tutorial-modal")) closeTutorial(false); });
    $("#btn-tb-update").addEventListener("click", applyUpdate);
    $("#btn-open-root-dir").addEventListener("click", () => api("/api/open_folder", { folder: "root" }));
    $("#btn-open-ext-dir").addEventListener("click", () => api("/api/open_folder", { folder: "extension" }));

    // Command Palette
    $("#btn-open-palette").addEventListener("click", async () => {
      await openModal($("#palette-modal"));
      $("#palette-input").value = "";
      renderPalette("");
      $("#palette-input").focus();
    });
    $("#palette-input").addEventListener("input", (e) => renderPalette(e.target.value));
    $("#palette-modal").addEventListener("click", (e) => { if (e.target === $("#palette-modal")) closeModal($("#palette-modal")); });
    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if ($("#palette-modal").classList.contains("hidden")) {
          $("#btn-open-palette").click();
        } else {
          closeModal($("#palette-modal"));
        }
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "n") {
        e.preventDefault();
        switchView("workspace", { keepActiveTab: false });
        showProviderPicker();
      } else if (e.key === "ArrowRight" && $("#tutorial-modal") && !$("#tutorial-modal").classList.contains("hidden")) {
        e.preventDefault();
        if (tutorialStep < TUTORIAL_TOTAL - 1) { tutorialStep++; renderTutorialStep(); }
      } else if (e.key === "ArrowLeft" && $("#tutorial-modal") && !$("#tutorial-modal").classList.contains("hidden")) {
        e.preventDefault();
        if (tutorialStep > 0) { tutorialStep--; renderTutorialStep(); }
      } else if (e.key === "Escape") {
        if ($("#tutorial-modal") && !$("#tutorial-modal").classList.contains("hidden")) closeTutorial(false);
        if (!$("#palette-modal").classList.contains("hidden")) closeModal($("#palette-modal"));
        if (!$("#skill-modal").classList.contains("hidden")) closeModal($("#skill-modal"));
      }
    });
  }

  // ── Boot ────────────────────────────────────────────────────────────
  applyTheme(localStorage.getItem("zs_theme") || "obsidian", localStorage.getItem("zs_accent") || "indigo");
  bindEvents();
  renderTitlebarTabs();
  renderProviderGrid();
  renderOverviewQuickAI();
  loadSettings().then(() => {
    setTimeout(() => {
      const seenLocal = localStorage.getItem("zs_tutorial_seen_v1") === "1";
      const seenCfg = state.settings && state.settings.tutorialSeen === true;
      if (!seenLocal && !seenCfg) {
        openTutorial(0);
      }
    }, 450);
  });
  loadAuthStatus();
  loadChatProfiles();
  loadTokenUsage();
  loadVaultStatus();
  loadAntigravityStatus();
  refreshStatus();
  setInterval(refreshStatus, 5000);
  setTimeout(() => checkForUpdates({ manual: false }), 5000);
})();
