import {BrowserController} from './controller.js';
const browser = new BrowserController(chrome);
let port = null;
let connected = false;
let error = '';

function badge(text) { chrome.action.setBadgeText({text}); }
function connect() {
  if (port) return;
  error = 'Connecting…';
  port = chrome.runtime.connectNative('com.jarvis.browser');
  const currentPort = port;
  currentPort.onMessage.addListener(async message => {
    if (message.event === 'ready') {
      connected = true; error = ''; badge('ON');
      chrome.runtime.sendMessage({type:'bridge_status'}).catch(() => {});
      return;
    }
    if (typeof message.id !== 'string' || !/^[0-9a-f]{32}$/.test(message.id)) return;
    let reply;
    try { reply = await browser.dispatch(message); }
    catch (failure) { reply = {success:false, verified:false, message:failure.message, data:{}}; }
    try { currentPort.postMessage({...reply, id:message.id}); } catch (_) {}
  });
  currentPort.onDisconnect.addListener(() => {
    error = chrome.runtime.lastError?.message || 'Disconnected. Click Connect to reconnect.';
    if (port === currentPort) { port = null; connected = false; badge('OFF'); }
    chrome.runtime.sendMessage({type:'bridge_status'}).catch(() => {});
  });
}

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id) return;
  if (message.type === 'bridge_status') return;
  if (message.type === 'connect') {
    chrome.storage.local.set({enabled:true});
    connect();
  }
  if (message.type === 'disconnect') {
    chrome.storage.local.set({enabled:false});
    if (port) port.disconnect();
    port=null; connected=false; error='Disconnected. Click Connect to enable Jarvis again.'; badge('OFF');
  }
  reply({connected, error});
});
chrome.runtime.onStartup.addListener(() => {
  chrome.storage.local.get({enabled:false}).then(state => { if (state.enabled) connect(); });
});
chrome.storage.local.get({enabled:false}).then(state => { if (state.enabled) connect(); });
