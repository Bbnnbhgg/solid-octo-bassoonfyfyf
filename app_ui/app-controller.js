(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => [...document.querySelectorAll(sel)];

  let state = {
    status: null,
    skills: [],
    logs: [],
    activity: { items: [], stats: { total: 0, ok: 0, errors: 0, avgMs: 0 } },
    expandedActs: new Set(),
    diagnostics: null,
    skillFilter: "All",
    provFilter: "All",
    actFilter: "all",
    tkLoaded: false,
    auditMode: "code",
    lastAudit: null,
    lastDebug: null,
    soundEnabled: true,
    modules: [],
    modFilter: "All",
    activeModule: null,
    styles: {},
    genres: [],
    selectedGenre: "classic",
    antiSlop: "",
    recovery: [],
    memory: [],
    lastRoute: null,
    editingId: null,
    motion: true,
    accent: "indigo",
    liquidGlass: true,
    backdrop: "sunset",
    glass: "liquid",
    chat: {
      profiles: [],
      activeProfileId: "",
      activeModel: "",
      studioEnabled: true,
      threads: [],
      activeThreadId: "",
      busy: false,
      abortRequested: false,
      fetchedModels: [],
      draftModels: [],
    },
    audiolab: {
      mode: "sfx",
      hasKey: false,
      maskedKey: "",
      voices: [],
      subscription: null,
      history: [],
      libFilter: "all",
      busy: false,
      loaded: false,
      currentItem: null,
      currentUrl: "",
    },
  };
  const _sig = { pinned: "", providers: "", presets: "", starter: "", custom: "", servers: "", tools: "", activity: "" };

  // Ambient motion & card springs run natively on GPU CSS/WAAPI for zero main-thread lag.
  function startAmbientCanvas() {}
  function startPointerSheen() {}

  // ── Non-Annoying Crystal Glass Acoustic Sound Engine ─────────────────
  let _audioCtx = null;
  function playUiSound(kind = "tap") {
    if (!state.soundEnabled) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!_audioCtx) _audioCtx = new AC();
      if (_audioCtx.state === "suspended") _audioCtx.resume().catch(() => {});
      const now = _audioCtx.currentTime;
      const playTone = (freq, start, dur, gainPeak, type = "sine") => {
        const osc = _audioCtx.createOscillator();
        const g = _audioCtx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, start);
        if (kind === "tap") osc.frequency.exponentialRampToValueAtTime(freq * 1.24, start + dur);
        g.gain.setValueAtTime(0.0001, start);
        g.gain.exponentialRampToValueAtTime(gainPeak, start + 0.003);
        g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
        osc.connect(g);
        g.connect(_audioCtx.destination);
        osc.start(start);
        osc.stop(start + dur + 0.005);
      };
      if (kind === "tab") {
        playTone(480, now, 0.036, 0.018, "triangle");
        playTone(720, now + 0.014, 0.042, 0.012, "sine");
      } else if (kind === "success") {
        playTone(587.33, now, 0.075, 0.02, "sine");
        playTone(880, now + 0.045, 0.11, 0.018, "sine");
      } else {
        playTone(620, now, 0.022, 0.014, "sine");
      }
    } catch {}
  }

  function syncSoundUi(on) {
    state.soundEnabled = on !== false;
    const hdrBtn = $("#btn-sound-toggle");
    if (hdrBtn) {
      hdrBtn.classList.toggle("muted", !state.soundEnabled);
      hdrBtn.title = state.soundEnabled ? "UI Sounds: On (Click to Mute)" : "UI Sounds: Muted (Click to Unmute)";
    }
    if ($("#set-sound")) $("#set-sound").checked = state.soundEnabled;
  }

  // ── Helpers ───────────────────────────────────────────────────────────
  async function api(path, body = null) {
    const opts = body !== null
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : { method: "GET" };
    const r = await fetch(path, opts);
    return await r.json();
  }

  function toast(msg) {
    const el = $("#toast");
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, 3200);
  }

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function copyText(text, okMsg = "Copied to clipboard.") {
    try {
      await navigator.clipboard.writeText(text);
      toast(okMsg);
    } catch {
      toast("Copy failed.");
    }
  }

  function greetingPrefix() {
    const h = new Date().getHours();
    if (h < 12) return "Good morning";
    if (h < 18) return "Good afternoon";
    return "Good evening";
  }

  function formatUptime(sec) {
    const s = Math.max(0, Number(sec || 0));
    if (s < 60) return `${s}s`;
    const m = Math.floor(s / 60);
    if (m < 60) return `${m}m`;
    const h = Math.floor(m / 60);
    return `${h}h ${m % 60}m`;
  }

  function applyTheme(settings) {
    const accent = (settings && settings.accentTheme) || "indigo";
    const liquidGlass = !settings || settings.liquidGlass !== false;
    const backdrop = (settings && settings.liquidBackdrop) || "sunset";
    const glass = (settings && settings.glassStyle) || "liquid";
    state.accent = accent;
    state.liquidGlass = liquidGlass;
    state.backdrop = backdrop;
    state.glass = glass;
    state.motion = !settings || settings.ambientMotion !== false;
    syncSoundUi(!settings || settings.soundEnabled !== false);
    window.ZSWorkspace?.setMotion(state.motion);
    document.documentElement.setAttribute("data-accent", accent);
    document.documentElement.setAttribute("data-liquid", liquidGlass ? "on" : "off");
    document.documentElement.setAttribute("data-backdrop", backdrop);
    document.documentElement.setAttribute("data-glass", glass);
    document.documentElement.setAttribute("data-motion", state.motion ? "on" : "off");
    $$("[data-accent-pick]").forEach((b) =>
      b.classList.toggle("active", b.dataset.accentPick === accent)
    );
    $$("[data-backdrop-pick]").forEach((b) =>
      b.classList.toggle("active", b.dataset.backdropPick === backdrop)
    );
    $$("[data-glass-pick]").forEach((b) =>
      b.classList.toggle("active", b.dataset.glassPick === glass)
    );
  }

  function animateCount(el, nextVal) {
    if (!el) return;
    const target = Number(nextVal) || 0;
    const prev = Number(el.dataset.numVal);
    if (Number.isNaN(prev) || prev === target || !state.motion) {
      el.dataset.numVal = String(target);
      el.textContent = String(target);
      return;
    }
    el.dataset.numVal = String(target);
    const start = performance.now();
    const dur = 320;
    const step = (now) => {
      const p = Math.min(1, (now - start) / dur);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = String(Math.round(prev + (target - prev) * eased));
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // ── Navigation ────────────────────────────────────────────────────────
  const VIEW_META = {
    home: { eyebrow: "— HOME", sub: "Pick an AI, equip anti-slop playbooks, and build cleanly." },
    chat: { eyebrow: "— STUDIO CHAT", sub: "Chat with any custom API or local model — Roblox Studio commands start automatically." },
    audiolab: { eyebrow: "— AUDIOLAB", sub: "Generate game SFX, voice dialogue & music powered by ElevenLabs." },
    activity: { eyebrow: "— ACTIVITY", sub: "Real-time inspector for every MCP tool call — jump straight into Advanced Debugger on errors." },
    environment: { eyebrow: "— SKILLS", sub: "24 sharp, lightweight playbooks with strict Anti-Slop + No-Terrain/No-Material defaults." },
    toolkit: { eyebrow: "— TOOLKIT", sub: "Advanced Luau Debugger (analyze_luau), 60-Gate Auditor, 19 Luau Modules & Project Memory." },
    prompts: { eyebrow: "— PROMPTS", sub: "Global instructions synced across all 16 AIs plus reusable developer templates." },
    connections: { eyebrow: "— CONNECTIONS", sub: "Health Doctor diagnostics, MCP processes, and live Studio command browser." },
    settings: { eyebrow: "— SETTINGS", sub: "Personalize gradient glass themes, sound feedback, motion & tray behavior." },
  };

  function switchView(view) {
    playUiSound("tab");
    window.ZSWorkspace?.setView(view);
    const main = $(".main-area");
    if (main) main.classList.toggle("is-chat-mode", view === "chat");
    $$("#side-nav .nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
    const meta = VIEW_META[view] || VIEW_META.home;
    $("#page-eyebrow").textContent = meta.eyebrow;
    if (view === "home") {
      const name = (state.status && state.status.settings && state.status.settings.userName) || "Builder";
      $("#page-title").textContent = `${greetingPrefix()}, ${name}`;
    } else {
      const titles = { chat: "Studio Chat", audiolab: "AudioLab", environment: "Skills & Playbooks", toolkit: "ZeroScript Toolkit", connections: "Connections & Doctor", prompts: "Prompt Studio", activity: "Live Activity", settings: "Settings" };
      $("#page-title").textContent = titles[view] || (view.charAt(0).toUpperCase() + view.slice(1));
    }
    $("#page-sub").textContent = meta.sub;
    if (view === "chat") { renderChatBar(); renderChatThreads(); renderChatMessages(); setTimeout(() => $("#chat-input")?.focus(), 40); }
    if (view === "audiolab") initAudioLab();
    if (view === "environment") loadSkills();
    if (view === "toolkit") loadToolkitSummary();
    if (view === "activity") loadActivity();
    if (view === "connections" && !state.diagnostics) runDiagnostics();
  }

  function switchSubtab(name) {
    playUiSound("tab");
    $$(".subtab").forEach((b) => b.classList.toggle("active", b.dataset.subtab === name));
    $$(".subpanel").forEach((p) => p.classList.toggle("active", p.id === `sub-${name}`));
    window.ZSWorkspace?.choreograph($(`#sub-${name}`));
  }

  function switchTkTab(name) {
    playUiSound("tab");
    $$(".tk-tab").forEach((b) => b.classList.toggle("active", b.dataset.tktab === name));
    $$(".tk-panel").forEach((p) => p.classList.toggle("active", p.id === `tk-${name}`));
    window.ZSWorkspace?.choreograph($(`#tk-${name}`));
  }

  // ── Render Status & Views ─────────────────────────────────────────────
  function renderStatus(s) {
    state.status = s;
    if (!s || !s.ok) return;

    const br = s.bridge || {};
    const st = s.studio || {};
    const servers = s.servers || [];
    const tools = s.tools || [];
    const settings = s.settings || {};
    const providers = s.providers || [];
    const stats = s.activityStats || {};

    applyTheme(settings);

    $("#brand-ver").textContent = `V${br.version || "1.9.2"}`;
    const name = settings.userName || "Builder";
    $("#profile-name").textContent = name;
    $("#profile-avatar").textContent = name.charAt(0).toUpperCase();
    $("#profile-role").textContent = `${providers.length} AI · LOCAL BRIDGE`;
    if ($("#view-home").classList.contains("active")) {
      $("#page-title").textContent = `${greetingPrefix()}, ${name}`;
    }

    const toolCount = tools.length || 0;
    const chatSt = $("#chat-studio-label");
    if (chatSt) {
      chatSt.textContent = !state.chat.studioEnabled
        ? "Commands Paused"
        : toolCount > 0
          ? `Studio Auto-Active · ${toolCount} tools`
          : "Commands Auto-Active";
    }
    if (typeof renderChatBar === "function") renderChatBar();

    // Settings & Global Prompt bindings (avoid overwriting while actively focused)
    if (document.activeElement !== $("#set-username")) $("#set-username").value = name;
    if (document.activeElement !== $("#global-prompt-input")) {
      $("#global-prompt-input").value = settings.globalPrompt || "";
    }
    $("#set-liquid-glass").checked = settings.liquidGlass !== false;
    $("#set-motion").checked = settings.ambientMotion !== false;
    $("#set-tray").checked = settings.minimizeToTray !== false;
    $("#set-autoopen").checked = settings.autoOpenWindow !== false;
    if ($("#set-discord-rpc")) $("#set-discord-rpc").checked = settings.discordRpc !== false;
    if ($("#set-discord-id") && document.activeElement !== $("#set-discord-id")) {
      $("#set-discord-id").value = settings.discordClientId || "1577993300651147264";
    }
    if ($("#set-discord-logo") && document.activeElement !== $("#set-discord-logo")) {
      $("#set-discord-logo").value = settings.discordLogo || "https://raw.githubusercontent.com/alihsgsy272828xh/AstroX/main/brand.png";
    }
    const dBadge = $("#discord-rpc-status");
    if (dBadge) {
      const dc = s.discord || {};
      dBadge.textContent = dc.enabled === false
        ? "Disabled"
        : dc.connected
          ? "Connected"
          : dc.configured
            ? "Waiting for Discord"
            : "Enter App ID";
    }

    if (s.paths) {
      $("#path-ext").textContent = s.paths.extension;
      $("#path-skills").textContent = s.paths.skills;
      if ($("#path-modules") && s.paths.modules) $("#path-modules").textContent = s.paths.modules;
      $("#path-logs").textContent = s.paths.logs;
    }

    // Header pill + pipeline diagram
    const pill = $("#header-pill");
    const pillTxt = $("#header-pill-txt");
    const diagBox = $("#diagram-status");
    const diagTxt = $("#diagram-status-txt");
    pill.classList.remove("warn", "off");
    diagBox.classList.remove("warn", "off");

    if (!br.online) {
      pill.classList.add("off");
      pillTxt.textContent = "BRIDGE OFFLINE";
      diagBox.classList.add("off");
      diagTxt.textContent = "Bridge offline · attempting startup";
    } else if (st.place === true) {
      pillTxt.textContent = "STUDIO READY";
      diagTxt.textContent = `Studio attached · ${tools.length} commands ready`;
    } else if (st.app === true) {
      pill.classList.add("warn");
      pillTxt.textContent = "NO PLACE OPEN";
      diagBox.classList.add("warn");
      diagTxt.textContent = "Studio open · open a place to attach";
    } else {
      pill.classList.add("warn");
      pillTxt.textContent = "BRIDGE ONLINE";
      diagTxt.textContent = `Bridge online · ${br.clients || 0} tab(s) connected`;
    }

    $("#diag-tabs").textContent = `${br.clients || 0} active tab(s)`;
    $("#diag-tools-sub").textContent = `${tools.length} commands`;
    $("#hero-uptime").textContent = `UPTIME ${formatUptime(br.uptime)}`;
    const enabledSkills = (s.skills || []).filter((sk) => sk.enabled).length;
    $("#hero-skills-pill").textContent = `${enabledSkills} SKILLS READY`;
    $("#prov-count-pill").textContent = String(providers.length);
    $("#nav-activity-badge").textContent = String(stats.total || 0);

    // Overview KPIs
    animateCount($("#kpi-commands"), tools.length);
    if (st.place === true) {
      $("#kpi-studio").textContent = "Connected";
      $("#kpi-studio-sub").textContent = "Place active and ready.";
    } else if (st.app === true) {
      $("#kpi-studio").textContent = "No place";
      $("#kpi-studio-sub").textContent = "Open a place in Roblox Studio.";
    } else if (st.proc === true) {
      $("#kpi-studio").textContent = "MCP waiting";
      $("#kpi-studio-sub").textContent = "Open Assistant Settings > MCP Servers.";
    } else {
      $("#kpi-studio").textContent = "Waiting";
      $("#kpi-studio-sub").textContent = "Open Roblox Studio & a place.";
    }

    animateCount($("#kpi-activity"), stats.total || 0);
    $("#kpi-activity-sub").textContent = stats.total ? `${stats.avgMs || 0}ms avg · ${stats.errors || 0} errors` : "No tool calls yet";

    animateCount($("#kpi-skills-kpi"), enabledSkills);
    $("#kpi-skills-sub").textContent = `${(s.skills || []).length} total playbooks installed`;
    $("#quick-skills-sub").textContent = `${enabledSkills} active playbooks & ${(s.presets || []).length} preset packs`;
    if (s.toolkit) {
      const tk = s.toolkit;
      if ($("#nav-toolkit-badge")) $("#nav-toolkit-badge").textContent = String(tk.gates || 60);
      if ($("#tk-mod-count")) $("#tk-mod-count").textContent = String(tk.modules || 19);
      if ($("#tk-mem-count")) $("#tk-mem-count").textContent = String(tk.memoryCount || 0);
      if ($("#quick-toolkit-sub")) {
        $("#quick-toolkit-sub").textContent = `${tk.gates || 60}-gate scanner, ${tk.modules || 19} modules & ${tk.memoryCount || 0} memory`;
      }
    }

    renderPinnedProviders(providers, settings.favoriteProviders || []);
    renderProviders(providers, settings.favoriteProviders || []);
    renderPresets(s.presets || []);
    renderPrompts(s.starterPrompts || [], settings.customPrompts || []);
    renderConnections(servers, tools);
  }

  function providerLogoUri(p) {
    const map = globalThis.ZS_LOGOS || {};
    return map[p.id] || "";
  }

  function renderPinnedProviders(providers, favIds) {
    const row = $("#pinned-providers-row");
    if (!row) return;
    const favSet = new Set(favIds);
    let picks = providers.filter((p) => favSet.has(p.id));
    if (!picks.length) picks = providers.slice(0, 4);
    const sig = picks.map((p) => p.id).join(",");
    if (sig === _sig.pinned) return;
    _sig.pinned = sig;
    row.innerHTML = picks.map((p) => {
      const logo = providerLogoUri(p);
      const badge = logo
        ? `<img class="pinned-logo" src="${esc(logo)}" alt="" />`
        : `<span class="pinned-dot" style="background:${esc(p.color || "#818cf8")}"></span>`;
      return `
      <button class="pinned-chip" data-url="${esc(p.url)}">
        ${badge}
        ${esc(p.name)}
      </button>`;
    }).join("");
  }

  function renderProviders(providers, favIds) {
    const grid = $("#providers-grid");
    if (!grid) return;
    const allBtn = document.querySelector('#prov-filters [data-pcat="All"]');
    if (allBtn) allBtn.textContent = `All (${providers.length})`;
    const favSet = new Set(favIds || []);
    const q = ($("#prov-search")?.value || "").trim().toLowerCase();
    const filtered = providers.filter((p) => {
      if (state.provFilter !== "All" && (p.category || "").toLowerCase() !== state.provFilter.toLowerCase()) return false;
      if (q && !`${p.name} ${p.desc} ${p.tag} ${p.category}`.toLowerCase().includes(q)) return false;
      return true;
    });
    const sig = `${state.provFilter}|${q}|${filtered.map((p) => `${p.id}:${favSet.has(p.id) ? 1 : 0}`).join(",")}`;
    if (sig === _sig.providers) return;
    _sig.providers = sig;

    grid.innerHTML = filtered.map((p) => {
      const isFav = favSet.has(p.id);
      const logo = providerLogoUri(p);
      const badgeHtml = logo
        ? `<div class="prov-badge" style="box-shadow:0 0 18px ${esc(p.color || "#818cf8")}28"><img class="prov-svg" src="${esc(logo)}" alt="${esc(p.name)}" /></div>`
        : `<div class="prov-badge" style="background:${esc(p.color || "#818cf8")}">${esc(p.badge || p.name.slice(0, 2).toUpperCase())}</div>`;
      return `
        <div class="provider-card">
          <div>
            <div class="prov-head">
              <div class="prov-ident">
                ${badgeHtml}
                <div class="prov-name">${esc(p.name)}</div>
              </div>
              <button class="fav-btn ${isFav ? "active" : ""}" data-fav-prov="${esc(p.id)}" title="${isFav ? "Unpin from Home" : "Pin to Home"}">${isFav ? "★" : "☆"}</button>
            </div>
            <div class="prov-tags">
              <span class="tag ${p.vision ? "green" : ""}">${esc(p.vision ? "Vision" : "Text")}</span>
              <span class="tag accent">${esc(p.tag)}</span>
            </div>
            <p class="prov-desc">${esc(p.desc)}</p>
          </div>
          <div class="prov-foot">
            <button class="btn-primary sm" data-url="${esc(p.url)}">LAUNCH ${esc(p.name)} →</button>
          </div>
        </div>
      `;
    }).join("") || `<div class="sec-sub">No matching AI providers.</div>`;
  }

  // ── Activity View ─────────────────────────────────────────────────────
  async function loadActivity() {
    try {
      const res = await api("/api/activity");
      if (res && res.ok) {
        state.activity = { items: res.items || [], stats: res.stats || {} };
        renderActivity();
      }
    } catch {}
  }

  function renderActivity() {
    const st = state.activity.stats || {};
    const total = st.total || 0;
    const ok = st.ok || 0;
    const err = st.errors || 0;
    const rate = total ? Math.round((ok / total) * 100) : 100;

    $("#act-total").textContent = String(total);
    $("#act-ok").textContent = String(ok);
    $("#act-rate").textContent = `${rate}% success rate`;
    $("#act-err").textContent = String(err);
    $("#act-ms").textContent = `${st.avgMs || 0}ms`;
    $("#nav-activity-badge").textContent = String(total);

    const list = $("#activity-list");
    if (!list) return;
    const q = ($("#activity-search")?.value || "").trim().toLowerCase();
    const filtered = (state.activity.items || []).filter((it) => {
      if (state.actFilter === "ok" && !it.ok) return false;
      if (state.actFilter === "err" && it.ok) return false;
      if (q && !`${it.tool} ${it.server} ${it.args} ${it.preview}`.toLowerCase().includes(q)) return false;
      return true;
    });
    const sig = `${state.actFilter}|${q}|${filtered.map((it) => `${it.id}:${it.ok ? 1 : 0}:${state.expandedActs.has(it.id) ? 1 : 0}`).join(",")}`;
    if (sig === _sig.activity) return;
    _sig.activity = sig;

    list.innerHTML = filtered.map((it) => `
      <div class="act-card">
        <div class="act-head" data-toggle-act="${it.id}">
          <div class="act-left">
            <span class="act-dot ${it.ok ? "" : "err"}"></span>
            <span class="act-tool">${esc(it.tool)}</span>
            <span class="tag">${esc(it.server)}</span>
            ${it.images ? `<span class="tag accent">${it.images} img</span>` : ""}
          </div>
          <div class="act-right">
            <button class="btn-outline sm" data-debug-act="${it.id}" title="Inspect code/error in Advanced Debugger">DEBUG</button>
            <button class="btn-outline sm" data-copy-act="${it.id}" title="Copy command JSON">COPY</button>
            <span class="tag ${it.ok ? "green" : "red"}">${it.ok ? "OK" : "ERROR"}</span>
            <span class="tag">${it.ms}ms</span>
            <span class="act-ts">${esc(it.ts)}</span>
          </div>
        </div>
        <div class="act-detail" id="act-det-${it.id}" ${state.expandedActs.has(it.id) ? "" : "hidden"}>
          <div>
            <div class="act-box-label">Arguments</div>
            <pre class="act-pre">${esc(it.args || "{}")}</pre>
          </div>
          <div>
            <div class="act-box-label">Output Preview</div>
            <pre class="act-pre">${esc(it.preview || "(empty)")}</pre>
          </div>
        </div>
      </div>
    `).join("") || `<div class="surface-card"><div class="sec-sub">No tool calls recorded yet. Start an AI agent in any supported browser tab to inspect live Studio execution here.</div></div>`;
  }

  // ── Skills & Presets View ─────────────────────────────────────────────
  function renderPresets(presets) {
    const row = $("#presets-row");
    if (!row) return;
    const sig = (presets || []).map((p) => p.id).join(",");
    if (sig === _sig.presets) return;
    _sig.presets = sig;
    row.innerHTML = presets.map((p) => `
      <button class="preset-btn" data-preset="${esc(p.id)}">
        <div class="preset-name">${esc(p.name)}</div>
        <div class="preset-desc">${esc(p.desc)}</div>
      </button>
    `).join("");
  }

  async function loadSkills() {
    const res = await api("/api/skills");
    if (res && res.ok) {
      state.skills = res.skills || [];
      renderSkills();
    }
  }

  function renderSkills() {
    const grid = $("#skills-grid");
    if (!grid) return;
    const cat = state.skillFilter;
    const q = ($("#skill-search")?.value || "").trim().toLowerCase();
    const list = state.skills.filter((s) => {
      if (cat !== "All" && (s.category || "").toLowerCase() !== cat.toLowerCase()) return false;
      if (q && !`${s.name} ${s.tagline} ${s.category} ${s.id}`.toLowerCase().includes(q)) return false;
      return true;
    });

    grid.innerHTML = list.map((s) => `
      <div class="skill-card ${s.enabled ? "" : "disabled"}">
        <div class="skill-top">
          <span class="tag accent">${esc(s.category || "Custom")}</span>
          <span class="tag">${s.builtin ? "Built-in" : "Custom"} · ${Math.round((s.chars || 0) / 100) / 10}k chars</span>
        </div>
        <h3 class="skill-title">${esc(s.name)}</h3>
        <p class="skill-tagline">${esc(s.tagline || "Specialized agent playbook.")}</p>
        <div class="skill-controls">
          <div class="mode-switch" title="Auto lets the agent read on demand; Always embeds in every session start">
            <button class="mode-btn ${s.mode === "auto" ? "active" : ""}" data-skill-mode="auto" data-id="${esc(s.id)}">AUTO</button>
            <button class="mode-btn ${s.mode === "always" ? "active" : ""}" data-skill-mode="always" data-id="${esc(s.id)}">ALWAYS</button>
          </div>
          <div class="toolbar-actions">
            <button class="btn-outline sm" data-edit-skill="${esc(s.id)}">EDIT</button>
            <button class="btn-outline sm" data-export-skill="${esc(s.id)}" title="Download Markdown file">EXPORT</button>
            ${!s.builtin ? `<button class="btn-outline sm" data-del-skill="${esc(s.id)}">DEL</button>` : ""}
            <label class="switch" title="Enable / disable skill">
              <input type="checkbox" data-toggle-skill="${esc(s.id)}" ${s.enabled ? "checked" : ""} />
              <span class="switch-track"></span>
            </label>
          </div>
        </div>
      </div>
    `).join("") || `<div class="sec-sub">No matching skills found.</div>`;
  }

  function openSkillModal(skill = null) {
    state.editingId = skill ? skill.id : null;
    $("#skill-modal-eyebrow").textContent = skill ? "— EDIT SKILL PLAYBOOK" : "— CREATE CUSTOM SKILL";
    $("#skill-modal-title").textContent = skill ? skill.name : "New Agent Skill";
    $("#sk-name").value = skill ? skill.name : "";
    $("#sk-id").value = skill ? skill.id : "";
    $("#sk-id").disabled = !!(skill && skill.builtin);
    $("#sk-cat").value = skill ? (skill.category || "Custom") : "Custom";
    $("#sk-mode").value = skill ? (skill.mode || "auto") : "auto";
    $("#sk-tagline").value = skill ? (skill.tagline || "") : "";
    $("#sk-content").value = skill ? (skill.content || "") : "# Custom Skill Playbook\n\nDescribe the rules, standards, and workflows the AI agent should follow:\n";
    $("#skill-form-msg").textContent = "";
    $("#skill-modal").hidden = false;
  }

  function exportSkillMarkdown(sk) {
    const q = (v) => `"${String(v || "").replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
    const md = `---\nid: ${sk.id}\nname: ${q(sk.name)}\ncategory: ${q(sk.category)}\ntagline: ${q(sk.tagline || "")}\nenabled: ${sk.enabled ? "true" : "false"}\nmode: ${sk.mode || "auto"}\n---\n\n${sk.content || ""}\n`;
    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${sk.id}.md`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    toast(`Exported ${sk.id}.md`);
  }

  // ── Prompts View ──────────────────────────────────────────────────────
  function renderPrompts(starter, custom) {
    const sGrid = $("#starter-prompts-grid");
    const sSig = JSON.stringify(starter || []);
    if (sGrid && sSig !== _sig.starter) {
      _sig.starter = sSig;
      sGrid.innerHTML = starter.map((p, idx) => `
        <div class="prompt-card">
          <div class="skill-top">
            <span class="tag accent">${esc(p.category || "Starter")}</span>
            <button class="btn-outline sm" data-copy-prompt="${idx}" data-source="starter">COPY</button>
          </div>
          <div class="prompt-title">${esc(p.title)}</div>
          <div class="prompt-body">${esc(p.text)}</div>
        </div>
      `).join("");
    }

    const cGrid = $("#custom-prompts-grid");
    const cSig = JSON.stringify(custom || []);
    if (cGrid && cSig !== _sig.custom) {
      _sig.custom = cSig;
      cGrid.innerHTML = (custom || []).map((p) => `
        <div class="prompt-card">
          <div class="skill-top">
            <span class="tag green">${esc(p.category || "Custom")}</span>
            <div class="toolbar-actions">
              <button class="btn-outline sm" data-copy-custom="${esc(p.id)}">COPY</button>
              <button class="btn-outline sm" data-del-custom="${esc(p.id)}">DEL</button>
            </div>
          </div>
          <div class="prompt-title">${esc(p.title)}</div>
          <div class="prompt-body">${esc(p.text)}</div>
        </div>
      `).join("") || `<div class="surface-card"><div class="sec-sub">No saved personal prompts yet. Click "+ Save Prompt" to build your reusable snippet library.</div></div>`;
    }
  }

  // ── Connections & Health Doctor ───────────────────────────────────────
  async function runDiagnostics() {
    const box = $("#diag-list");
    if (box) box.innerHTML = `<div class="sec-sub">Running diagnostics...</div>`;
    try {
      const res = await api("/api/diagnostics");
      if (res && res.ok) {
        state.diagnostics = res;
        renderDiagnostics(res);
      }
    } catch {
      if (box) box.innerHTML = `<div class="sec-sub">Diagnostics check failed.</div>`;
    }
  }

  function renderDiagnostics(res) {
    const box = $("#diag-list");
    if (!box || !res) return;
    const iconFor = { ok: "✓", warn: "!", fail: "✕" };
    box.innerHTML = (res.checks || []).map((c) => `
      <div class="diag-row">
        <div class="diag-ic ${esc(c.status)}">${iconFor[c.status] || "!"}</div>
        <div>
          <div class="diag-name">${esc(c.title)}</div>
          <div class="diag-detail">${esc(c.detail)}</div>
        </div>
      </div>
    `).join("");
  }

  function renderConnections(servers, tools) {
    const sList = $("#servers-list");
    const srvSig = JSON.stringify(servers || []);
    if (sList && srvSig !== _sig.servers) {
      _sig.servers = srvSig;
      sList.innerHTML = servers.map((sv) => `
        <div class="server-card">
          <div class="srv-top">
            <strong>${esc(sv.id)}</strong>
            <span class="tag ${sv.alive ? "green" : "amber"}">${sv.alive ? `Online · ${sv.tools} tools` : "Offline"}</span>
          </div>
          <div class="srv-cmd">${esc(sv.command)} ${esc((sv.args || []).join(" "))}</div>
          ${sv.startError ? `<div class="srv-err">${esc(sv.startError)}</div>` : ""}
          <div class="srv-actions">
            <button class="btn-outline sm" data-restart-srv="${esc(sv.id)}">RESTART</button>
            ${sv.id !== "roblox" ? `<button class="btn-outline sm" data-remove-srv="${esc(sv.id)}">REMOVE</button>` : ""}
          </div>
        </div>
      `).join("");
    }

    const q = ($("#tool-search")?.value || "").trim().toLowerCase();
    const filtered = q
      ? tools.filter((t) => `${t.name} ${t.description} ${t.server}`.toLowerCase().includes(q))
      : tools;
    $("#tools-count-sub").textContent = `${filtered.length} of ${tools.length} commands · click any command to copy JSON`;
    const tList = $("#tools-list");
    const toolSig = `${q}|${filtered.map((t) => `${t.server}/${t.name}`).join(",")}`;
    if (tList && toolSig !== _sig.tools) {
      _sig.tools = toolSig;
      tList.innerHTML = filtered.map((t) => `
        <div class="tool-row" data-copy-tool="${esc(t.name)}">
          <div class="tool-head">
            <span class="tool-name">${esc(t.name)}</span>
            <span class="tag">${esc(t.server)}</span>
          </div>
          ${t.description ? `<div class="tool-desc">${esc(t.description)}</div>` : ""}
        </div>
      `).join("") || `<div class="sec-sub">No matching commands loaded.</div>`;
    }
  }

  // ── Command Palette (Ctrl+K) ──────────────────────────────────────────
  let _paletteIndex = 0;
  function openPalette() {
    $("#cmd-palette").hidden = false;
    const inp = $("#palette-input");
    inp.value = "";
    _paletteIndex = 0;
    renderPalette("");
    requestAnimationFrame(() => inp.focus());
  }

  function buildPaletteEntries() {
    const out = [
      { title: "Go to Studio Chat (Custom APIs)", sub: "Chat with custom endpoints & auto Studio commands", badge: "CHAT", run: () => switchView("chat") },
      { title: "Go to AudioLab (ElevenLabs)", sub: "Generate SFX, voice dialogue & music", badge: "AUDIO", run: () => switchView("audiolab") },
      { title: "Add Custom AI Model / Provider", sub: "Configure endpoint URL, API key & models", badge: "CHAT", run: () => { switchView("chat"); openProviderModal(null); } },
      { title: "Go to Home Overview", sub: "Navigation", badge: "VIEW", run: () => { switchView("home"); switchSubtab("overview"); } },
      { title: "Go to Live Activity Inspector", sub: "Inspect MCP tool calls", badge: "VIEW", run: () => switchView("activity") },
      { title: "Go to Skills & Presets", sub: "Manage 17 AAA AI playbooks", badge: "VIEW", run: () => switchView("environment") },
      { title: "Go to Toolkit (Debugger, Auditor & Modules)", sub: "Advanced Luau Debugger, 60-gate analyzer & modules", badge: "VIEW", run: () => switchView("toolkit") },
      { title: "Toolkit: Advanced Luau Debugger (analyze_luau)", sub: "Inspect runtime bugs, dependency graph, exploits & auto-repair", badge: "DEBUGGER", run: () => { switchView("toolkit"); switchTkTab("debugger"); } },
      { title: "Toolkit: 60-Gate Luau Auditor", sub: "Scan any Luau script or Rojo folder", badge: "TOOLKIT", run: () => { switchView("toolkit"); switchTkTab("auditor"); } },
      { title: `${state.soundEnabled ? "Mute" : "Enable"} UI Sound Effects`, sub: "Toggle gentle click & completion audio", badge: "SOUND", run: () => toggleSoundSetting() },
      { title: "Toolkit: 19 Battle-Tested Luau Modules", sub: "TokenBucket, AttackWindow, CriticalSpring, StudioProbe...", badge: "TOOLKIT", run: () => { switchView("toolkit"); switchTkTab("modules"); } },
      { title: "Toolkit: 12-Genre Style Vocab & Bug Guide", sub: "Style grammar, anti-slop & recovery recipes", badge: "TOOLKIT", run: () => { switchView("toolkit"); switchTkTab("guides"); } },
      { title: "Toolkit: Local Project Memory Ledger", sub: "Shared architecture facts for all AIs", badge: "TOOLKIT", run: () => { switchView("toolkit"); switchTkTab("memory"); } },
      { title: "Go to Prompt Studio", sub: "Global instructions & starter prompts", badge: "VIEW", run: () => switchView("prompts") },
      { title: "Go to Connections & Health Doctor", sub: "MCP servers, commands & diagnostics", badge: "VIEW", run: () => { switchView("connections"); runDiagnostics(); } },
      { title: "Go to Settings & Liquid Glass", sub: "Liquid Glass mode, backdrops & themes", badge: "VIEW", run: () => switchView("settings") },
      { title: `${state.liquidGlass ? "Disable" : "Enable"} Liquid Glass Mode`, sub: "Toggle translucent blown-glass UI", badge: "GLASS", run: () => api("/api/settings", { liquidGlass: !state.liquidGlass }).then((r) => { if (r.ok && state.status) { state.status.settings = r.settings; applyTheme(r.settings); $("#set-liquid-glass").checked = r.settings.liquidGlass; toast(`Liquid Glass ${r.settings.liquidGlass ? "enabled" : "disabled"}.`); } }) },
      { title: "Refresh Bridge & Studio Status", sub: "Action", badge: "ACTION", run: () => refreshNow() },
      { title: "Restart Roblox MCP Proxy", sub: "Action", badge: "ACTION", run: () => api("/api/restart_mcp", { server: "roblox" }).then((r) => { if (r.ok) renderStatus(r); toast("Roblox MCP restarted."); }) },
      { title: "Open Chrome Extension Folder", sub: "Load unpacked extension", badge: "FOLDER", run: () => api("/api/open_folder", { folder: "extension" }) },
      { title: "Open Bridge Logs Drawer", sub: "Telemetry", badge: "LOGS", run: () => { $("#logs-drawer").hidden = false; loadLogs(); } },
    ];
    for (const bd of ["sunset", "aurora", "ocean", "midnight"]) {
      out.push({
        title: `Liquid Backdrop: ${bd.charAt(0).toUpperCase() + bd.slice(1)}`,
        sub: "Switch scenic atmospheric refraction backdrop",
        badge: "BACKDROP",
        run: () => api("/api/settings", { liquidGlass: true, liquidBackdrop: bd }).then((r) => { if (r.ok && state.status) { state.status.settings = r.settings; applyTheme(r.settings); toast(`Backdrop: ${bd}`); } }),
      });
    }
    for (const gs of ["liquid", "frosted", "crystal"]) {
      out.push({
        title: `Glass Style: ${gs.charAt(0).toUpperCase() + gs.slice(1)}`,
        sub: "Switch workspace glass surface style",
        badge: "GLASS",
        run: () => api("/api/settings", { glassStyle: gs }).then((r) => { if (r.ok && state.status) { state.status.settings = r.settings; applyTheme(r.settings); toast(`Glass style: ${gs}`); } }),
      });
    }
    for (const p of ((state.status && state.status.providers) || [])) {
      out.push({ title: `Launch ${p.name}`, sub: `${p.tag} · ${p.url}`, badge: "AI", run: () => api("/api/open_url", { url: p.url }) });
    }
    for (const pr of ((state.status && state.status.presets) || [])) {
      out.push({ title: `Apply Preset: ${pr.name}`, sub: pr.desc, badge: "PRESET", run: () => applyPresetById(pr.id) });
    }
    for (const sk of (state.skills || [])) {
      out.push({
        title: `${sk.enabled ? "Disable" : "Enable"} Skill: ${sk.name}`,
        sub: sk.category,
        badge: "SKILL",
        run: () => api("/api/skills/toggle", { id: sk.id, enabled: !sk.enabled }).then((r) => { if (r.ok) { state.skills = r.skills; renderSkills(); toast(`Updated ${sk.name}`); } }),
      });
    }
    for (const m of (state.modules || [])) {
      out.push({
        title: `Inspect Luau Module: ${m.id}.luau`,
        sub: `${m.category} · ${m.context}`,
        badge: "MODULE",
        run: () => { switchView("toolkit"); switchTkTab("modules"); openModuleModal(m); },
      });
    }
    return out;
  }

  let _paletteActions = [];
  function renderPalette(query) {
    const q = (query || "").trim().toLowerCase();
    const all = buildPaletteEntries();
    _paletteActions = q ? all.filter((x) => `${x.title} ${x.sub} ${x.badge}`.toLowerCase().includes(q)) : all.slice(0, 14);
    if (_paletteIndex >= _paletteActions.length) _paletteIndex = 0;
    $("#palette-results").innerHTML = _paletteActions.map((it, idx) => `
      <button class="pal-item ${idx === _paletteIndex ? "selected" : ""}" data-pal-idx="${idx}">
        <div>
          <div class="pal-item-title">${esc(it.title)}</div>
          <div class="pal-item-sub">${esc(it.sub)}</div>
        </div>
        <span class="tag accent">${esc(it.badge)}</span>
      </button>
    `).join("") || `<div class="sec-sub" style="padding:12px">No matching commands.</div>`;
  }

  // ── Logs Drawer ───────────────────────────────────────────────────────
  async function loadLogs() {
    const res = await api("/api/logs");
    if (!res || !res.ok) return;
    state.logs = res.logs || [];
    $("#logs-badge").textContent = String(state.logs.length);
    renderLogs();
  }

  function renderLogs() {
    const box = $("#logs-stream");
    if (!box || $("#logs-drawer").hidden) return;
    const q = ($("#logs-filter").value || "").trim().toLowerCase();
    const lines = q ? state.logs.filter((l) => l.msg.toLowerCase().includes(q)) : state.logs;
    box.innerHTML = lines.map((l) => `
      <div class="log-line">
        <span class="log-ts">${esc(l.ts)}</span>
        <span class="log-msg ${esc(l.color || "dim")}">${esc(l.msg)}</span>
      </div>
    `).join("");
    box.scrollTop = box.scrollHeight;
  }

  // ── Toolkit (60-Gate Luau Auditor, 19 Modules, Styles & Memory) ─────
  async function loadToolkitSummary(force = false) {
    if (state.tkLoaded && !force) return;
    try {
      const res = await api("/api/toolkit/summary");
      if (!res || !res.ok) return;
      state.tkLoaded = true;
      state.modules = res.modules || [];
      state.styles = res.styles || {};
      state.genres = res.genres || Object.keys(state.styles);
      if (state.genres.length && !state.styles[state.selectedGenre]) {
        state.selectedGenre = state.genres[0];
      }
      state.antiSlop = res.antiSlop || "";
      state.recovery = res.recovery || [];
      state.memory = res.memory || [];
      state.demoLuau = res.demoLuau || "";

      if ($("#audit-code-input") && !$("#audit-code-input").value.trim() && state.demoLuau) {
        $("#audit-code-input").value = state.demoLuau;
      }
      if ($("#dbg-code-input") && !$("#dbg-code-input").value.trim() && state.demoLuau) {
        $("#dbg-code-input").value = state.demoLuau;
      }
      if ($("#tk-mod-count")) $("#tk-mod-count").textContent = String(state.modules.length);
      if ($("#tk-mem-count")) $("#tk-mem-count").textContent = String(state.memory.length);
      if ($("#antislop-body")) $("#antislop-body").textContent = state.antiSlop;

      renderModules();
      renderStylePills();
      renderStyleTokens();
      renderRecoveryList();
      renderMemoryList();
    } catch {}
  }

  function setAuditMode(mode) {
    state.auditMode = mode === "dir" ? "dir" : "code";
    $$("[data-audit-mode]").forEach((b) => b.classList.toggle("active", b.dataset.auditMode === state.auditMode));
    $("#audit-code-meta").hidden = state.auditMode === "dir";
    $("#audit-code-wrap").hidden = state.auditMode === "dir";
    $("#audit-dir-wrap").hidden = state.auditMode !== "dir";
  }

  async function runLuauAudit() {
    const payload = state.auditMode === "dir"
      ? { directory: ($("#audit-dir-input").value || "").trim() }
      : {
          code: $("#audit-code-input").value || "",
          filename: ($("#audit-filename").value || "").trim() || "Script.luau",
          context: $("#audit-context").value || "unknown",
        };
    toast("Running 60-gate Luau audit...");
    const res = await api("/api/toolkit/audit", payload);
    if (!res || !res.ok) {
      toast((res && res.error) || "Audit failed");
      return;
    }
    state.lastAudit = res;
    renderAuditResult(res);
    const sm = res.summary || {};
    playUiSound("success");
    toast(`Audit complete: ${sm.status} (${sm.total || 0} findings)`);
  }

  async function toggleSoundSetting() {
    const next = !state.soundEnabled;
    syncSoundUi(next);
    if (next) playUiSound("success");
    const res = await api("/api/settings", { soundEnabled: next });
    if (res && res.ok && state.status) state.status.settings = res.settings;
    toast(`UI Sound Effects ${next ? "enabled" : "muted"}.`);
  }

  async function runDebugAnalysis() {
    const payload = {
      code: $("#dbg-code-input")?.value || "",
      filename: ($("#dbg-filename")?.value || "").trim() || "Script.luau",
      context: $("#dbg-context")?.value || "server",
      runtimeError: ($("#dbg-runtime-err")?.value || "").trim(),
    };
    if (!payload.code.trim()) {
      toast("Paste Luau code first.");
      return;
    }
    toast("Running analyze_luau deep debugger...");
    const res = await api("/api/toolkit/analyze", payload);
    if (!res || !res.ok) {
      toast((res && res.error) || "Analysis failed");
      return;
    }
    state.lastDebug = res;
    renderDebugAnalysis(res);
    playUiSound("success");
    toast(`Debugger complete: Grade ${res.grade || "?"} (${res.qualityScore ?? 0}/100)`);
  }

  function renderDebugAnalysis(res) {
    const errs = res.runtimeErrors || [];
    const secs = res.securityRisks || [];
    const deps = res.dependencies || {};
    const svcs = deps.services || [];
    const reqs = deps.requires || [];
    const rems = deps.remotes || [];
    const waits = deps.waitForChildren || [];
    const totalDeps = svcs.length + reqs.length + rems.length;

    animateCount($("#dbg-score"), res.qualityScore ?? 0);
    $("#dbg-grade-sub").textContent = `Grade ${res.grade || "?"} · Findings: ${res.auditBefore ?? 0} → ${res.auditAfter ?? 0}`;
    animateCount($("#dbg-errs"), errs.length);
    animateCount($("#dbg-sec"), secs.length);
    animateCount($("#dbg-deps"), totalDeps);
    $("#dbg-conn-sub").textContent = `${deps.connections || 0} Connect / ${deps.disconnects || 0} Disconnect`;

    const box = $("#dbg-results");
    if (!box) return;
    const rc = res.rootCauses || [];
    const fixes = res.fixesApplied || [];
    const grade = res.grade || "B";

    const rcHtml = rc.length
      ? rc.map((c) => `
        <div class="dbg-rc-item sev-${esc(c.priority || "medium")}">
          <div style="display:flex;justify-content:space-between;gap:8px;margin-bottom:3px">
            <b>${esc(c.title || "Root Cause")}</b>
            ${c.line ? `<span class="tag">${esc(res.filename)}:${c.line}</span>` : ""}
          </div>
          <div style="color:var(--text-muted)">${esc(c.cause || "")}</div>
          ${c.fix ? `<div style="margin-top:4px;color:var(--accent-2)">Fix: ${esc(c.fix)}</div>` : ""}
        </div>`).join("")
      : `<div class="sec-sub">No major bugs or exploit vectors detected!</div>`;

    const depPills = [
      ...svcs.map((s) => `<span class="dbg-dep-pill">Service: ${esc(s.name)} (L${s.line})</span>`),
      ...reqs.map((r) => `<span class="dbg-dep-pill ${r.boundaryLeak || r.numeric ? "danger" : ""}">require(${esc(r.target)}) L${r.line}${r.boundaryLeak ? " · LEAK!" : ""}</span>`),
      ...rems.map((r) => `<span class="dbg-dep-pill">${esc(r.direction)}: ${esc(r.name)}.${esc(r.event)} L${r.line}</span>`),
      ...waits.map((w) => `<span class="dbg-dep-pill ${w.bounded ? "" : "warn"}">WaitForChild("${esc(w.target)}") ${w.bounded ? "bounded" : "UNBOUNDED"}</span>`),
    ].join("") || `<span class="sec-sub">No external services, requires, or remotes detected.</span>`;

    const fixesHtml = fixes.length
      ? fixes.map((f) => `<span class="dbg-dep-pill">L${f.line} · ${esc(f.kind)}</span>`).join("")
      : `<span class="sec-sub">Already clean!</span>`;

    box.innerHTML = `
      <div class="dbg-header-card">
        <div style="display:flex;align-items:center;gap:12px">
          <div class="dbg-grade grade-${esc(grade)}">${esc(grade)}</div>
          <div>
            <div style="font-family:var(--display);font-weight:700;font-size:15px">${esc(res.filename)} (${res.qualityScore}/100)</div>
            <div class="sec-sub">${errs.length} bug lead(s) · ${secs.length} security risk(s) · Static issues ${res.auditBefore} → ${res.auditAfter}</div>
          </div>
        </div>
        <button type="button" class="btn-primary sm" id="btn-dbg-copy-fixed-inline">COPY IMPROVED LUAU</button>
      </div>
      <div class="dbg-section">
        <div class="dbg-sec-title"><span>Root Cause &amp; Bug Diagnosis</span><span>${rc.length} item(s)</span></div>
        ${rcHtml}
      </div>
      <div class="dbg-section">
        <div class="dbg-sec-title"><span>Script Dependency Trace</span><span>${totalDeps} nodes</span></div>
        <div class="dbg-deps-wrap">${depPills}</div>
      </div>
      <div class="dbg-section">
        <div class="dbg-sec-title"><span>Auto-Repaired &amp; Hardened Luau</span><span>${fixes.length} fix(es) applied</span></div>
        <div class="dbg-deps-wrap" style="margin-bottom:8px">${fixesHtml}</div>
        <pre class="dbg-code-preview">${esc(res.improvedCode || "")}</pre>
      </div>`;

    const inlineCopy = $("#btn-dbg-copy-fixed-inline");
    if (inlineCopy) {
      inlineCopy.addEventListener("click", () => copyText(res.improvedCode || "", "Copied hardened Luau script!"));
    }
  }

  function renderAuditResult(res) {
    const sm = res.summary || {};
    $("#aud-status").textContent = sm.status || "PASS";
    $("#aud-mode-sub").textContent = res.filesScanned ? `${res.filesScanned} file(s) scanned` : `Mode: ${sm.mode || "default"}`;
    animateCount($("#aud-high"), sm.high || 0);
    animateCount($("#aud-med"), (sm.medium || 0) + (sm.low || 0));
    animateCount($("#aud-gates"), (sm.gates_triggered || []).length);
    $("#aud-lines-sub").textContent = `${sm.lines || 0} line(s) inspected`;

    const list = $("#audit-findings-list");
    const items = res.findings || [];
    if (!items.length) {
      list.innerHTML = `<div class="surface-card tk-card"><div class="sec-sub">✓ Clean! Zero findings triggered across all ${res.gateCount || 60} Aegis + Omni static gates.</div></div>`;
      return;
    }
    list.innerHTML = items.map((f) => {
      const p = f.priority || "medium";
      const tagCls = p === "high" ? "red" : (p === "medium" ? "amber" : "green");
      return `
        <div class="finding-row prio-${esc(p)}">
          <div class="finding-head">
            <div class="finding-left">
              <span class="tag ${tagCls}">${esc(p)} · ${esc(f.gate)}</span>
              <span class="finding-code">${esc(f.code)}</span>
            </div>
            <span class="finding-loc">${esc(f.path)}:${f.line}</span>
          </div>
          <div class="finding-msg">${esc(f.message)}</div>
        </div>
      `;
    }).join("");
  }

  function renderModules() {
    const grid = $("#modules-grid");
    if (!grid) return;
    const cat = state.modFilter || "All";
    const q = ($("#mod-search")?.value || "").trim().toLowerCase();
    const list = (state.modules || []).filter((m) => {
      if (cat !== "All" && (m.category || "").toLowerCase() !== cat.toLowerCase()) return false;
      if (q && !`${m.id} ${m.category} ${m.context} ${m.summary}`.toLowerCase().includes(q)) return false;
      return true;
    });
    grid.innerHTML = list.map((m) => `
      <div class="skill-card">
        <div class="skill-top">
          <span class="tag accent">${esc(m.category)}</span>
          <span class="tag">${esc(m.context)} · ${m.lines}L</span>
        </div>
        <h3 class="skill-title">${esc(m.id)}.luau</h3>
        <p class="skill-tagline">${esc(m.summary)}</p>
        <div class="skill-controls">
          <button class="btn-outline sm" data-preview-mod="${esc(m.id)}">PREVIEW</button>
          <div class="toolbar-actions">
            <button class="btn-outline sm" data-ai-mod="${esc(m.id)}" title="Copy AI prompt to fetch & wire this module">AI PROMPT</button>
            <button class="btn-primary sm" data-copy-mod="${esc(m.id)}">COPY</button>
          </div>
        </div>
      </div>
    `).join("") || `<div class="sec-sub">No matching Luau modules found.</div>`;
  }

  function openModuleModal(mod) {
    if (!mod) return;
    state.activeModule = mod;
    $("#mod-modal-eyebrow").textContent = `— ${String(mod.category || "LUAU MODULE").toUpperCase()} · ${String(mod.context || "SHARED").toUpperCase()}`;
    $("#mod-modal-title").textContent = `${mod.id}.luau`;
    $("#mod-modal-desc").textContent = mod.summary || "";
    $("#mod-modal-example").textContent = mod.example || "-- Require this ModuleScript cleanly from ReplicatedStorage or ServerScriptService";
    $("#mod-modal-code").textContent = mod.code || "";
    $("#module-modal").hidden = false;
  }

  async function runSkillRouterPreview(e) {
    if (e) e.preventDefault();
    const q = ($("#router-query").value || "").trim();
    if (!q) { toast("Enter a game task or feature first."); return; }
    const res = await api("/api/toolkit/route", { query: q, limit: 4 });
    if (!res || !res.ok) {
      toast((res && res.error) || "Routing failed");
      return;
    }
    state.lastRoute = res;
    renderRouterResults(res);
  }

  function renderRouterResults(res) {
    const box = $("#router-results");
    if (!box || !res) return;
    const skHtml = (res.skills || []).map((s) => `<span class="tag accent">${esc(s.id)} (${s.score})</span>`).join("");
    const stHtml = (res.styles || []).map((g) => `<span class="tag green">${esc(g)}</span>`).join("");
    const modHtml = (res.modules || []).map((m) => `<span class="tag">${esc(m.id)}.luau</span>`).join("");
    box.innerHTML = `
      <div class="router-chips"><span class="kpi-label">PLAYBOOKS:</span>${skHtml || '<span class="sec-sub">None</span>'}</div>
      ${stHtml ? `<div class="router-chips"><span class="kpi-label">STYLES:</span>${stHtml}</div>` : ""}
      ${modHtml ? `<div class="router-chips"><span class="kpi-label">MODULES:</span>${modHtml}</div>` : ""}
    `;
  }

  function renderStylePills() {
    const row = $("#style-genre-pills");
    if (!row) return;
    row.innerHTML = (state.genres || []).map((g) => `
      <button type="button" class="filter-pill ${g === state.selectedGenre ? "active" : ""}" data-style-genre="${esc(g)}">${esc(g)}</button>
    `).join("");
  }

  function renderStyleTokens() {
    const grid = $("#style-tokens-grid");
    if (!grid) return;
    const tokens = (state.styles && state.styles[state.selectedGenre]) || {};
    const entries = Object.entries(tokens);
    grid.innerHTML = entries.map(([k, v]) => `
      <div class="style-token">
        <div class="style-token-k">${esc(k.replace(/_/g, " "))}</div>
        <div class="style-token-v">${esc(v)}</div>
      </div>
    `).join("") || `<div class="sec-sub">No tokens loaded.</div>`;
  }

  function renderRecoveryList() {
    const box = $("#recovery-list");
    if (!box) return;
    const q = ($("#recovery-search")?.value || "").trim().toLowerCase();
    const list = (state.recovery || []).filter((r) => {
      if (!q) return true;
      return `${r.symptom} ${r.probe} ${r.repair} ${r.retest}`.toLowerCase().includes(q);
    });
    box.innerHTML = list.map((r, idx) => `
      <div class="recovery-card">
        <div class="recovery-head">
          <div class="recovery-title">${esc(r.symptom)}</div>
          <button type="button" class="btn-outline sm" data-copy-rec="${esc(r.symptom)}">DEBUG PROMPT</button>
        </div>
        <div class="recovery-step"><b>Probe:</b> ${esc(r.probe)}</div>
        <div class="recovery-step"><b>Repair:</b> ${esc(r.repair)}</div>
        <div class="recovery-step"><b>Retest:</b> ${esc(r.retest)}</div>
      </div>
    `).join("") || `<div class="sec-sub">No matching bug recovery recipes.</div>`;
  }

  function renderMemoryList() {
    const box = $("#memory-list");
    if (!box) return;
    if ($("#tk-mem-count")) $("#tk-mem-count").textContent = String((state.memory || []).length);
    const q = ($("#mem-search")?.value || "").trim().toLowerCase();
    const list = (state.memory || []).filter((r) => {
      if (!q) return true;
      return `${r.project} ${r.kind} ${r.key} ${r.value}`.toLowerCase().includes(q);
    });
    box.innerHTML = list.map((r) => `
      <div class="memory-row">
        <div class="skill-top">
          <div class="finding-left">
            <span class="tag accent">${esc(r.project)}</span>
            <span class="tag green">${esc(r.kind)} · rev ${r.revision}</span>
            <span class="finding-code">${esc(r.key)}</span>
          </div>
          <div class="toolbar-actions">
            <button type="button" class="btn-outline sm" data-copy-mem="${esc(r.id)}">COPY</button>
            <button type="button" class="btn-outline sm" data-del-mem="${esc(r.id)}">DEL</button>
          </div>
        </div>
        <div class="memory-val">${esc(r.value)}</div>
      </div>
    `).join("") || `<div class="sec-sub">No architecture memory entries saved yet. Add one on the left, or let any AI save verified decisions via <code>memory_write</code>.</div>`;
  }

  // ── Shared Actions ────────────────────────────────────────────────────
  async function refreshNow() {
    const btn = $("#btn-refresh-top");
    if (btn) btn.classList.add("is-spinning");
    toast("Refreshing Studio & MCP connections...");
    try {
      const res = await api("/api/refresh", {});
      renderStatus(res);
      toast("Connections refreshed.");
    } finally {
      if (btn) btn.classList.remove("is-spinning");
    }
  }

  async function applyPresetById(id) {
    const res = await api("/api/skills/preset", { preset: id });
    if (res && res.ok) {
      state.skills = res.skills || [];
      renderSkills();
      toast(`Applied preset: ${res.preset.name}`);
      tick();
    } else {
      toast((res && res.error) || "Preset failed");
    }
  }

  // ── Event Wiring ──────────────────────────────────────────────────────
  $$("#side-nav .nav-item").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
  $$(".subtab").forEach((b) => b.addEventListener("click", () => switchSubtab(b.dataset.subtab)));

  $("#cta-browse-providers").addEventListener("click", () => { switchView("home"); switchSubtab("providers"); });
  $("#cta-open-skills").addEventListener("click", () => switchView("environment"));
  $("#quick-skills").addEventListener("click", () => switchView("environment"));
  $("#quick-toolkit").addEventListener("click", () => switchView("toolkit"));
  $("#quick-prompts").addEventListener("click", () => switchView("prompts"));
  $$(".tk-tab").forEach((b) => b.addEventListener("click", () => switchTkTab(b.dataset.tktab)));
  $$("[data-audit-mode]").forEach((b) => b.addEventListener("click", () => setAuditMode(b.dataset.auditMode)));
  $("#btn-run-audit").addEventListener("click", runLuauAudit);
  $("#btn-run-debug").addEventListener("click", runDebugAnalysis);
  $("#btn-dbg-demo").addEventListener("click", () => {
    $("#dbg-filename").value = "CombatHandler.server.luau";
    $("#dbg-context").value = "server";
    $("#dbg-runtime-err").value = "ServerScriptService.CombatHandler:15: attempt to index nil with 'Humanoid'";
    $("#dbg-code-input").value = state.demoLuau || "";
    runDebugAnalysis();
  });
  $("#btn-dbg-clear").addEventListener("click", () => {
    $("#dbg-code-input").value = "";
    $("#dbg-runtime-err").value = "";
    state.lastDebug = null;
    $("#dbg-score").textContent = "--";
    $("#dbg-grade-sub").textContent = "Run analyze_luau";
    $("#dbg-errs").textContent = "0";
    $("#dbg-sec").textContent = "0";
    $("#dbg-deps").textContent = "0";
    $("#dbg-results").innerHTML = `<div class="surface-card tk-card"><div class="sec-sub">Cleared. Paste any Luau script and run <b>Analyze &amp; Repair</b>.</div></div>`;
  });
  $("#btn-dbg-apply").addEventListener("click", () => {
    if (!state.lastDebug || !state.lastDebug.improvedCode) { toast("Run Analyze & Repair first."); return; }
    $("#dbg-code-input").value = state.lastDebug.improvedCode;
    playUiSound("success");
    toast("Applied improved Luau to editor!");
  });
  $("#btn-dbg-ai-prompt").addEventListener("click", () => {
    const fn = ($("#dbg-filename")?.value || "Script.luau").trim();
    const err = ($("#dbg-runtime-err")?.value || "").trim();
    const msg = `Run {"command": "analyze_luau", "params": {"filename": "${fn}", "context": "${$("#dbg-context")?.value || "server"}"${err ? `, "runtime_error": "${err.replace(/"/g, '\\"')}"` : ""}}} on our script, apply the security/bug repairs via multi_edit, and re-verify cleanly.`;
    copyText(msg, "Copied AI Debug Prompt!");
  });
  if ($("#btn-sound-toggle")) $("#btn-sound-toggle").addEventListener("click", toggleSoundSetting);
  $("#btn-audit-demo").addEventListener("click", () => {
    setAuditMode("code");
    $("#audit-filename").value = "CombatHandler.server.luau";
    $("#audit-context").value = "server";
    $("#audit-code-input").value = state.demoLuau || "";
    runLuauAudit();
  });
  $("#btn-audit-clear").addEventListener("click", () => {
    $("#audit-code-input").value = "";
    $("#audit-dir-input").value = "";
    state.lastAudit = null;
    $("#aud-status").textContent = "READY";
    $("#aud-high").textContent = "0";
    $("#aud-med").textContent = "0";
    $("#aud-gates").textContent = "0";
    $("#aud-lines-sub").textContent = "0 lines inspected";
    $("#audit-findings-list").innerHTML = `<div class="surface-card tk-card"><div class="sec-sub">Cleared. Paste a Luau script or folder path and run the 60-gate audit.</div></div>`;
  });
  $("#btn-audit-fix-prompt").addEventListener("click", () => {
    const res = state.lastAudit;
    if (!res || !(res.findings || []).length) {
      toast("Run an audit with findings first.");
      return;
    }
    const bullets = res.findings.slice(0, 20).map((f) => `- [${f.priority.toUpperCase()} ${f.gate}] line ${f.line} (${f.code}): ${f.message}`).join("\n");
    const prompt = `Inspect and fix these ${res.findings.length} ZeroScript 60-Gate Luau Audit findings in ${res.filename} (${res.context} context), then re-run audit_luau to verify 0 findings remain:\n${bullets}`;
    copyText(prompt, "Copied AI Fix Prompt!");
  });

  $$("#mod-filters .filter-pill").forEach((b) => {
    b.addEventListener("click", () => {
      $$("#mod-filters .filter-pill").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.modFilter = b.dataset.mcat;
      renderModules();
    });
  });
  $("#mod-search").addEventListener("input", renderModules);
  $("#mod-modal-close").addEventListener("click", () => { $("#module-modal").hidden = true; });
  $("#mod-modal-done").addEventListener("click", () => { $("#module-modal").hidden = true; });
  $("#mod-modal-copy").addEventListener("click", () => {
    if (state.activeModule) copyText(state.activeModule.code || "", `Copied ${state.activeModule.id}.luau`);
  });
  $("#mod-modal-ai").addEventListener("click", () => {
    if (!state.activeModule) return;
    const m = state.activeModule;
    copyText(`Call {"command": "get_luau_module", "params": {"module_id": "${m.id}"}} first, install it into our project cleanly (${m.context}), and wire it up.`, `Copied AI prompt for ${m.id}.luau`);
  });

  $("#router-form").addEventListener("submit", runSkillRouterPreview);
  $("#btn-copy-routed-prompt").addEventListener("click", () => {
    const r = state.lastRoute;
    const q = ($("#router-query").value || "").trim();
    if (!r || !(r.skills || []).length) { toast("Run Route Task first."); return; }
    const skillsList = r.skills.map((s) => s.id).join(", ");
    const modsList = (r.modules || []).map((m) => m.id).join(", ");
    const stylesList = (r.styles || []).join(", ");
    const prompt = `Read these ZeroScript playbooks first: ${skillsList}.${stylesList ? ` Call get_style_guide for: ${stylesList}.` : ""}${modsList ? ` Pull starter modules via get_luau_module: ${modsList}.` : ""}\n\nTask: ${q}`;
    copyText(prompt, "Copied optimized AI prompt!");
  });
  $("#btn-copy-style-brief").addEventListener("click", () => {
    const g = state.selectedGenre;
    const tok = (state.styles && state.styles[g]) || {};
    const text = `Follow ZeroScript's ${g.toUpperCase()} Style Grammar:\n` + Object.entries(tok).map(([k, v]) => `- ${k}: ${v}`).join("\n");
    copyText(text, `Copied ${g} style brief!`);
  });
  $("#recovery-search").addEventListener("input", renderRecoveryList);

  $("#memory-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await api("/api/toolkit/memory/save", {
      project: ($("#mem-project").value || "").trim() || "default",
      key: $("#mem-key").value.trim(),
      kind: $("#mem-kind").value,
      state: $("#mem-state").value,
      value: $("#mem-value").value.trim(),
    });
    const msg = $("#mem-form-msg");
    if (res && res.ok) {
      msg.classList.remove("err");
      msg.textContent = `Saved rev ${res.record.revision}`;
      $("#mem-key").value = "";
      $("#mem-value").value = "";
      state.memory = res.records || [];
      renderMemoryList();
      tick();
      setTimeout(() => { msg.textContent = ""; }, 2500);
    } else {
      msg.classList.add("err");
      msg.textContent = (res && res.error) || "Save failed";
    }
  });
  $("#mem-search").addEventListener("input", renderMemoryList);
  $("#btn-clear-memory").addEventListener("click", async () => {
    const res = await api("/api/toolkit/memory/delete", { clear: true });
    if (res && res.ok) {
      state.memory = [];
      renderMemoryList();
      tick();
      toast("Project memory cleared.");
    }
  });
  $("#quick-activity").addEventListener("click", () => switchView("activity"));
  $("#quick-connections").addEventListener("click", () => { switchView("connections"); runDiagnostics(); });
  $("#guide-diag").addEventListener("click", () => { switchView("connections"); runDiagnostics(); });
  $("#guide-open-env").addEventListener("click", () => switchView("environment"));
  $("#guide-browse-ai").addEventListener("click", () => { switchView("home"); switchSubtab("providers"); });

  $("#btn-refresh-top").addEventListener("click", refreshNow);
  $("#btn-refresh-overview").addEventListener("click", refreshNow);
  $("#btn-overview-diag").addEventListener("click", () => { switchView("connections"); runDiagnostics(); });
  $("#btn-overview-ext").addEventListener("click", () => api("/api/open_folder", { folder: "extension" }));
  $("#btn-run-diag").addEventListener("click", runDiagnostics);
  $("#btn-copy-diag").addEventListener("click", () => {
    if (!state.diagnostics) { toast("Run Health Check first."); return; }
    const txt = (state.diagnostics.checks || [])
      .map((c) => `[${c.status.toUpperCase()}] ${c.title}: ${c.detail}`).join("\n");
    copyText(txt, "Diagnostic report copied.");
  });

  $("#btn-restart-top").addEventListener("click", async () => {
    toast("Restarting Roblox MCP proxy...");
    const res = await api("/api/restart_mcp", { server: "roblox" });
    if (res.ok) renderStatus(res);
    toast(res.ok ? "Roblox MCP restarted." : (res.error || "Restart failed"));
  });

  $("#btn-restart-all").addEventListener("click", async () => {
    toast("Restarting all MCP servers...");
    const res = await api("/api/restart_mcp", {});
    if (res.ok) renderStatus(res);
    toast(res.ok ? "All servers restarted." : (res.error || "Restart failed"));
  });

  $("#btn-clear-activity").addEventListener("click", async () => {
    const res = await api("/api/activity/clear", {});
    if (res && res.ok) {
      state.activity = { items: res.items || [], stats: res.stats || {} };
      renderActivity();
      toast("Activity timeline cleared.");
    }
  });

  $("#btn-open-palette").addEventListener("click", openPalette);
  $("#palette-input").addEventListener("input", (e) => { _paletteIndex = 0; renderPalette(e.target.value); });
  $("#palette-input").addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" && _paletteActions.length) {
      e.preventDefault();
      _paletteIndex = (_paletteIndex + 1) % _paletteActions.length;
      renderPalette(e.target.value);
    } else if (e.key === "ArrowUp" && _paletteActions.length) {
      e.preventDefault();
      _paletteIndex = (_paletteIndex - 1 + _paletteActions.length) % _paletteActions.length;
      renderPalette(e.target.value);
    } else if (e.key === "Enter" && _paletteActions.length) {
      e.preventDefault();
      $("#cmd-palette").hidden = true;
      (_paletteActions[_paletteIndex] || _paletteActions[0]).run();
    }
  });
  for (const bId of ["#cmd-palette", "#skill-modal", "#module-modal", "#prompt-modal", "#chat-provider-modal", "#logs-drawer"]) {
    const el = $(bId);
    if (el) {
      el.addEventListener("click", (e) => {
        if (e.target === e.currentTarget) e.currentTarget.hidden = true;
      });
    }
  }
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if ($("#cmd-palette").hidden) openPalette();
      else $("#cmd-palette").hidden = true;
    } else if (e.key === "Escape") {
      $("#cmd-palette").hidden = true;
      $("#skill-modal").hidden = true;
      $("#module-modal").hidden = true;
      $("#prompt-modal").hidden = true;
      if ($("#chat-provider-modal")) $("#chat-provider-modal").hidden = true;
      if ($("#chat-model-menu")) $("#chat-model-menu").hidden = true;
      $("#logs-drawer").hidden = true;
    }
  });

  document.addEventListener("click", async (e) => {
    const pal = e.target.closest("[data-pal-idx]");
    if (pal) {
      const idx = Number(pal.dataset.palIdx);
      $("#cmd-palette").hidden = true;
      if (_paletteActions[idx]) _paletteActions[idx].run();
      return;
    }
    const urlBtn = e.target.closest("[data-url]");
    if (urlBtn) { await api("/api/open_url", { url: urlBtn.dataset.url }); return; }
    const folderBtn = e.target.closest("[data-folder]");
    if (folderBtn) { await api("/api/open_folder", { folder: folderBtn.dataset.folder }); return; }

    const favBtn = e.target.closest("[data-fav-prov]");
    if (favBtn) {
      const id = favBtn.dataset.favProv;
      const cur = new Set(((state.status && state.status.settings && state.status.settings.favoriteProviders) || []));
      if (cur.has(id)) cur.delete(id);
      else cur.add(id);
      const res = await api("/api/settings", { favoriteProviders: [...cur] });
      if (res && res.ok && state.status) {
        state.status.settings = res.settings;
        renderPinnedProviders(state.status.providers || [], res.settings.favoriteProviders || []);
        renderProviders(state.status.providers || [], res.settings.favoriteProviders || []);
      }
      return;
    }

    const presetBtn = e.target.closest("[data-preset]");
    if (presetBtn) { await applyPresetById(presetBtn.dataset.preset); return; }

    const debugAct = e.target.closest("[data-debug-act]");
    if (debugAct) {
      e.stopPropagation();
      const aid = Number(debugAct.dataset.debugAct);
      const item = (state.activity.items || []).find((x) => x.id === aid);
      if (item) {
        let parsed = {};
        try { parsed = JSON.parse(item.args || "{}"); } catch {}
        const code = parsed.code || parsed.source || (state.demoLuau || "");
        const err = !item.ok ? (item.preview || "") : "";
        switchView("toolkit");
        switchTkTab("debugger");
        if (parsed.target_file) $("#dbg-filename").value = parsed.target_file;
        if (err) $("#dbg-runtime-err").value = err.split("\n")[0].slice(0, 260);
        if (code) $("#dbg-code-input").value = code;
        if (code && code.trim()) runDebugAnalysis();
        else toast("Loaded error details into Advanced Debugger.");
      }
      return;
    }

    const copyAct = e.target.closest("[data-copy-act]");
    if (copyAct) {
      e.stopPropagation();
      const aid = Number(copyAct.dataset.copyAct);
      const item = (state.activity.items || []).find((x) => x.id === aid);
      if (item) {
        let parsedArgs = {};
        try { parsedArgs = JSON.parse(item.args || "{}"); } catch {}
        copyText(JSON.stringify({ command: item.tool, params: parsedArgs }, null, 2), `Copied ${item.tool} call`);
      }
      return;
    }

    const toggleAct = e.target.closest("[data-toggle-act]");
    if (toggleAct) {
      const aid = Number(toggleAct.dataset.toggleAct);
      if (state.expandedActs.has(aid)) state.expandedActs.delete(aid);
      else state.expandedActs.add(aid);
      const det = $(`#act-det-${aid}`);
      if (det) det.hidden = !state.expandedActs.has(aid);
      _sig.activity = "";
      return;
    }

    const restartSrv = e.target.closest("[data-restart-srv]");
    if (restartSrv) {
      const id = restartSrv.dataset.restartSrv;
      toast(`Restarting ${id}...`);
      const res = await api("/api/restart_mcp", { server: id });
      if (res.ok) renderStatus(res);
      toast(res.ok ? `${id} restarted.` : (res.error || "Restart failed"));
      return;
    }
    const removeSrv = e.target.closest("[data-remove-srv]");
    if (removeSrv) {
      const res = await api("/api/servers/remove", { server_id: removeSrv.dataset.removeSrv });
      if (res.ok) renderStatus(res);
      toast(res.ok ? "Server removed." : (res.error || "Remove failed"));
      return;
    }

    const modeBtn = e.target.closest("[data-skill-mode]");
    if (modeBtn) {
      const res = await api("/api/skills/toggle", { id: modeBtn.dataset.id, mode: modeBtn.dataset.skillMode });
      if (res.ok) { state.skills = res.skills; renderSkills(); toast("Skill mode updated."); }
      return;
    }
    const editSkill = e.target.closest("[data-edit-skill]");
    if (editSkill) {
      const sk = state.skills.find((x) => x.id === editSkill.dataset.editSkill);
      if (sk) openSkillModal(sk);
      return;
    }
    const expSkill = e.target.closest("[data-export-skill]");
    if (expSkill) {
      const sk = state.skills.find((x) => x.id === expSkill.dataset.exportSkill);
      if (sk) exportSkillMarkdown(sk);
      return;
    }
    const delSkill = e.target.closest("[data-del-skill]");
    if (delSkill) {
      const res = await api("/api/skills/delete", { id: delSkill.dataset.delSkill });
      if (res.ok) { state.skills = res.skills; renderSkills(); toast("Skill deleted."); }
      else toast(res.error || "Could not delete skill");
      return;
    }

    const copyStarter = e.target.closest("[data-copy-prompt]");
    if (copyStarter) {
      const idx = Number(copyStarter.dataset.copyPrompt);
      const list = (state.status && state.status.starterPrompts) || [];
      if (list[idx]) copyText(list[idx].text, "Prompt copied — paste into any AI chat!");
      return;
    }
    const copyCustom = e.target.closest("[data-copy-custom]");
    if (copyCustom) {
      const list = (state.status && state.status.settings && state.status.settings.customPrompts) || [];
      const item = list.find((x) => x.id === copyCustom.dataset.copyCustom);
      if (item) copyText(item.text, "Prompt copied!");
      return;
    }
    const delCustom = e.target.closest("[data-del-custom]");
    if (delCustom) {
      const res = await api("/api/prompts/delete", { id: delCustom.dataset.delCustom });
      if (res && res.ok && state.status) {
        state.status.settings = res.settings;
        renderPrompts(state.status.starterPrompts || [], res.customPrompts || []);
        toast("Prompt deleted.");
      }
      return;
    }

    const copyTool = e.target.closest("[data-copy-tool]");
    if (copyTool) {
      const name = copyTool.dataset.copyTool;
      copyText(`{"command": "${name}", "params": {}}`, `Copied ${name} snippet`);
      return;
    }

    const sw = e.target.closest("[data-accent-pick]");
    if (sw) {
      const accent = sw.dataset.accentPick;
      const res = await api("/api/settings", { accentTheme: accent });
      if (res && res.ok && state.status) state.status.settings = res.settings;
      applyTheme({ accentTheme: accent, liquidGlass: state.liquidGlass, liquidBackdrop: state.backdrop, glassStyle: state.glass, ambientMotion: state.motion });
      toast(`Accent theme: ${accent}`);
      return;
    }

    const bd = e.target.closest("[data-backdrop-pick]");
    if (bd) {
      const liquidBackdrop = bd.dataset.backdropPick;
      const res = await api("/api/settings", { liquidGlass: true, liquidBackdrop });
      if (res && res.ok && state.status) state.status.settings = res.settings;
      $("#set-liquid-glass").checked = true;
      applyTheme({ accentTheme: state.accent, liquidGlass: true, liquidBackdrop, glassStyle: state.glass, ambientMotion: state.motion });
      toast(`Liquid backdrop: ${liquidBackdrop}`);
      return;
    }

    const gs = e.target.closest("[data-glass-pick]");
    if (gs) {
      const glassStyle = gs.dataset.glassPick;
      const res = await api("/api/settings", { glassStyle });
      if (res && res.ok && state.status) state.status.settings = res.settings;
      applyTheme({ accentTheme: state.accent, liquidGlass: state.liquidGlass, liquidBackdrop: state.backdrop, glassStyle, ambientMotion: state.motion });
      toast(`Glass style: ${glassStyle}`);
      return;
    }

    const pMod = e.target.closest("[data-preview-mod]");
    if (pMod) {
      const m = (state.modules || []).find((x) => x.id === pMod.dataset.previewMod);
      if (m) openModuleModal(m);
      return;
    }
    const cMod = e.target.closest("[data-copy-mod]");
    if (cMod) {
      const m = (state.modules || []).find((x) => x.id === cMod.dataset.copyMod);
      if (m) copyText(m.code || "", `Copied ${m.id}.luau`);
      return;
    }
    const aiMod = e.target.closest("[data-ai-mod]");
    if (aiMod) {
      const m = (state.modules || []).find((x) => x.id === aiMod.dataset.aiMod);
      if (m) copyText(`Call {"command": "get_luau_module", "params": {"module_id": "${m.id}"}} first, install it cleanly (${m.context}), and wire it into the project.`, `Copied AI prompt for ${m.id}.luau`);
      return;
    }

    const sgBtn = e.target.closest("[data-style-genre]");
    if (sgBtn) {
      state.selectedGenre = sgBtn.dataset.styleGenre;
      renderStylePills();
      renderStyleTokens();
      return;
    }

    const recBtn = e.target.closest("[data-copy-rec]");
    if (recBtn) {
      const sym = recBtn.dataset.copyRec;
      copyText(`Call {"command": "diagnose_bug", "params": {"query": "${sym}"}} first, then follow Probe -> Repair -> Retest against our live Studio place.`, `Copied debug prompt for '${sym}'`);
      return;
    }

    const cMem = e.target.closest("[data-copy-mem]");
    if (cMem) {
      const item = (state.memory || []).find((x) => x.id === cMem.dataset.copyMem);
      if (item) copyText(`[${item.project}] (${item.kind}) ${item.key}: ${item.value}`, "Memory entry copied.");
      return;
    }
    const dMem = e.target.closest("[data-del-mem]");
    if (dMem) {
      const res = await api("/api/toolkit/memory/delete", { id: dMem.dataset.delMem });
      if (res && res.ok) {
        state.memory = res.records || [];
        renderMemoryList();
        tick();
        toast("Memory entry deleted.");
      }
      return;
    }
  });

  document.addEventListener("change", async (e) => {
    const toggle = e.target.closest("[data-toggle-skill]");
    if (toggle) {
      const res = await api("/api/skills/toggle", { id: toggle.dataset.toggleSkill, enabled: toggle.checked });
      if (res.ok) { state.skills = res.skills; renderSkills(); tick(); }
    }
  });

  // Filters & searches
  $$("#prov-filters .filter-pill").forEach((b) => {
    b.addEventListener("click", () => {
      $$("#prov-filters .filter-pill").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.provFilter = b.dataset.pcat;
      if (state.status) renderProviders(state.status.providers || [], (state.status.settings && state.status.settings.favoriteProviders) || []);
    });
  });
  $("#prov-search").addEventListener("input", () => {
    if (state.status) renderProviders(state.status.providers || [], (state.status.settings && state.status.settings.favoriteProviders) || []);
  });

  $$("#activity-filters .filter-pill").forEach((b) => {
    b.addEventListener("click", () => {
      $$("#activity-filters .filter-pill").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.actFilter = b.dataset.af;
      renderActivity();
    });
  });
  $("#btn-export-activity").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify(state.activity, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `zeroscript-activity-${Date.now()}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    toast("Activity exported as JSON.");
  });
  $("#activity-search").addEventListener("input", renderActivity);

  $("#set-liquid-glass").addEventListener("change", async (e) => {
    const liquidGlass = e.target.checked;
    const res = await api("/api/settings", { liquidGlass });
    if (res && res.ok && state.status) state.status.settings = res.settings;
    applyTheme({ accentTheme: state.accent, liquidGlass, liquidBackdrop: state.backdrop, glassStyle: state.glass, ambientMotion: state.motion });
    toast(`Liquid Glass ${liquidGlass ? "enabled" : "disabled"}.`);
  });

  $$("#skill-filters .filter-pill").forEach((b) => {
    b.addEventListener("click", () => {
      $$("#skill-filters .filter-pill").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.skillFilter = b.dataset.cat;
      renderSkills();
    });
  });
  $("#skill-search").addEventListener("input", renderSkills);

  // Import Markdown Skill
  $("#btn-import-skill").addEventListener("click", () => $("#skill-import-file").click());
  $("#skill-import-file").addEventListener("change", async (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    const raw = await file.text();
    const baseName = file.name.replace(/\.(md|markdown|txt)$/i, "");
    let name = baseName, category = "Custom", tagline = "", mode = "auto", content = raw.trim();
    if (raw.startsWith("---\n")) {
      const end = raw.indexOf("\n---\n", 4);
      if (end !== -1) {
        const fm = raw.slice(4, end);
        content = raw.slice(end + 5).trim();
        for (const line of fm.split("\n")) {
          const i = line.indexOf(":");
          if (i === -1) continue;
          const k = line.slice(0, i).trim().toLowerCase();
          const v = line.slice(i + 1).trim().replace(/^["']|["']$/g, "");
          if (k === "name" && v) name = v;
          if (k === "category" && v) category = v;
          if (k === "tagline" && v) tagline = v;
          if (k === "mode" && (v === "auto" || v === "always")) mode = v;
        }
      }
    }
    const res = await api("/api/skills/save", { name, category, tagline, mode, content });
    e.target.value = "";
    if (res && res.ok) {
      state.skills = res.skills || [];
      renderSkills();
      toast(`Imported skill: ${res.skill.name}`);
    } else {
      toast((res && res.error) || "Import failed");
    }
  });

  // Modals
  $("#btn-new-skill").addEventListener("click", () => openSkillModal(null));
  $("#skill-modal-close").addEventListener("click", () => { $("#skill-modal").hidden = true; });
  $("#skill-modal-cancel").addEventListener("click", () => { $("#skill-modal").hidden = true; });
  $("#skill-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await api("/api/skills/save", {
      id: $("#sk-id").value.trim() || state.editingId,
      name: $("#sk-name").value.trim(),
      category: $("#sk-cat").value,
      mode: $("#sk-mode").value,
      tagline: $("#sk-tagline").value.trim(),
      content: $("#sk-content").value,
    });
    if (res.ok) {
      state.skills = res.skills;
      renderSkills();
      $("#skill-modal").hidden = true;
      toast("Skill saved and synced to extensions.");
    } else {
      $("#skill-form-msg").textContent = res.error || "Failed to save";
      $("#skill-form-msg").classList.add("err");
    }
  });

  $("#btn-new-prompt").addEventListener("click", () => {
    $("#pr-title").value = "";
    $("#pr-cat").value = "Custom";
    $("#pr-text").value = "";
    $("#prompt-form-msg").textContent = "";
    $("#prompt-modal").hidden = false;
  });
  $("#prompt-modal-close").addEventListener("click", () => { $("#prompt-modal").hidden = true; });
  $("#prompt-modal-cancel").addEventListener("click", () => { $("#prompt-modal").hidden = true; });
  $("#prompt-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await api("/api/prompts/save", {
      title: $("#pr-title").value.trim(),
      category: $("#pr-cat").value.trim() || "Custom",
      text: $("#pr-text").value,
    });
    if (res && res.ok) {
      if (state.status) state.status.settings = res.settings;
      renderPrompts((state.status && state.status.starterPrompts) || [], res.customPrompts || []);
      $("#prompt-modal").hidden = true;
      toast("Prompt saved to library.");
    } else {
      $("#prompt-form-msg").textContent = (res && res.error) || "Failed to save";
    }
  });

  // Global Prompt Form
  $("#global-prompt-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await api("/api/settings", { globalPrompt: $("#global-prompt-input").value });
    if (res && res.ok) {
      if (state.status) state.status.settings = res.settings;
      $("#global-prompt-msg").textContent = "Synced to all 12 AIs.";
      toast("Global instructions synced.");
      setTimeout(() => { $("#global-prompt-msg").textContent = ""; }, 2600);
    }
  });
  $("#btn-clear-global-prompt").addEventListener("click", async () => {
    $("#global-prompt-input").value = "";
    const res = await api("/api/settings", { globalPrompt: "" });
    if (res && res.ok && state.status) state.status.settings = res.settings;
    toast("Global instructions cleared.");
  });

  // Add MCP Server Form
  $("#add-server-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = $("#add-server-msg");
    msg.classList.remove("err");
    msg.textContent = "Connecting...";
    let env = null;
    const rawEnv = $("#srv-env").value.trim();
    if (rawEnv) {
      try { env = JSON.parse(rawEnv); } catch {
        msg.textContent = "Invalid Env JSON";
        msg.classList.add("err");
        return;
      }
    }
    const res = await api("/api/servers/add", {
      server_id: $("#srv-id").value.trim(),
      command: $("#srv-cmd").value.trim(),
      args: $("#srv-args").value.trim(),
      env,
    });
    if (res.ok) {
      renderStatus(res);
      $("#add-server-form").reset();
      msg.textContent = "Server connected.";
    } else {
      msg.textContent = res.error || "Failed to add server";
      msg.classList.add("err");
    }
  });

  $("#tool-search").addEventListener("input", () => {
    if (state.status) renderConnections(state.status.servers || [], state.status.tools || []);
  });

  // Settings Form
  document.addEventListener("click", (e) => {
    if (e.target && e.target.closest && e.target.closest(".btn-primary, .btn-outline, .filter-pill, .swatch, .preset-btn, .hdr-btn, .pinned-chip, .fav-btn, .winbar-btn")) {
      playUiSound("tap");
    }
  }, true);

  $("#settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const soundEnabled = $("#set-sound") ? $("#set-sound").checked : state.soundEnabled;
    const res = await api("/api/settings", {
      userName: $("#set-username").value.trim(),
      liquidGlass: $("#set-liquid-glass").checked,
      liquidBackdrop: state.backdrop,
      glassStyle: state.glass,
      soundEnabled,
      ambientMotion: $("#set-motion").checked,
      minimizeToTray: $("#set-tray").checked,
      autoOpenWindow: $("#set-autoopen").checked,
      discordRpc: $("#set-discord-rpc") ? $("#set-discord-rpc").checked : true,
      discordClientId: ($("#set-discord-id") ? $("#set-discord-id").value.trim() : "") || "1577993300651147264",
      discordLogo: ($("#set-discord-logo") ? $("#set-discord-logo").value.trim() : "") || "https://raw.githubusercontent.com/alihsgsy272828xh/AstroX/main/brand.png",
      accentTheme: state.accent,
    });
    if (res.ok) {
      if (state.status) state.status.settings = res.settings;
      syncSoundUi(soundEnabled);
      playUiSound("success");
      renderStatus(state.status);
      $("#settings-msg").textContent = "Saved.";
      toast("Preferences saved.");
      setTimeout(() => { $("#settings-msg").textContent = ""; }, 2400);
    }
  });

  $("#btn-open-logs").addEventListener("click", () => { $("#logs-drawer").hidden = false; loadLogs(); });
  $("#btn-close-logs").addEventListener("click", () => { $("#logs-drawer").hidden = true; });
  $("#logs-filter").addEventListener("input", renderLogs);
  $("#btn-copy-logs").addEventListener("click", () => {
    const text = state.logs.map((l) => `${l.ts} ${l.msg}`).join("\n");
    copyText(text, "Logs copied.");
  });

  async function quitApp() {
    await api("/api/quit", {});
    toast("ZeroScript stopped.");
    setTimeout(() => window.close(), 300);
  }
  $("#btn-quit-side").addEventListener("click", quitApp);
  $("#btn-quit-settings").addEventListener("click", quitApp);

  // ── Boot, Functional Preloader & Polling ──────────────────────────────
  function finishSplash() {
    const splash = $("#zs-splash");
    document.documentElement.removeAttribute("data-booting");
    if (splash && !splash.classList.contains("is-done")) {
      splash.classList.add("is-done");
      setTimeout(() => { try { splash.hidden = true; } catch {} }, 320);
    }
    window.ZSWorkspace?.choreograph($("#view-home"));
  }

  function preloadProviderLogos() {
    const urls = Object.values(globalThis.ZS_LOGOS || {});
    return Promise.all(urls.map((src) => new Promise((resolve) => {
      try {
        const img = new Image();
        img.onload = img.onerror = () => resolve();
        img.src = src;
        if (typeof img.decode === "function") img.decode().then(resolve, resolve);
      } catch {
        resolve();
      }
    })));
  }

  async function tick() {
    try {
      const s = await api("/api/status");
      renderStatus(s);
      await loadLogs();
      if ($("#view-activity").classList.contains("active")) await loadActivity();
    } catch {}
  }

  async function bootWorkspace() {
    const bootStart = performance.now();
    const MIN_BOOT_MS = 5000;
    const failsafe = setTimeout(finishSplash, 9500);
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    const fill = $("#zs-splash-fill");
    let targetPct = 8;
    let shownPct = 4;
    let rafActive = true;
    const pump = () => {
      if (!rafActive) return;
      const timePct = Math.min(97, 6 + ((performance.now() - bootStart) / MIN_BOOT_MS) * 91);
      const goal = Math.max(targetPct, Math.min(targetPct + 12, timePct));
      shownPct += (goal - shownPct) * 0.14;
      if (goal >= 99.5 && shownPct > 98.8) shownPct = 100;
      if (fill) fill.style.width = `${shownPct.toFixed(2)}%`;
      requestAnimationFrame(pump);
    };
    requestAnimationFrame(pump);
    const step = (pct, label, meta) => {
      targetPct = pct;
      const stepEl = $("#zs-splash-step");
      const metaEl = $("#zs-splash-meta");
      if (stepEl && label) stepEl.textContent = label;
      if (metaEl && meta !== undefined) metaEl.textContent = meta;
    };
    const paceTo = async (minMs) => {
      const need = minMs - (performance.now() - bootStart);
      if (need > 16) await wait(need);
    };

    try {
      step(18, "Starting local bridge & checking Studio…", "Connecting to desktop service & settings");
      let status = null;
      for (let i = 0; i < 6; i++) {
        try {
          status = await api("/api/status");
          if (status && status.ok) break;
        } catch {}
        await wait(150);
      }
      if (status && status.ok) renderStatus(status);
      await paceTo(950);

      step(42, "Preparing AI providers & icons…", "Decoding provider badges & workspace fonts");
      await Promise.all([
        preloadProviderLogos(),
        (document.fonts && document.fonts.ready) ? document.fonts.ready.catch(() => {}) : Promise.resolve(),
      ]);
      await paceTo(2000);

      step(64, "Loading skills & playbooks…", "Warming skill cards & presets");
      await loadSkills().catch(() => {});
      await paceTo(3100);

      step(82, "Preparing tools, debugger & modules…", "Loading Luau analyzer, modules, styles & logs");
      await Promise.all([
        loadToolkitSummary().catch(() => {}),
        loadLogs().catch(() => {}),
        loadChatProfiles().catch(() => {}),
        loadAudioLabConfig().catch(() => {}),
      ]);
      await paceTo(4050);

      step(94, "Running workspace health & diagnostics…", "Warming MCP connections & GPU layers");
      await api("/api/diagnostics").then((d) => { if (d && d.ok) state.diagnostics = d; }).catch(() => {});
      await paceTo(MIN_BOOT_MS - 240);

      const toolCount = (state.status && state.status.tools && state.status.tools.length) || 0;
      const skillCount = (state.skills && state.skills.length) || 0;
      targetPct = 100;
      step(100, "Workspace ready", `${toolCount} tools · ${skillCount} skills loaded`);
      if (fill) fill.style.width = "100%";
      await wait(240);
    } finally {
      rafActive = false;
      clearTimeout(failsafe);
      finishSplash();
      setInterval(tick, 2500);
    }
  }

  // ── Studio Chat (Custom Providers, Quick Switch & Auto Commands) ─────
  const CHAT_THREADS_KEY = "zs_chat_threads_v1";
  const CHAT_PRESETS = [
    { id: "openai", name: "OpenAI", proto: "openai", sub: "api.openai.com", url: "https://api.openai.com/v1", models: ["gpt-4.1", "gpt-4.1-mini", "o4-mini"] },
    { id: "openrouter", name: "OpenRouter", proto: "openai", sub: "100+ models", url: "https://openrouter.ai/api/v1", models: ["anthropic/claude-sonnet-4", "openai/gpt-4.1", "google/gemini-2.5-flash"] },
    { id: "groq", name: "Groq", proto: "openai", sub: "Ultra-fast LPU", url: "https://api.groq.com/openai/v1", models: ["llama-3.3-70b-versatile", "qwen/qwen3-32b"] },
    { id: "deepseek", name: "DeepSeek", proto: "openai", sub: "api.deepseek.com", url: "https://api.deepseek.com/v1", models: ["deepseek-chat", "deepseek-reasoner"] },
    { id: "anthropic", name: "Anthropic", proto: "anthropic", sub: "Claude Messages", url: "https://api.anthropic.com/v1", models: ["claude-sonnet-4-20250514", "claude-3-5-haiku-20241022"] },
    { id: "gemini", name: "Gemini", proto: "gemini", sub: "Google AI Studio", url: "https://generativelanguage.googleapis.com/v1beta", models: ["gemini-2.5-flash", "gemini-2.5-pro"] },
    { id: "ollama", name: "Ollama", proto: "openai", sub: "Local 11434", url: "http://localhost:11434/v1", models: ["qwen2.5-coder:7b", "llama3.2"] },
    { id: "custom", name: "Custom URL", proto: "openai", sub: "Any OpenAI/proxy", url: "", models: [] },
  ];

  function loadStoredThreads() {
    try {
      const raw = JSON.parse(localStorage.getItem(CHAT_THREADS_KEY) || "null");
      if (raw && Array.isArray(raw.threads) && raw.threads.length) {
        state.chat.threads = raw.threads.slice(0, 12);
        state.chat.activeThreadId = state.chat.threads.some((t) => t.id === raw.activeThreadId)
          ? raw.activeThreadId
          : state.chat.threads[0].id;
        return;
      }
    } catch {}
    const fresh = { id: `t_${Date.now()}`, title: "New Chat", messages: [] };
    state.chat.threads = [fresh];
    state.chat.activeThreadId = fresh.id;
  }

  function saveStoredThreads() {
    try {
      const trimmed = state.chat.threads.slice(0, 12).map((t) => ({
        id: t.id,
        title: t.title,
        messages: (t.messages || []).slice(-40).map((m) => ({
          role: m.role,
          content: m.content || "",
          modelLabel: m.modelLabel || "",
          toolSteps: (m.toolSteps || []).map((st) => ({
            id: st.id,
            name: st.name,
            argsPreview: st.argsPreview,
            status: st.status === "run" ? "ok" : st.status,
            ms: st.ms || 0,
            resultPreview: st.resultPreview || "",
          })),
          isCompact: !!m.isCompact,
          compactedCount: m.compactedCount || 0,
          savedChars: m.savedChars || 0,
          error: m.error || "",
        })),
      }));
      localStorage.setItem(CHAT_THREADS_KEY, JSON.stringify({
        activeThreadId: state.chat.activeThreadId,
        threads: trimmed,
      }));
    } catch {}
  }

  function currentThread() {
    let t = state.chat.threads.find((x) => x.id === state.chat.activeThreadId);
    if (!t) {
      t = { id: `t_${Date.now()}`, title: "New Chat", messages: [] };
      state.chat.threads.unshift(t);
      state.chat.activeThreadId = t.id;
    }
    return t;
  }

  function activeProfile() {
    return state.chat.profiles.find((p) => p.id === state.chat.activeProfileId) || state.chat.profiles[0] || null;
  }

  async function loadChatProfiles() {
    const res = await api("/api/chat/profiles", { action: "get" });
    if (res && res.ok) {
      state.chat.profiles = res.profiles || [];
      state.chat.activeProfileId = res.activeProfileId || (state.chat.profiles[0]?.id || "");
      state.chat.activeModel = res.activeModel || (state.chat.profiles[0]?.defaultModel || "");
      state.chat.studioEnabled = res.studioEnabled !== false;
      renderChatBar();
      renderSavedProviders();
    }
  }

  function renderChatBar() {
    const prof = activeProfile();
    const model = state.chat.activeModel || (prof && (prof.defaultModel || (prof.models && prof.models[0]))) || "";
    const lbl = $("#chat-model-label");
    const prv = $("#chat-model-prov");
    if (lbl) lbl.textContent = model || "Add a model to start";
    if (prv) prv.textContent = prof ? prof.name : "Setup";
    const chip = $("#btn-chat-tools");
    if (chip) chip.classList.toggle("active", !!state.chat.studioEnabled);
    const stLbl = $("#chat-studio-label");
    if (stLbl) {
      const tc = (state.status && state.status.tools && state.status.tools.length) || 0;
      stLbl.textContent = !state.chat.studioEnabled
        ? "Commands Paused"
        : tc > 0
          ? `Studio Auto-Active · ${tc} tools`
          : "Commands Auto-Active";
    }
  }

  function renderChatModelMenu() {
    const menu = $("#chat-model-menu");
    if (!menu) return;
    if (!state.chat.profiles.length) {
      menu.innerHTML = `
        <div class="sec-sub" style="padding:10px">No AI providers configured yet.</div>
        <div class="chat-menu-footer">
          <button type="button" class="btn-primary sm" style="width:100%" data-chat-open-modal="new">+ ADD PROVIDER &amp; MODEL</button>
        </div>`;
      return;
    }
    const groups = state.chat.profiles.map((p) => {
      const items = (p.models || []).map((m) => {
        const isActive = p.id === state.chat.activeProfileId && m === state.chat.activeModel;
        return `
          <button type="button" class="chat-menu-item ${isActive ? "active" : ""}" data-pick-model="${esc(m)}" data-pick-prof="${esc(p.id)}">
            <span>${esc(m)}</span>
            ${isActive ? `<span class="tag accent">Active</span>` : ""}
          </button>`;
      }).join("");
      return `
        <div class="chat-menu-group">
          <span>${esc(p.name)}</span>
          <button type="button" class="chat-mini-btn" data-edit-prof="${esc(p.id)}">Edit</button>
        </div>
        ${items}`;
    }).join("");
    menu.innerHTML = `${groups}
      <div class="chat-menu-footer">
        <button type="button" class="btn-outline sm" style="width:100%" data-chat-open-modal="new">+ ADD PROVIDER OR MODEL</button>
      </div>`;
  }

  function renderChatThreads() {
    const strip = $("#chat-thread-strip");
    if (!strip) return;
    if (state.chat.threads.length <= 1 && !(state.chat.threads[0]?.messages?.length)) {
      strip.innerHTML = "";
      return;
    }
    strip.innerHTML = state.chat.threads.map((t) => `
      <button type="button" class="chat-thread-tab ${t.id === state.chat.activeThreadId ? "active" : ""}" data-switch-thread="${esc(t.id)}">
        <span class="tab-t">${esc(t.title || "New Chat")}</span>
        ${state.chat.threads.length > 1 ? `<span class="chat-thread-x" data-close-thread="${esc(t.id)}" title="Close thread">✕</span>` : ""}
      </button>
    `).join("");
  }

  function stripStrayStars(s) {
    return s
      .replace(/\*{3,}/g, "")
      .replace(/\*\*([^\n*]+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[\s(])\*([^*\n]+?)\*(?=[\s.,!?:;)]|$)/g, "$1<em>$2</em>")
      .replace(/\*/g, "");
  }

  function renderInlineMd(raw) {
    let html = "";
    const parts = String(raw || "").split(/(`[^`\n]+`)/g);
    for (let idx = 0; idx < parts.length; idx++) {
      const part = parts[idx];
      if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
        html += `<code>${esc(part.slice(1, -1))}</code>`;
      } else {
        html += stripStrayStars(esc(part));
      }
    }
    return html;
  }

  function formatChatContent(raw) {
    let text = String(raw || "").replace(/\r\n/g, "\n").replace(/"""/g, "").trim();
    if (!text) return "";

    const blocks = [];
    text = text.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
      const token = `\x00CODE${blocks.length}\x00`;
      const cleanCode = code.replace(/\n$/, "");
      blocks.push(`
        <div class="chat-code-wrap">
          <div class="chat-code-bar">
            <span>${esc((lang || "code").toUpperCase())}</span>
            <button type="button" class="chat-mini-btn" data-copy-code="${blocks.length}">Copy</button>
          </div>
          <pre data-code-slot="${blocks.length}">${esc(cleanCode)}</pre>
        </div>`);
      return `\n${token}\n`;
    });

    const lines = text.split("\n");
    const out = [];
    let listOpen = false;
    const closeList = () => { if (listOpen) { out.push("</ul>"); listOpen = false; } };

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) { closeList(); continue; }
      const codeMatch = trimmed.match(/^\x00CODE(\d+)\x00$/);
      if (codeMatch) {
        closeList();
        out.push(blocks[Number(codeMatch[1])] || "");
        continue;
      }
      if (/^[*_-]{3,}$/.test(trimmed)) { closeList(); continue; }
      const h = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (h) {
        closeList();
        const tag = h[1].length <= 3 ? "h3" : "h4";
        out.push(`<${tag}>${renderInlineMd(h[2])}</${tag}>`);
        continue;
      }
      const li = trimmed.match(/^(?:[-*•]|\d+\.)\s+(.+)$/);
      if (li) {
        if (!listOpen) { out.push("<ul>"); listOpen = true; }
        out.push(`<li>${renderInlineMd(li[1])}</li>`);
        continue;
      }
      closeList();
      out.push(`<p>${renderInlineMd(trimmed)}</p>`);
    }
    closeList();
    return out.join("");
  }

  function updateChatCtxMeter() {
    const pill = $("#chat-ctx-pill");
    if (!pill) return;
    const msgs = currentThread().messages || [];
    const chars = msgs.reduce((sum, m) => sum + (m.content ? m.content.length : 0) + ((m.toolSteps || []).length * 140), 0);
    const label = chars >= 1000 ? `~${(chars / 1000).toFixed(1)}k chars` : `${chars} chars`;
    pill.textContent = label;
    pill.classList.toggle("warn", chars >= 28000);
    pill.title = chars >= 28000 ? "Context getting large — click to run /compact" : "Estimated context size — click to run /compact";
  }

  function renderChatMessages() {
    const stream = $("#chat-stream");
    if (!stream) return;
    const nearBottom = (stream.scrollHeight - stream.scrollTop - stream.clientHeight) < 90;
    const thread = currentThread();
    const msgs = thread.messages || [];
    updateChatCtxMeter();

    if (!msgs.length) {
      const prof = activeProfile();
      const starters = [
        { title: "Inspect Studio Place", sub: "Scan Workspace & summarize structure", prompt: "Inspect my current Roblox Studio Workspace and give a brief summary." },
        { title: "Check Console Errors", sub: "Read output logs & fix warnings", prompt: "Check Roblox Studio console output for errors and explain what to fix." },
        { title: "Build Obby Checkpoint", sub: "Glowing pad + clean leaderstats script", prompt: "Create a clean glowing checkpoint stage with Sound + leaderstats Stage counter in Workspace." },
        { title: "Audit Selected Script", sub: "Run 60-gate ZeroScript quality check", prompt: "Find scripts in ServerScriptService and audit them cleanly." },
      ];
      stream.innerHTML = `
        <div class="chat-empty">
          <div class="chat-empty-emblem">
            <img src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI5MzAiIGhlaWdodD0iNzMwIiB2aWV3Qm94PSIxNzAgMjcwIDkzMCA3MzAiPjxwYXRoIGZpbGw9IiNmZmYiIGZpbGwtcnVsZT0iZXZlbm9kZCIgZD0iTTI1NiAyOThMNzAxIDI5OEw2ODIgMzI5TDEwNjUgNTgyTDk0NiA3NjFMNzA5IDYwMEw2NjMgNjY2TDc0NiA3MjJMNzgzIDY3OUw5MzIgNzgyTDc5OCA5NzRMNTg2IDgzMkwyMTcgODMyTDQ3NCA0MDhMMTk5IDQwOFpNNjY1IDM1OEw1MjggNTc3TDYzNyA2NDlMNzAxIDU1Nkw5MzcgNzE3TDEwMjEgNTkwWk01MTEgNjAyTDQyNSA3MzlMNTA5IDczOUw3OTAgOTMwTDg4OCA3ODlMNzg4IDcyMEw3NTEgNzY0WiIvPjwvc3ZnPg==" width="32" height="26" alt="" />
          </div>
          <h3>ZeroScript Studio Chat</h3>
          <p>${prof ? `Connected to <b>${esc(prof.name)}</b> (${esc(state.chat.activeModel || prof.defaultModel)}). Studio commands run automatically — type <code>/</code> for quick shortcuts.` : "Add any OpenAI-compatible, Anthropic, Gemini, or local Ollama endpoint to start building."}</p>
          ${prof ? `<div class="chat-starters">${starters.map((s) => `
            <button type="button" class="chat-starter-card" data-chat-starter="${esc(s.prompt)}">
              <div class="chat-starter-t">${esc(s.title)}</div>
              <div class="chat-starter-s">${esc(s.sub)}</div>
            </button>`).join("")}</div>` : `<button type="button" class="btn-primary" id="btn-empty-add-model">+ ADD YOUR FIRST PROVIDER</button>`}
        </div>`;
      if ($("#chat-scroll-btn")) $("#chat-scroll-btn").hidden = true;
      return;
    }

    stream.innerHTML = msgs.map((m, idx) => {
      if (m.role === "user") {
        return `<div class="chat-msg user"><div class="chat-bubble-user">${esc(m.content)}</div></div>`;
      }
      if (m.isCompact) {
        return `
          <div class="chat-msg assistant">
            <details class="chat-compact-card">
              <summary>
                <span>✦ Context Compacted · ${m.compactedCount || 0} messages → saved ~${Math.max(1, Math.round((m.savedChars || 0) / 1000))}k chars</span>
                <span style="opacity:.7">Click to view summary</span>
              </summary>
              <div class="chat-compact-body chat-ai-body">${formatChatContent(m.content)}</div>
            </details>
          </div>`;
      }
      const stepsHtml = (m.toolSteps || []).length
        ? `<div class="chat-tools-strip">${m.toolSteps.map((st) => `
            <details class="chat-tool-pill ${esc(st.status || "ok")}">
              <summary>${st.status === "run" ? "◌" : st.status === "err" ? "✕" : "✓"} ${esc(st.name)}${st.ms ? ` · ${st.ms}ms` : ""}</summary>
              <div class="chat-tool-detail">${st.argsPreview ? `Args: ${esc(st.argsPreview)}\n\n` : ""}${esc(st.resultPreview || "Running...")}</div>
            </details>`).join("")}</div>`
        : "";
      const isCtxErr = m.error && /context|token|length|too long|413/i.test(m.error);
      const bodyHtml = m.error
        ? `<div class="chat-ai-body" style="color:#fda4af">${esc(m.error)}</div>
           ${!state.chat.busy ? `<div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap">
             ${isCtxErr ? `<button type="button" class="btn-primary sm" data-compact-retry="${idx}">Compact &amp; Continue</button>` : ""}
             <button type="button" class="btn-outline sm" data-retry-chat="${idx}">Retry Turn</button>
           </div>` : ""}`
        : m.thinking && !m.content
          ? `<div class="chat-thinking"><span class="chat-pulse"></span><span>${(m.toolSteps || []).some((s) => s.status === "run") ? "Running Studio command…" : "Thinking…"}</span></div>`
          : `<div class="chat-ai-body">${formatChatContent(m.content)}</div>`;
      return `
        <div class="chat-msg assistant">
          <div class="chat-card-ai">
            <div class="chat-ai-head">
              <div class="chat-ai-who">
                <span class="chat-model-dot"></span>
                <span>${esc(m.modelLabel || state.chat.activeModel || "Studio AI")}</span>
              </div>
              <div class="chat-ai-actions">
                ${m.content ? `<button type="button" class="chat-mini-btn" data-copy-chat="${idx}">Copy</button>` : ""}
              </div>
            </div>
            ${stepsHtml}
            ${bodyHtml}
          </div>
        </div>`;
    }).join("");
    if (nearBottom) {
      stream.scrollTop = stream.scrollHeight;
      if ($("#chat-scroll-btn")) $("#chat-scroll-btn").hidden = true;
    } else if ($("#chat-scroll-btn")) {
      $("#chat-scroll-btn").hidden = false;
    }
  }

  function renderPresetButtons(activeId = "openai") {
    const grid = $("#cp-preset-grid");
    if (!grid) return;
    grid.innerHTML = CHAT_PRESETS.map((p) => `
      <button type="button" class="cp-preset-btn ${p.id === activeId ? "active" : ""}" data-cp-preset="${esc(p.id)}">
        ${esc(p.name)}
        <span class="cp-preset-sub">${esc(p.sub)}</span>
      </button>
    `).join("");
  }

  function renderDraftModels() {
    const box = $("#cp-selected-models");
    if (!box) return;
    const list = state.chat.draftModels || [];
    box.innerHTML = list.map((m) => `
      <button type="button" class="cp-chip" data-cp-remove-model="${esc(m)}" title="Click to remove">${esc(m)} <span>✕</span></button>
    `).join("") || `<span class="sec-sub" style="margin:0">No models added yet — fetch from endpoint or type one above.</span>`;
    renderFetchedGrid();
  }

  function renderFetchedGrid() {
    const wrap = $("#cp-fetched-wrap");
    const grid = $("#cp-fetched-grid");
    if (!wrap || !grid) return;
    const all = state.chat.fetchedModels || [];
    wrap.hidden = !all.length;
    if (!all.length) return;
    const q = ($("#cp-model-search")?.value || "").trim().toLowerCase();
    const filtered = (q ? all.filter((m) => m.toLowerCase().includes(q)) : all).slice(0, 80);
    const chosen = new Set(state.chat.draftModels || []);
    grid.innerHTML = filtered.map((m) => `
      <button type="button" class="cp-fetched-btn ${chosen.has(m) ? "selected" : ""}" data-cp-toggle-model="${esc(m)}">${chosen.has(m) ? "✓ " : "+ "}${esc(m)}</button>
    `).join("") || `<span class="sec-sub">No matching models.</span>`;
  }

  function renderSavedProviders() {
    const wrap = $("#cp-saved-wrap");
    const list = $("#cp-saved-list");
    if (!wrap || !list) return;
    const profiles = state.chat.profiles || [];
    wrap.hidden = !profiles.length;
    list.innerHTML = profiles.map((p) => `
      <div class="cp-saved-row">
        <div>
          <div style="font-weight:700;font-size:12.5px">${esc(p.name)} <span class="tag">${esc(p.kind)}</span></div>
          <div class="cp-saved-meta">${esc(p.baseUrl)} · ${(p.models || []).length} model(s)</div>
        </div>
        <div class="form-actions">
          <button type="button" class="btn-outline sm" data-edit-prof="${esc(p.id)}">EDIT</button>
          <button type="button" class="btn-outline sm" data-del-prof="${esc(p.id)}">DELETE</button>
        </div>
      </div>
    `).join("");
  }

  function openProviderModal(profileId = null) {
    const prof = profileId ? state.chat.profiles.find((p) => p.id === profileId) : null;
    $("#cp-form-msg").textContent = "";
    $("#cp-form-msg").classList.remove("err");
    $("#cp-modal-title").textContent = prof ? `Edit ${prof.name}` : "Add Provider & Models";
    state.chat.fetchedModels = [];
    if (prof) {
      $("#cp-id").value = prof.id;
      $("#cp-name").value = prof.name || "";
      $("#cp-proto").value = prof.kind || "openai";
      $("#cp-kind").value = prof.kind || "openai";
      $("#cp-base-url").value = prof.baseUrl || "";
      $("#cp-api-key").value = prof.apiKey || "";
      state.chat.draftModels = [...(prof.models || [])];
      renderPresetButtons("");
    } else {
      const def = CHAT_PRESETS[0];
      $("#cp-id").value = "";
      $("#cp-name").value = def.name;
      $("#cp-proto").value = def.proto;
      $("#cp-kind").value = def.proto;
      $("#cp-base-url").value = def.url;
      $("#cp-api-key").value = "";
      state.chat.draftModels = [...def.models];
      renderPresetButtons(def.id);
    }
    $("#cp-model-input").value = "";
    renderDraftModels();
    renderSavedProviders();
    $("#chat-provider-modal").hidden = false;
  }

  function setChatBusy(busy) {
    state.chat.busy = busy;
    const sendBtn = $("#btn-chat-send");
    const stopBtn = $("#btn-chat-stop");
    if (sendBtn) sendBtn.hidden = busy;
    if (stopBtn) stopBtn.hidden = !busy;
  }

  async function runChatPrompt(promptText) {
    const cleanPrompt = String(promptText || "").trim();
    if (!cleanPrompt || state.chat.busy) return;
    const prof = activeProfile();
    const model = state.chat.activeModel || (prof && (prof.defaultModel || (prof.models && prof.models[0]))) || "";
    if (!prof || !model) {
      openProviderModal(null);
      toast("Add a provider & model first.");
      return;
    }

    const thread = currentThread();
    if (!thread.messages.length) {
      thread.title = cleanPrompt.slice(0, 34) + (cleanPrompt.length > 34 ? "…" : "");
    }
    thread.messages.push({ role: "user", content: cleanPrompt });
    const aiMsg = { role: "assistant", content: "", modelLabel: `${prof.name} · ${model}`, toolSteps: [], thinking: true, error: "" };
    thread.messages.push(aiMsg);
    renderChatThreads();
    renderChatMessages();

    // Build LLM conversation window from prior completed messages + current prompt
    const llmHistory = [];
    for (let i = 0; i < thread.messages.length - 1; i++) {
      const m = thread.messages[i];
      if (!m.error && (m.content || "").trim()) {
        if (m.isCompact) {
          llmHistory.push({ role: "user", content: `[Earlier Conversation Summary]\n${m.content}` });
        } else {
          llmHistory.push({ role: m.role, content: m.content });
        }
      }
    }

    state.chat.abortRequested = false;
    setChatBusy(true);

    try {
      let emptyRecoveries = 0;
      let lengthContinuations = 0;
      const MAX_STEPS = 32;
      for (let step = 0; step < MAX_STEPS; step++) {
        if (state.chat.abortRequested) break;
        const turnRes = await api("/api/chat/turn", {
          profileId: prof.id,
          model,
          useTools: state.chat.studioEnabled !== false,
          messages: llmHistory,
        });
        if (state.chat.abortRequested) break;
        if (!turnRes || !turnRes.ok) {
          aiMsg.error = (turnRes && turnRes.error) || "Request failed";
          break;
        }

        const tcs = Array.isArray(turnRes.toolCalls) ? turnRes.toolCalls : [];
        const replyChunk = (turnRes.text || "").trim();
        if (!tcs.length) {
          if (replyChunk) {
            aiMsg.content = aiMsg.content ? `${aiMsg.content}\n\n${replyChunk}` : replyChunk;
            if (turnRes.truncated && lengthContinuations < 2) {
              lengthContinuations++;
              llmHistory.push({ role: "assistant", content: replyChunk });
              llmHistory.push({ role: "user", content: "Continue concisely from where you left off." });
              renderChatMessages();
              continue;
            }
            break;
          }
          // Model returned empty response after running commands: prompt one brief wrap-up without tools
          if (aiMsg.toolSteps.length > 0 && emptyRecoveries < 1) {
            emptyRecoveries++;
            const wrapRes = await api("/api/chat/turn", {
              profileId: prof.id,
              model,
              useTools: false,
              messages: [...llmHistory, { role: "user", content: "Summarize what you completed in 1-2 short sentences." }],
            }).catch(() => null);
            aiMsg.content = (wrapRes && wrapRes.ok && (wrapRes.text || "").trim()) || "Completed the Studio commands.";
            break;
          }
          if (emptyRecoveries < 1) {
            emptyRecoveries++;
            continue;
          }
          aiMsg.error = "Model returned an empty response.";
          break;
        }

        if (replyChunk) {
          aiMsg.content = aiMsg.content ? `${aiMsg.content}\n\n${replyChunk}` : replyChunk;
        }
        llmHistory.push({ role: "assistant", content: replyChunk, toolCalls: tcs });
        for (const tc of tcs) {
          if (state.chat.abortRequested) break;
          const argsObj = tc.arguments && typeof tc.arguments === "object" ? tc.arguments : {};
          const stepEntry = {
            id: tc.id,
            name: tc.name,
            argsPreview: JSON.stringify(argsObj).slice(0, 220),
            status: "run",
            ms: 0,
            resultPreview: "",
          };
          aiMsg.toolSteps.push(stepEntry);
          renderChatMessages();

          const t0 = performance.now();
          const toolRes = await api("/api/chat/tool", { name: tc.name, arguments: argsObj });
          stepEntry.ms = Math.round(performance.now() - t0);
          stepEntry.status = toolRes && toolRes.ok ? "ok" : "err";
          const outText = (toolRes && (toolRes.ok ? toolRes.text : toolRes.error || toolRes.text)) || "No output";
          stepEntry.resultPreview = String(outText).slice(0, 1200);
          renderChatMessages();

          llmHistory.push({
            role: "tool",
            toolCallId: tc.id || "tool_1",
            name: tc.name,
            fromFallback: !!tc.fromFallback,
            content: String(outText).slice(0, 16000),
          });
        }
        if (step === MAX_STEPS - 1 && !aiMsg.error) {
          const wrapRes = await api("/api/chat/turn", {
            profileId: prof.id,
            model,
            useTools: false,
            messages: [...llmHistory, { role: "user", content: "Summarize progress cleanly in 1-2 short sentences." }],
          }).catch(() => null);
          if (wrapRes && wrapRes.ok && (wrapRes.text || "").trim()) {
            aiMsg.content = (wrapRes.text || "").trim();
          } else if (!aiMsg.content) {
            aiMsg.content = `Completed ${aiMsg.toolSteps.length} Studio commands.`;
          }
        }
      }
    } catch (err) {
      aiMsg.error = String(err && err.message ? err.message : err || "Request error");
    } finally {
      aiMsg.thinking = false;
      if (!aiMsg.content && !aiMsg.error) {
        aiMsg.content = state.chat.abortRequested
          ? (aiMsg.toolSteps.length ? "Stopped after running Studio commands." : "Stopped.")
          : (aiMsg.toolSteps.length ? "Done." : "");
      }
      setChatBusy(false);
      renderChatMessages();
      saveStoredThreads();
      tick();
    }
  }

  // Chat Event Bindings
  loadStoredThreads();
  $("#chat-model-btn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    const menu = $("#chat-model-menu");
    if (!menu) return;
    if (menu.hidden) { renderChatModelMenu(); menu.hidden = false; }
    else menu.hidden = true;
  });
  document.addEventListener("click", (e) => {
    const menu = $("#chat-model-menu");
    if (menu && !menu.hidden && !e.target.closest("#chat-model-wrap")) {
      menu.hidden = true;
    }
  });
  $("#btn-open-add-model")?.addEventListener("click", () => openProviderModal(null));
  $("#cp-modal-close")?.addEventListener("click", () => { $("#chat-provider-modal").hidden = true; });
  $("#cp-modal-cancel")?.addEventListener("click", () => { $("#chat-provider-modal").hidden = true; });
  $("#btn-cp-eye")?.addEventListener("click", () => {
    const inp = $("#cp-api-key");
    if (!inp) return;
    const isPw = inp.type === "password";
    inp.type = isPw ? "text" : "password";
    $("#btn-cp-eye").textContent = isPw ? "HIDE" : "VIEW";
  });
  $("#cp-proto")?.addEventListener("change", (e) => { $("#cp-kind").value = e.target.value; });
  $("#btn-cp-add-model")?.addEventListener("click", () => {
    const inp = $("#cp-model-input");
    const val = (inp?.value || "").trim();
    if (!val) return;
    if (!state.chat.draftModels.includes(val)) state.chat.draftModels.push(val);
    inp.value = "";
    renderDraftModels();
  });
  $("#cp-model-input")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); $("#btn-cp-add-model").click(); }
  });
  $("#cp-model-search")?.addEventListener("input", renderFetchedGrid);
  $("#btn-cp-fetch")?.addEventListener("click", async () => {
    const msg = $("#cp-form-msg");
    msg.classList.remove("err");
    msg.textContent = "Fetching models...";
    const res = await api("/api/chat/models", {
      profileId: $("#cp-id").value.trim(),
      kind: $("#cp-proto").value,
      baseUrl: $("#cp-base-url").value.trim(),
      apiKey: $("#cp-api-key").value.trim(),
    });
    if (res && res.ok) {
      state.chat.fetchedModels = res.models || [];
      renderFetchedGrid();
      msg.textContent = `Loaded ${state.chat.fetchedModels.length} model(s).`;
    } else {
      msg.classList.add("err");
      msg.textContent = (res && res.error) || "Could not fetch models";
    }
  });
  $("#cp-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const typed = ($("#cp-model-input")?.value || "").trim();
    if (typed && !state.chat.draftModels.includes(typed)) {
      state.chat.draftModels.push(typed);
      $("#cp-model-input").value = "";
    }
    const msg = $("#cp-form-msg");
    msg.classList.remove("err");
    const res = await api("/api/chat/profiles", {
      action: "save",
      select: true,
      profile: {
        id: $("#cp-id").value.trim(),
        name: $("#cp-name").value.trim(),
        kind: $("#cp-proto").value,
        baseUrl: $("#cp-base-url").value.trim(),
        apiKey: $("#cp-api-key").value.trim(),
        models: state.chat.draftModels,
        defaultModel: state.chat.draftModels[0] || "",
      },
    });
    if (res && res.ok) {
      state.chat.profiles = res.profiles || [];
      state.chat.activeProfileId = res.activeProfileId || "";
      state.chat.activeModel = res.activeModel || "";
      renderChatBar();
      renderChatMessages();
      $("#chat-provider-modal").hidden = true;
      toast(`Active model: ${state.chat.activeModel}`);
    } else {
      msg.classList.add("err");
      msg.textContent = (res && res.error) || "Failed to save provider";
    }
  });

  $("#btn-chat-tools")?.addEventListener("click", async () => {
    const next = !state.chat.studioEnabled;
    state.chat.studioEnabled = next;
    renderChatBar();
    await api("/api/chat/profiles", { action: "studio", enabled: next });
    toast(next ? "Studio commands enabled." : "Studio commands paused.");
  });
  $("#btn-chat-new")?.addEventListener("click", () => {
    if (state.chat.busy) return;
    const t = { id: `t_${Date.now()}`, title: "New Chat", messages: [] };
    state.chat.threads.unshift(t);
    state.chat.activeThreadId = t.id;
    saveStoredThreads();
    renderChatThreads();
    renderChatMessages();
    $("#chat-input")?.focus();
  });
  $("#btn-chat-clear")?.addEventListener("click", () => {
    if (state.chat.busy) return;
    const t = currentThread();
    t.messages = [];
    t.title = "New Chat";
    saveStoredThreads();
    renderChatThreads();
    renderChatMessages();
  });
  $("#btn-chat-stop")?.addEventListener("click", () => {
    state.chat.abortRequested = true;
    toast("Stopping after current step...");
  });
  // ── Slash Commands & Functional /compact ────────────────────────────
  const CHAT_SLASH_COMMANDS = [
    { name: "/compact", arg: "[focus]", tag: "ACTION", desc: "Summarize older turns & free context window", run: (arg) => compactCurrentThread(arg) },
    { name: "/studio", arg: "", tag: "PROMPT", desc: "Inspect Studio workspace & recent errors", run: () => runChatPrompt("Inspect current Roblox Studio workspace structure and console output concisely.") },
    { name: "/fix", arg: "", tag: "PROMPT", desc: "Read Studio output errors & repair broken scripts", run: () => runChatPrompt("Check Roblox Studio console output for errors, inspect affected scripts, and fix them cleanly.") },
    { name: "/audit", arg: "", tag: "PROMPT", desc: "Run 60-gate ZeroScript Luau audit on scripts", run: () => runChatPrompt("Find key scripts in ServerScriptService and audit them cleanly with audit_luau.") },
    { name: "/new", arg: "", tag: "ACTION", desc: "Start a fresh chat thread", run: () => $("#btn-chat-new")?.click() },
    { name: "/clear", arg: "", tag: "ACTION", desc: "Clear messages in current thread", run: () => $("#btn-chat-clear")?.click() },
    { name: "/model", arg: "", tag: "ACTION", desc: "Open Quick Model Switcher", run: () => { const m = $("#chat-model-menu"); if (m) { renderChatModelMenu(); m.hidden = false; } } },
    { name: "/tools", arg: "", tag: "ACTION", desc: "Toggle automatic Roblox Studio commands", run: () => $("#btn-chat-tools")?.click() },
  ];

  let _slashIdx = 0;
  let _slashVisible = [];

  function hideSlashMenu() {
    const m = $("#chat-slash-menu");
    if (m) m.hidden = true;
    _slashVisible = [];
    _slashIdx = 0;
  }

  function renderSlashMenu(val) {
    const m = $("#chat-slash-menu");
    if (!m) return;
    const raw = String(val || "");
    if (!raw.startsWith("/") || raw.includes("\n")) {
      hideSlashMenu();
      return;
    }
    const token = raw.split(/\s+/)[0].toLowerCase();
    // Hide popup once user finishes typing `/compact ` with extra focus text
    if (raw.includes(" ") && CHAT_SLASH_COMMANDS.some((c) => c.name === token)) {
      hideSlashMenu();
      return;
    }
    _slashVisible = CHAT_SLASH_COMMANDS.filter((c) => c.name.startsWith(token) || c.desc.toLowerCase().includes(token.slice(1)));
    if (!_slashVisible.length) { hideSlashMenu(); return; }
    if (_slashIdx >= _slashVisible.length) _slashIdx = 0;
    m.innerHTML = _slashVisible.map((c, idx) => `
      <button type="button" class="chat-slash-item ${idx === _slashIdx ? "active" : ""}" data-slash-pick="${idx}">
        <div>
          <div><span class="chat-slash-cmd">${esc(c.name)}</span>${c.arg ? `<span class="chat-slash-arg">${esc(c.arg)}</span>` : ""}</div>
          <div class="chat-slash-desc">${esc(c.desc)}</div>
        </div>
        <span class="tag accent">${esc(c.tag)}</span>
      </button>
    `).join("");
    m.hidden = false;
  }

  function localCompactFallback(olderMsgs, focus) {
    const bullets = [];
    for (const m of olderMsgs) {
      if (m.error) continue;
      const prefix = m.role === "user" ? "User asked" : m.isCompact ? "Prior summary" : "Assistant";
      const snippet = String(m.content || "").replace(/\s+/g, " ").trim().slice(0, 220);
      const tools = (m.toolSteps || []).map((s) => `${s.name}(${s.status})`).slice(0, 6);
      if (snippet || tools.length) {
        bullets.push(`- **${prefix}:** ${snippet || "Executed Studio tools"}${tools.length ? ` [${tools.join(", ")}]` : ""}`);
      }
    }
    const hdr = focus ? `Compacted focus (${focus}):\n` : "Compacted conversation context:\n";
    return hdr + bullets.slice(-14).join("\n");
  }

  async function compactCurrentThread(focusNote = "") {
    if (state.chat.busy) return false;
    const thread = currentThread();
    const valid = (thread.messages || []).filter((m) => !m.error && ((m.content || "").trim() || (m.toolSteps || []).length));
    if (valid.length <= 1) {
      toast("Not enough messages to compact yet.");
      return false;
    }

    const keepTail = valid.length > 4 ? valid.slice(-2) : [];
    const toCompact = valid.length > 4 ? valid.slice(0, -2) : valid;
    const beforeChars = toCompact.reduce((n, m) => n + (m.content ? m.content.length : 0) + ((m.toolSteps || []).length * 140), 0);

    const hintEl = $("#chat-hint");
    const prevHint = hintEl ? hintEl.textContent : "";
    if (hintEl) hintEl.textContent = "Compacting conversation context…";
    setChatBusy(true);

    let summaryText = "";
    try {
      const prof = activeProfile();
      const model = state.chat.activeModel || (prof && (prof.defaultModel || (prof.models && prof.models[0]))) || "";
      if (prof && model) {
        // Bound transcript sent to summarizer (~14k chars max) so compaction itself never overflows context
        const digestLines = toCompact.map((m) => {
          const who = m.role === "user" ? "USER" : "AI";
          const tools = (m.toolSteps || []).map((s) => s.name).join(", ");
          const body = String(m.content || "").slice(0, 700);
          return `[${who}]${tools ? ` (tools: ${tools})` : ""}: ${body}`;
        }).join("\n\n").slice(-14000);

        const prompt = `Compact this Roblox Studio session into concise bullets (under 320 words, no """ or *** dividers). Include: User goal, Scripts/Instances touched, Results/Errors, and Pending next steps.${focusNote ? ` Focus extra on: ${focusNote}` : ""}\n\n${digestLines}`;
        const res = await api("/api/chat/turn", {
          profileId: prof.id,
          model,
          useTools: false,
          messages: [{ role: "user", content: prompt }],
        });
        if (res && res.ok && (res.text || "").trim()) {
          summaryText = res.text.trim();
        }
      }
    } catch {}
    if (!summaryText) {
      summaryText = localCompactFallback(toCompact, focusNote);
    }

    const savedChars = Math.max(0, beforeChars - summaryText.length);
    const compactCard = {
      role: "assistant",
      isCompact: true,
      compactedCount: toCompact.length,
      savedChars,
      modelLabel: "Context Compacted",
      content: summaryText,
    };
    thread.messages = [compactCard, ...keepTail];
    setChatBusy(false);
    if (hintEl) hintEl.textContent = prevHint;
    saveStoredThreads();
    renderChatThreads();
    renderChatMessages();
    playUiSound("success");
    toast(`Compacted ${toCompact.length} messages · saved ~${Math.max(1, Math.round(savedChars / 1000))}k chars`);
    return true;
  }

  function tryExecuteSlashInput(rawText) {
    const trimmed = String(rawText || "").trim();
    if (!trimmed.startsWith("/")) return false;
    const sp = trimmed.search(/\s/);
    const cmdName = (sp === -1 ? trimmed : trimmed.slice(0, sp)).toLowerCase();
    const arg = sp === -1 ? "" : trimmed.slice(sp + 1).trim();
    const cmd = CHAT_SLASH_COMMANDS.find((c) => c.name === cmdName);
    if (!cmd) return false;
    hideSlashMenu();
    cmd.run(arg);
    return true;
  }

  $("#chat-scroll-btn")?.addEventListener("click", () => {
    const stream = $("#chat-stream");
    if (stream) stream.scrollTop = stream.scrollHeight;
    $("#chat-scroll-btn").hidden = true;
  });
  $("#chat-stream")?.addEventListener("scroll", () => {
    const stream = $("#chat-stream");
    const btn = $("#chat-scroll-btn");
    if (!stream || !btn) return;
    btn.hidden = (stream.scrollHeight - stream.scrollTop - stream.clientHeight) < 90;
  });
  $("#chat-ctx-pill")?.addEventListener("click", () => compactCurrentThread());
  $("#chat-input")?.addEventListener("input", (e) => {
    const el = e.target;
    el.style.height = "auto";
    el.style.height = Math.min(160, Math.max(24, el.scrollHeight)) + "px";
    renderSlashMenu(el.value);
  });
  $("#chat-input")?.addEventListener("keydown", (e) => {
    const menu = $("#chat-slash-menu");
    const open = menu && !menu.hidden && _slashVisible.length > 0;
    if (open) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        _slashIdx = (_slashIdx + 1) % _slashVisible.length;
        renderSlashMenu(e.target.value);
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        _slashIdx = (_slashIdx - 1 + _slashVisible.length) % _slashVisible.length;
        renderSlashMenu(e.target.value);
        return;
      }
      if (e.key === "Tab") {
        e.preventDefault();
        const chosen = _slashVisible[_slashIdx];
        if (chosen) {
          e.target.value = chosen.arg ? `${chosen.name} ` : chosen.name;
          hideSlashMenu();
        }
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        hideSlashMenu();
        return;
      }
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        const chosen = _slashVisible[_slashIdx];
        if (chosen) {
          e.target.value = "";
          e.target.style.height = "24px";
          hideSlashMenu();
          chosen.run("");
        }
        return;
      }
    }
    if (e.key === "ArrowUp" && !e.target.value.trim()) {
      const lastUser = [...(currentThread().messages || [])].reverse().find((m) => m.role === "user");
      if (lastUser) {
        e.preventDefault();
        e.target.value = lastUser.content;
        e.target.style.height = Math.min(160, Math.max(24, e.target.scrollHeight)) + "px";
      }
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("#chat-form")?.requestSubmit();
    }
  });
  $("#chat-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const inp = $("#chat-input");
    const txt = inp ? inp.value.trim() : "";
    if (!txt || state.chat.busy) return;
    inp.value = "";
    inp.style.height = "24px";
    if (!tryExecuteSlashInput(txt)) {
      runChatPrompt(txt);
    }
  });

  document.addEventListener("click", async (e) => {
    const presetBtn = e.target.closest("[data-cp-preset]");
    if (presetBtn) {
      const p = CHAT_PRESETS.find((x) => x.id === presetBtn.dataset.cpPreset);
      if (p) {
        renderPresetButtons(p.id);
        $("#cp-name").value = p.name;
        $("#cp-proto").value = p.proto;
        $("#cp-kind").value = p.proto;
        $("#cp-base-url").value = p.url;
        if (!$("#cp-id").value.trim()) state.chat.draftModels = [...p.models];
        renderDraftModels();
      }
      return;
    }
    const rmMod = e.target.closest("[data-cp-remove-model]");
    if (rmMod) {
      state.chat.draftModels = state.chat.draftModels.filter((m) => m !== rmMod.dataset.cpRemoveModel);
      renderDraftModels();
      return;
    }
    const togMod = e.target.closest("[data-cp-toggle-model]");
    if (togMod) {
      const m = togMod.dataset.cpToggleModel;
      if (state.chat.draftModels.includes(m)) {
        state.chat.draftModels = state.chat.draftModels.filter((x) => x !== m);
      } else {
        state.chat.draftModels.push(m);
      }
      renderDraftModels();
      return;
    }
    const pickMod = e.target.closest("[data-pick-model]");
    if (pickMod) {
      const model = pickMod.dataset.pickModel;
      const profileId = pickMod.dataset.pickProf;
      state.chat.activeProfileId = profileId;
      state.chat.activeModel = model;
      $("#chat-model-menu").hidden = true;
      renderChatBar();
      await api("/api/chat/profiles", { action: "select", profileId, model });
      toast(`Switched to ${model}`);
      return;
    }
    if (e.target.closest("[data-chat-open-modal]") || e.target.id === "btn-empty-add-model") {
      if ($("#chat-model-menu")) $("#chat-model-menu").hidden = true;
      openProviderModal(null);
      return;
    }
    const editProf = e.target.closest("[data-edit-prof]");
    if (editProf) {
      if ($("#chat-model-menu")) $("#chat-model-menu").hidden = true;
      openProviderModal(editProf.dataset.editProf);
      return;
    }
    const delProf = e.target.closest("[data-del-prof]");
    if (delProf) {
      const res = await api("/api/chat/profiles", { action: "delete", id: delProf.dataset.delProf });
      if (res && res.ok) {
        state.chat.profiles = res.profiles || [];
        state.chat.activeProfileId = res.activeProfileId || "";
        state.chat.activeModel = res.activeModel || "";
        renderChatBar();
        renderSavedProviders();
        toast("Provider deleted.");
      }
      return;
    }
    const swThread = e.target.closest("[data-switch-thread]");
    if (swThread && !e.target.closest("[data-close-thread]") && !state.chat.busy) {
      state.chat.activeThreadId = swThread.dataset.switchThread;
      saveStoredThreads();
      renderChatThreads();
      renderChatMessages();
      return;
    }
    const clThread = e.target.closest("[data-close-thread]");
    if (clThread && !state.chat.busy) {
      const cid = clThread.dataset.closeThread;
      state.chat.threads = state.chat.threads.filter((t) => t.id !== cid);
      if (!state.chat.threads.length) state.chat.threads.push({ id: `t_${Date.now()}`, title: "New Chat", messages: [] });
      if (state.chat.activeThreadId === cid) state.chat.activeThreadId = state.chat.threads[0].id;
      saveStoredThreads();
      renderChatThreads();
      renderChatMessages();
      return;
    }
    const starter = e.target.closest("[data-chat-starter]");
    if (starter) {
      runChatPrompt(starter.dataset.chatStarter);
      return;
    }
    const copyCode = e.target.closest("[data-copy-code]");
    if (copyCode) {
      const pre = copyCode.closest(".chat-code-wrap")?.querySelector("pre");
      if (pre) copyText(pre.textContent || "", "Code copied.");
      return;
    }
    const copyChat = e.target.closest("[data-copy-chat]");
    if (copyChat) {
      const m = currentThread().messages[Number(copyChat.dataset.copyChat)];
      if (m && m.content) copyText(m.content, "Reply copied.");
      return;
    }
    const retryChat = e.target.closest("[data-retry-chat]");
    if (retryChat && !state.chat.busy) {
      const t = currentThread();
      const idx = Number(retryChat.dataset.retryChat);
      const prevUser = t.messages.slice(0, idx).reverse().find((m) => m.role === "user");
      if (prevUser) {
        t.messages = t.messages.slice(0, idx - 1);
        runChatPrompt(prevUser.content);
      }
      return;
    }
    const compRetry = e.target.closest("[data-compact-retry]");
    if (compRetry && !state.chat.busy) {
      const t = currentThread();
      const idx = Number(compRetry.dataset.compactRetry);
      const prevUser = t.messages.slice(0, idx).reverse().find((m) => m.role === "user");
      if (prevUser) {
        t.messages = t.messages.slice(0, idx - 1);
        if (await compactCurrentThread()) {
          runChatPrompt(prevUser.content);
        }
      }
      return;
    }
    const slashPick = e.target.closest("[data-slash-pick]");
    if (slashPick) {
      const chosen = _slashVisible[Number(slashPick.dataset.slashPick)];
      const inp = $("#chat-input");
      if (chosen) {
        if (inp) { inp.value = ""; inp.style.height = "24px"; }
        hideSlashMenu();
        chosen.run("");
        inp?.focus();
      }
      return;
    }
  });

  // ── AudioLab (ElevenLabs SFX, TTS, Music & Live Spectrum) ────────────
  const AL_PRESETS = {
    sfx: [
      { label: "UI Click", prompt: "Crisp glassy futuristic UI button click with subtle harmonic chime" },
      { label: "Sword Slash", prompt: "Sharp metallic katana sword slash through the air with clean whoosh" },
      { label: "Loot Chest", prompt: "Magical treasure chest opening with shimmering crystal sparkle" },
      { label: "Level Up", prompt: "Triumphant bright arcade level-up fanfare chord with sparkle" },
      { label: "Explosion", prompt: "Deep punchy cinematic explosion with crisp debris tail" },
      { label: "Footstep Stone", prompt: "Clean single footstep on echoing stone dungeon floor" },
    ],
    tts: [
      { label: "Boss Intro", prompt: "Step forward, challenger. Few have reached the obsidian citadel alive." },
      { label: "Quest NPC", prompt: "Welcome back, traveler! Bring me three starlight shards and the gate opens." },
      { label: "Match Start", prompt: "Ten seconds until arena deployment. Lock in your loadout!" },
      { label: "System Alert", prompt: "Warning: reactor core temperature critical. Evacuate sector four immediately." },
    ],
    music: [
      { label: "Cyber Lobby", prompt: "Sleek atmospheric synthwave lobby loop, warm analog bass, glossy arpeggios" },
      { label: "Boss Fight", prompt: "High-energy hybrid orchestral electronic boss battle theme, driving percussion" },
      { label: "Cozy Tycoon", prompt: "Playful upbeat marimba and light funk tycoon building loop" },
      { label: "Dark Dungeon", prompt: "Minimal tense dark ambient dungeon underscore with subtle sub-bass pulses" },
    ],
  };

  let _alCtx = null;
  let _alAnalyser = null;
  let _alFreq = null;
  let _alRaf = 0;

  function playAudioLabChime() {
    if (!state.soundEnabled) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!_alCtx) _alCtx = new AC();
      if (_alCtx.state === "suspended") _alCtx.resume().catch(() => {});
      const t0 = _alCtx.currentTime;
      [523.25, 659.25, 783.99, 1046.5].forEach((freq, idx) => {
        const osc = _alCtx.createOscillator();
        const gain = _alCtx.createGain();
        osc.type = "triangle";
        osc.frequency.setValueAtTime(freq, t0 + idx * 0.045);
        gain.gain.setValueAtTime(0.0001, t0 + idx * 0.045);
        gain.gain.exponentialRampToValueAtTime(0.018, t0 + idx * 0.045 + 0.01);
        gain.gain.exponentialRampToValueAtTime(0.0001, t0 + idx * 0.045 + 0.22);
        osc.connect(gain);
        gain.connect(_alCtx.destination);
        osc.start(t0 + idx * 0.045);
        osc.stop(t0 + idx * 0.045 + 0.24);
      });
    } catch {}
  }

  function ensureAudioVizConnected() {
    const audio = $("#al-audio");
    if (!audio || _alAnalyser) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!_alCtx) _alCtx = new AC();
      const src = _alCtx.createMediaElementSource(audio);
      _alAnalyser = _alCtx.createAnalyser();
      _alAnalyser.fftSize = 128;
      _alAnalyser.smoothingTimeConstant = 0.78;
      _alFreq = new Uint8Array(_alAnalyser.frequencyBinCount);
      src.connect(_alAnalyser);
      _alAnalyser.connect(_alCtx.destination);
    } catch {}
  }

  function drawAudioViz(active) {
    const canvas = $("#al-viz");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const bars = 42;
    const gap = 4;
    const bw = (w - gap * (bars - 1)) / bars;
    const cs = getComputedStyle(document.documentElement);
    const c1 = cs.getPropertyValue("--accent").trim() || "#818cf8";
    const c2 = cs.getPropertyValue("--accent-2").trim() || "#38bdf8";
    const c3 = cs.getPropertyValue("--accent-3").trim() || "#e879f9";
    const grad = ctx.createLinearGradient(0, h, w, 0);
    grad.addColorStop(0, c1);
    grad.addColorStop(0.55, c2);
    grad.addColorStop(1, c3);
    ctx.fillStyle = grad;

    if (active && _alAnalyser && _alFreq) {
      _alAnalyser.getByteFrequencyData(_alFreq);
      for (let i = 0; i < bars; i++) {
        const val = _alFreq[Math.min(_alFreq.length - 1, Math.floor((i * _alFreq.length) / bars))] / 255;
        const bh = Math.max(6, val * (h - 10));
        const x = i * (bw + gap);
        const y = (h - bh) / 2;
        ctx.beginPath();
        ctx.roundRect(x, y, bw, bh, 3);
        ctx.fill();
      }
      _alRaf = requestAnimationFrame(() => drawAudioViz(!$("#al-audio")?.paused));
    } else {
      cancelAnimationFrame(_alRaf);
      _alRaf = 0;
      for (let i = 0; i < bars; i++) {
        const wave = Math.sin(i * 0.34) * 0.5 + 0.5;
        const bh = 7 + wave * 15;
        const x = i * (bw + gap);
        const y = (h - bh) / 2;
        ctx.globalAlpha = 0.36;
        ctx.beginPath();
        ctx.roundRect(x, y, bw, bh, 3);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    }
  }

  function fmtSec(sec) {
    if (!Number.isFinite(sec) || sec < 0) return "0:00";
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function b64ToBlobUrl(b64, mime = "audio/mpeg") {
    const bin = atob(b64);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    return URL.createObjectURL(new Blob([arr], { type: mime }));
  }

  function setDeckAudio(url, title, sub, tag, item = null) {
    const audio = $("#al-audio");
    if (!audio) return;
    if (state.audiolab.currentUrl && state.audiolab.currentUrl.startsWith("blob:")) {
      try { URL.revokeObjectURL(state.audiolab.currentUrl); } catch {}
    }
    state.audiolab.currentUrl = url;
    state.audiolab.currentItem = item;
    audio.src = url;
    $("#al-now-title").textContent = title || "Audio Ready";
    $("#al-now-sub").textContent = sub || "Ready to play";
    $("#al-now-tag").textContent = tag || "MP3";
    $("#btn-al-play").disabled = false;
    $("#al-scrub").disabled = false;
    $("#al-scrub").value = "0";
    $("#btn-al-download").disabled = !item && !url;
    if ($("#btn-al-import")) $("#btn-al-import").disabled = !item;
    if (_alCtx && _alCtx.state === "suspended") _alCtx.resume().catch(() => {});
    ensureAudioVizConnected();
    audio.play().catch(() => {});
    renderAudioLibrary();
  }

  async function loadAudioLabConfig() {
    const res = await api("/api/audiolab/config", {});
    if (!res || !res.ok) return;
    state.audiolab.hasKey = !!res.hasKey;
    state.audiolab.maskedKey = res.maskedKey || "";
    state.audiolab.history = res.history || [];
    if ($("#al-key-status")) {
      $("#al-key-status").textContent = res.hasKey
        ? `Connected (${res.maskedKey}) · Clips save to ${res.outputDir || "audiolab/"}`
        : "Paste your ElevenLabs xi-api-key to enable generation";
    }
    if ($("#al-credits-pill") && !state.audiolab.subscription) {
      $("#al-credits-pill").textContent = res.hasKey ? `Key ${res.maskedKey}` : "No API Key";
    }
    renderAudioLibrary();
  }

  async function loadElevenLabsVoices() {
    if (!state.audiolab.hasKey) return;
    const res = await api("/api/audiolab/voices", {});
    if (res && res.ok) {
      state.audiolab.voices = res.voices || [];
      if (res.subscription) {
        state.audiolab.subscription = res.subscription;
        const left = Math.max(0, (res.subscription.limit || 0) - (res.subscription.used || 0));
        if ($("#al-credits-pill")) {
          $("#al-credits-pill").textContent = `${left.toLocaleString()} credits · ${res.subscription.tier || "free"}`;
        }
      }
      renderVoiceSelect();
    }
  }

  function renderVoiceSelect() {
    const sel = $("#al-voice");
    if (!sel) return;
    const voices = state.audiolab.voices || [];
    if (!voices.length) {
      sel.innerHTML = `<option value="21m00Tcm4TlvDq8ikWAM">Rachel (Default)</option>`;
      return;
    }
    const prev = sel.value;
    sel.innerHTML = voices.map((v) => `<option value="${esc(v.id)}">${esc(v.name)} (${esc(v.category || "premade")})</option>`).join("");
    if (prev && voices.some((v) => v.id === prev)) sel.value = prev;
  }

  function renderAudioPresets() {
    const box = $("#al-presets");
    if (!box) return;
    const list = AL_PRESETS[state.audiolab.mode] || AL_PRESETS.sfx;
    box.innerHTML = list.map((p) => `<button type="button" class="al-preset-pill" data-al-preset="${esc(p.prompt)}">${esc(p.label)}</button>`).join("");
  }

  function switchAudioMode(mode) {
    playUiSound("tab");
    state.audiolab.mode = mode;
    $$("#al-mode-tabs .subtab").forEach((b) => b.classList.toggle("active", b.dataset.alMode === mode));
    $("#al-ctrl-sfx").hidden = mode !== "sfx";
    $("#al-ctrl-tts").hidden = mode !== "tts";
    $("#al-ctrl-music").hidden = mode !== "music";
    const meta = {
      sfx: { eye: "— SOUND EFFECTS ENGINE", title: "Game SFX Generator", badge: $("#al-sfx-model")?.value || "eleven_text_to_sound_v2", lbl: "Sound Description", ph: "e.g. Crisp crystalline sci-fi UI button click with subtle warm chime" },
      tts: { eye: "— NEURAL VOICE STUDIO", title: "Text-to-Speech Voiceover", badge: $("#al-tts-model")?.value || "eleven_flash_v2_5", lbl: "Spoken Dialogue / Script", ph: "e.g. Welcome to the Cyber Citadel, challenger. Your mission starts now." },
      music: { eye: "— AI MUSIC COMPOSER", title: "Soundtrack & Loops", badge: "eleven_music", lbl: "Musical Style & Mood", ph: "e.g. Sleek futuristic synthwave lobby loop with warm analog bass" },
    }[mode];
    $("#al-panel-eyebrow").textContent = meta.eye;
    $("#al-panel-title").textContent = meta.title;
    $("#al-model-badge").textContent = meta.badge;
    $("#al-prompt-label").textContent = meta.lbl;
    $("#al-prompt").placeholder = meta.ph;
    renderAudioPresets();
    if (mode === "tts" && !state.audiolab.voices.length) loadElevenLabsVoices();
  }

  function renderAudioLibrary() {
    const list = $("#al-lib-list");
    const cnt = $("#al-lib-count");
    if (!list) return;
    const all = state.audiolab.history || [];
    if (cnt) cnt.textContent = `${all.length} saved clip${all.length === 1 ? "" : "s"} in audiolab/`;
    const f = state.audiolab.libFilter || "all";
    const items = f === "all" ? all : all.filter((x) => x.mode === f);
    if (!items.length) {
      list.innerHTML = `<div class="sec-sub" style="padding:12px 0">No clips generated yet — pick a preset or describe any sound!</div>`;
      return;
    }
    const activeId = state.audiolab.currentItem?.id || "";
    list.innerHTML = items.map((it) => `
      <div class="al-clip-row ${it.id === activeId ? "playing" : ""}">
        <div class="al-clip-main">
          <div class="al-clip-title">${esc(it.title || it.prompt)}</div>
          <div class="al-clip-meta">${esc(String(it.mode || "sfx").toUpperCase())} · ${Math.max(1, Math.round((it.bytes || 0) / 1024))} KB${it.voiceName ? ` · ${esc(it.voiceName)}` : ""}</div>
        </div>
        <div class="al-clip-actions">
          <button type="button" class="btn-primary sm" data-al-import-id="${esc(it.id)}" title="Insert into Roblox Studio SoundService">STUDIO</button>
          <button type="button" class="btn-outline sm" data-al-play-id="${esc(it.id)}">PLAY</button>
          <button type="button" class="btn-outline sm" data-al-del-id="${esc(it.id)}">DEL</button>
        </div>
      </div>`).join("");
  }

  function initAudioLab() {
    renderAudioPresets();
    renderVoiceSelect();
    renderAudioLibrary();
    drawAudioViz(!$("#al-audio")?.paused);
    if (!state.audiolab.loaded) {
      state.audiolab.loaded = true;
      loadAudioLabConfig().then(() => { if (state.audiolab.hasKey) loadElevenLabsVoices(); });
    }
  }

  // AudioLab Event Bindings
  $$("#al-mode-tabs .subtab").forEach((b) => {
    b.addEventListener("click", () => switchAudioMode(b.dataset.alMode));
  });
  $("#btn-al-key-toggle")?.addEventListener("click", () => {
    const d = $("#al-key-drawer");
    if (d) d.hidden = !d.hidden;
  });
  $("#btn-al-key-eye")?.addEventListener("click", () => {
    const inp = $("#al-api-key");
    if (!inp) return;
    const isPw = inp.type === "password";
    inp.type = isPw ? "text" : "password";
    $("#btn-al-key-eye").textContent = isPw ? "HIDE" : "VIEW";
  });
  $("#btn-al-key-save")?.addEventListener("click", async () => {
    const key = ($("#al-api-key")?.value || "").trim();
    if (!key) { toast("Paste an ElevenLabs API key first."); return; }
    const res = await api("/api/audiolab/config", { action: "save", apiKey: key });
    if (res && res.ok) {
      state.audiolab.hasKey = !!res.hasKey;
      state.audiolab.maskedKey = res.maskedKey || "";
      $("#al-key-status").textContent = `Connected (${res.maskedKey})`;
      $("#al-key-drawer").hidden = true;
      $("#al-api-key").value = "";
      playUiSound("success");
      toast("ElevenLabs API key saved.");
      loadElevenLabsVoices();
    } else {
      toast((res && res.error) || "Failed to save key");
    }
  });
  $("#btn-al-folder")?.addEventListener("click", () => api("/api/audiolab/open_folder", {}));
  $("#al-duration")?.addEventListener("input", (e) => {
    const v = Number(e.target.value);
    $("#al-dur-val").textContent = v <= 0 ? "Auto" : `${v}s`;
  });
  $("#al-influence")?.addEventListener("input", (e) => { $("#al-inf-val").textContent = Number(e.target.value).toFixed(2); });
  $("#al-stability")?.addEventListener("input", (e) => { $("#al-stab-val").textContent = Number(e.target.value).toFixed(2); });
  $("#al-similarity")?.addEventListener("input", (e) => { $("#al-sim-val").textContent = Number(e.target.value).toFixed(2); });
  $("#al-music-len")?.addEventListener("input", (e) => { $("#al-mlen-val").textContent = `${e.target.value}s`; });
  $("#al-sfx-model")?.addEventListener("change", (e) => { if (state.audiolab.mode === "sfx") $("#al-model-badge").textContent = e.target.value; });
  $("#al-tts-model")?.addEventListener("change", (e) => { if (state.audiolab.mode === "tts") $("#al-model-badge").textContent = e.target.value; });

  $("#btn-al-preview-voice")?.addEventListener("click", () => {
    const vid = $("#al-voice")?.value;
    const v = (state.audiolab.voices || []).find((x) => x.id === vid);
    if (v && v.previewUrl) {
      setDeckAudio(v.previewUrl, `${v.name} (Sample)`, v.description || "ElevenLabs Voice Preview", "PREVIEW", null);
    } else {
      toast("No preview sample URL available for this voice.");
    }
  });

  $("#al-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (state.audiolab.busy) return;
    const prompt = ($("#al-prompt")?.value || "").trim();
    if (!prompt) return;
    const btn = $("#btn-al-generate");
    const msg = $("#al-gen-msg");
    msg.classList.remove("err");
    msg.textContent = "Synthesizing with ElevenLabs...";
    state.audiolab.busy = true;
    btn.disabled = true;
    btn.textContent = "SYNTHESIZING…";

    try {
      const mode = state.audiolab.mode;
      const voiceSel = $("#al-voice");
      const voiceOpt = voiceSel && voiceSel.selectedOptions && voiceSel.selectedOptions[0];
      const payload = {
        mode,
        prompt,
        modelId: mode === "tts" ? $("#al-tts-model").value : mode === "sfx" ? $("#al-sfx-model").value : undefined,
        durationSeconds: mode === "sfx" && Number($("#al-duration").value) > 0 ? Number($("#al-duration").value) : null,
        promptInfluence: Number($("#al-influence").value),
        loop: !!$("#al-loop")?.checked,
        voiceId: voiceSel ? voiceSel.value : "21m00Tcm4TlvDq8ikWAM",
        voiceName: voiceOpt ? voiceOpt.textContent.replace(/\s*\([^)]*\)$/, "") : "",
        stability: Number($("#al-stability").value),
        similarityBoost: Number($("#al-similarity").value),
        musicLengthMs: Number($("#al-music-len").value) * 1000,
        forceInstrumental: !!$("#al-instrumental")?.checked,
      };
      const res = await api("/api/audiolab/generate", payload);
      if (res && res.ok) {
        state.audiolab.history = res.history || state.audiolab.history;
        const url = b64ToBlobUrl(res.audioBase64, res.mimeType || "audio/mpeg");
        setDeckAudio(url, res.item?.title || "Generated Audio", res.item?.fileName || "Saved in audiolab/", String(mode).toUpperCase(), res.item);
        playAudioLabChime();
        msg.textContent = `Saved ${res.item?.fileName || "MP3"}`;
        loadElevenLabsVoices();
      } else {
        msg.classList.add("err");
        msg.textContent = (res && res.error) || "Generation failed";
      }
    } catch (err) {
      msg.classList.add("err");
      msg.textContent = String(err && err.message ? err.message : err);
    } finally {
      state.audiolab.busy = false;
      btn.disabled = false;
      btn.textContent = "GENERATE AUDIO ✦";
    }
  });

  $("#btn-al-play")?.addEventListener("click", () => {
    const audio = $("#al-audio");
    if (!audio || !audio.src) return;
    if (_alCtx && _alCtx.state === "suspended") _alCtx.resume().catch(() => {});
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
  });
  $("#al-scrub")?.addEventListener("input", (e) => {
    const audio = $("#al-audio");
    if (audio && Number.isFinite(audio.duration) && audio.duration > 0) {
      audio.currentTime = (Number(e.target.value) / 100) * audio.duration;
    }
  });
  $("#btn-al-download")?.addEventListener("click", () => {
    const url = state.audiolab.currentUrl;
    if (!url) return;
    const a = document.createElement("a");
    a.href = url;
    a.download = (state.audiolab.currentItem && state.audiolab.currentItem.fileName) || `zeroscript-audio-${Date.now()}.mp3`;
    a.click();
  });
  $("#al-audio")?.addEventListener("play", () => {
    $("#btn-al-play").textContent = "❚❚ PAUSE";
    drawAudioViz(true);
  });
  $("#al-audio")?.addEventListener("pause", () => {
    $("#btn-al-play").textContent = "▶ PLAY";
    drawAudioViz(false);
  });
  $("#al-audio")?.addEventListener("ended", () => {
    $("#btn-al-play").textContent = "▶ PLAY";
    drawAudioViz(false);
  });
  $("#al-audio")?.addEventListener("timeupdate", () => {
    const audio = $("#al-audio");
    if (!audio) return;
    const cur = audio.currentTime || 0;
    const dur = Number.isFinite(audio.duration) ? audio.duration : 0;
    $("#al-time").textContent = `${fmtSec(cur)} / ${fmtSec(dur)}`;
    if (dur > 0) $("#al-scrub").value = String(Math.round((cur / dur) * 100));
  });
  $$("#al-lib-filters .filter-pill").forEach((b) => {
    b.addEventListener("click", () => {
      $$("#al-lib-filters .filter-pill").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.audiolab.libFilter = b.dataset.alf;
      renderAudioLibrary();
    });
  });

  document.addEventListener("click", async (e) => {
    const alPre = e.target.closest("[data-al-preset]");
    if (alPre) {
      playUiSound("tap");
      $("#al-prompt").value = alPre.dataset.alPreset;
      $("#al-prompt").focus();
      return;
    }
    const alPlay = e.target.closest("[data-al-play-id]");
    if (alPlay) {
      const id = alPlay.dataset.alPlayId;
      const res = await api("/api/audiolab/read", { id });
      if (res && res.ok) {
        const url = b64ToBlobUrl(res.audioBase64, res.mimeType || "audio/mpeg");
        setDeckAudio(url, res.item?.title || "Saved Clip", res.item?.fileName || "", String(res.item?.mode || "sfx").toUpperCase(), res.item);
      } else {
        toast((res && res.error) || "Could not load audio clip");
      }
      return;
    }
    const alDel = e.target.closest("[data-al-del-id]");
    if (alDel) {
      const res = await api("/api/audiolab/delete", { id: alDel.dataset.alDelId });
      if (res && res.ok) {
        state.audiolab.history = res.history || [];
        renderAudioLibrary();
        toast("Clip deleted.");
      }
      return;
    }
    const alImp = e.target.closest("[data-al-import-id]");
    if (alImp) {
      await importClipToStudio(alImp.dataset.alImportId, alImp);
      return;
    }
  });

  async function importClipToStudio(id, btn = null) {
    if (!id) return;
    const prev = btn ? btn.textContent : "";
    if (btn) { btn.disabled = true; btn.textContent = "IMPORTING…"; }
    try {
      const res = await api("/api/audiolab/import_studio", { id, loop: !!$("#al-loop")?.checked });
      if (res && res.ok) {
        playAudioLabChime();
        const dur = res.timeLength ? ` (${Number(res.timeLength).toFixed(1)}s)` : "";
        $("#al-now-sub").textContent = `Studio Ready: ${res.fullName}${dur}`;
        toast(`Imported to ${res.studioName}: ${res.fullName}`);
      } else {
        toast((res && res.error) || "Import to Studio failed");
      }
    } catch (err) {
      toast(String(err && err.message ? err.message : err));
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = prev; }
    }
  }

  $("#btn-al-import")?.addEventListener("click", () => {
    const item = state.audiolab.currentItem;
    if (item) importClipToStudio(item.id, $("#btn-al-import"));
  });

  bootWorkspace();
})();
