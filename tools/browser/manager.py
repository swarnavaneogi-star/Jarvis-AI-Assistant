"""Browser facade for an existing Chrome profile or an isolated Selenium session."""
import os
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote_plus, urlparse, parse_qs

from tools.browser.bridge import ChromeBridge, BridgeUnavailable, installed
from tools.browser.selection import choose_result

@dataclass
class ToolResult:
    success: bool
    action: str
    message: str
    verified: bool = False
    data: dict[str, Any] = field(default_factory=dict)

SITES = {"youtube":"https://www.youtube.com/","google":"https://www.google.com/","instagram":"https://www.instagram.com/","github":"https://github.com/","gmail":"https://mail.google.com/"}
MEDIA = {"pause","resume","stop","mute","unmute","volume","volume_up","volume_down","seek_forward","seek_backward"}

class BrowserManager:
    def __init__(self, browser=None, timeout=15, mode=None, bridge=None):
        self.browser=(browser or os.getenv("JARVIS_BROWSER","chrome")).lower()
        self.timeout=timeout
        self.mode=(mode or os.getenv("JARVIS_BROWSER_MODE") or ("personal" if installed() else "selenium")).lower()
        self.bridge=bridge or ChromeBridge()
        self.driver=None

    def start(self):
        if self.driver is not None:
            try:
                handles=self.driver.window_handles
                if not handles: raise RuntimeError("No browser windows remain.")
                try:
                    current = self.driver.current_window_handle
                except Exception:
                    current = None
                if current not in handles:
                    self.driver.switch_to.window(handles[-1])
                return self.driver
            except Exception:
                self.close()
        if self.browser not in {"chrome","edge","firefox"}:
            raise ValueError("Choose chrome, edge, or firefox for JARVIS_BROWSER.")
        from selenium import webdriver
        factory={"chrome":webdriver.Chrome,"edge":webdriver.Edge,"firefox":webdriver.Firefox}
        self.driver=factory[self.browser]()
        self.driver.set_page_load_timeout(30)
        return self.driver

    def close(self):
        # Exiting Jarvis leaves your personal Chrome tabs and account session open.
        driver,self.driver=self.driver,None
        if driver is not None:
            try: driver.quit()
            except Exception: pass

    def _from_bridge(self, action, reply):
        data = reply.get("data") or {}
        message = reply.get("message", "Chrome returned no message.")
        if action == "get_state" and data.get("title"):
            message = "The current page is " + data["title"] + ", sir."
        return ToolResult(bool(reply.get("success")),action,message,bool(reply.get("verified")),data)

    def _personal(self,intent):
        if self.browser!="chrome":
            return ToolResult(False,intent.action,"Personal-session control currently supports Chrome. Use Selenium mode for Edge or Firefox, sir.")
        action=intent.action
        if action.startswith("open_") and action[5:] in SITES:
            return self._from_bridge(action,self.bridge.request("open_site",site=action[5:]))
        if action=="youtube_play":
            search=self.bridge.request("youtube_search",query=intent.query)
            if not search.get("success"):
                return self._from_bridge(action,search)
            candidates=(search.get("data") or {}).get("results",[])
            chosen=choose_result(intent.query,candidates)
            if chosen is None:
                return ToolResult(False,action,"I found search results, but couldn't identify a confident match. Please repeat the song title and artist, sir.",data={"results":candidates})
            video_id=parse_qs(urlparse(chosen["url"]).query).get("v",[None])[0]
            return self._from_bridge(action,self.bridge.request("select_result",index=chosen["index"],video_id=video_id,expected_query=intent.query))
        parameters={}
        if action in {"google_search","youtube_search"}: parameters["query"]=intent.query
        if intent.value is not None:
            parameters["index" if action in {"select_result","switch_tab"} else "value"]=intent.value
        return self._from_bridge(action,self.bridge.request(action,**parameters))

    def quiet_media(self):
        try:
            if self.mode=="personal":
                response=self.bridge.request("quiet_media")
                return (response.get("data") or {}).get("token") if response.get("success") else None
            if self.driver is None: return None
            token=self.driver.execute_script("const v=document.querySelector('video'); if(!v)return null; const t={url:location.href,was_playing:!v.paused}; if(t.was_playing)v.pause(); return t;")
            if token: token["window"]=self.driver.current_window_handle
            return token
        except Exception:
            return None

    def restore_media(self,token):
        if not token or not token.get("was_playing"): return
        try:
            if self.mode=="personal":
                self.bridge.request("restore_media",token=token)
                return
            if self.driver is None or token.get("window") not in self.driver.window_handles: return
            active=self.driver.current_window_handle
            self.driver.switch_to.window(token["window"])
            self.driver.execute_script("const t=arguments[0],v=document.querySelector('video'); if(v&&location.href===t.url)v.play().catch(()=>{});",token)
            if active in self.driver.window_handles: self.driver.switch_to.window(active)
        except Exception:
            pass

    def execute(self,intent,_retried=False):
        action,query=intent.action,intent.query
        try:
            if self.mode=="personal": return self._personal(intent)
            if self.mode!="selenium": raise ValueError("JARVIS_BROWSER_MODE must be personal or selenium.")
            if action=="close_browser":
                if self.driver is None: return ToolResult(False,action,"There is no Jarvis browser open, sir.")
                self.close();return ToolResult(True,action,"I closed the Jarvis browser, sir.",True)
            if (action in MEDIA or action in {"back","forward","refresh","close_tab","switch_tab","scroll_up","scroll_down","select_result","get_state","next_video","previous_video"}) and self.driver is None:
                return ToolResult(False,action,"Please open the Jarvis browser first, sir.")
            driver=self.start()
            if action.startswith("open_") or action in {"youtube_search","google_search","youtube_play"}:
                return self._navigate(driver,action,query)
            if action in MEDIA: return self._media(driver,action,intent.value)
            if action in {"back","forward","refresh"}:
                getattr(driver,action)();return ToolResult(True,action,"I sent the browser command, sir.",False,{"url":driver.current_url})
            if action=="new_tab":
                before=set(driver.window_handles);driver.switch_to.new_window("tab")
                verified=len(set(driver.window_handles)-before)==1
                return ToolResult(verified,action,"New tab opened, sir." if verified else "I couldn't verify the new tab, sir.",verified)
            if action=="close_tab":
                if len(driver.window_handles)<=1: return ToolResult(False,action,"That's the last tab. Say close browser to close it, sir.")
                current=driver.current_window_handle;driver.close();driver.switch_to.window(driver.window_handles[-1])
                verified=current not in driver.window_handles
                return ToolResult(verified,action,"Tab closed, sir." if verified else "I couldn't verify the tab closed, sir.",verified)
            if action=="switch_tab":
                number=intent.value or 0
                if not 1<=number<=len(driver.window_handles): return ToolResult(False,action,"That tab number is unavailable, sir.")
                driver.switch_to.window(driver.window_handles[number-1]);return ToolResult(True,action,"Tab switched, sir.",True)
            if action.startswith("scroll_"):
                moved=driver.execute_script("const before=scrollY;scrollBy(0,arguments[0]*innerHeight*.8);return before!==scrollY;",1 if action=="scroll_down" else -1)
                return ToolResult(bool(moved),action,"Scrolled, sir." if moved else "The page did not scroll further, sir.",bool(moved))
            if action=="get_state": return ToolResult(True,action,f"The current page is {driver.title}, sir.",True,{"url":driver.current_url})
            if action=="select_result": return self._select(driver,intent.value or 1)
            if action in {"next_video","previous_video"}:
                from selenium.webdriver.common.by import By
                buttons=driver.find_elements(By.CSS_SELECTOR,".ytp-next-button" if action=="next_video" else ".ytp-prev-button")
                if not buttons or not buttons[0].is_displayed(): return ToolResult(False,action,"That player button is unavailable, sir.")
                buttons[0].click();return ToolResult(True,action,"I requested the next player action, sir.",False)
            return ToolResult(False,action,"I don't support that browser action yet, sir.")
        except BridgeUnavailable as exc:
            return ToolResult(False,action,str(exc))
        except Exception as exc:
            if type(exc).__name__ in {"NoSuchWindowException","InvalidSessionIdException"}:
                self.close()
                if not _retried and (action.startswith("open_") or action in {"google_search","youtube_search"}):
                    return self.execute(intent,_retried=True)
            print(f"Browser error ({action}): {type(exc).__name__}: {exc}",flush=True)
            return ToolResult(False,action,"I couldn't complete the browser action, sir. Please check the terminal.",data={"error":str(exc)})

    def _navigate(self,driver,action,query):
        youtube=action.startswith("youtube") or action=="open_youtube"
        if action in {"youtube_search","youtube_play"}:
            url="https://www.youtube.com/results?search_query="+quote_plus(query)
        elif action=="google_search": url="https://www.google.com/search?q="+quote_plus(query)
        else:
            site=action.removeprefix("open_")
            if site not in SITES: raise ValueError("Unsupported website.")
            url=SITES[site]
        driver.get(url)
        host=(urlparse(driver.current_url).hostname or "").lower()
        expected=urlparse(url).hostname
        if host!=expected: return ToolResult(False,action,"The browser opened an unexpected page. Check for a consent or sign-in screen, sir.",data={"url":driver.current_url})
        if action == "google_search" and not driver.execute_script("return location.pathname==='/search' && !!document.querySelector('#search');"):
            return ToolResult(False,action,"Google opened, but I couldn't verify search results. Check for a consent or verification page, sir.")
        if action in {"youtube_search","youtube_play"}:
            candidates=self._results(driver)
            if action=="youtube_play":
                chosen=choose_result(query,candidates)
                if chosen is None: return ToolResult(False,action,"I couldn't identify a confident match for that title. Please repeat the title and artist, sir.",data={"results":candidates})
                return self._select(driver,chosen["index"],chosen["url"])
        message=(action.removeprefix("open_").capitalize()+" is open, sir.") if action.startswith("open_") else f"I opened search results for {query}, sir."
        return ToolResult(True,action,message,True,{"url":driver.current_url})

    def _results(self,driver):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        def collect(d):
            items=[]
            for anchor in d.find_elements(By.CSS_SELECTOR,"ytd-search ytd-video-renderer a#video-title"):
                if not anchor.is_displayed(): continue
                url=anchor.get_attribute("href") or ""
                parsed=urlparse(url)
                if parsed.hostname!="www.youtube.com" or parsed.path!="/watch": continue
                items.append({"title":anchor.get_attribute("title") or anchor.text,"url":url,"index":len(items)+1})
            return items[:12] or False
        return WebDriverWait(driver,self.timeout).until(collect)

    def _select(self,driver,index,expected_url=None):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        candidates=self._results(driver)
        if not 1<=index<=len(candidates): return ToolResult(False,"youtube_play","That result number is unavailable, sir.")
        chosen=candidates[index-1]
        if expected_url and chosen["url"]!=expected_url: return ToolResult(False,"youtube_play","The search results changed. Please search again, sir.")
        for anchor in driver.find_elements(By.CSS_SELECTOR,"ytd-search ytd-video-renderer a#video-title"):
            if anchor.is_displayed() and anchor.get_attribute("href")==chosen["url"]:
                anchor.click();break
        else: return ToolResult(False,"youtube_play","That search result is no longer available, sir.")
        expected_id=parse_qs(urlparse(chosen["url"]).query).get("v",[""])[0]
        previous=[None]
        def playing(d):
            current_id=parse_qs(urlparse(d.current_url).query).get("v",[""])[0]
            state=d.execute_script("const v=document.querySelector('video');return {ad:!!document.querySelector('.ad-showing,.ad-interrupting'),time:v?.currentTime||0,paused:v?.paused??true,ready:v?.readyState||0};")
            if current_id!=expected_id: return False
            if state["ad"]: return "ad"
            passed=not state["paused"] and state["ready"]>=2 and previous[0] is not None and state["time"]>previous[0]
            previous[0]=state["time"]
            return passed
        try:
            state=WebDriverWait(driver,self.timeout,poll_frequency=.4).until(playing)
            if state=="ad": return ToolResult(False,"youtube_play","The requested video is open, but YouTube is showing an ad. Requested playback is not verified yet, sir.",False,{"opened":True,"ad":True})
            return ToolResult(True,"youtube_play",f"Playing {chosen['title']}, sir.",True,chosen)
        except Exception:
            return ToolResult(False,"youtube_play",f"I opened {chosen['title']}, but couldn't verify playback, sir.",False,{"opened":True})

    def _media(self,driver,action,value):
        if action == "resume":
            resumed = driver.execute_async_script("const done=arguments[arguments.length-1],v=document.querySelector('video');if(!v){done(false);return;}v.play().then(()=>done(!v.paused)).catch(()=>done(false));")
            return ToolResult(bool(resumed),action,"YouTube resumed, sir." if resumed else "Chrome hasn't resumed playback. You may need to press Play once, sir.",bool(resumed))
        state=driver.execute_script("""
            const op=arguments[0], amount=arguments[1],v=document.querySelector('video');
            if(!v)return null;
            if(op==='pause'||op==='stop')v.pause();
            if(op==='resume')v.play().catch(()=>{});
            if(op==='mute')v.muted=true;
            if(op==='unmute')v.muted=false;
            if(op==='volume')v.volume=Math.min(1,Math.max(0,amount/100));
            if(op==='volume_up'||op==='volume_down')v.volume=Math.min(1,Math.max(0,v.volume+(op==='volume_up'?0.1:-0.1)));
            if(op==='seek_forward'||op==='seek_backward')v.currentTime=Math.max(0,v.currentTime+(op==='seek_forward'?1:-1)*amount);
            return {paused:v.paused,muted:v.muted,volume:v.volume};
        """,action,value if value is not None else 10)
        if state is None: return ToolResult(False,action,"There is no video player on this page, sir.")
        if action=="resume" and state["paused"]: return ToolResult(False,action,"Chrome hasn't resumed playback. You may need to press Play once, sir.")
        return ToolResult(True,action,"YouTube "+action.replace("_"," ")+", sir.",True,state)
