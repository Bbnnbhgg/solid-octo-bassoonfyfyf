const KOFI_URL="https://ko-fi.com/sebattfg",SUPPORTED_HOSTS=["chat.deepseek.com","deepseek.com","claude.ai","chatgpt.com","www.chatgpt.com","chat.openai.com","gemini.google.com","aistudio.google.com","grok.com","chat.mistral.ai","www.kimi.ai","kimi.ai","chat.z.ai","chat.qwen.ai","arena.ai","www.arena.ai","lmarena.ai","www.lmarena.ai","beta.lmarena.ai","chat.lmsys.org","www.meta.ai","meta.ai","aistudio.tencent.ai","yuanbao.tencent.com","duck.ai","deepai.org","freebuff.com","aistudio.xiaomimimo.com"],DEFAULT_AI_URL="https://chat.deepseek.com/";function isChatTab(str){try{const u=new URL(str);return u.protocol==="https:"&&SUPPORTED_HOSTS.includes(u.hostname)&&(u.hostname!=="deepai.org"||/^\/chat\/deepseek-v4\.1-flash\/?$/.test(u.pathname));}catch{return false;}}
document.getElementById("ver").textContent=`v${chrome.runtime.getManifest().version}`;function render(e){
  const get=id=>document.getElementById(id), servers=Array.isArray(e.servers)?e.servers.filter(Boolean):[];
  const roblox=servers.find(s=>s.id==="roblox");
  // A running bridge or another provider's tools alone do not mean Studio is live.
  const live=roblox ? roblox.alive===true&&roblox.tools>0&&e.mcpAlive!==false
    : !servers.length&&e.mcpAlive===true&&e.tools>0;
  const ready=e.connected===true&&live&&e.studio===true&&e.studioApp!==false&&e.studioProc!==false;
  get("dot").className="dot "+(e.connected?ready?"on":"warn":"");
  const state=e.unavailable?"Status unavailable":!e.connected?"Bridge offline"
    :ready?"Connected \xB7 Roblox Studio ready"
    :e.studioApp===true&&e.studio===false?"Studio connected \xB7 open a place"
    :e.studioProc===false?"Bridge OK \xB7 open Roblox Studio"
    :e.studioApp===false?"Studio not connected \xB7 enable the MCP server in Studio"
    :!live?"Bridge OK \xB7 waiting for the Roblox server"
    :"Bridge OK \xB7 checking Studio";
  if(get("state").textContent!==state)get("state").textContent=state;
  get("tools").textContent=e.unavailable?"":e.connected?(e.tools||0)+" tools available":"Open ZeroScript desktop app";
  get("servers").textContent=e.connected?servers.map(s=>(s.alive?"\u25CF":"\u25CB")+" "+s.id+" ("+(s.alive?s.tools+" tools":"down")+")").join("\n"):"";
}
// Discard a stale poll if a newer push or refresh has already arrived.
let statusRevision=0;
function refresh(){
  const revision=++statusRevision;
  chrome.runtime.sendMessage({type:"status"},e=>{
    const error=chrome.runtime.lastError;
    if(revision===statusRevision)render(error||!e?{unavailable:true}:e);
  });
}
function wireAction(id,msg,working){
  const button=document.getElementById(id),label=button.textContent;
  button.addEventListener("click",()=>{
    if(button.disabled)return;
    button.disabled=true;
    button.textContent=working;
    chrome.runtime.sendMessage(msg,reply=>{
      const err=chrome.runtime.lastError;
      button.disabled=false;
      if(err||!reply||!reply.ok){
        button.textContent=(err&&err.message)||(reply&&reply.error)||"Request failed";
        setTimeout(()=>{if(!button.disabled)button.textContent=label},3500);
      }else button.textContent=label;
      setTimeout(refresh,600);
    });
  });
}
wireAction("reconnect",{type:"reconnect"},"Reconnecting\u2026");
wireAction("restart",{type:"restart_mcp",server:"roblox"},"Restarting\u2026");
document.getElementById("kofi").addEventListener("click",()=>{chrome.tabs.create({url:KOFI_URL})}),document.getElementById("settings").addEventListener("click",()=>{chrome.tabs.query({},e=>{const n=e.find(t=>t.active&&t.url&&isChatTab(t.url))||e.find(t=>t.url&&isChatTab(t.url));n?(chrome.tabs.sendMessage(n.id,{type:"zs-open-menu"}),chrome.tabs.update(n.id,{active:!0})):chrome.tabs.create({url:DEFAULT_AI_URL})})}),chrome.runtime.onMessage.addListener(e=>{
  if(e&&e.type==="zs-status"){++statusRevision;render(e)}
});
refresh();
setInterval(refresh,2e3);
