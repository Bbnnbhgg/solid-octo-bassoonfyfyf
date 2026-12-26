// Requires esbuild and linkedom (resolve via NODE_PATH for an isolated install).
// Run with node --test; set ZS_TEST_BUILT=1 to test the shipped extension scripts.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const { parseHTML } = require('linkedom');
const esbuild = require('esbuild');

const sources = path.join(__dirname, '../extension-src');

function fixture(provider, html) {
  const { window } = parseHTML(`<html><body>${html}</body></html>`);
  window.HTMLElement.prototype.getBoundingClientRect = function () {
    // Whole-turn masking collapses the turn until its chip has been mounted.
    const collapsed = this.classList.contains('zs-hidden') && !this.querySelector('.zs-chip');
    return { width: 600, height: collapsed ? 0 : 80 };
  };
  const events = [];
  const context = vm.createContext({
    document: window.document, window, Element: window.Element,
    HTMLElement: window.HTMLElement, Node: window.Node,
    location: { hostname: provider === 'duckai' ? 'duck.ai' : 'aistudio.tencent.ai', pathname: '/chat/test', search: '' },
    getComputedStyle: () => ({ display: 'block', visibility: 'visible', opacity: '1' }),
    setTimeout, Date, console,
    A: { started: true, lastGenAt: Date.now(), imageTools: new Set() },
    ZS: { SYS_MARKER: '⟦ZS-SYS⟧', RESEND_MARKER: '⟦ZS-RESEND⟧', toolCategory: () => 'tool' },
    diag: (event) => events.push(event),
    iconFor: () => '', termMeta: () => ({ prompt: '$', tag: 'RUN' }), SVG: () => '',
    isRememberedHalted: () => false, isRememberedExecuted: () => true,
    forgetHalted: () => {}, feedbackIsError: () => false,
    bareToolName: (name) => name, RESUME_FRESH_MS: 30000,
    IMAGE_FEEDBACK_RE: /image is attached/, rememberImageTool: () => {},
  });
  const load = (file) => esbuild.transformSync(fs.readFileSync(file, 'utf8'), { loader: 'ts' }).code;
  const providerFile = process.env.ZS_TEST_BUILT === '1'
    ? path.join(__dirname, `../../zeroscript-extension/providers/${provider}.js`)
    : path.join(sources, `providers/${provider}.ts`);
  vm.runInContext(load(providerFile), context);
  vm.runInContext(load(path.join(sources, 'core/parser.ts')), context);
  vm.runInContext('const P = ZSProvider; globalThis.provider = P;', context);
  const core = fs.readFileSync(path.join(sources, 'core/main.ts'), 'utf8');
  const start = core.indexOf('  function resetDecoration(');
  const end = core.indexOf('\n  // ═', start);
  vm.runInContext(core.slice(start, end) + '\nglobalThis.decorate = decorate;', context);
  return { document: window.document, provider: context.provider, decorate: context.decorate, events, context };
}

function providerSession(provider) {
  const f = fixture(provider, '<form data-chat-footer="true"><textarea name="user-prompt"></textarea></form>');
  const route = provider === 'duckai' ? '/' : '/chat/HunyuanDefault';
  f.context.location.pathname = route;
  f.context.A.started = false;
  f.context.chrome = { storage: { local: {
    // Older versions persisted shared chat URLs as active conversations.
    get: (_key, callback) => callback({ zsStartedSessions: [route] }),
    set: () => {},
  } } };
  f.context.ui = { setStarted() {}, setStarting() {}, inputCover() {} };
  const core = fs.readFileSync(path.join(sources, 'core/main.ts'), 'utf8');
  const start = core.indexOf('  const startedSessions = new Set();');
  const end = core.indexOf('  // Schedule a debounced sweep.', start);
  vm.runInContext(core.slice(start, end) + '\nglobalThis.syncSessionState = syncSessionState;', f.context);
  return f;
}

for (const provider of ['duckai', 'hunyuan']) {
test(`${provider}: a fresh chat ignores the previously persisted shared URL`, () => {
  const f = providerSession(provider);
  assert.equal(f.provider.conversationKey(), '', 'empty chat has no persistent session identity');
  assert.equal(f.context.A.started, false, 'connected bridge does not activate a fresh chat');
});

test(`${provider}: starting one chat does not activate subsequent chats on the same URL`, () => {
  const f = providerSession(provider);
  f.document.body.insertAdjacentHTML('afterbegin', '<div data-message-author-role="user">⟦ZS-SYS⟧ Bootstrap</div>');
  f.context.syncSessionState();
  assert.equal(f.context.A.started, true);
  const activeKey = f.provider.conversationKey();
  assert.ok(activeKey);

  // A populated rerender of the same conversation keeps its active state.
  f.document.querySelector('[data-message-author-role]').textContent = 'A later turn';
  f.context.syncSessionState();
  assert.equal(f.provider.conversationKey(), activeKey);
  assert.equal(f.context.A.started, true);

  // The site's New chat button clears turns without changing the URL.
  f.document.querySelector('[data-message-author-role]').remove();
  f.context.syncSessionState();
  assert.equal(f.context.A.started, false);
  assert.equal(f.provider.conversationKey(), '');
  f.document.body.insertAdjacentHTML('afterbegin', '<div data-message-author-role="user">Hello</div>');
  f.context.syncSessionState();
  assert.notEqual(f.provider.conversationKey(), activeKey);
  assert.equal(f.context.A.started, false, 'ordinary chat must not inherit agent status');
});
}

for (const provider of ['duckai', 'hunyuan']) {
  test(`${provider}: exports the timing values consumed by the agent loop`, () => {
    const { provider: p } = fixture(provider, '');
    const core = fs.readFileSync(path.join(sources, 'core/main.ts'), 'utf8');
    const keys = new Set([...core.matchAll(/\bT\.([A-Z_]+)\b/g)].map((match) => match[1]));
    assert.ok(keys.has('RESPONSE_TIMEOUT_MS'));
    for (const key of keys) {
      assert.ok(Number.isFinite(p.timings?.[key]) && p.timings[key] > 0,
        `missing or invalid provider timing: ${key}`);
    }
  });

  test(`${provider}: command card stays mounted across repeated decoration sweeps`, () => {
    const { document, provider: p, decorate, events } = fixture(provider,
      '<div data-message-author-role="assistant"><p>I will check Studio now.</p><pre><code>{"command":"list_roblox_studios"}</code></pre></div>');
    const item = document.querySelector('[data-message-author-role]');
    decorate.sweep();
    const chip = item.querySelector('.zs-chip');
    assert.ok(chip, 'initial command card');
    for (let i = 0; i < 8; i++) {
      decorate.sweep();
      assert.ok(item.querySelector('.zs-chip') === chip, 'reuse the same card and spinner');
      assert.match(p.classifyText(item, '.zs-chip'), /"command"/, 'classification must see masked command source');
      assert.match(p.readAssistant().reply, /"command"/, 'agent must still read the command');
      assert.ok(item.querySelector('pre.zs-tool-hide'), 'raw command stays masked');
    }
    assert.ok(!events.includes('chip.reset'), 'masking must not reclassify the turn as plain narration');
    // Actual site content replacement must still clear the obsolete card.
    item.querySelector('pre').remove();
    decorate.sweep();
    assert.equal(item.querySelector('.zs-chip'), null);
  });

  test(`${provider}: pre-hidden startup and result turns remain enumerable`, () => {
    const { document, provider: p, decorate } = fixture(provider,
      '<div class="zs-hidden" data-message-author-role="user"><p>⟦ZS-SYS⟧ Bootstrap</p></div>' +
      '<div class="zs-hidden" data-message-author-role="user"><p>Output of \'list_roblox_studios\': connected</p></div>');
    assert.equal(p.allItems().length, 2, 'pre-hide must not remove turns from provider discovery');
    decorate.sweep();
    assert.equal(document.querySelectorAll('.zs-chip').length, 2, 'both collapsed turns receive their cards');
    assert.equal(p.userCount(), 2, 'masking must not change message counts');
  });
}
