import {invoke} from '@tauri-apps/api/core';

document.documentElement.dataset.nativeApp='1';

const browserFetch=window.fetch.bind(window);
window.fetch=async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
  const source=input instanceof Request?input.url:String(input);
  const url=new URL(source,window.location.href);
  if(!url.pathname.startsWith('/api/'))return browserFetch(input,init);
  try{
    const body=typeof init?.body==='string'?JSON.parse(init.body):{};
    if(url.pathname==='/api/window'){
      const data=await invoke('window_control',{action:String(body?.action||'state')});
      return new Response(JSON.stringify(data),{status:200,headers:{'Content-Type':'application/json'}});
    }
    const data=await invoke('request',{action:'api',params:{path:url.pathname,query:url.search,body}});
    return new Response(JSON.stringify(data),{status:200,headers:{'Content-Type':'application/json'}});
  }catch(error){
    return new Response(JSON.stringify({ok:false,error:String(error)}),{status:200,headers:{'Content-Type':'application/json'}});
  }
};
