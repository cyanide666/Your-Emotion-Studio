'use strict';
(()=>{
 const q=s=>document.querySelector(s), t=(s,v)=>q(s).textContent=v, el=(tag,text='',cls='')=>{let x=document.createElement(tag);x.textContent=text;if(cls)x.className=cls;return x};
 const num=(n,d=1)=>Number.isFinite(n)?n.toLocaleString('en-US',{maximumFractionDigits:d}):'—';
 const date=(n)=>n?new Date(n*1000).toLocaleString('en-GB',{timeZone:'Asia/Dhaka',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):'—';
 const days=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Dhaka',year:'numeric',month:'2-digit',day:'2-digit'});
 const today=()=>{let o=Object.fromEntries(days.formatToParts(new Date()).map(a=>[a.type,a.value]));return o.year+'-'+o.month+'-'+o.day};
 let state=null,st=null,dirty=false,querying=false,operating=false,month=today().slice(0,7),lastCalendar='',previewURL=null,previewGeneration=0;
 const bindings={mode:'v2Mode',custom_topic:'v2CustomTopic',custom_style:'v2CustomStyle',max_days:'v2Days',ai_review:'v2Ai',learning:'v2Learning',manual_review:'v2Review',auto_quarantine:'v2Quarantine',backup:'v2Backup'};
 const field=k=>q('#'+bindings[k]);
 function customFields(){const on=field('mode').value==='custom';q('#v2CustomFields').hidden=!on;field('custom_topic').disabled=!on;field('custom_style').disabled=!on;field('custom_topic').required=on;field('custom_topic').minLength=on?3:0}
 for(let k in bindings){field(k).oninput=()=>{dirty=true;customFields();t('#v2Saved','Unsaved edits')};field(k).onchange=field(k).oninput}
 function list(target,rows,empty){let p=q(target);p.replaceChildren();if(!rows.length)p.append(el('p',empty,'small muted'));for(const [name,value] of rows){let r=el('div','','v2-kv');r.append(el('span',name),el('b',value));p.append(r)}}
 function meter(id,percentage,label){t('#'+id,label);q('#'+id+'Bar').value=percentage??0}
 function drawCalendar(){
  if(!st)return;
  const data=st.calendar||[],key=month+JSON.stringify(data);
  if(key===lastCalendar)return;lastCalendar=key;
  let out=q('#v2Calendar');out.replaceChildren();
  const [y,m]=month.split('-').map(Number),start=new Date(Date.UTC(y,m-1,1)),count=new Date(Date.UTC(y,m,0)).getUTCDate(),offset=(start.getUTCDay()+6)%7;
  t('#v2Month',start.toLocaleDateString('en-GB',{timeZone:'UTC',year:'numeric',month:'long'}));
  for(const name of ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'])out.append(el('div',name,'v2-dayname'));
  for(let i=0;i<offset;i++)out.append(el('div','','v2-day blank'));
  const fmt=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Dhaka',hour:'2-digit',minute:'2-digit'});
  for(let n=1;n<=count;n++){let key=month+'-'+String(n).padStart(2,'0'),box=el('div','','v2-day'+(key===today()?' today':''));box.append(el('b',String(n)));
   for(const v of data.filter(v=>{let p=Object.fromEntries(days.formatToParts(new Date(v.slot)).map(a=>[a.type,a.value]));return p.year+'-'+p.month+'-'+p.day===key})){
    let a=el('a',fmt.format(new Date(v.slot))+' '+v.title,'v2-event '+v.state);a.title=v.title;a.href='https://studio.youtube.com/video/'+v.id+'/edit';a.target='_blank';a.rel='noopener';box.append(a)}
   out.append(box)}
 }
 function changeMonth(delta){const [y,m]=month.split('-').map(Number),d=new Date(Date.UTC(y,m-1+delta,1));month=d.toISOString().slice(0,7);drawCalendar()}
 function render(s){
  st=s;let cfg=s.settings,live=state?.running||state?.external,task=state?.task;
  if(!dirty){for(let k in bindings){let e=field(k);if(typeof cfg[k]==='boolean')e.checked=cfg[k];else e.value=String(cfg[k]??(k==='custom_style'?'fiction':''))}}
  customFields();
  t('#v2Phase',s.phase||'Idle');q('#v2Skip').disabled=q('#v2Regenerate').disabled=!s.can_archive||operating||!!task;
  q('#v2Emergency').disabled=!live||state?.stopping||operating;
  q('#v2Pause').disabled=operating;t('#v2Pause',cfg.pause_upload?'Resume uploads':'Pause uploads');
  t('#v2Hold',cfg.pause_upload?'New uploads paused':cfg.manual_review?'Manual approval enabled':'Automatic publishing');
  q('#v2Preview').disabled=!s.ready||operating;q('#v2Approve').disabled=!s.ready||s.approved||operating;
  t('#v2PreviewHint',s.ready?s.approved?'Approved; upload waits for other checks.':'Completed local video available to preview.':'Enable manual review or pause uploads to hold the next rendered MP4.');
  let r=s.resources||{};
  meter('v2Cpu',r.cpu,r.cpu==null?'—':num(r.cpu)+'%');meter('v2Ram',r.ram_total?100*r.ram/r.ram_total:null,r.ram==null?'—':num(r.ram)+' / '+num(r.ram_total)+' GiB');
  meter('v2Gpu',r.gpu,r.gpu==null?'Unavailable':num(r.gpu)+'%');meter('v2Disk',state?.disk?state.free/state.disk*100:null,state?num(state.free)+' GiB / '+num(state.disk):'—');
  let proof=s.quality||{},checks=proof.checks||{};
  t('#v2Quality',proof.status||'Pending');q('#v2Quality').className='badge '+(proof.status==='passed'?'good':'');
  let rows=[];if(proof.title)rows.push(['Checked video',proof.title]);if(checks.audio)rows.push(['Audio RMS',num(checks.audio.rms_db)+' dBFS'],['Audio peak',num(checks.audio.peak_db)+' dBFS']);
  if(checks.shots)rows.push(['Scene samples',String(checks.shots)],['Subtitle events',String(checks.captions)]);
  if(checks.script_review)rows.push(['Editorial review',checks.script_review.status]);
  if(proof.review)rows.push(['Visual review',proof.review.pass?'Passed':'Rejected']);
  for(const warn of proof.warnings||[])rows.push(['Note',warn]);list('#v2QualityRows',rows,'Waiting for the next rendered video.');
  t('#v2ArchiveCount',String(s.archived));let a=q('#v2Archive');a.replaceChildren();for(const row of s.archive||[]){let x=el('div','','v2-record');x.append(el('b',row.title+' · '+row.action),el('p',row.reason||'Retained on disk.','small'));a.append(x)}
  let learn=s.learning||{};t('#v2LearnNote',!cfg.learning?'Learning disabled.':learn.updated?'Last learning sync '+date(learn.updated)+' Dhaka · '+learn.window:'Waiting for connected Analytics and mature published videos.');
  list('#v2LearnRows',Object.entries(learn.groups||{}).flatMap(([k,x])=>[[k==='mother'?'Mother stories':'Country stories',x.n+' videos · median '+num(x.median_daily_views)+' views/day · '+num(x.median_retention)+'% viewed · '+num(x.median_interactions_per_100_views)+' interactions/100 views']]),'No eligible comparison available yet.');
  t('#v2BackupStatus',s.backup?.day?'Last snapshot '+s.backup.day+' · '+s.backup.path:'No daily snapshot yet.');
  q('#v2BackupNow').disabled=!!live||!!task||operating;q('#v2Save').disabled=operating;
  t('#v2CalendarUpdated',s.calendar_at?'Last remote scan '+date(s.calendar_at)+' Dhaka · includes local records':'Local receipts only; refresh channel data in Connections or Analytics.');
  drawCalendar();
  let notify=q('#v2Notifications');notify.replaceChildren();for(let e of s.notifications||[]){let x=el('div','','v2-record');x.append(el('span',date(e.at),'small'),el('p',e.text));notify.append(x)}if(!s.notifications?.length)notify.append(el('p','No stored alerts yet.','small'));
  t('#v2TelegramBadge',s.telegram?'Connected':'Optional');q('#v2TelegramBadge').className='badge '+(s.telegram?'good':'');
  t('#v2TelegramNote',s.telegram_note||'Token stored encrypted using your Windows account.');
  q('#v2TelegramConnect').disabled=!!live||s.telegram_busy||operating;q('#v2TelegramDisconnect').disabled=!s.telegram||s.telegram_busy||operating;
 }
 async function poll(){if(querying||q('#intelligent').hidden)return;querying=true;try{render(await api('v2-status'))}catch(e){t('#v2Saved',e.message)}finally{querying=false}}
 async function invoke(cmd,body={}){if(operating)return;operating=true;if(st)render(st);
  try{await api(cmd,body);msg('Saved · '+cmd.replace('v2-','').replaceAll('-',' '));return true;}
  catch(e){msg(e.message);return false}finally{operating=false;await poll()}}
 q('#v2Form').onsubmit=async e=>{e.preventDefault();if(!st)return;let cfg={...st.settings};for(let k in bindings){let x=field(k);cfg[k]=typeof cfg[k]==='boolean'?x.checked:typeof cfg[k]==='number'?Number(x.value):x.value}const ok=await invoke('v2-settings',{settings:cfg});if(ok){dirty=false;await poll();t('#v2Saved','Saved. The next writing attempt uses the selected topic.')}else t('#v2Saved','Settings not saved. Check the alert.')};
 q('#v2Pause').onclick=()=>st&&invoke('v2-settings',{settings:{...st.settings,pause_upload:!st.settings.pause_upload}});
 for(const [id,cmd] of [['v2Skip','v2-skip'],['v2Regenerate','v2-regenerate']])q('#'+id).onclick=()=>st&&confirm('Archive this job and generate a different story? All existing files stay on disk.')&&invoke(cmd,{queue_token:st.queue_token});
 q('#v2Emergency').onclick=()=>invoke('v2-emergency');
 q('#v2Approve').onclick=()=>st?.digest&&invoke('v2-approve',{digest:st.digest});
 q('#v2BackupNow').onclick=()=>invoke('v2-backup');
 q('#v2CalPrev').onclick=()=>changeMonth(-1);q('#v2CalNext').onclick=()=>changeMonth(1);
 q('#v2TelegramForm').onsubmit=e=>{e.preventDefault();let token=q('#v2TelegramToken').value,chat=q('#v2TelegramChat').value;q('#v2TelegramToken').value='';invoke('v2-telegram-connect',{token,chat})};
 q('#v2TelegramDisconnect').onclick=()=>confirm('Disconnect Telegram notifications? Local alerts remain.')&&invoke('v2-telegram-disconnect');
 q('#v2Preview').onclick=async()=>{if(!st?.digest)return;let generation=++previewGeneration;q('#v2PreviewDialog').showModal();t('#v2VideoNote','Loading local video…');
  try{let r=await fetch('/api/v2-preview',{method:'POST',headers:{'Content-Type':'application/json','X-Studio':key},body:JSON.stringify({digest:st.digest})});
   if(!r.ok)throw Error((await r.json()).error||'Preview unavailable');
   const b=await r.blob();if(generation!==previewGeneration)return;if(previewURL)URL.revokeObjectURL(previewURL);previewURL=URL.createObjectURL(b);q('#v2Video').src=previewURL;t('#v2VideoNote','Preview loaded. Closing releases browser memory.');
  }catch(e){t('#v2VideoNote',e.message)}};
 q('#v2PreviewClose').onclick=()=>q('#v2PreviewDialog').close();
 q('#v2PreviewDialog').addEventListener('close',()=>{previewGeneration++;q('#v2Video').pause();q('#v2Video').removeAttribute('src');q('#v2Video').load();if(previewURL)URL.revokeObjectURL(previewURL);previewURL=null});
 window.addEventListener('ye-intelligent',poll);document.addEventListener('ye-studio-status',e=>{state=e.detail;if(st&&!q('#intelligent').hidden)render(st)});
 setInterval(poll,3000);poll();
})();
