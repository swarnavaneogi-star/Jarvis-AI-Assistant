import test from 'node:test';
import assert from 'node:assert/strict';
import {BrowserController} from '../../chrome_extension/controller.js';

function fakeAPI() {
  const tabs=[{id:1,windowId:1,index:0,url:'https://www.youtube.com/watch?v=abcdefghijk',active:true}];
  const calls=[];
  const api={
    tabs:{
      query:async filter=>filter.active?tabs.filter(t=>t.active):tabs,
      get:async id=>{const t=tabs.find(t=>t.id===id);if(!t)throw Error('Missing tab');return t;},
      update:async(id,changes)=>{calls.push(['update',id,changes]);const t=tabs.find(t=>t.id===id);Object.assign(t,changes);return t;},
      create:async data=>{const t={id:tabs.length+1,windowId:1,...data};tabs.push(t);calls.push(['create',t]);return t;},
      remove:async ids=>{calls.push(['remove',ids]);},
      goBack:async id=>calls.push(['back',id]),
    },
    windows:{update:async(...args)=>calls.push(['window',...args])},
    scripting:{executeScript:async()=>[{result:{ok:true}}]},
  };
  return {api,tabs,calls};
}

test('opening YouTube reuses an existing signed-in-profile tab',async()=>{
  const {api,calls}=fakeAPI();const controller=new BrowserController(api);
  const reply=await controller.dispatch({action:'open_site',site:'youtube'});
  assert.equal(reply.success,true);
  assert.equal(reply.data.tab_id,1);
  assert.equal(calls.some(call=>call[0]==='create'),false);
});

test('close browser only closes tabs created by Jarvis',async()=>{
  const {api,tabs,calls}=fakeAPI();tabs.push({id:2,windowId:1,index:1,url:'https://www.google.com/'});
  const controller=new BrowserController(api);controller.created.add(2);
  await controller.dispatch({action:'close_browser'});
  assert.deepEqual(calls.find(call=>call[0]==='remove'),['remove',[2]]);
});

test('ads are not reported as verified requested playback',async()=>{
  const {api}=fakeAPI();const controller=new BrowserController(api);
  controller.script=async()=>({id:'abcdefghijk',ad:true,time:3,paused:false,ready:4});
  const reply=await controller.verifyPlayback(1,{video_id:'abcdefghijk',title:'Requested song'});
  assert.equal(reply.success,false);assert.equal(reply.verified,false);assert.equal(reply.data.ad,true);
});

test('volume zero is preserved in the bridge request',async()=>{
  const {api}=fakeAPI();const controller=new BrowserController(api);
  let passed=null;
  controller.script=async(id,fn,args)=>{passed=args;return {ok:true};};
  await controller.dispatch({action:'volume',value:0});
  assert.equal(passed[1],0);
});

test('unknown website and arbitrary code are rejected',async()=>{
  const {api}=fakeAPI();const controller=new BrowserController(api);
  await assert.rejects(controller.dispatch({action:'open_site',site:'not-approved'}));
  await assert.rejects(controller.dispatch({action:'execute_javascript',code:'anything'}));
});

test('out-of-range tab selection leaves existing tabs alone',async()=>{
  const {api,calls}=fakeAPI();const controller=new BrowserController(api);
  const reply=await controller.dispatch({action:'switch_tab',index:12});
  assert.equal(reply.success,false);
  assert.equal(calls.length,0);
});

test('resume does not claim success when the play promise is blocked',async()=>{
  const {api}=fakeAPI();const controller=new BrowserController(api);
  controller.script=async()=>{throw Error('NotAllowedError: play() blocked');};
  await assert.rejects(controller.dispatch({action:'resume'}));
});
