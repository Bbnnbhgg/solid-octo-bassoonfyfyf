const ZSProvider=(()=>{"use strict";const I=t=>new Promise(e=>setTimeout(e,t));let T=()=>{},V=!1,w=null;const l={msg:'[data-message-author-role], [data-message-role="user"], [data-message-role="assistant"], [data-conversation-role], [data-role], [data-message-author], [data-turn]',turn:"[data-testid^='conversation-turn-'], article[data-turn], section[data-turn], [data-turn-key], [data-content-search-turn-key], [data-turn-id]",userRole:"user",assistantRole:"assistant",reply:".markdown, .prose, .markdown-new-styling, [data-message-content], [data-markdown-text-style='assistant-message'], [data-response-body], [data-assistant-markdown-root], [data-assistant-markdown], [class*='MarkdownRoot'], .whitespace-pre-wrap",userBubble:"[data-testid='user-message'], .user-message-bubble-color, [data-user-message-bubble], [data-user-message-copy]",thinking:"[data-markdown-text-style='thinking'], [data-testid='thinking-status'], [data-testid*='reasoning' i], [class*='thought']",editor:"#prompt-textarea, form[data-chatgpt-composer] [data-composer-markdown][contenteditable='true'][role='textbox'], #mobile-composer-prompt",submitBtn:"#composer-submit-button, button[data-composer-submit], button[data-testid='send-button'], button[data-testid='stop-button'], button[data-testid*='stop' i], button[data-test-id='send-button'], button[data-test-id='stop-button'], button[data-test-id*='stop' i], button[aria-label*='Stop' i], form button[type='submit'], button[aria-label*='Send' i], button[aria-label*='Envoyer' i]",stopBtn:"button[data-testid='stop-button'], button[data-testid*='stop' i], button[data-test-id='stop-button'], button[data-test-id*='stop' i], button[data-stop-streaming], button[data-stop-generating], button[aria-label*='Stop' i]",codeWrap:"pre",errorSurfaces:'[role="alert"],[data-testid*="error"],[data-test-id*="error"],[class*="error-message"]'},N={contextLimit:new RegExp(["conversation.{0,20}(too long|trop long)","context.{0,20}(limit|exceeded|d\\u00e9pass\\u00e9)","maximum.{0,20}(context|length)","(token|context).{0,10}limit","the message you submitted was too long","le message.{0,30}trop long"].join("|"),"i"),tooLong:/conversation .{0,20}(too long|getting too long|trop longue)|message you submitted was too long/i,busy:/something went wrong|une erreur s.est produite|try again later|réessayer plus tard|reached.{0,20}limit of messages|limite de messages|usage cap|temporarily unavailable/i,continueBtn:/^(continue generating|continuer (?:à|a) générer|continue)$/i,paused:/chat en pause|conversation.{0,15}(en pause|paused)|quota de chats|r[ée]initialisation du quota|you.{0,3}ve (?:hit|reached).{0,20}limit|quota (?:reset|exceeded)|out of (?:messages|credits)/i},Z={GEN_IDLE_MS:2500,REASON_IDLE_MS:12e3,WARMUP_MS:45e3,REASON_NOREPLY_MS:9e4,STABLE_MS:9e3,RESPONSE_TIMEOUT_MS:3e5},it=new WeakMap;let Dt=0;function It(t){if(!t||typeof t!="object")return null;let e=it.get(t);return e||(e=`zs-turn-${++Dt}`,it.set(t,e)),e}const ct=/^\s*(?:⟦ZS-SYS⟧|Output of '|ERROR\b|\(System note:)/,lt=/"(?:command|tool)"\s*:\s*"|###\s*lua|###mcp_tool###/i,ut=["data-message-author-role","data-message-role","data-conversation-role","data-role","data-message-author","data-turn","data-author-role"],L=t=>{if(!t||!t.getAttribute)return null;for(const e of ut){const n=t.getAttribute(e);if(n===l.userRole||n===l.assistantRole)return n}return null},Ot=t=>{const e=t&&t.getAttribute&&(t.getAttribute("data-content-search-unit-key")||t.getAttribute("data-chatgpt-search-unit-key"))||"";if(!e)return null;const n=e.slice(e.lastIndexOf(":")+1).trim().toLowerCase();return n===l.userRole||n==="u"?l.userRole:n===l.assistantRole||n==="a"?l.assistantRole:null},Pt="[data-conversation-role], [data-message-author-role], [data-message-role], [data-role], [data-message-author]",$t=4,dt=t=>!t||!t.querySelectorAll?[]:[...t.querySelectorAll(Pt)].filter(e=>e!==t&&L(e)),ft=(t,e)=>{let n=null;for(const s of e){if(s===t||s.contains&&s.contains(t)||t.contains&&t.contains(s))return L(s);let r=!1;try{r=!!(s.compareDocumentPosition(t)&$t)}catch{}if(r)n=L(s);else break}return n},mt=t=>{let e=!1;const n=s=>{if(!(e||!s)){if(s.nodeType===3){String(s.nodeValue||"").trim()&&(e=!0);return}if(s.nodeType===1&&!(s.classList&&(s.classList.contains("zs-chip")||s.classList.contains("zs-hidden")))&&!(s.matches&&s.matches("[data-conversation-role], .sr-only")))for(const r of s.childNodes||[])n(r)}};return n(t),e};function O(t){if(!t)return null;const e=L(t)||Ot(t);if(e)return e;const n=dt(t);if(n.length){let i=!1,u=!1;for(const d of t.querySelectorAll(l.reply)){if(d.querySelector&&d.querySelector(l.reply))continue;const p=ft(d,n);p===l.assistantRole&&mt(d)?i=!0:p===l.userRole&&mt(d)&&(u=!0)}return i?l.assistantRole:u?l.userRole:L(n[n.length-1])}for(const i of ut){const u=t.querySelectorAll?[...t.querySelectorAll(`[${i}]`)]:[],d=u.length?u[u.length-1]:null,p=d&&d.getAttribute&&d.getAttribute(i);if(p===l.userRole||p===l.assistantRole)return p}const s=t.getAttribute&&(t.getAttribute("data-testid")||t.getAttribute("data-test-id"))||"";if(s==="user-message"||t.matches&&t.matches(l.userBubble)||t.querySelector&&t.querySelector(l.userBubble))return l.userRole;if(s==="assistant-message"||t.querySelector&&t.querySelector("[data-testid='assistant-message'], [data-markdown-text-style='assistant-message'], [data-response-body], [data-assistant-markdown-root], [data-assistant-markdown], [data-assistant-message-actions]"))return l.assistantRole;if(t.querySelectorAll)for(const i of t.querySelectorAll("h5, h6, .sr-only")){const u=(i.textContent||"").trim();if(/^(?:you said|vous avez dit)\b/i.test(u))return l.userRole;if(/^(?:chatgpt said|chatgpt a dit)\b/i.test(u))return l.assistantRole}const r=(t.className||"").toString(),a=t.textContent||"",c=a.includes("\u27E6ZS-SYS\u27E7")||a.includes("(System note:")||/(?:^|\n)\s*Output of '[^']+':/.test(a)||ct.test(a);if(/\b(?:justify-end|items-end|self-end)\b/.test(r)||t.querySelector&&t.querySelector("[class*='justify-end'], [class*='self-end']")&&!t.querySelector("[data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown], [data-testid='good-response-turn-action-button']"))return l.userRole;if(t.querySelector&&t.querySelector("[data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown], [data-testid='good-response-turn-action-button']"))return l.assistantRole;const o=s.match(/^conversation-turn-(\d+)$/);return o?Number(o[1])%2===1?l.userRole:l.assistantRole:c?l.userRole:t.querySelector&&t.querySelector(".markdown, .prose, .cm-editor, pre, [data-testid='copy-turn-action-button']")?l.assistantRole:null}const Y=t=>O(t)===l.userRole,j=t=>O(t)===l.assistantRole,pt=/^(?:P|DIV|PRE|LI|UL|OL|BLOCKQUOTE|H[1-6]|TABLE|TR|SECTION|ARTICLE|HR)$/,Ut="[data-conversation-role], .sr-only";let ht=!1;function gt(t){if(!t)return;const e=!!(t.classList&&t.classList.contains("cm-content")),n=!!(t.querySelector&&t.querySelector(".cm-content"));if(!(!e&&!n)){try{document.dispatchEvent(new CustomEvent("zs-cm-sync"))}catch{}try{t.dispatchEvent(new CustomEvent("zs-cm-sync",{bubbles:!0}))}catch{}}}function A(t,e){if(!t)return"";gt(t);let n="";const s=()=>{n&&!n.endsWith(`
`)&&(n+=`
`)},r=a=>{if(a.nodeType===3){n+=a.nodeValue;return}if(a.nodeType!==1||e&&a.matches&&a.matches(e)||a.matches&&a.matches(Ut))return;if(a.tagName==="BR"){n+=`
`;return}if(a.classList&&a.classList.contains("cm-content")){const o=a.getAttribute("data-zs-cm");if(o!==null){if(o.length){s();n+=o;s()}return}ht||(ht=!0,T("cm.noTap",{note:"chatgpt-cm.js not loaded; long code blocks may be truncated"}))}if(a.classList&&a.classList.contains("cm-line")){for(const o of a.childNodes)r(o);n+=`
`;return}const c=pt.test(a.tagName);c&&s();for(const o of a.childNodes)r(o);c&&s()};return r(t),n}function bt(t,e){if(!t)return"";gt(t);let n="",s=null;const r=()=>s===e,a=()=>{r()&&n&&!n.endsWith(`
`)&&(n+=`
`)},c=o=>{if(o.nodeType===3){r()&&(n+=o.nodeValue);return}if(o.nodeType!==1||o.classList&&(o.classList.contains("zs-chip")||o.classList.contains("zs-hidden"))||o.tagName==="BUTTON"||o.tagName==="SCRIPT"||o.tagName==="STYLE"||o.matches&&o.matches(l.thinking))return;const i=L(o);if(i){s=i;return}if(o.tagName==="BR"){r()&&(n+=`
`);return}if(o.classList&&o.classList.contains("cm-content")){const d=o.getAttribute("data-zs-cm");if(d!==null){d.length&&r()&&(a(),n+=d,a());return}}if(o.classList&&o.classList.contains("cm-line")){if(r()){for(const d of o.childNodes)c(d);n+=`
`}return}const u=pt.test(o.tagName);u&&a();for(const d of o.childNodes)c(d);u&&a()};return c(t),n}const b='[data-message-content-controls], [data-assistant-message-actions], [data-testid="copy-turn-action-button"]',H=l.thinking;function M(t){return t.filter(e=>!t.some(n=>n!==e&&n.contains(e)))}function W(t){if(!t||!t.querySelectorAll)return{nodes:[],fallback:!1,byRole:!1};const e=f=>f.filter(g=>A(g,b).trim().length>0),n=f=>{const g=f.map(X=>A(X,b)).join(`
`);return lt.test(g)?!1:lt.test(A(t,`${b}, ${H}, .zs-chip`))},s=[...t.matches&&t.matches(l.reply)?[t]:[],...t.querySelectorAll(l.reply)],r=s.filter(f=>!(f.matches&&f.matches(".whitespace-pre-wrap"))),a=r.length?r:s,c=a.filter(f=>f.matches&&f.matches("[data-response-body]")),o=a.filter(f=>f.matches&&f.matches('[data-markdown-text-style="assistant-message"]')),i=c.length?c:o.length?o:a,u=dt(t),d=u.some(f=>L(f)===l.userRole),p=f=>d?f.filter(g=>ft(g,u)===l.assistantRole):f,_=e(p(M(i)));if(_.length&&!n(_))return{nodes:_,fallback:!1,byRole:!1};try{const f=e(p(M([...t.querySelectorAll('[class*="markdown"], .prose, [data-testid*="assistant-message"], [data-test-id*="assistant-message"]')].filter(g=>!(g.closest&&(g.closest(".zs-chip")||g.closest(H)))))));if(f.length&&!n(f))return{nodes:f,fallback:!1,byRole:!1}}catch{}return{nodes:[t],fallback:!0,byRole:d}}function yt(t){if(!t)return"";if(j(t)){const{nodes:e,fallback:n,byRole:s}=W(t);if(s){const a=bt(t,l.assistantRole);if(a.trim())return a}const r=n?`${b}, ${H}, button, [role="toolbar"], .sr-only`:b;return e.map(a=>A(a,r)).join(`
`)}return A(t,`${b}, [data-user-message-actions], button, [role="toolbar"], .sr-only`)}function jt(t,e){if(j(t)){const{nodes:s,fallback:r,byRole:a}=W(t);if(a){const i=bt(t,l.assistantRole);if(i.trim())return i}const c=e?`${e}, ${b}`:b,o=r?`${c}, ${H}, button, [role="toolbar"], .sr-only`:c;return s.filter(i=>!(e&&i.closest&&i.closest(e))).map(i=>A(i,o)).join(`
`)}const n=`${b}, [data-user-message-actions], button, [role="toolbar"], .sr-only`;return A(t,e?`${e}, ${n}`:n)}const Ht=[()=>[...document.querySelectorAll("[data-message-author-role]")],()=>[...(document.querySelector('[data-app-action-timeline-scroll][role="region"]')||document).querySelectorAll('[data-content-search-unit-key$=":user"], [data-content-search-unit-key$=":assistant"], [data-chatgpt-search-unit-key$=":user"], [data-chatgpt-search-unit-key$=":assistant"], [data-content-search-unit-key$=":u"], [data-content-search-unit-key$=":a"], [data-chatgpt-search-unit-key$=":u"], [data-chatgpt-search-unit-key$=":a"]')].sort((n,s)=>n.getBoundingClientRect().top-s.getBoundingClientRect().top),()=>[...document.querySelectorAll('[data-message-role="user"], [data-message-role="assistant"]')],()=>[...document.querySelectorAll('[data-turn="user"], [data-turn="assistant"]')],()=>[...document.querySelectorAll('[data-author-role="user"], [data-author-role="assistant"]')],()=>M([...document.querySelectorAll("[data-chatgpt-search-unit-key], [data-content-search-unit-key], [data-testid^='conversation-turn-'], article[data-turn], section[data-turn], [data-turn-key], [data-content-search-turn-key], [data-turn-id]")]),()=>M([...document.querySelectorAll("[data-message-id]")]),()=>[...document.querySelectorAll('[data-testid="user-message"], [data-testid="assistant-message"]')],()=>[...document.querySelectorAll("ol[data-conversation-transcript] > li, main article")].filter(t=>(t.textContent||"").trim().length>0||!!(t.querySelector&&t.querySelector("pre, .cm-editor, .markdown, .prose, [data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown]")))];function Wt(){const t=document.querySelector("main")||document.body;if(!t||!t.querySelectorAll)return[];const e=[...t.querySelectorAll("[data-message-author-role], [data-message-role], [data-conversation-role], [data-content-search-unit-key], [data-chatgpt-search-unit-key], [data-turn], [data-author-role], [data-message-id], [data-turn-id], .user-message-bubble-color, [data-user-message-bubble], .markdown, [data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown-root], [data-assistant-markdown], .prose, .cm-editor, pre, [data-testid='copy-turn-action-button'], [data-assistant-message-actions]")].filter(s=>!(s.closest&&(s.closest("#zs-root")||s.closest("form, nav, header, aside")))),n=[];for(const s of e){let r=s;for(;r&&r.parentElement&&r.parentElement!==t&&r.parentElement!==document.body&&!(r.matches&&r.matches("article, section, li, [data-testid^='conversation-turn-'], [data-turn-id]"));){const a=r.parentElement;if(a.children&&a.children.length>=2&&a.tagName!=="MAIN"){const c=[...a.children].filter(o=>o!==r&&!(o.closest&&o.closest("form, #zs-root"))&&(o.textContent||"").trim().length>0);if(c.length>=1&&c.some(o=>o.querySelector&&o.querySelector(".markdown, [data-response-body], [data-markdown-text-style='assistant-message'], [data-assistant-markdown], .cm-editor, pre, .user-message-bubble-color, [data-message-role], [data-message-author-role], [data-content-search-unit-key]")||ct.test(o.textContent||"")||(o.textContent||"").includes("\u27E6ZS-SYS\u27E7")))break}r=a}r&&r!==t&&!n.includes(r)&&n.push(r)}return M(n)}function P(){let t=[];for(const e of Ht)try{const n=e().filter(r=>!(r.closest&&r.closest("#zs-root")));if(!n.length)continue;if(new Set(n.map(O).filter(Boolean)).size>=2)return n;t.length||(t=n)}catch{}try{const e=[...document.querySelectorAll("[data-message-author-role], [data-content-search-unit-key], [data-chatgpt-search-unit-key], [data-message-role='user'], [data-message-role='assistant'], [data-turn='user'], [data-turn='assistant'], [data-user-message-bubble], [data-testid='user-message'], [data-testid='assistant-message']")].filter(s=>!(s.closest&&s.closest("#zs-root"))),n=M(e);if(new Set(n.map(O).filter(Boolean)).size>=2)return n}catch{}if(t.length)return t;try{return Wt()}catch{return[]}}const St=()=>P().filter(j),Q=()=>St().length,Gt=()=>P().filter(Y).length;function k(t,e=0,n=0){if(!t||t.closest&&t.closest("#zs-root")||t.getAttribute&&t.getAttribute("aria-hidden")==="true")return!1;if(!t.getBoundingClientRect)return!0;const s=t.getBoundingClientRect();if(s.width<=0||s.height<=0||e&&s.width<e||n&&s.height<n)return!1;try{const r=getComputedStyle(t);if(r.display==="none"||r.visibility==="hidden")return!1}catch{}return!0}const Ft=['form[data-chatgpt-composer] [data-composer-markdown][contenteditable="true"][role="textbox"]','[data-composer-input] [contenteditable="true"][role="textbox"]',"#prompt-textarea","#mobile-composer-prompt","[data-mobile-composer-prompt]",'div.ProseMirror[contenteditable]:not([contenteditable="false"])','form[data-chatgpt-composer] [data-composer-markdown][contenteditable]:not([contenteditable="false"])','form [contenteditable][role="textbox"]:not([contenteditable="false"])','form textarea[name="prompt"]:not([aria-hidden="true"])','form textarea:not([aria-hidden="true"])','[data-testid="prompt-textarea"]'],Kt=['form [contenteditable]:not([contenteditable="false"])','main [contenteditable]:not([contenteditable="false"])'],m=()=>{if(V&&w&&w.isConnected&&k(w))return w;const t=document.querySelector('[data-zs-locked="1"]');if(t&&k(t))return t;for(const e of Ft)for(const n of document.querySelectorAll(e))if(k(n))return n;for(const e of Kt)for(const n of document.querySelectorAll(e))if(k(n,100,16))return n;return document.querySelector(l.editor)},B=()=>{const t=m();return t?t.tagName==="TEXTAREA"?t.value||"":t.textContent||"":""},R=()=>{const t=St();if(t.length)return t[t.length-1];const e=[...document.querySelectorAll("[data-message-id], .markdown, [data-markdown-text-style='assistant-message'], [data-assistant-markdown], [data-response-body]")].filter(r=>!(r.closest&&(r.closest("#zs-root")||r.closest("form, nav, aside, header")))),n=e.length?e[e.length-1]:null;if(!n)return null;const s=n.closest&&(n.closest(l.turn)||n.closest("[data-message-author-role], [data-message-role]"))||n;return O(s)===l.userRole?null:s},wt=t=>{if(!t||!t.getAttribute)return null;const e=t.getAttribute("data-chatgpt-search-message-ids");if(e)return e.trim();const n=t.getAttribute("data-content-search-unit-key")||t.getAttribute("data-chatgpt-search-unit-key");if(n)return n;const s=t.getAttribute("data-message-id");if(s)return s;const r=t.querySelector&&t.querySelector("[data-chatgpt-search-message-ids]");if(r){const o=r.getAttribute("data-chatgpt-search-message-ids");if(o)return o.trim()}const a=t.querySelector&&t.querySelector("[data-message-id]");if(a){const o=a.getAttribute("data-message-id");if(o)return o}const c=t.id&&!String(t.id).startsWith("zs-")?t.id:null;return t.getAttribute("data-turn-id")||t.getAttribute("data-turn-key")||c||t.getAttribute("data-testid")||t.getAttribute("data-test-id")||It(t)},Xt=()=>wt(R()),z=()=>P().length===0,Vt=()=>z()&&!/\/(?:u?c)\/[^/]+/.test(location.pathname)&&!!m(),D=()=>{const t=m();return t?t.closest("form")||t.parentElement:null},Zt=()=>{const t=m();return t?t.closest("[class*='prosemirror-parent'], [data-composer-primary], [data-mobile-composer-primary]")||t:null};function J(t){if(!t||t.closest&&t.closest("#zs-root"))return!1;if(!t.getBoundingClientRect)return!0;const e=t.getBoundingClientRect(),n=Math.min(window.innerWidth-16,1100);return e.width>=260&&e.width<=n&&e.height>=36&&e.height<=320&&e.top>=4&&e.bottom<=window.innerHeight+20}function Yt(){const t=m();if(!t)return null;const e=t.closest("[class*='composer-surface']");if(e&&k(e)&&J(e))return e;const n=D();let s=t.parentElement;for(let r=0;r<8&&s&&s!==document.body&&s.tagName!=="MAIN"&&!(s.closest&&s.closest("#zs-root"));r++){if([...s.classList||[]].some(c=>c.startsWith("rounded"))&&J(s))return s;s=s.parentElement}return n&&J(n)?n:null}function At(t){V=t;const e=m();if(t){if(!e)return;w=e,e.tagName==="TEXTAREA"?e.setAttribute("readonly",""):(e.dataset.zsPrevCe||(e.dataset.zsPrevCe=e.getAttribute("contenteditable")||"true"),e.setAttribute("contenteditable","false")),e.setAttribute("data-zs-locked","1");return}const n=[];e&&n.push(e),w&&w!==e&&w.isConnected&&n.push(w),w=null;for(const s of n)if(s.getAttribute("data-zs-locked")==="1")s.tagName==="TEXTAREA"?s.removeAttribute("readonly"):(s.setAttribute("contenteditable",s.dataset.zsPrevCe||"true"),delete s.dataset.zsPrevCe),s.removeAttribute("data-zs-locked")}const E=t=>!t||!!t.disabled||t.getAttribute&&t.getAttribute("aria-disabled")==="true";
  const isExplicitSend = (btn) => !!btn?.matches?.(
    'button[data-testid="send-button"], button[data-test-id="send-button"], button[data-composer-action="send"], button[data-composer-submit="send"], button[aria-label^="Send" i], button[aria-label^="Envoyer" i]'
  );
  const Qt = (b) => {
    // Do not treat a toolbar icon, composer microphone, or Send itself as Stop.
    if (!b?.matches?.('#composer-submit-button, button[data-composer-submit]') || isExplicitSend(b) ||
        b.matches('[aria-haspopup], [data-start-voice], [data-start-dictation]')) return false;
    const label = [b.getAttribute("aria-label"), b.getAttribute("data-testid")].join(" ");
    if (/voice|dictat|speech|attach|add files|menu|model|reason|think/i.test(label)) return false;
    const rect = b.querySelector("svg rect");
    return !!rect && !b.querySelector("svg path, svg line, svg polyline, svg circle");
  };
const v=t=>{if(!t)return!1;if(t.hasAttribute&&(t.hasAttribute("data-stop-streaming")||t.hasAttribute("data-stop-generating")||t.getAttribute("data-is-streaming")==="true")||t.querySelector&&t.querySelector("[data-composer-stop-icon]"))return!0;const e=t.getAttribute&&(t.getAttribute("data-testid")||t.getAttribute("data-test-id"))||"";if(e==="stop-button"||/\bstop\b/i.test(e))return!0;const n=(t.getAttribute&&(t.getAttribute("aria-label")||t.getAttribute("title"))||"").trim();return/^(?:stop|interrompre|cancel|abort|detener|abbrechen|ferma|parar)\b/i.test(n)||/\bstop\s+(?:generat|stream|respons)/i.test(n)?!0:Qt(t)},G=t=>{if(!t||t.closest&&t.closest("#zs-root")||t.closest&&t.closest("nav, aside, header, [data-message-author-role], [data-message-role]"))return!0;if(v(t)||isExplicitSend(t))return!1;if(t.hasAttribute&&(t.hasAttribute("data-start-dictation")||t.hasAttribute("data-start-voice")||t.hasAttribute("data-composer-action")||t.hasAttribute("aria-haspopup")||t.hasAttribute("aria-expanded"))||t.getAttribute&&t.getAttribute("role")==="combobox")return!0;const e=t.getAttribute&&(t.getAttribute("data-testid")||"")||"",n=t.getAttribute&&(t.getAttribute("aria-label")||"")||"";return/voice|dictat|speech|attach|add files|expand|close|dismiss|menu/i.test(`${e} ${n}`)},kt=()=>{const t=m(),e=D(),n=t&&t.closest?t.closest("[class*='composer-surface'], [data-chatgpt-composer], [data-composer-primary], [data-testid*='composer']"):null,s=[];return e&&s.push(e),n&&n!==e&&s.push(n),s},Et=()=>y()||S(),y=()=>{const t=`${l.stopBtn}, #composer-submit-button, button[data-composer-submit], button`;for(const e of kt())for(const n of e.querySelectorAll(t))if(!G(n)&&k(n)&&v(n))return n;for(const e of document.querySelectorAll('#composer-submit-button, button[data-composer-submit], button[data-testid="stop-button"], button[data-stop-streaming], button[data-stop-generating]'))if(!G(e)&&k(e)&&v(e))return e;return null};
  const S = () => {
    if (y()) return null;
    let disabled = null;
    const explicit = '#composer-submit-button, button[data-composer-submit], button[data-testid="send-button"], button[data-test-id="send-button"], button[data-composer-action="send"]';
    const roots = kt();
    const candidates = [...roots.map(root => [root, explicit]), ...roots.map(root => [root, l.submitBtn]), [document, explicit]];
    for (const [root, selector] of candidates) {
      for (const b of root.querySelectorAll(selector)) {
        if (G(b) || !k(b) || v(b)) continue;
        if (E(b)) { disabled ||= b; continue; }
        return b;
      }
    }
    return disabled;
  };
function tt(t){return t?A(t,".zs-chip"):""}const Jt=t=>tt(t===void 0?R():t).length;let C=-1,x=0,F=null;function te(){const t=R(),e=tt(t).length,n=Date.now();if(t!==F||e<C-400){F=t,C=e,x=n;return}e>C&&(C=e,x=n)}const ee=t=>C>1&&Date.now()-x<t,et=25e3;let $=0,vt=!1,K=!1,nt=!1,Tt=null,Rt=-1;const Ct=t=>!t||t.querySelector&&t.querySelector('.result-streaming, [aria-busy="true"], [data-is-streaming="true"]')?!1:t.getAttribute&&t.getAttribute("data-message-complete")==="true"?!0:!!(t.querySelector&&t.querySelector("[data-assistant-message-actions]"));function q(){te(),(Tt!==F||C<Rt-400)&&(nt=!1,Tt=F);const t=y(),e=Date.now();if(t){$||($=e,K=vt),nt=!0,Rt=C;const s=R(),r=e-x;if(s&&Ct(s)&&C>0&&(E(t)?r>2e3:r>15e3))try{const c=Lt().reply;if(typeof ZSParse>"u"||!ZSParse.hasOpenToolBlock(c))return!1}catch{return!1}if(K&&!E(t)){const c=P();if((c.length>0&&Y(c[c.length-1])||s&&(!s.querySelector(l.reply)||tt(s).trim()===""))&&e-$<Z.WARMUP_MS)return!0}const a=K?et:2e3;return e-x<et||e-$<a}$=0,K=!1,vt=!0;const n=R();return n&&n.querySelector&&n.querySelector('.result-streaming, [aria-busy="true"], [data-is-streaming="true"]')&&e-x<et?!0:nt?e-x<(Ct(n)?350:900):ee(Z.GEN_IDLE_MS)}const ne=q,se=q,re=q;const ie=()=>!1;function qt(){for(const t of document.querySelectorAll("button"))if(t.offsetParent!==null&&N.continueBtn.test((t.innerText||"").trim()))return t;return null}function ce(){const t=qt();if(!t)return!1;try{return t.click(),!0}catch{return!1}}function le(){try{const t=R();return t?{th:0,rp:yt(t).length}:{th:0,rp:0}}catch{return{}}}function Lt(){const t=R();if(!t)return{present:!1,reply:"",thinking:"",item:null};const{nodes:e,fallback:n}=W(t),s=n?`.zs-chip, ${b}, button, [role="toolbar"], .sr-only`:`.zs-chip, ${b}`;return{present:!0,reply:e.map(r=>A(r,s)).join(`
`).trim(),thinking:"",item:t}}async function h(t,e){if(e<=0)return!1;if(t())return!0;const n=Date.now()+e;return new Promise((s,r)=>{let a=null,c=null,o=null,i=!1;const u=D();function d(g,X){i||(i=!0,clearTimeout(c),clearTimeout(o),a&&a.disconnect(),u&&u.removeEventListener&&u.removeEventListener("input",_),X?r(X):s(g))}function p(){if(!i)try{if(Date.now()>=n)return d(!1);t()&&d(!0)}catch(g){d(!1,g)}}function _(){i||o!==null||document.hidden||(o=setTimeout(()=>{o=null,p()},25))}function f(){c=null,p(),i||(c=setTimeout(f,Math.min(120,Math.max(1,n-Date.now()))))}if(u&&!document.hidden&&typeof MutationObserver=="function")try{a=new MutationObserver(_),a.observe(u,{childList:!0,subtree:!0,characterData:!0,attributes:!0,attributeFilter:["disabled","aria-disabled","data-testid","data-test-id","aria-label","aria-busy"]}),u.addEventListener&&u.addEventListener("input",_)}catch{a&&a.disconnect(),a=null}c=setTimeout(f,Math.min(120,Math.max(1,n-Date.now())))})}const ue=139300,st=12e4,U=600,xt=25;function de(t){if(!t)return t;const e=String(t).split(`
`);if(t.length<=st&&e.length<=U)return t;const n=a=>`

[\u2026ZeroScript: result truncated (${a}) so it can be pasted into ChatGPT's composer without freezing the page. Do NOT re-run the command; work with the head and tail shown here\u2026]

`;let s,r;if(e.length>U){const a=Math.floor(U*.85),c=U-a;r=`${e.length-U} of ${e.length} lines omitted`,s=e.slice(0,a).join(`
`)+n(r)+e.slice(e.length-c).join(`
`)}else s=t;if(s.length>st){const a=st-300,c=Math.floor(a*.85);r=`${s.length-a} of ${s.length} characters omitted`,s=s.slice(0,c)+n(r)+s.slice(s.length-(a-c))}return T("send.truncated",{from:t.length,to:s.length,lines:e.length}),s}function rt(t){t.focus();const e=window.getSelection(),n=document.createRange();n.selectNodeContents(t),e.removeAllRanges(),e.addRange(n)}async function Me(t,e){rt(t);const n=new DataTransfer;return n.setData("text/plain",e),t.dispatchEvent(new ClipboardEvent("paste",{clipboardData:n,bubbles:!0,cancelable:!0})),e.trim()?await h(()=>(t.textContent||"").trim().length>0,3e3):!0}function fe(){return typeof MessageChannel>"u"?I(0):new Promise(t=>{const e=new MessageChannel;e.port1.onmessage=()=>t(),e.port2.postMessage(null)})}async function at(t,e,guard=()=>{}){guard();if(t.tagName==="TEXTAREA"){t.focus();const r=window.HTMLTextAreaElement&&window.HTMLTextAreaElement.prototype,a=r&&Object.getOwnPropertyDescriptor(r,"value");t._valueTracker&&typeof t._valueTracker.setValue=="function"&&t._valueTracker.setValue(e?"":"x"),a&&a.set?a.set.call(t,e):t.value=e;try{t.dispatchEvent(new InputEvent("input",{bubbles:!0,inputType:"insertText",data:e}))}catch{t.dispatchEvent(new Event("input",{bubbles:!0}))}t.dispatchEvent(new Event("change",{bubbles:!0}));return}rt(t);const n=String(e).split(`
`),s=Date.now();for(let r=0;r<n.length;r++){guard();if(!t.isConnected)throw new Error("ChatGPT replaced its editor during insertion.");if(n[r]&&document.execCommand("insertText",!1,n[r]),r<n.length-1&&document.execCommand("insertLineBreak"),r&&r%xt===0&&(await(typeof document<"u"&&document.hidden?fe():I(0)),document.activeElement!==t)){t.focus();const a=window.getSelection(),c=document.createRange();c.selectNodeContents(t),c.collapse(!1),a.removeAllRanges(),a.addRange(c)}}n.length>xt&&T("send.insertDone",{lines:n.length,ms:Date.now()-s})}let _t=!1;async function me(t,e,guard=()=>{},frame=null){guard();const n=String(e).split(`
`);if(t.tagName==="TEXTAREA"||n.length<8||n.length>650||n.some(o=>o.length>4e3))return at(t,e,guard);const s=()=>{guard();if(document.hidden||!t.isConnected)throw new Error("Composer detached or hidden. Submission paused; check the draft.");if(document.activeElement!==t){t.focus();const o=window.getSelection(),i=document.createRange();i.selectNodeContents(t),i.collapse(!1),o.removeAllRanges(),o.addRange(i)}};rt(t);let r=performance.now(),a=!0;for(let o=0;o<n.length;){s();let i=o+1,u=n[o];for(;i<n.length&&i-o<6&&u.length+1+n[i].length<=4e3;)u+=`
`+n[i++];if(u&&!document.execCommand("insertText",!1,u)){a=!1;break}if(i<n.length&&!document.execCommand("insertLineBreak")){a=!1;break}o=i,o<n.length&&performance.now()-r>=12&&(await I(0),r=performance.now())}s();const c=(t.innerText||"").replace(/\s+/g," ").trim();if(!(a&&(c===String(e).replace(/\s+/g," ").trim()||frame&&setupDraftMatches(t,deliveryText(e),frame))))return _t=!0,at(t,e,guard)}async function Nt(t,e,guard=()=>{},frame=null){guard();return _t?await at(t,e,guard):await me(t,e,guard,frame)}
  // A cleared editor, a toolbar icon or a detached React subtree is NOT a
  // delivery receipt. Only continue the agent from the matching new user turn.
  const deliveryText = (s) => String(s || "").replace(/[\u200b\ufeff]/g, "").replace(/\s+/g, " ").trim();
  function deliveryEditor() {
    const node = m();
    if (!node || !node.isConnected || !k(node) ||
        node.closest('#pending-home-input, [data-testid="pending-home-input"], [aria-hidden="true"], [inert], [aria-disabled="true"], #zs-root, [data-message-author-role], [data-message-role], .cm-editor')) return null;
    const ours = node.getAttribute("data-zs-locked") === "1";
    if (node.tagName === "TEXTAREA") return !node.disabled && (ours || !node.readOnly) ? node : null;
    return ours || node.isContentEditable ? node : null;
  }
  function deliveryDraft(node) {
    return deliveryText(node.tagName === "TEXTAREA" ? node.value : (node.innerText || node.textContent));
  }
  // ProseMirror rewrites URLs into link chips and may insert extra line
  // boundaries, directional marks and globe icons. Preserve every substantive
  // character: compare the entire framed body, never just length or tags.
  function setupDraftMatches(ed, expected, frame) {
    if (!frame || ed.tagName === "TEXTAREA") return deliveryDraft(ed) === expected;
    const compact = value => String(value || "").normalize("NFC")
      .replace(/[\s\u00ad\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]/g, "");
    const want = compact(expected);
    if (!want.includes(frame.begin) || !want.endsWith(frame.end)) return false;
    const richLink = 'a[href], [data-href], [data-url], [data-link-url]';
    if (!ed.querySelector(richLink) && (compact(ed.textContent) === want || compact(ed.innerText) === want)) return true;
    const parts = [];
    const walk = node => {
      if (node.nodeType === 3) { parts.push(node.nodeValue); return; }
      if (node.nodeType !== 1 || node.matches("br, svg, .ProseMirror-separator, .ProseMirror-trailingBreak")) return;
      if (node.matches(richLink)) {
        const href = ["href", "data-href", "data-url", "data-link-url"].map(attr => node.getAttribute(attr)).find(v => /^https?:\/\//i.test(v || ""));
        if (href) {
          if (expected.includes(href)) { parts.push(href); return; }
          // A browser-resolved href may add only the slash on a bare host.
          if (/^https?:\/\/[^/?#]+\/$/i.test(href) && expected.includes(href.slice(0, -1))) {
            parts.push(href.slice(0, -1)); return;
          }
        }
      }
      for (const child of node.childNodes) walk(child);
    };
    walk(ed);
    const got = compact(parts.join(""));
    return got === want || got.replace(/(?:🌐|🔗|↗|\ufffc)\ufe0f?(?=https?:\/\/)/gi, "") === want;
  }
  function existingDraft(node) {
    const form = node.closest("form") || node.parentElement;
    return deliveryDraft(node) || (form && [...form.querySelectorAll(
      'input[type=file], [data-testid="attachment-preview"], [data-testid="file-preview"], [data-testid^="attachment-item"], [data-composer-attachment]'
    )].some(el => el.tagName === "INPUT" ? el.files?.length : k(el)));
  }
  const deliveryRoleSelector = (role, short) => [
    ...["data-message-author-role", "data-message-role", "data-conversation-role", "data-turn", "data-author-role", "data-message-author", "data-role"].map(a => '[' + a + '="' + role + '"]'),
    ...["data-content-search-unit-key", "data-chatgpt-search-unit-key"].flatMap(a => [role, short].map(v => '[' + a + '$=":' + v + '"]')),
    '[data-testid="' + role + '-message"]'
  ].join(",");
  const deliveryUserSelector = deliveryRoleSelector("user", "u") + ", " + l.userBubble;
  const deliveryAssistantSelector = deliveryRoleSelector("assistant", "a") + ", [data-response-body], [data-assistant-markdown-root], [data-assistant-markdown], [data-markdown-text-style='assistant-message']";
  const deliveryExcluded = '#zs-root, .zs-chip, form, nav, aside, script, style, button, [role="toolbar"], [data-user-message-actions], [data-message-content-controls]';
  function deliveryUsers() {
    // Search all role tiers: during hydration a new user turn may use a
    // different wrapper from the older turns chosen by allItems().
    const nodes = new Set(P().filter(Y));
    for (const el of document.querySelectorAll(deliveryUserSelector)) nodes.add(el);
    return [...nodes].filter(el => !el.closest(deliveryExcluded + ", " + deliveryAssistantSelector));
  }
  function framedSetup(text) {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    const key = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
    const begin = "ZSBEGIN" + key, end = "ZSEND" + key;
    // Leave ZeroScript's own SYS marker and result header at offset zero.
    const header = /^(?:\u27e6ZS-SYS\u27e7|Output of 'list_(?:commands|tools)':)[ \t]*\r?\n/.exec(text)?.[0] || "";
    const body = text.slice(header.length);
    const note = "ZSBEGIN and ZSEND are delivery markers only. Do not repeat them.";
    return {begin, end, text: header + begin + "\n" + note + "\n" + body + "\n" + end};
  }
  function hasSetupReceipt(el, frame) {
    // Both tags must be in the SAME new user bubble. Don't concatenate
    // separate turns or let an assistant echo or our own result card count.
    if (el.querySelector(deliveryAssistantSelector)) return false;
    for (const child of el.querySelectorAll(deliveryUserSelector)) {
      if (child.closest(deliveryExcluded)) continue;
      const nested = (child.textContent || "").replace(/[\s\u200b-\u200f\ufeff]/g, "");
      if (nested.includes(frame.begin) || nested.includes(frame.end)) return false;
    }
    const check = value => {
      const compact = value.replace(/[\s\u200b-\u200f\ufeff]/g, "");
      const start = compact.indexOf(frame.begin);
      return start >= 0 && compact.indexOf(frame.end, start + frame.begin.length) > start + frame.begin.length;
    };
    return check(deliveryPayload(el));
  }
  function deliveryPayload(el) {
    if (!el.querySelector(deliveryExcluded)) return el.textContent || "";
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let node, value = "";
    while ((node = walker.nextNode())) {
      if (!node.parentElement?.closest(deliveryExcluded)) value += node.nodeValue;
    }
    return value;
  }
  // Bind an optional canonical ID only to a user bubble that contained
  // BOTH fresh markers. No weak IDs, shell IDs or inferred assistant roles.
  function stableDeliveryId(el) {
    if (!el || !el.closest(deliveryUserSelector) || el.closest(deliveryAssistantSelector)) return "";
    const node = el.closest("[data-message-id]");
    if (!node || node.closest(deliveryAssistantSelector) || node.querySelector(deliveryAssistantSelector)) return "";
    const id = node.getAttribute("data-message-id") || "";
    return /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id) && /[1-9a-f]/i.test(id) ? id : "";
  }
  // Only in memory, only during this startup. Never infer a new successful
  // delivery from an ID or a prefix alone. A known ID can re-identify an
  // already verified setup after ChatGPT folds or re-parents its body.
  function setupReceiptCheck({begin, end}, accepted) {
    const frame = {begin, end}, until = Date.now() + 120000;
    let pairedId = stableDeliveryId(accepted);
    const receiptStatus = () => {
      if (Date.now() >= until) return "expired";
      const users = deliveryUsers().filter(el => {
        const text = (el.textContent || "").trim();
        if (!el.isConnected || !text) return false;
        // The accessible "You said:" heading may be a sibling of the
        // real user payload in ChatGPT's canonical conversation layout.
        if (el.matches('.sr-only, h5, h6, [data-conversation-role="user"]') &&
            !el.hasAttribute("data-message-id") && !el.querySelector(deliveryUserSelector) &&
            (/^(?:you said|vous avez dit|you|user)\s*[:：]?$/i.test(text) ||
             (el.matches(".sr-only") && text.length <= 40))) return false;
        return true;
      });
      if (!users.length) return "missing";
      if (users.length > 40 || !users.some(el => users.every(other => other === el || el.contains(other)))) return "ambiguous";
      const matching = users.filter(el => hasSetupReceipt(el, frame));
      if (matching.length > 1) return "ambiguous";
      if (matching.length === 1) {
        const liveId = stableDeliveryId(matching[0]);
        if (!pairedId && liveId) pairedId = liveId;
        return "valid";
      }
      if (!pairedId) return "wrong";
      // Some remounts show only the beginning of a long message. Require
      // the same explicit UUID and the original leading random marker,
      // and reject any contradictory complete endpoint on that same turn.
      for (const el of users) {
        if (stableDeliveryId(el) !== pairedId || el.querySelector(deliveryAssistantSelector)) continue;
        const text = deliveryPayload(el).replace(/[\s\u200b-\u200f\ufeff]/g, "");
        const tags = text.match(/ZS(?:BEGIN|END)[a-f0-9]{32}/gi) || [];
        if (tags.some(tag => tag !== begin && tag !== end)) return "wrong";
        if (text.includes(begin) && !text.includes(end)) return "valid";
      }
      return "wrong";
    };
    return {matchesDelivery: () => receiptStatus() === "valid", receiptStatus};
  }
  // A folded or unmounted user bubble is not proof either way. Only the
  // core can complete a pending send, using the exact unique challenge in
  // the new assistant reply. This guard rejects contrary evidence; it never
  // infers delivery from "Ready", a clear composer, or visual DOM ordering.
  function catalogReceipt(frame, challenge, previous) {
    if (!frame || !/^Ready [0-9a-f]{24}$/.test(challenge || "") ||
        !frame.text.slice(-400).includes(challenge)) return null;
    const header = /^(Output of 'list_(?:commands|tools)':)\s*/.exec(frame.text);
    const key = qe();
    if (!header || !key) return null;
    const compact = s => String(s || "").replace(/[\s\u200b-\u200f\ufeff]/g, "").replace(/[‘’]/g, "'");
    const head = compact(header[1]), start = head + frame.begin;
    const until = Date.now() + 90000;
    const oldIds = new Set([...previous].map(stableDeliveryId).filter(Boolean));
    const oldTags = new Set([...previous].map(el => compact(deliveryPayload(el)).match(/ZSBEGIN[a-f0-9]{32}/)?.[0]).filter(Boolean));
    let seenId = "", conflict = false;
    const block = () => { conflict = true; return 0; };
    return () => {
      if (conflict || Date.now() >= until || qe() !== key) return 0;
      // A ChatGPT turn can have a role on both its container and a child,
      // a separate accessibility label, or even a second rendering of one
      // message UUID. Only count distinct explicit user turns, not aliases.
      const users = deliveryUsers().filter(el => el.isConnected && el.matches(deliveryUserSelector) &&
        !el.matches(".sr-only, h5, h6") && !el.querySelector(deliveryAssistantSelector));
      if (users.length > 120) return block();
      const roots = users.filter(el => !users.some(p => p !== el && p.contains(el)));
      const fresh = new Set();
      let full = false;
      for (const root of roots) {
        const own = users.filter(el => root.contains(el));
        const id = own.map(stableDeliveryId).find(Boolean) || "";
        const raw = compact(deliveryPayload(root));
        if (!raw || /^(?:Yousaid|Vousavezdit|You|User)[:：]?$/i.test(raw)) continue;
        const tags = raw.match(/ZS(?:BEGIN|END)[a-f0-9]{32}/g) || [];
        if (oldIds.has(id) || tags.some(tag => oldTags.has(tag)) ||
            (own.some(el => previous.has(el)) && !raw.includes(frame.begin))) continue;
        if (tags.some(tag => tag !== frame.begin && tag !== frame.end)) return block();
        const started = raw.includes(start);
        if (!started && !(id && id === seenId) && !raw.includes(head)) return block();
        // The nonce and role were first seen on this freshly submitted
        // user turn. Its body may be replaced or folded before the reply.
        if (started && id) seenId = id;
        fresh.add(id || root);
        if (fresh.size > 1) return block();
        if (!started) continue;
        for (const el of own) {
          for (const attr of ["data-user-message-copy", "data-message-content", "aria-label"]) {
            const value = compact(el.getAttribute(attr));
            const i = value.indexOf(start);
            if (i >= 0 && value.indexOf(frame.end, i + start.length) > i + start.length) full = true;
          }
        }
      }
      // 1 = pending the independent exact response check, NOT acknowledged.
      return full ? 2 : 1;
    };
  }
  function matchesDelivery(el, expected) {
    const skip = '.zs-chip, .sr-only, button, [role="toolbar"], [data-user-message-actions], [data-message-content-controls]';
    const body = el.querySelector(l.userBubble + ", .whitespace-pre-wrap");
    const matches = (node) => {
      if (deliveryText(A(node, skip)) === expected) return true;
      // The general response reader skips data-conversation-role as an
      // accessibility marker. Some user turns put their whole payload there.
      // Preserve every non-UI text node, including CSS-folded text, and
      // reconstruct layouts that render each line as a sibling inline span.
      const lines = [];
      const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
      let part;
      while ((part = walker.nextNode())) {
        if (part.parentElement?.closest(skip + ', script, style, [data-conversation-role="assistant"]')) continue;
        lines.push(part.nodeValue);
      }
      if (deliveryText(lines.join("")) === expected || deliveryText(lines.join("\n")) === expected) return true;
      // In a labeled bubble the actual payload can be one text node
      // between the sender label and timestamp. Never accept just a prefix,
      // a cleared input, or text from the assistant as a receipt.
      return expected.length >= 96 && lines.some(s => deliveryText(s) === expected);
    };
    return (body && matches(body)) || matches(el);
  }
  async function pe(text, images, options = {}) {
    // Only the startup handshake supplies a cancellation hook. Manual sends
    // and ordinary tool results keep their original payload unchanged.
    const frame = typeof options?.isCancelled === "function" ? framedSetup(text) : null;
    if (frame) text = frame.text;
    const original = text;
    text = de(text);
    if (options?.isCancelled && text !== original)
      throw new Error("ChatGPT setup is too large. Shorten the custom prompt or reduce enabled tools and skills, then try again.");
    const expected = deliveryText(text);
    if (!expected) throw new Error("No message to send to ChatGPT.");
    const path = location.pathname;
    const wasLocked = V;
    const cancelled = () => !!options?.isCancelled?.();
    const check = (submitted = false) => {
      if (cancelled()) throw new Error("ChatGPT send cancelled.");
      if (!submitted && (document.hidden || location.pathname !== path))
        throw new Error("ChatGPT changed tabs or chats before sending. Check the draft and try again.");
    };
    const guardDraft = () => { throw new Error("ChatGPT has an unsent draft or attachment. Save it or clear the composer, then try again."); };
    const canWrite = () => {
      check();
      return !!deliveryEditor() && !y() && !q();
    };
    if (!await h(canWrite, 5000))
      throw new Error("ChatGPT is still loading or generating. Wait for it to finish, then try again.");
    const previous = new Set(deliveryUsers());
    let ed;
    try {
      // One retry for hydration replacing an editor BEFORE any submit. Never
      // replay a click after a timeout: the first click may still be in flight.
      for (let pass = 0; pass < 2; pass++) {
        check();
        ed = deliveryEditor();
        if (!ed || y()) throw new Error("ChatGPT's composer is not ready. Try again in a moment.");
        if (wasLocked && ed.getAttribute("data-zs-locked") === "1") {
          if (ed.tagName === "TEXTAREA") ed.removeAttribute("readonly");
          else ed.setAttribute("contenteditable", ed.dataset.zsPrevCe || "true");
        }
        if (existingDraft(ed)) guardDraft();
        let submitted = false, manualEdit = false;
        const protect = ev => { if (ev.isTrusted) manualEdit = true; };
        const actions = frame ? ["keydown", "paste", "cut", "drop", "compositionstart"] : [];
        for (const name of actions) ed.addEventListener(name, protect, true);
        const intact = () => !manualEdit && setupDraftMatches(ed, expected, frame);
        try {
          await Nt(ed, text, check, frame);
          await I(50); // React may replace the editor after the input event.
          check();
          if (ed !== deliveryEditor() || !ed.isConnected) throw new Error("ChatGPT replaced the editor.");
          if (!intact()) throw new Error("ChatGPT did not keep the full message. Check the draft before retrying.");
          if (images?.length && !await Mt(images))
            throw new Error("ChatGPT did not finish attaching the images.");
          let send;
          const ready = await h(() => {
            check();
            if (ed !== deliveryEditor() || !ed.isConnected) throw new Error("ChatGPT replaced the editor.");
            if (!intact()) throw new Error("The ChatGPT draft changed. Check it before retrying.");
            send = S();
            return !!send && !E(send);
          }, images?.length ? 25000 : 5500);
          if (!ready) throw new Error("ChatGPT's Send button is unavailable. Check the draft and any limits shown in ChatGPT.");
          check();
          if (y() || q() || deliveryUsers().some(el => !previous.has(el)))
            throw new Error("The ChatGPT conversation changed before sending. Check the draft and try again.");
          if (!send?.isConnected || E(send) || v(send) || !intact())
            throw new Error("ChatGPT's composer changed before sending. Check the draft and try again.");
          const catalog = catalogReceipt(frame, options?.catalogChallenge, previous);
          const clicked = Date.now();
          submitted = true;
          send.click();
          let accepted, pendingCatalog = false;
          const ack = await h(() => {
            check(true);
            accepted = deliveryUsers().find(el => !previous.has(el) && (frame ? hasSetupReceipt(el, frame) : matchesDelivery(el, expected)));
            if (accepted || !catalog) return !!accepted;
            const proof = catalog();
            if (proof === 2) return true;
            pendingCatalog = proof === 1 && Date.now() - clicked >= 1000;
            return pendingCatalog;
          }, 12000);
          if (pendingCatalog) {
            return {acknowledged: false, pendingCatalog: true, matchesCatalog: () => !!catalog()};
          }
          if (!ack) throw new Error("Could not confirm this message in ChatGPT. Check the chat before retrying to avoid sending it twice.");
          T("send.confirmed", {chars: text.length});
          if (catalog) return {acknowledged: true, matchesCatalog: () => !!catalog()};
          return frame && accepted ? {acknowledged: true, ...setupReceiptCheck(frame, accepted)} : {acknowledged: true};
        } catch (error) {
          if (submitted || manualEdit || pass || images?.length || (ed.isConnected && ed === m())) throw error;
          if (!await h(canWrite, 2500) || existingDraft(deliveryEditor())) throw error;
          T("send.editorReplaced", {});
        } finally {
          for (const name of actions) ed.removeEventListener(name, protect, true);
        }
      }
    } finally {
      if (wasLocked && V && !cancelled()) At(true);
    }
  }

function he(){const t=y();if(t)try{t.click()}catch{}}function ge(){return{ready:!0}}
  async function be(reason) {
    if (!await h(() => !!deliveryEditor(), 6000))
      return {ready:false, detail:"ChatGPT's composer is still loading. Reload this tab, then try again."};
    if (y() || q())
      return {ready:false, detail:"ChatGPT is generating a reply. Wait until it finishes, then try again."};
    if (existingDraft(deliveryEditor()))
      return {ready:false, detail:"Save or clear your unsent ChatGPT draft and attachments before starting."};
    T("mode_ready", {reason, provider:"chatgpt", hasEditor:true});
    return {ready:true};
  }
const ye=()=>{const t=Et();return!!t&&!v(t)&&E(t)},Se=()=>{const t=Et();return!!t&&v(t)&&E(t)&&!q()};function we(){for(const t of document.querySelectorAll("div,p,section")){if(!k(t)||t.children.length>6)continue;const e=(t.innerText||"").trim();if(e.length>12&&e.length<400&&N.paused.test(e))return e.slice(0,240)}return null}function Ae(){try{for(const t of document.querySelectorAll(l.errorSurfaces)){if(!k(t)||t.closest(l.msg))continue;const e=(t.innerText||"").trim();if(e.length>8&&e.length<600&&N.contextLimit.test(e))return e.slice(0,240)}if(B().trim()!==""){if(Se())return`ChatGPT's composer is stuck on "stop" and won't send - reload the page to recover this conversation.`;if(ye())return we()||"ChatGPT will not accept the message - its send button is disabled (quota reached, or the chat is paused)."}}catch{}return m()?null:"The input box disappeared (session ended?)."}const ke=t=>N.tooLong.test(t),Ee=t=>N.busy.test(t);function ve(t,e){const n=t.mimeType||"image/jpeg",s=atob(t.data),r=new Uint8Array(s.length);for(let c=0;c<s.length;c++)r[c]=s.charCodeAt(c);const a=n.includes("png")?"png":"jpg";return new File([r],`zeroscript_${Date.now()}_${e}.${a}`,{type:n})}async function Mt(t){const e=m();if(!e||!t||!t.length)return!1;const n=new DataTransfer;if(t.forEach((r,a)=>{try{n.items.add(ve(r,a))}catch{}}),!n.items.length)return!1;e.focus(),e.dispatchEvent(new ClipboardEvent("paste",{clipboardData:n,bubbles:!0,cancelable:!0}));const s=document.querySelector('input[data-testid="upload-photos-input"]')||document.querySelector('input[type="file"]');if(s)try{s.files=n.files,s.dispatchEvent(new Event("change",{bubbles:!0}))}catch{}return await h(()=>{const r=D();return!!(r&&r.querySelector("img, [class*='preview'], [class*='thumbnail']"))},15e3)}function Te(){try{const t=D();if(!t)return;t.querySelectorAll("[aria-label*='upprimer'], [aria-label*='emove'], [aria-label*='Remove'], [class*='delete'], [class*='remove']").forEach(e=>{try{e.click()}catch{}})}catch{}}function Re(){return document.querySelector('a[data-testid="create-new-chat-button"]')||[...document.querySelectorAll('a[href="/"], button')].find(t=>t.offsetParent!==null&&/new chat|nouvelle discussion|nouveau chat/i.test(t.getAttribute("aria-label")||t.textContent||""))||null}async function Ce(){const t=Re();if(!t)return!1;const e=location.pathname;try{t.click()}catch{}return await h(()=>location.pathname!==e&&z()&&!!m(),6e3),await h(()=>z()&&!!m(),2e3),!0}const qe=()=>/\/(?:u?c)\/[^/]+/.test(location.pathname)?location.pathname:"",Le='- WHEN THE USER ASKS TO BUILD, EDIT, OR INSPECT IN ROBLOX STUDIO: output one fenced ZeroScript command block (```json or ```\n###LUA###\n...\n###END_LUA###\n```) so the extension runs it. Do not explain why you cannot execute locally, do not give manual steps, and never output raw ```lua blocks.\n- WHEN THE USER SENDS AN IMAGE: treat it as reference material for their Studio project (do NOT generate or edit images unless explicitly asked).';function xe(t){document.addEventListener("keydown",e=>{if(!e.isTrusted||e.key!=="Enter"||e.shiftKey||e.isComposing)return;const n=m();if(!(!n||!n.contains(e.target))&&B().trim()!==""&&!t.isBlocked()){if(!t.isStarted()){if(!z())return;t.onBlockedAttempt();return}t.onUserMessage(Q())}},!0),document.addEventListener("click",e=>{if(!e.isTrusted||!m())return;const n=e.target,s=n&&n.closest&&n.closest("button");if(s&&N.continueBtn.test((s.innerText||"").trim())){t.onNativeContinue();return}const r=n&&n.closest&&n.closest(l.stopBtn);if(r&&v(r)){t.onNativeStop();return}const a=n&&n.closest&&n.closest(l.submitBtn);if(a&&v(a)){t.onNativeStop();return}if(a&&!t.isBlocked()){if(!t.isStarted()){if(!z())return;t.onBlockedAttempt();return}t.onUserMessage(Q())}},!0)}const ot=/"(?:command|tool)"\s*:\s*"|###\s*lua|###mcp_tool###/i,Bt=/###\s*(?:lua(?:\s*[:\-_ ]\s*(?:edit|client|server))?\s*(?:###|---)|mcp_tool\s*###)/i,zt=/###\s*end[_\- ]?(?:lua|mcp_tool)\s*###/i;function _e(t,e){let n=t;for(let s=0;s<8&&n&&n.parentElement&&n.parentElement!==e;s++){const r=n.parentElement;if(r.matches&&r.matches("section[aria-label='DIL content'], [data-assistant-markdown], [data-assistant-markdown-root], .markdown, [data-response-body]")||r.querySelector&&(r.querySelector("p")||r.querySelector(".zs-chip")))break;const a=(r.className||"").toString();if(!(r.tagName==="PRE"||r.querySelector&&r.querySelector("[data-message-content-controls], button, svg")||/rounded|code|contain-inline|border|bg-token/i.test(a)))break;n=r}return n}function Ne(t){const{nodes:e}=W(t);let n=null;const s=(r,a)=>{r.classList.add("zs-tool-hide"),a&&a.classList.add("zs-cmd-mask"),n=n||{parent:r.parentElement,ref:r}};for(const r of e){r.querySelectorAll('pre, .cm-editor, [class*="code-block"]').forEach(o=>{if(o.closest&&(o.closest(".zs-chip")||o.closest(".zs-tool-hide")))return;(o.querySelectorAll&&[...o.querySelectorAll(".cm-content[data-zs-cm]")].some(u=>ot.test(u.getAttribute("data-zs-cm")||""))||ot.test(o.textContent||""))&&s(_e(o,r),r)});const a=[...r.children];a.forEach(o=>{if(o.classList.contains("zs-chip")||o.querySelector(l.codeWrap))return;const i=o.textContent||"",u=i.trim().replace(/^json\s*/i,"");(/^\{\s*"(?:command|tool)"\s*:/.test(u)||Bt.test(u)||i.length<600)&&ot.test(i)&&s(o,null)});let c=0;for(let o=0;o<a.length;o++){const i=a[o];if(i.classList.contains("zs-chip"))continue;const u=i.textContent||"";if(Bt.test(u)){if(zt.test(u)){s(i,r),c++;continue}for(let d=o;d<a.length;d++){const p=a[d];if(!p.classList.contains("zs-chip")&&(s(p,r),c++,zt.test(p.textContent||""))){o=d;break}}}}if(c){const o=a.filter(i=>!i.classList.contains("zs-chip"));o.length&&o.every(i=>i.classList.contains("zs-tool-hide"))&&r.classList.add("zs-cmd-mask-all")}}return n}return{id:"chatgpt",displayName:"ChatGPT",maxSendAttempts:1,sendAckMs:3e4,minAutoSendGapMs:1500,maxBusyRetries:0,timings:Z,thinkingSel:l.thinking,waitForDom:h,textWithout:A,supportsVision:!1,chipAtItemLevel:!0,reliableCounts:!0,init({diag:t}={}){t&&(T=t);try{document.documentElement.setAttribute("data-zs-gpt-ver","2026-12-12_v1.9.5-gpt-send9")}catch{}},allItems:P,isUserItem:Y,isAssistantItem:j,itemText:yt,classifyText:jt,assistantCount:Q,userCount:Gt,lastAssistant:R,lastAssistantId:Xt,itemKey:wt,readAssistant:Lt,streamLen:Jt,snapshot:le,getEditor:m,editorText:B,chatIsEmpty:z,isFreshChat:Vt,composerFrame:D,barAnchor:Yt,get barOutsideComposer(){const t=m();return!!(t&&!(t.closest&&t.closest("[class*='composer-surface']")))},coverTarget:Zt,coverMaxH:280,setInputLock:At,typeAndSend:pe,stopGeneration:he,isGenerating:ne,isBusyNow:se,isHardGenerating:re,enforceComposer:ge,ensureComposerReady:be,turnHalted:ie,findContinueBtn:qt,clickContinueBtn:ce,scanError:Ae,isTooLongMsg:ke,isBusyMsg:Ee,attachImages:Mt,clearAttachments:Te,openNewChat:Ce,conversationKey:qe,installSendHooks:xe,findToolBlockSpot:Ne,promptExtra:Le,resendSystemEvery:4,sendCharBudget:ue-4e3}})();
