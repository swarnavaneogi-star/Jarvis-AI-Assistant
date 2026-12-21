const SITES = {
  youtube:'https://www.youtube.com/', google:'https://www.google.com/',
  instagram:'https://www.instagram.com/', github:'https://github.com/', gmail:'https://mail.google.com/'
};
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const result = (success, message, verified=false, data={}) => ({success, message, verified, data});
function isYouTube(url='') { try {return new URL(url).hostname === 'www.youtube.com';} catch (_) {return false;} }

export class BrowserController {
  constructor(api) {this.api=api; this.lastYouTube=null; this.created=new Set();}

  async active() {
    const tabs = await this.api.tabs.query({active:true,lastFocusedWindow:true});
    if (!tabs.length) throw new Error('Open a normal Chrome window first.');
    return tabs[0];
  }

  async focus(tab) {
    await this.api.windows.update(tab.windowId,{focused:true});
    await this.api.tabs.update(tab.id,{active:true});
    return tab;
  }

  async siteTab(site) {
    const host = new URL(SITES[site]).hostname;
    const tabs = await this.api.tabs.query({});
    const active = await this.active();
    const candidates = tabs.filter(tab => {try{return new URL(tab.url).hostname===host;}catch(_){return false;}});
    const tab = candidates.find(tab=>tab.id===active.id) || candidates.find(tab=>tab.windowId===active.windowId) || candidates[0];
    if (tab) return this.focus(tab);
    const created = await this.api.tabs.create({url:SITES[site],active:true,windowId:active.windowId});
    this.created.add(created.id);
    if(site==='youtube') this.lastYouTube=created.id;
    return created;
  }

  async script(tabId, func, args=[]) {
    const output = await this.api.scripting.executeScript({target:{tabId},func,args});
    if (!output.length) throw new Error('Chrome did not return the page state.');
    return output[0].result;
  }

  async mediaTab() {
    const tabs = (await this.api.tabs.query({})).filter(tab=>isYouTube(tab.url));
    const active=await this.active();
    const tab=tabs.find(tab=>tab.id===active.id) || tabs.find(tab=>tab.id===this.lastYouTube) || tabs[0];
    if(!tab) throw new Error('Open a YouTube video first.');
    this.lastYouTube=tab.id;
    return tab;
  }

  async youtubeResults(query) {
    const tab=await this.siteTab('youtube'); this.lastYouTube=tab.id;
    await this.api.tabs.update(tab.id,{url:'https://www.youtube.com/results?search_query='+encodeURIComponent(query)});
    const deadline=Date.now()+18000;
    while(Date.now()<deadline) {
      const data=await this.script(tab.id, expected=>{
        if(location.pathname!=='/results' || new URLSearchParams(location.search).get('search_query')!==expected) return null;
        const root=document.querySelector('ytd-search');
        if(!root || !root.getClientRects().length) return null;
        const items=[...root.querySelectorAll('ytd-video-renderer a#video-title')].filter(a=>a.getClientRects().length);
        return items.map(a=>({title:a.getAttribute('title')||a.textContent.trim(),url:a.href,channel:a.closest('ytd-video-renderer')?.querySelector('#channel-name')?.textContent.trim()||''})).filter(item=>{
          try{const url=new URL(item.url);return url.hostname==='www.youtube.com' && url.pathname==='/watch' && /^[\w-]{11}$/.test(url.searchParams.get('v')||'');}catch(_){return false;}
        }).slice(0,12).map((item,index)=>({...item,index:index+1}));
      },[query]);
      if(data?.length) return result(true, 'YouTube search results are ready, sir.',true,{tab_id:tab.id,query,results:data});
      await sleep(250);
    }
    return result(false,'YouTube results were not ready. Check for a consent, sign-in or verification screen, sir.');
  }

  async selectResult(index, expectedVideoId=null, expectedQuery=null) {
    if(!Number.isInteger(index) || index<1 || index>50) throw new Error('Choose a result number between 1 and 50.');
    const tab=await this.mediaTab();
    const chosen=await this.script(tab.id,(number,videoId,query)=>{
      if(location.pathname!=='/results') return null;
      if(query!==null && new URLSearchParams(location.search).get('search_query')!==query) return null;
      const links=[...document.querySelectorAll('ytd-search ytd-video-renderer a#video-title')].filter(a=>{
        if(!a.getClientRects().length) return false;
        try {const u=new URL(a.href);return u.hostname==='www.youtube.com' && u.pathname==='/watch' && /^[\w-]{11}$/.test(u.searchParams.get('v')||'');} catch(_){return false;}
      });
      const link=links[number-1];
      if(!link) return null;
      const url=new URL(link.href);
      const id=url.searchParams.get('v');
      if(url.hostname!=='www.youtube.com' || url.pathname!=='/watch' || !/^[\w-]{11}$/.test(id||'') || (videoId && id!==videoId)) return null;
      const title=link.getAttribute('title')||link.textContent.trim();
      link.click();return {video_id:id,title};
    },[index,expectedVideoId,expectedQuery]);
    if(!chosen) return result(false,'The search results changed or that result is unavailable. Please search again, sir.');
    return this.verifyPlayback(tab.id,chosen);
  }

  async verifyPlayback(tabId, chosen) {
    const deadline=Date.now()+16000;
    let previous=null;
    while(Date.now()<deadline) {
      const state=await this.script(tabId,()=>{
        const video=document.querySelector('video');
        return {id:new URLSearchParams(location.search).get('v'),ad:!!document.querySelector('.ad-showing,.ad-interrupting'),time:video?.currentTime||0,paused:video?.paused??true,ready:video?.readyState||0};
      });
      if(state.id===chosen.video_id && state.ad) return result(false,'The requested video is open, but YouTube is showing an ad. The requested video playback is not verified yet, sir.',false,{...chosen,opened:true,ad:true,tab_id:tabId});
      if(state.id===chosen.video_id && !state.paused && state.ready>=2 && previous!==null && state.time>previous) return result(true,'Playing '+chosen.title+', sir.',true,{...chosen,tab_id:tabId});
      previous=state.id===chosen.video_id?state.time:null;
      await sleep(400);
    }
    return result(false,'I opened '+chosen.title+', but could not confirm playback. Chrome may need you to press Play, sir.',false,{...chosen,opened:true,tab_id:tabId});
  }

  async media(action,value=0,token=null) {
    const tab=token?.tab_id ? await this.api.tabs.get(token.tab_id) : await this.mediaTab();
    const data=await this.script(tab.id,async(operation,amount,saved)=>{
      const video=document.querySelector('video');
      if(!video) return {ok:false,message:'There is no video player on this page.'};
      if(operation==='quiet_media') {
        const state={tab_id:0,url:location.href,was_playing:!video.paused};
        if(state.was_playing) video.pause();
        return {ok:true,token:state};
      }
      if(operation==='restore_media') {
        if(!saved?.was_playing || location.href!==saved.url) return {ok:true};
        await video.play(); return {ok:!video.paused};
      }
      if(operation==='pause'||operation==='stop') video.pause();
      if(operation==='resume') await video.play();
      if(operation==='mute') video.muted=true;
      if(operation==='unmute') video.muted=false;
      if(operation==='volume') video.volume=Math.max(0,Math.min(1,amount/100));
      if(operation==='volume_up'||operation==='volume_down') video.volume=Math.max(0,Math.min(1,video.volume+(operation==='volume_up'?0.1:-0.1)));
      if(operation==='seek_forward'||operation==='seek_backward') video.currentTime=Math.max(0,Math.min(Number.isFinite(video.duration)?video.duration:Infinity,video.currentTime+(operation==='seek_forward'?1:-1)*amount));
      return {ok:operation==='resume'?!video.paused:(operation==='pause'||operation==='stop')?video.paused:true,time:video.currentTime,volume:video.volume,muted:video.muted};
    },[action,value,token]);
    if(data.token) data.token.tab_id=tab.id;
    return result(!!data.ok,data.ok?'YouTube '+action.replaceAll('_',' ')+', sir.':data.message||'The media action could not be confirmed, sir.',!!data.ok,data);
  }

  async dispatch(request) {
    const {action}=request;
    if(action==='ping') return result(true,'Connected to your Chrome profile.',true);
    if(action==='open_site') {
      if(!Object.hasOwn(SITES,request.site)) throw new Error('Unsupported website.');
      const tab=await this.siteTab(request.site);
      return result(true,request.site+' is open, sir.',true,{tab_id:tab.id});
    }
    if(action==='youtube_search') return this.youtubeResults(request.query);
    if(action==='select_result') return this.selectResult(request.index,request.video_id||null,request.expected_query??null);
    if(action==='google_search') {
      const tab=await this.siteTab('google');
      const url='https://www.google.com/search?q='+encodeURIComponent(request.query);
      await this.api.tabs.update(tab.id,{url});
      const deadline=Date.now()+12000;
      while(Date.now()<deadline) {
        const ready=await this.script(tab.id,expected=>location.pathname==='/search' && new URLSearchParams(location.search).get('q')===expected && !!document.querySelector('#search'),[request.query]);
        if(ready) return result(true,'Google search results are ready, sir.',true,{tab_id:tab.id});
        await sleep(250);
      }
      return result(false,'I opened Google, but could not verify search results. Check the page, sir.');
    }
    if(['pause','resume','stop','mute','unmute','volume','volume_up','volume_down','seek_forward','seek_backward','quiet_media','restore_media'].includes(action)) return this.media(action,request.value??0,request.token||null);
    if(action==='next_video'||action==='previous_video') {
      const tab=await this.mediaTab();
      const clicked=await this.script(tab.id,selector=>{const button=document.querySelector(selector);if(!button||!button.getClientRects().length)return false;button.click();return true;},[action==='next_video'?'.ytp-next-button':'.ytp-prev-button']);
      return result(clicked,clicked?'I requested the '+(action==='next_video'?'next':'previous')+' video, sir.':'That player button is unavailable, sir.',false);
    }
    const tab=await this.active();
    if(action==='get_state') return result(true,'Current Chrome tab, sir.',true,{url:tab.url,title:tab.title,tab_id:tab.id});
    if(action==='close_browser') {
      const tabs=await this.api.tabs.query({});
      const ids=tabs.filter(t=>this.created.has(t.id)).map(t=>t.id);
      if(ids.length) await this.api.tabs.remove(ids);
      this.created.clear();
      return result(true,ids.length?'Jarvis-created tabs are closed, sir.':'There are no Jarvis-created tabs to close, sir.',true);
    }
    if(action==='new_tab') {
      const created=await this.api.tabs.create({url:'https://www.google.com/',windowId:tab.windowId});
      this.created.add(created.id);return result(true,'New tab opened, sir.',true);
    }
    if(action==='close_tab') {
      await this.api.tabs.remove(tab.id);this.created.delete(tab.id);return result(true,'Tab closed, sir.',true);
    }
    if(action==='switch_tab') {
      const tabs=(await this.api.tabs.query({windowId:tab.windowId})).sort((a,b)=>a.index-b.index);
      if(!Number.isInteger(request.index)||request.index<1||request.index>tabs.length) return result(false,'That tab number is unavailable, sir.');
      await this.focus(tabs[request.index-1]);return result(true,'Tab switched, sir.',true);
    }
    if(['back','forward','refresh'].includes(action)) {
      const method={back:'goBack',forward:'goForward',refresh:'reload'}[action];
      await this.api.tabs[method](tab.id);
      return result(true,'I sent the '+action+' command to your current Chrome tab, sir.',false);
    }
    if(action==='scroll_up'||action==='scroll_down') {
      const moved=await this.script(tab.id,direction=>{const before=scrollY;scrollBy(0,direction*innerHeight*0.8);return scrollY!==before;},[action==='scroll_down'?1:-1]);
      return result(moved,moved?'Scrolled, sir.':'The page did not scroll further, sir.',moved);
    }
    throw new Error('This browser action is not supported.');
  }
}
