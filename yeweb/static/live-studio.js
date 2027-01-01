'use strict';
(()=>{
const $=id=>document.getElementById(id);
const t=(id,v)=>{$(id).textContent=v};
const root=$('live'),toggle=$('lsPreview');
let timer=null,busy=false,render='',seen=null,hasFrame=false,lastFrameAt=0,scriptKey='',eventKey='',generation=0;
const human=s=>String(s||'').replaceAll('_',' ');
const seconds=s=>s==null?'—':s>=3600?Math.floor(s/3600)+'h '+Math.floor(s%3600/60)+'m':s>=60?Math.floor(s/60)+'m '+Math.floor(s%60)+'s':Math.floor(s)+'s';
const fmt=n=>Number(n||0).toLocaleString('en-US');
const ratio=(n,d)=>d>0?Math.min(100,Math.max(0,n*100/d)):0;
const active=()=>!document.hidden&&location.hash==='#live';
const headers={'Content-Type':'application/json','X-Studio':sessionStorage.getItem('ye-local')||''};
try{toggle.checked=localStorage.getItem('ye-live-preview')!=='off'}catch{}
function clearImage(){const img=$('lsFrame');img.hidden=true;img.removeAttribute('src');$('lsFrameEmpty').hidden=false;$('lsFrameTag').hidden=true;seen=null;hasFrame=false;lastFrameAt=0}
function refreshView(s){
 t('lsPhase',s.phase||'Waiting');t('lsMode',({make:'Video making only',release:'Release to YouTube only',both:'Autopilot',landscape:'Landscape production'})[s.mode]||'Worker stopped');
 t('lsPreviewState',s.preview);t('lsCPU',s.cpu==null?'—':s.cpu.toFixed(1)+'%');t('lsRAM',s.free_ram==null?'—':s.free_ram.toFixed(1)+' GiB');
 const r=s.telemetry||{},total=r.total||0;
 t('lsFrames',total?fmt(r.frame)+' / '+fmt(total):'—');t('lsFPS',r.fps==null?'—':r.fps.toFixed(2)+' fps');t('lsETA',seconds(r.eta_seconds));$('lsProgress').value=ratio(r.frame,total);
 if(render!==s.render){render=s.render||'';clearImage()}
 if(!toggle.checked){clearImage();t('lsFrameNote','Preview off. Final rendering continues normally.')}
 else{
  if(s.frame&&typeof s.frame.data==='string'&&s.frame.data.startsWith('data:image/bmp;base64,')){
   $('lsFrame').src=s.frame.data;$('lsFrame').hidden=false;$('lsFrameEmpty').hidden=true;$('lsFrameTag').hidden=false;
   seen=s.frame.frame;hasFrame=true;lastFrameAt=s.frame.at*1000;t('lsFrameTag','Captured frame '+fmt(seen));
  }
  const age=lastFrameAt?Math.max(0,Math.round((Date.now()-lastFrameAt)/1000)):0;
  t('lsFrameNote',hasFrame?'Last captured '+age+'s ago · '+(s.enabled?'Preview active; cached shots may not have a fresh frame.':s.preview):s.enabled?'Waiting for the next available native render frame.':'Preview suspended; production is unaffected.');
 }
 const checkpoint=s.checkpoint;
 $('lsCheckpoint').hidden=!checkpoint;
 if(checkpoint){
  const remaining=Math.max(0,Math.ceil(checkpoint.until-Date.now()/1000));
  t('lsCheckpoint',checkpoint.reason+' · Retry in '+seconds(remaining)+(checkpoint.reason==='Story quality retry'?' · Rejections: '+checkpoint.retries:'')+(checkpoint.feedback?' · '+checkpoint.feedback:''));
 }
 t('lsWriter',checkpoint?checkpoint.reason:(s.writer||'Waiting for script'));const story=s.script;
 t('lsScriptTitle',story?.title||'');t('lsScriptCount',(story?.lines?.length||0)+' lines');
 const sk=JSON.stringify(story||null);
 if(sk!==scriptKey){scriptKey=sk;$('lsScriptLines').replaceChildren();if(story?.lines)story.lines.forEach((line,i)=>{let row=document.createElement('div');row.className='ls-script-line';let num=document.createElement('span');num.textContent=i+1;let col=document.createElement('div'),speaker=document.createElement('b'),p=document.createElement('p'),action=document.createElement('small');speaker.textContent=human(line.speaker);p.textContent=line.text;action.textContent=human(line.action);col.append(speaker,p,action);row.append(num,col);$('lsScriptLines').append(row)})}
 const v=s.voice||{};t('lsVoiceName',v.name||'Waiting');t('lsVoiceReady',v.total?fmt(v.ready)+' / '+fmt(v.total):'—');t('lsVoiceTiming',v.total?fmt(v.timed)+' / '+fmt(v.total):'—');$('lsVoiceBar').value=ratio(v.ready,v.total);$('lsTimingBar').value=ratio(v.timed,v.total);
 const u=s.upload||{};t('lsUploadState',u.status||'Idle');t('lsUploadBytes',u.total?(u.sent/1048576).toFixed(1)+' / '+(u.total/1048576).toFixed(1)+' MiB confirmed':'Confirmed bytes');
 t('lsUploadPercent',u.total?Math.floor(ratio(u.sent,u.total))+'%':'—');$('lsUploadBar').value=ratio(u.sent,u.total);
 t('lsUploadNote',s.release_wait_until*1000>Date.now()?'YouTube quota wait until '+new Date(s.release_wait_until*1000).toLocaleString('en-GB',{timeZone:'Asia/Dhaka'})+' Dhaka. Production can continue.':'Bytes advance only when YouTube confirms a received offset; a single-request upload may jump from 0% to 100%.');
 const ek=JSON.stringify(s.events||[]);
 if(ek!==eventKey){eventKey=ek;$('lsEvents').replaceChildren();(s.events||[]).slice(0,20).forEach(e=>{let row=document.createElement('div');row.className='ls-event';let date=document.createElement('time');date.textContent=new Date(e.at*1000).toLocaleTimeString('en-GB',{timeZone:'Asia/Dhaka'});let body=document.createElement('span');body.textContent=e.text;row.append(date,body);$('lsEvents').append(row)})}
}
async function request(enabled,signal){
 const resp=await fetch('/api/live-status',{method:'POST',headers,body:JSON.stringify({preview:enabled,seen_frame:seen,render}),signal});
 if(!resp.ok)throw Error('Live monitor unavailable. Reopen Studio if needed.');return resp.json()
}
async function tick(){
 if(!active()||busy)return;busy=true;let g=generation;
 try{let data=await request(toggle.checked,AbortSignal.timeout(8000));if(active()&&g===generation)refreshView(data)}
 catch(e){if(active())t('lsPreviewState',e.message||'Live monitor unavailable')}
 finally{busy=false}
}
function disable(){
 generation++;clearInterval(timer);timer=null;clearImage();
 // The short-lived lease also expires if the tab/browser closes or connectivity is lost.
 fetch('/api/live-status',{method:'POST',headers,body:JSON.stringify({preview:false}),keepalive:true}).catch(()=>{})
}
function route(){
 if(active()){if(timer)return;generation++;tick();timer=setInterval(tick,5000)}
 else if(timer)disable()
}
toggle.addEventListener('change',()=>{try{localStorage.setItem('ye-live-preview',toggle.checked?'on':'off')}catch{}
 generation++;if(!toggle.checked){clearImage();fetch('/api/live-status',{method:'POST',headers,body:JSON.stringify({preview:false}),keepalive:true}).catch(()=>{})}tick()});
window.addEventListener('hashchange',route);document.addEventListener('visibilitychange',route);window.addEventListener('pagehide',()=>{if(timer)disable()});
route();
})();
