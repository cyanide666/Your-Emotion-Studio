'use strict';
const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s));
const icons={
chart:'M3 3v18h18M7 16V9m5 7V5m5 11v-5',
home:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM7 3v4m10-4v4M3 10h18M7 14h2m4 0h3M7 17h2',
link:'M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2m3 6a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2',
pulse:'M2 12h5l3-9 4 18 3-9h5',book:'M12 6Q6 2 2 5v14q5-2 10 1 5-3 10-1V5q-4-3-10 1v14',
play:'M6 3l14 9-14 9z',stop:'M5 5h14v14H5z',history:'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l4 2',
film:'M4 3h16v18H4zM8 3v18m8-18v18M4 8h4m-4 8h4m8-8h4m-4 8h4M4 12h16',edit:'M4 16L17 3l4 4L8 20l-5 1zM14 6l4 4',
gear:'M10 2h4l1 3 3 1 2-1 2 4-2 2v2l2 2-2 4-2-1-3 1-1 3h-4l-1-3-3-1-2 1-2-4 2-2v-2L2 9l2-4 2 1 3-1zM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
external:'M10 5H4v15h15v-6M13 3h8v8M21 3 10 14',drive:'M6 4h12l4 10v6H2v-6zM2 14h20M6 17h1m3 0h1',
plus:'M12 5v14M5 12h14',check:'M4 12l5 5L20 6',close:'M6 6l12 12M6 18 18 6',clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
refresh:'M20 11A8 8 0 1 0 18 17M20 5v6h-6',user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2',
cloud:'M6 18a5 5 0 0 1 0-10 7 7 0 0 1 13 2 4 4 0 0 1-1 8z',folder:'M2 19V5h7l2 3h11v11H2Z',
star:'M12 2l2.6 7.4L22 12l-7.4 2.6L12 22l-2.6-7.4L2 12l7.4-2.6ZM19 2v5m-2.5-2.5h5'
};
function icon(k){return '<svg viewBox="0 0 24 24" aria-hidden="true" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none">'+(k==='yt'?'<rect x="1" y="5" width="22" height="14" rx="4" fill="currentColor"/><path d="M10 8.5l6 3.5-6 3.5z" stroke="none" fill="white"/>':'<path d="'+icons[k]+'" fill="'+(['play','stop'].includes(k)?'currentColor':'none')+'"/>')+'</svg>'}
all('[data-i],[data-icon]').forEach(e=>e.insertAdjacentHTML('afterbegin',icon(e.dataset.i||e.dataset.icon)));
const names={home:'Studio overview',live:'Live Studio',schedule:'Release schedule',accounts:'Connections',activity:'Activity',analytics:'Analytics',intelligent:'Intelligent Autopilot',production:'Production Lab',optimizer:'PC Optimizer'};
if(/^#[a-zA-Z0-9_-]{36,}$/.test(location.hash)){sessionStorage.setItem('ye-local',location.hash.slice(1));history.replaceState(null,'','/')}
const key=sessionStorage.getItem('ye-local')||'';
function view(){
 const page=Object.hasOwn(names,location.hash.slice(1))?location.hash.slice(1):'home';
 all('.view').forEach(e=>e.hidden=e.id!==page);
 all('#nav a').forEach(e=>{e.classList.toggle('active',e.hash==='#'+page);if(e.hash==='#'+page)e.setAttribute('aria-current','page');else e.removeAttribute('aria-current')});
 $('#heading').textContent=names[page];window.scrollTo(0,0);if(page==='analytics')window.dispatchEvent(new Event('ye-analytics'));if(page==='intelligent')window.dispatchEvent(new Event('ye-intelligent'));if(page==='production')window.dispatchEvent(new Event('ye-production'));if(page==='optimizer')window.dispatchEvent(new Event('ye-optimizer'))
}
window.addEventListener('hashchange',view);view();
const links={
 intelligent:['Intelligent Autopilot V2','intelligent',[
 'Automation settings থেকে গল্পের বিভাগ, কত দিন আগ পর্যন্ত বুকিং, AI review ও manual preview বেছে নাও। 0 = আগের মতো কোনো নতুন সীমা নেই।',
 'Custom topic বেছে নিজের বিষয় লিখে Fictional story বা Informational explainer নির্বাচন করুন। পরের writing attempt থেকে topic কার্যকর; accepted script, local video ও schedule অপরিবর্তিত।',
 'Pause uploads চাপলে পরের ready MP4 রাখা হবে। Preview local video দেখে Approve চাইলে ব্যবহার করো। Resume uploads দিলে quality check পাসের পর আগাবে।',
 'Skip বা Regenerate করার আগে Stop করে সম্পূর্ণ থামাও। পুরনো script, audio, output ও archive রাখা হয়; শুরু হওয়া upload পরিবর্তন করা যায় না।',
 'AI review একই Codex usage ব্যবহার করে। Fact review উৎসের excerpt যাচাই করে; নিখুঁত সত্যতার নিশ্চয়তা নয়।'],
 [['Codex documentation','https://developers.openai.com/codex/'],['YouTube Studio','https://studio.youtube.com/']]],
 recovery:['Recovery ও backup','recovery',[
 'Start করলে durable checkpoint থেকে resume হয়। Emergency stop চলমান render shot শেষ হওয়ার আগেও থামাতে পারে, তবে network request বা AI response তাৎক্ষণিক থামবে এমন নয়। Upload session সংরক্ষিত থাকে।',
 'প্রতিদিনের metadata snapshot autopilot-data/intelligent-backups-এ থাকে। backup করার জন্য cloud storage লাগে না। আগের কাজ ও schedule নিজে থেকে rollback হয় না।',
 'Upload limit, Internet, Codex usage ও render retry automatic। ভুল channel/expired permission বা অনিশ্চিত upload হলে থেমে যায় যাতে duplicate না হয়।'],[['YouTube Studio','https://studio.youtube.com/']]],
 telegram:['Telegram alert setup','telegram',[
 'Official @BotFather-এ /newbot দিয়ে নিজের bot তৈরি করো। Bot chat-এ /start পাঠাও।',
 'নিজের Telegram bot-এর getUpdates response-এ message.chat.id দেখো। নিজের PC terminal-এ token ব্যবহার করো; token বা getUpdates URL অন্য কাউকে দিও না। পূর্ণ command বাংলা manual-এ আছে।',
 'Dashboard-এ password field-এ token এবং numeric chat ID বসিয়ে Connect & test চাপো। Windows encryption দিয়ে token local রাখা হয়। Disconnect দিলে token মুছে যাবে।'],[['Official BotFather','https://t.me/BotFather'],['Telegram Bot API','https://core.telegram.org/bots/api#getupdates']]],

 analytics:['Analytics ও Reach সেটআপ','analytics',[
 'আগের Google Cloud প্রোজেক্টে YouTube Analytics API ও YouTube Reporting API চালু করুন। নিচের লিংক ব্যবহার করুন।',
 'Google Auth Platform → Data Access-এ youtube.readonly ও yt-analytics.readonly scope যোগ করুন। Testing হলে নিজের Google অ্যাকাউন্ট Test users-এ রাখুন।',
 'Autopilot Stop করে Analytics → Connect Analytics চাপুন। Google-এর অফিসিয়াল পেজে নির্বাচিত চ্যানেল এবং দুইটি read-only permission দিন। আগের upload grant বদলাবে না।',
 'Analytics → Refresh চাপুন। Enable reach reports-এ ক্লিক করে daily reporting শুরু করুন। প্রথম রিপোর্ট আসতে সময় লাগে। Analytics data YouTube-এর processing অনুযায়ী বিলম্বিত হতে পারে।',
 'Removed access চাইলে Remove local access চাপুন। Google connection revoke করলে একই client-এর upload grant-ও প্রভাবিত হতে পারে, তাই Google settings-এ সতর্ক থাকুন।'
 ],[['Analytics API','https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com'],['Reporting API','https://console.cloud.google.com/apis/library/youtubereporting.googleapis.com'],['Data access','https://console.cloud.google.com/auth/scopes'],['Audience','https://console.cloud.google.com/auth/audience'],['YouTube Studio','https://studio.youtube.com/']]],

 chat:['ChatGPT ও Codex','chat',[
 'নতুন গল্প তৈরি বন্ধ করতে Stop চাপুন। কাজ বন্ধ হলে Sign in / Switch চাপুন।',
 'অফিসিয়াল OpenAI পেজে নিজের নতুন অ্যাকাউন্ট বাছুন। পুরোনোটি এলে ব্রাউজারে অ্যাকাউন্ট বদলান। স্টুডিও পাসওয়ার্ড চায় না।',
 'লগইন শেষ হলে Check connections চাপুন। CLI login শুধু সাইন ইন যাচাই করে। প্ল্যানের জন্য ChatGPT-এর অ্যাকাউন্ট সেটিংস এবং বাকি ব্যবহারের জন্য Codex-এর Usage দেখুন।',
 'কর্মস্থলের অ্যাকাউন্ট হলে অ্যাডমিনকে স্থানীয় Codex CLI ব্যবহারের অনুমতি দিতে হবে। আগের সাধারণ CLI লগইনে ফিরতে Use Windows CLI login চাপুন।'
 ],[['ChatGPT','https://chatgpt.com/'],['Codex login','https://developers.openai.com/codex/auth/']]],
 youtube:['YouTube পুনঃসংযোগ','youtube',[
 'Stop করে Reconnect YouTube চাপুন। সঠিক Google অ্যাকাউন্ট এবং নির্বাচিত চ্যানেল বাছুন।',
 'View your YouTube account এবং Manage your YouTube videos অনুমতি দিন। একটির অনুমতি বাদ পড়লে শিডিউল হবে না।',
 'Testing মোডে থাকলে Audience → Test users-এ নিজের Google ইমেইল যোগ করুন। সাত দিন পর আবার অনুমতি লাগতে পারে।',
 'ফিরে এসে Check connections চাপুন। চ্যানেলের নাম, হ্যান্ডেল ও সংরক্ষিত আইডি মিললে কাজ শুরু করুন।'
 ],[['Test users','https://console.cloud.google.com/auth/audience'],['Data access','https://console.cloud.google.com/auth/scopes'],['YouTube Studio','https://studio.youtube.com/']]],
 client:['নতুন Desktop OAuth client','client',[
 'নিজের Google Cloud প্রোজেক্ট বেছে YouTube Data API v3 চালু করুন। Google Auth Platform → Branding-এ অ্যাপের নাম ও যোগাযোগের ইমেইল দিন।',
 'Audience-এ External / Testing হলে নিজের Google ইমেইল Test users-এ দিন। Data Access-এ youtube.readonly ও youtube.upload বেছে সেভ করুন।',
 'Clients → Create client → Desktop app বেছে JSON ডাউনলোড করুন। Web application বা service account নেবেন না।',
 'ড্যাশবোর্ডে Choose JSON চাপুন। Windows ফাইল পিকার থেকে নতুন JSON বেছে Google-এ অনুমতি দিন। JSON কাউকে পাঠাবেন না।'
 ],[['API চালু করুন','https://console.cloud.google.com/apis/library/youtube.googleapis.com'],['Branding','https://console.cloud.google.com/auth/branding'],['Audience','https://console.cloud.google.com/auth/audience'],['Clients','https://console.cloud.google.com/auth/clients'],['Data Access','https://console.cloud.google.com/auth/scopes']]],
 schedule:['প্রকাশের সময়','schedule',[
 'Add time দিয়ে সর্বোচ্চ চারটি আলাদা সময় দিন। যেমন 06:00, 12:00, 18:00 ও 22:00। Save schedule চাপুন।',
 'সময় setup-এ নির্বাচিত time zone অনুযায়ী। আজকের সময় পেরিয়ে গেলে বা হাতে ৩০ মিনিটের বেশি না থাকলে পরের খালি সময় নেবে।',
 'সময় সংখ্যা দৈনিক সর্বোচ্চ প্রকাশসংখ্যাও নির্ধারণ করে। আগে থেকে বুকিং থাকা দিনেও খালি সময় ব্যবহার করা যায়।',
 'এখনই আপলোড হতে পারে। আগে থেকে শিডিউল করা ভিডিওর সময় বদলাতে YouTube Studio → Content → Visibility → Schedule খুলুন।'
 ],[['YouTube Studio','https://studio.youtube.com/'],['প্রকাশের নিয়ম','https://support.google.com/youtube/answer/1270709']]],
 production:['ভিডিও তৈরি ও থামানো','start',[
 'Start Video Making শুধু নতুন ভিডিও বানায়; Release to YouTube শুধু local queue-এর ভিডিও শিডিউল করে; Start Autopilot দুই কাজ পালাক্রমে করে।',
 'General audience থাকবে। AI music ছাড়া নতুন eligible cartoon-এ disclosure No; AI-generated music, বাস্তবসম্মত বা অনিশ্চিত content হলে Yes। যাচাই শেষে স্থানীয় MP4, অডিও, স্ক্রিপ্ট ও রেকর্ড সংরক্ষিত থাকবে।',
 'Stop চাপলে চলতি ধাপ শেষে থামবে। আগে পাঠানো ভিডিও বাতিল হবে না। আবার Start দিলে আগের কাজ থেকেই চেষ্টা করবে।'
 ],[['YouTube Studio','https://studio.youtube.com/']]],
 accounts:['কানেকশন ও অনুমতি','connections',[
 'Manage accounts থেকে Check connections চাপুন। ChatGPT লগইন, YouTube অনুমতি ও শিডিউল যাচাই হবে।',
 'প্রতিটি সার্ভিসের পাশে i চাপলে সেটির লগইন ও প্রয়োজনীয় অনুমতির লিংক পাবেন।',
 'শুধু কোটা শেষ হলে সময় দিন। অ্যাকাউন্টের মেয়াদ শেষ হলে নিজের বৈধ অ্যাকাউন্টে লগইন করুন।'
 ],[['Google access','https://myaccount.google.com/connections'],['ChatGPT','https://chatgpt.com/']]]
};
function node(tag,text,cls){const e=document.createElement(tag);e.textContent=text||'';if(cls)e.className=cls;return e}
all('[data-help]').forEach(el=>el.onclick=()=>{
 let [title,id,items,urls]=links[el.dataset.help],ol=node('ol');
 $('#guideTitle').textContent=title;items.forEach(x=>ol.append(node('li',x)));let d=$('#details');d.replaceChildren(ol);
 urls.forEach(([name,url])=>{const a=node('a',name+' ↗');a.href=url;a.target='_blank';a.rel='noopener';d.append(a,'　')});
 $('#guideLink').href='/Your-Emotion-Manual-BN.html#'+id;$('#guide').showModal();
});
$('#close').onclick=()=>$('#guide').close();
$('#guide').onclick=e=>{if(e.target===$('#guide'))$('#guide').close()};
let state=null,dirty=false,pending=false,busy=false,toastTimer,down=false,lastInputs='',seenTask='';
const dhaka={timeZone:'Asia/Dhaka'};
function fmt(t,opts){return new Date(t).toLocaleString('en-US',{...dhaka,...opts})}
const hm=t=>fmt(t,{hour:'numeric',minute:'2-digit',hour12:true}), day=t=>fmt(t,{weekday:'short',day:'numeric',month:'short',year:'numeric'});
function clock(){$('#date').textContent=day(Date.now());$('#clock').textContent=fmt(Date.now(),{hour:'numeric',minute:'2-digit',second:'2-digit',hour12:true})}clock();setInterval(clock,1000);
function msg(s){clearTimeout(toastTimer);$('#toast').textContent=s;$('#toast').hidden=false;toastTimer=setTimeout(()=>$('#toast').hidden=true,4500)}
async function api(cmd,body={}){
 let res=await fetch('/api/'+cmd,{method:'POST',headers:{'Content-Type':'application/json','X-Studio':key},body:JSON.stringify(body),signal:AbortSignal.timeout(10000)});
 let r=await res.json();if(!res.ok)throw Error(r.error||'Open Studio from your PC.');return r;
}
function warn(s){$('#alert').textContent=s;$('#alert').hidden=!s}
function values(){return all('#inputs input').map(e=>e.value)}
function drawInputs(v){
 let parent=$('#inputs');parent.replaceChildren();
 v.forEach((x,i)=>{let r=node('div','','slotRow'),l=node('label','Release '+(i+1)),f=node('input'),b=node('button','','square');
 f.id=l.htmlFor='time'+i;f.type='time';f.required=true;f.value=x;f.step='60';f.oninput=()=>{dirty=true;$('#validation').textContent=''};
 b.type='button';b.disabled=v.length===1;b.setAttribute('aria-label','Remove release '+(i+1));b.innerHTML=icon('close');
 b.onclick=()=>{let vv=values();vv.splice(i,1);dirty=true;drawInputs(vv)};r.append(l,f,b);parent.append(r)});
 $('#add').disabled=v.length>=4;
}
$('#add').onclick=()=>{let v=values();if(v.length>=4)return;v.push(['06:00','12:00','18:00','22:00','09:00'].find(t=>!v.includes(t)));dirty=true;drawInputs(v)};
$('#reset').onclick=()=>{if(state){drawInputs(state.times);dirty=false;$('#validation').textContent=''}};
$('#slotForm').onsubmit=async e=>{e.preventDefault();let times=values();if(!times.length||new Set(times).size!==times.length){$('#validation').textContent='Choose a different time for every release.';return}
 $('#save').disabled=true;try{await api('times',{times});dirty=false;lastInputs='';$('#validation').textContent='';msg('Schedule saved · Asia/Dhaka');await refresh()}catch(e){$('#validation').textContent=e.message}finally{$('#save').disabled=false}};
function logs(selector,rows){
 let box=$(selector);box.replaceChildren();if(!rows.length)box.append(node('div','No activity in this session yet.','empty'));
 rows.forEach(ev=>{const level=['good','bad','info'].includes(ev.level)?ev.level:'info';let line=node('div','','log session-log log-level-'+level);line.append(node('time',ev.time),node('div',ev.text,'log-message'));box.append(line)})
}
function badge(el,val){el.className='badge '+(el.dataset.role||'')+' '+val;el.textContent=({ok:'Connected',check:'Check access',unchecked:'Unchecked',busy:'Checking…'})[val]}
all('.chatState').forEach(e=>e.dataset.role='chatState');all('.ytState').forEach(e=>e.dataset.role='ytState');
// Local media playback uses the existing authenticated loopback API. It is independent of production.
let playing=null, playerURL=null, playerAbort=null, playerGeneration=0;
const PAGE_SIZE=20;
let queuePage=0,savedPage=0,mediaDrawKey='';
function clearPlayer(){
 playerGeneration++;if(playerAbort)playerAbort.abort();playerAbort=null;
 const video=$('#localVideo');video.pause();video.removeAttribute('src');video.load();
 if(playerURL)URL.revokeObjectURL(playerURL);playerURL=null;playing=null;
}
function playButton(media){
 let button=node('button','Play','soft queue-play');button.type='button';
 button.insertAdjacentHTML('afterbegin',icon('play'));button.disabled=!media||down;
 button.setAttribute('aria-label',media?'Play '+media.title:'Video file unavailable');
 button.title=media?'Play saved local video':'Local MP4 is not available';
 if(media)button.onclick=()=>playMedia(media);return button;
}
async function playMedia(media){
 if(!media||down)return;
 clearPlayer();let generation=playerGeneration;
 playing=media;
 $('#playerTitle').textContent=media.title;$('#playerMeta').textContent=media.resolution+' · '+media.seconds+'s · '+(media.bytes/1048576).toFixed(1)+' MiB';
 $('#playerStatus').textContent='Opening saved MP4…';$('#nativePlayer').disabled=false;
 const dlg=$('#localPlayer'),video=$('#localVideo');
 if(!dlg.open)dlg.showModal();
 if(!media.inline){$('#playerStatus').textContent='Large video — opening in Windows media player.';await playNative();return}
 playerAbort=new AbortController();
 try{
  let response=await fetch('/api/local-preview',{method:'POST',headers:{'Content-Type':'application/json','X-Studio':key},body:JSON.stringify({id:media.id}),signal:playerAbort.signal});
  if(!response.ok){let error=await response.json();throw Error(error.error||'Local video unavailable.')}
  let blob=await response.blob();if(playerGeneration!==generation||!dlg.open)return;
  playerURL=URL.createObjectURL(blob);video.src=playerURL;
  $('#playerStatus').textContent='';
  try{await video.play()}catch(e){if(playerGeneration===generation)$('#playerStatus').textContent='Press Play on the video controls to begin.'}
 }catch(e){if(playerGeneration===generation&&e.name!=='AbortError')$('#playerStatus').textContent=e.message||'Unable to play local video.'}
}
async function playNative(){
 if(!playing||down)return;
 let current=playing,generation=playerGeneration;$('#nativePlayer').disabled=true;
 try{await api('play-native',{id:current.id});if(playerGeneration===generation)$('#playerStatus').textContent='Opened in Windows media player. Close it before automatic deletion if needed.'}
 catch(e){if(playerGeneration===generation)$('#playerStatus').textContent=e.message}
 finally{if(playerGeneration===generation)$('#nativePlayer').disabled=false}
}
$('#playerClose').onclick=()=>$('#localPlayer').close();
$('#localPlayer').addEventListener('close',clearPlayer);
$('#nativePlayer').onclick=playNative;
$('#localVideo').addEventListener('error',()=>{if(playing&&playerURL)$('#playerStatus').textContent='Browser could not decode this MP4. Open in Windows player.'});
function drawMedia(s,force=false){
 const queue=s.local_queue?.items||[],saved=s.other_media||[],current=s.current_media;
 queuePage=Math.max(0,Math.min(queuePage,Math.ceil(queue.length/PAGE_SIZE)-1));
 savedPage=Math.max(0,Math.min(savedPage,Math.ceil(saved.length/PAGE_SIZE)-1));
 const stamp=JSON.stringify([queue.map(x=>[x.file,x.media?.id,x.title,x.frames]),saved.map(x=>x.id),current?.id,queuePage,savedPage,down]);
 if(!force&&stamp===mediaDrawKey)return;mediaDrawKey=stamp;
 if(playing)$('#nativePlayer').disabled=down;
 const currentButton=$('#playCurrent');currentButton.hidden=!current;currentButton.disabled=down||!current;currentButton.onclick=()=>current&&playMedia(current);
 function draw(rows,selector,prefix,page,waiting){
  let box=$(selector);box.replaceChildren();
  if(!rows.length)box.append(node('div',waiting?'No completed local videos waiting.':'No other generated videos saved locally.','empty'));
  rows.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE).forEach((row,i)=>{
   const media=waiting?row.media:row;let line=node('div','','queue-item media-item'),name=node('div',row.title,'queue-name');
   name.append(node('span',row.file,'small queue-path'));
   const summary=media?media.seconds+'s · '+media.resolution:(row.frames/24).toFixed(1)+'s';
   line.append(node('span',String(page*PAGE_SIZE+i+1),'queue-number'),name,node('span',summary,'small queue-duration'),playButton(media));box.append(line);
  });
  $('#'+prefix+'Paging').hidden=rows.length<=PAGE_SIZE;
  $('#'+prefix+'Page').textContent=(page+1)+' / '+Math.max(1,Math.ceil(rows.length/PAGE_SIZE));
  $('#'+prefix+'Prev').disabled=down||page===0;$('#'+prefix+'Next').disabled=down||(page+1)*PAGE_SIZE>=rows.length;
 }
 draw(queue,'#localItems','queue',queuePage,true);
 draw(saved,'#savedItems','saved',savedPage,false);
 $('#savedCount').textContent=saved.length;
}
$('#queuePrev').onclick=()=>{queuePage--;if(state)drawMedia(state,true)};
$('#queueNext').onclick=()=>{queuePage++;if(state)drawMedia(state,true)};
$('#savedPrev').onclick=()=>{savedPage--;if(state)drawMedia(state,true)};
$('#savedNext').onclick=()=>{savedPage++;if(state)drawMedia(state,true)};
function render(s){
 state=s;let live=s.running||s.external,waiting=s.task,active=live||waiting,blocked=active||down||pending;
 const text=(x,v)=>$(x).textContent=v;
 let step=s.stopping?'Stopping at checkpoint':s.external?'Another worker is active':s.running?s.step||'Starting worker':s.error?'Paused':s.task?'Checking connections':s.phase?'Ready to resume':'Idle';
 if(!live&&!s.error&&s.phase==='ready'&&!s.frame&&!s.rendered)step='Ready to start';
 if(s.running&&s.until&&s.until*1000>Date.now())step=(s.wait_reason||'Story wait')+' · retry '+hm(s.until*1000);
 if(!s.stopping&&s.worker_kind!=='make'&&s.worker_kind!=='both'&&s.upload_wait_until&&s.upload_wait_until*1000>Date.now()&&(live||!s.error))step='YouTube limit · '+(live?'retry ':'Start to wait · ')+day(s.upload_wait_until*1000)+' '+hm(s.upload_wait_until*1000);text('#banner',step);$('#banner').classList.toggle('on',!!live);
 text('#heroTitle',s.title|| (live?'Creating your next Short':'Ready for a new story'));
 if(s.worker_kind==='landscape')text('#heroTitle',s.title||'Landscape export');
 text('#heroSub',s.external?'Stop the other worker before starting here.':s.stopping?'Waiting for the current step to finish.':live?({make:'Video making only',release:'Release only',both:'Autopilot',landscape:'Landscape export'})[s.worker_kind]+' · '+step+' · '+s.times.length+' daily release'+(s.times.length===1?'':'s'):s.phase==='ready'&&s.title&&!s.rendered?'Saved audio and captions are ready for the next step.':s.phase?'A saved job is waiting. Start to continue from the last checkpoint.':'Alternate factual shorts and stories about mothers, in English.');
 ['start','make','release'].forEach(id=>$('#'+id).disabled=!!blocked||['connect','disconnect'].includes(s.analytics_task));$('#stop').disabled=!live||pending||s.stopping||down;
 text('#jobTitle',s.title||'Next English Short');text('#jobInfo',[({mother:'Mother story',country:'Country explainer',custom:'Custom topic'})[s.series]||'Automatic story',s.frames?(s.frames/24).toFixed(2)+' sec':''].filter(Boolean).join(' · '));
 let jobname=({ready:'Ready',writing:'Writing',script:'Script saved',mix:'Audio',render:'Render',sending:'Uploading',accepted:'Processing',verified:'Verified'})[s.phase]||'Queue empty';
 if(s.phase==='ready'&&s.rendered)jobname='Rendered';text('#jobStatus',jobname);$('#jobStatus').className='badge '+(s.phase==='ready'?'good':'');
 const tele=s.telemetry||{frame:s.frame,total:s.frames,stage:s.phase==='render'?'rendering':'idle'};
 let frac=tele.total>0?Math.min(100,Math.max(0,100*tele.frame/tele.total)):0;
 const duration=seconds=>seconds==null?'—':seconds>=3600?Math.floor(seconds/3600)+'h '+Math.floor(seconds%3600/60)+'m':seconds>=60?Math.floor(seconds/60)+'m '+seconds%60+'s':seconds+'s';
 const fmtNum=v=>v==null?'—':Number(v).toLocaleString('en-US');
 let show=tele.total>0&&['rendering','stalled','finalizing','complete','paused'].includes(tele.stage);
 $('#progress').hidden=!show;if(show){text('#frame','Frame '+fmtNum(tele.frame)+' / '+fmtNum(tele.total));text('#percent',Math.round(frac)+'%');$('#progress progress').value=frac;text('#progressHint',tele.stage==='rendering'&&tele.eta_seconds!=null?'~ '+duration(tele.eta_seconds)+' remaining':tele.stage==='finalizing'?'Finalizing MP4':tele.stage==='complete'?'Render verified':'Waiting for speed estimate')}
 text('#liveFrames',tele.total?fmtNum(tele.frame)+' / '+fmtNum(tele.total):'—');
 text('#liveShot',tele.shots?'Shot '+tele.shot+' of '+tele.shots+' · '+Math.round(frac)+'%':'No active shot');
 text('#liveETA',tele.eta_seconds==null?'—':duration(tele.eta_seconds));
 text('#liveEstimate',tele.stage==='finalizing'?'Joining & verifying':tele.stage==='complete'?'Render complete':tele.stage==='stalled'?'Awaiting next frame':tele.eta_seconds==null?'Measuring speed':'Frame estimate, plus finalization');
 text('#liveFPS',tele.fps==null?'—':tele.fps.toFixed(2));
 text('#liveElapsed',duration(tele.elapsed_seconds));
 text('#liveCached',fmtNum(tele.cached||0)+' reused frames');
 $('#liveBar').value=frac;$('#activityBar').value=frac;
 text('#activityFrame',tele.total?'Frames '+fmtNum(tele.frame)+' / '+fmtNum(tele.total):'No active render');
 text('#activityETA',tele.stage==='finalizing'?'Finalizing':tele.stage==='complete'?'Complete':tele.eta_seconds==null?'ETA —':'~ '+duration(tele.eta_seconds)+' left');
 text('#activitySpeed',(tele.fps==null?'Speed —':tele.fps.toFixed(2)+' fps')+' · '+fmtNum(tele.cached||0)+' cached · '+duration(tele.elapsed_seconds)+' elapsed');
 text('#livePhase',({rendering:'Rendering frames',stalled:'Waiting for next frame update',finalizing:'Joining audio and video',complete:'Video rendering verified',paused:'Render paused',idle:live?step:'Waiting for production'})[tele.stage]||step);
 text('#liveNote',live&&tele.last_update_seconds!=null?'Last frame / shot update '+tele.last_update_seconds+'s ago. Estimates vary by scene complexity.':'Live progress updates every ~2 seconds when Studio is running.');
 const lq=s.local_queue||{count:0,bytes:0,items:[]};
 text('#localCount',fmtNum(lq.count)+' ready');text('#localStorage',(lq.bytes/1048576).toFixed(1)+' MiB · output folder · 1080p');
 let wait=s.release_retry||s.upload_wait_until;$('#releaseWait').hidden=!(wait*1000>Date.now());
 text('#releaseWait',(s.upload_wait_until===wait&&s.upload_wait_until*1000>Date.now()?'YouTube limit':'Release retry')+' · '+day(wait*1000)+' '+hm(wait*1000)+' Asia/Dhaka. Video making can continue.');
 drawMedia(s);
 text('#localQueueNote','Oldest first · Local MP4 retained after verified YouTube processing and schedule.');
 $('#openOutput').disabled=down;
 text('#verifiedCount',fmtNum(s.verified_uploads??s.total));
 text('#pendingCount',s.accepted_pending?'1 upload accepted, verification pending':'Verified upload receipts · all versions');
 text('#channelCount',fmtNum(s.channel_count));text('#channelCountNote',s.channel_count_at?'Last scan '+hm(s.channel_count_at*1000)+' Asia/Dhaka · includes manual uploads':'Last scan · includes manual uploads');
 document.dispatchEvent(new CustomEvent('ye-studio-status',{detail:s}));
 let slot=s.current||s.slots[0];text('#soon',hm(slot));text('#soonDay',day(slot));text('#soonNote',s.current?'Upload target · check YouTube status':'Tentative · Asia/Dhaka');text('#perday',s.times.length+' per day');
 all('.chatState').forEach(e=>badge(e,['chat','logout','default','check'].includes(waiting)?'busy':s.auth.chat));
 all('.ytState').forEach(e=>badge(e,['youtube','client','check'].includes(waiting)?'busy':s.auth.youtube));
 all('[data-action]').forEach(e=>e.disabled=!!blocked||!!s.analytics_task);
 if(!dirty&&lastInputs!==s.times.join()){drawInputs(s.times);lastInputs=s.times.join()}
 text('#syncStatus',s.synced?'Last channel scan at '+s.synced+' · '+s.scanned+' videos':'Based on local history. Refresh to include YouTube.');
 let upcoming=$('#upcoming');upcoming.replaceChildren();s.slots.forEach(t=>{let x=node('div','','row');x.append(node('span',day(t)),node('b',hm(t)));upcoming.append(x)});
 all('.total').forEach(e=>e.textContent=s.total+' total');
 all('.history').forEach(box=>{box.replaceChildren();if(!s.history.length)box.append(node('div','No verified Full HD uploads yet.','empty'));
 s.history.forEach(h=>{let row=node('div','','log good'),content=node('div',h.title),url=node('a','Studio ↗');content.append(node('span',day(h.slot)+' · '+hm(h.slot)+' · '+(h.local==='deleted'?'Local MP4 deleted':'Verified'),'small'));
 row.append(content);if(/^[A-Za-z0-9_-]{11}$/.test(h.id)){url.href='https://studio.youtube.com/video/'+h.id+'/edit';url.target='_blank';url.rel='noopener';row.append(url)}box.append(row)})});
 text('#profile',s.profile);$('#default').hidden=$('#logout').hidden=s.profile==='Windows CLI';text('#clientProfile',s.custom?'Studio client':'Desktop app');
 let taskName=({chat:'Complete ChatGPT sign-in in your browser',client:'Select the Desktop JSON, then sign in',youtube:'Complete Google sign-in in your browser',check:'Checking connections…',logout:'Signing out…',default:'Checking the Windows login…'})[s.task];
 text('#accountTask',taskName||'Connected services');text('#accountMessage',live?'Stop production before changing accounts.':waiting?'Return here when the sign-in has finished.':s.note||'Stop production before changing a login.');
 if(seenTask&&!waiting&&s.note)msg(s.note);seenTask=waiting;
 logs('#recent',s.events.slice(0,3));logs('#events',s.events);text('#logState',live?'Active':'Idle');
 $('#disk').innerHTML=icon('drive');$('#disk').append(document.createTextNode(s.free+' GiB free of '+s.disk+' GiB'));
 warn(s.error||'');
}
async function refresh(){if(busy)return;busy=true;try{let info=await api('status');down=false;render(info)}catch(e){down=true;warn(e.message==='Failed to fetch'?'Local server offline. Reopen Start-Your-Emotion.cmd.':e.message);['start','make','release','stop','openOutput','playCurrent','nativePlayer'].forEach(id=>$('#'+id).disabled=true);all('.queue-play').forEach(e=>e.disabled=true);mediaDrawKey=''}finally{busy=false}}
async function action(cmd){
 if(pending)return;pending=true;if(state)render(state);
 try{await api(cmd);msg(({start:'Starting Autopilot…',make:'Starting video making only…',release:'Starting scheduled release only…','open-output':'Opening local output folder…',stop:'Stop requested.',times:'Times saved.',check:'Checking connections…',client:'Choose your Desktop OAuth JSON.'})[cmd]||'Follow the official sign-in window.')}
 catch(e){msg(e.message)}finally{pending=false;await refresh()}
}
$('#start').onclick=()=>action('start');$('#make').onclick=()=>action('make');$('#release').onclick=()=>action('release');$('#openOutput').onclick=()=>action('open-output');$('#stop').onclick=()=>action('stop');all('[data-action]').forEach(e=>e.onclick=()=>action(e.dataset.action));
$('#saveLog').onclick=()=>{if(!state)return;const text=state.events.slice().reverse().map(e=>e.time+' · '+e.level+' · '+e.text).join('\n');const u=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download='Your-Emotion-session-log.txt';a.click();setTimeout(()=>URL.revokeObjectURL(u),5000)};
refresh();setInterval(refresh,2200);
