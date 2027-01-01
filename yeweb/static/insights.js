'use strict';
(() => {
 const q=s=>document.querySelector(s), el=(tag,text='',cls='')=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e};
 const T=(s,v)=>q(s).textContent=v;
 const fmt=(x,d=0)=>x==null||!Number.isFinite(Number(x))?'—':Number(x).toLocaleString('en-US',{maximumFractionDigits:d});
 const pct=x=>x==null?'—':fmt(x,1)+'%';
 const seconds=x=>x==null?'—':fmt(x,1)+'s';
 const iso=()=>Number(q('#range').value);
 const dateText=s=>s||'—';
 const timeText=s=>s?new Date(s*1000).toLocaleString('en-GB',{timeZone:'Asia/Dhaka',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):'—';
 let data=null,info=null,studio=null,loading=false,commandBusy=false,pg=0,lastKey='',detail=null,detailKey='',initial=new Set(),detailPolling=false;
 const paths=(x,p)=>p.split('.').reduce((a,k)=>a?.[k],x);
 const mapCountry=new Intl.DisplayNames(['en'],{type:'region'});
 const country=x=>{try{return mapCountry.of(x)||x}catch{return x}};
 const traffic=x=>({SHORTS:'Shorts feed',YT_SEARCH:'YouTube search',RELATED_VIDEO:'Suggested videos',SUBSCRIBER:'Browse features / subscribers',YT_CHANNEL:'Channel pages',EXT_URL:'External',NO_LINK_OTHER:'Direct or unknown',PLAYLIST:'Playlists',NOTIFICATION:'Notifications',END_SCREEN:'End screens',HASHTAGS:'Hashtag pages',ADVERTISING:'Advertising'})[x]||x.replaceAll('_',' ').toLowerCase();
 const age=x=>x.replace(/^age/,'').replace('65-','65–').replace('65plus','65+').replace('Under18','Under 18');
 const fState=x=>({public:'Public',scheduled:'Scheduled',private:'Private',unlisted:'Unlisted',processing:'Processing',failed:'Failed',unknown:'Unknown'})[x]||x;
 const story=x=>({country:'Country explainer',mother:'Mother story',custom:'Custom topic',other:'Other video'})[x]||'Other video';
 function empty(target,message='No report data available.'){q(target).replaceChildren(el('p',message,'chart-empty'))}
 function bars(target,rows,key,value,formatter,label,limit=8){
  const out=q(target);out.replaceChildren();
  const r=(rows||[]).filter(x=>x[value]!=null&&Number.isFinite(Number(x[value]))).slice().sort((a,b)=>b[value]-a[value]).slice(0,limit);
  if(!r.length)return empty(target);
  const max=Math.max(1,...r.map(x=>x[value]));
  for(const x of r){
   let div=el('div','','bar-item'),caption=el('div','','bar-caption'),track=el('div','','bar-track'),fill=el('span');
   caption.append(el('span',label(x[key])),el('b',formatter(x[value])));fill.style.width=Math.min(100,100*x[value]/max)+'%';
   track.append(fill);div.append(caption,track);out.append(div);
  }
 }
 function chart(target,rows,xKey,yKey,{percentage=false}={}){
  const parent=q(target);parent.replaceChildren();
  const points=(rows||[]).filter(r=>r[yKey]!=null&&Number.isFinite(Number(r[yKey]))&&r[xKey]!=null);
  if(!points.length)return empty(target);
  points.sort((a,b)=>percentage?Number(a[xKey])-Number(b[xKey]):String(a[xKey]).localeCompare(String(b[xKey])));
  const title=(percentage?'Watch ratio':'Daily value')+' chart';
  const canvas=el('canvas');canvas.setAttribute('aria-label',title);canvas.setAttribute('role','img');
  parent.append(canvas);
  const width=Math.max(280,Math.round(parent.clientWidth)),height=224,dpr=Math.max(1,Math.min(2,window.devicePixelRatio||1));
  canvas.style.width='100%';canvas.style.height=height+'px';canvas.width=width*dpr;canvas.height=height*dpr;
  const ctx=canvas.getContext('2d');ctx.scale(dpr,dpr);
  const left=49,top=17,right=13,bottom=31,w=width-left-right,h=height-top-bottom;
  const values=points.map(r=>Number(r[yKey])*(percentage?100:1));const maximum=Math.max(percentage?100:1,...values);
  const pow=Math.pow(10,Math.floor(Math.log10(maximum))),max=Math.ceil(maximum/pow*2)/2*pow;
  const xvals=points.map(r=>percentage?Number(r[xKey]):Date.parse(r[xKey]+'T00:00:00Z')/86400000);
  const x0=percentage?0:xvals[0],x1=percentage?1:xvals.at(-1),span=x1-x0;
  const px=i=>left+(span?(xvals[i]-x0)/span*w:w/2);
  const py=v=>top+h-(v/max)*h;
  ctx.font='11px DM, sans-serif';ctx.lineWidth=1;
  for(let i=0;i<=4;i++){const y=top+h*i/4;ctx.strokeStyle='#e9eaf0';ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(width-right,y);ctx.stroke();ctx.fillStyle='#676b7c';ctx.textAlign='right';ctx.fillText(fmt(max*(1-i/4),1)+(percentage?'%':''),left-7,y+3)}
  const ticks=[0,Math.floor((points.length-1)/2),points.length-1];
  [...new Set(ticks)].forEach(i=>{ctx.fillStyle='#676b7c';ctx.textAlign=i===0?'left':i===points.length-1?'right':'center';const label=percentage?fmt(Number(points[i][xKey])*100)+'%':String(points[i][xKey]).slice(5);ctx.fillText(label,px(i),height-8)});
  let grad=ctx.createLinearGradient(0,top,0,top+h);grad.addColorStop(0,'rgba(246,101,67,.24)');grad.addColorStop(1,'rgba(246,101,67,.01)');
  ctx.beginPath();ctx.moveTo(px(0),top+h);values.forEach((v,i)=>ctx.lineTo(px(i),py(v)));ctx.lineTo(px(values.length-1),top+h);ctx.closePath();ctx.fillStyle=grad;ctx.fill();
  ctx.beginPath();values.forEach((v,i)=>i?ctx.lineTo(px(i),py(v)):ctx.moveTo(px(i),py(v)));ctx.strokeStyle='#ef684d';ctx.lineWidth=2.5;ctx.lineJoin='round';ctx.stroke();
  if(values.length===1){ctx.beginPath();ctx.arc(px(0),py(values[0]),4,0,Math.PI*2);ctx.fillStyle='#ef684d';ctx.fill()}
  let tip=el('div','','chart-tip small');tip.textContent=String(points.at(-1)[xKey])+' · '+fmt(values.at(-1),1)+(percentage?'%':'');parent.append(tip);
  canvas.onpointermove=e=>{let box=canvas.getBoundingClientRect(),x=e.clientX-box.left,i=points.reduce((a,_,j)=>Math.abs(px(j)-x)<Math.abs(px(a)-x)?j:a,0);tip.textContent=(percentage?fmt(Number(points[i][xKey])*100)+'% through video':points[i][xKey])+' · '+fmt(values[i],2)+(percentage?'%':'')};
 }
 function summary(report){
  const c=report.channel,s=report.sections.summary?.[0]||{},states=c.states||{},rows=report.videos||[],r=report.reach||{};
  T('#aUploads',fmt(c.total));T('#aUploadsNote',fmt(states.public)+' public · '+fmt(states.private)+' private · '+fmt(states.unlisted)+' unlisted'+(c.missing?' · '+c.missing+' unavailable':''));
  T('#aLifetime',fmt(c.views));T('#aSubs',fmt(c.subscribers));T('#aScheduled',fmt(states.scheduled));
  T('#homeViews',fmt(c.views));T('#aViews',fmt(s.views));T('#aEngaged','Engaged views '+fmt(s.engagedViews));
  T('#aHours',s.estimatedMinutesWatched==null?'—':fmt(s.estimatedMinutesWatched/60,2));
  T('#aAvg',pct(s.averageViewPercentage));T('#aDuration','Average watch duration '+seconds(s.averageViewDuration));
  T('#aNet',s.subscribersGained==null||s.subscribersLost==null?'—':fmt(s.subscribersGained-s.subscribersLost));
  T('#aChanges',fmt(s.subscribersGained)+' gained · '+fmt(s.subscribersLost)+' lost');
  const last=report.sections.trend?.at(-1)?.day;
  T('#analyticsDate','Requested '+dateText(report.first)+' to '+dateText(report.last)+' · YouTube reporting days'+(last?' · available through '+last:'')+' · synced '+timeText(report.updated)+' Dhaka');
  T('#topLabel',report.sections.top?'Selected period':'Lifetime');
  const top=rows.filter(x=>report.sections.top?x.period?.views!=null:x.views!=null).map(x=>({...x,count:report.sections.top?x.period.views:x.views}));
  bars('#topContent',top,'title','count',v=>fmt(v),x=>x,6);
  chart('#trendChart',report.sections.trend,'day',q('#trendMetric').value);
  const imp=rows.filter(v=>v.reach?.impressions!=null);
  let coverage=r.state==='ready',total=imp.reduce((a,b)=>a+b.reach.impressions,0);
  const valid=imp.filter(v=>v.reach.ctr!=null&&v.reach.impressions>0),den=valid.reduce((a,b)=>a+b.reach.impressions,0);
  T('#aImpressions',coverage?fmt(total):'—');T('#aCTR',coverage&&den>0&&total===den?pct(valid.reduce((a,b)=>a+b.reach.ctr*b.reach.impressions,0)/den):'—');
  T('#aCoverage',coverage?r.days+' / '+report.days:'—');
  T('#reachStatus',({not_connected:'Connect Analytics to read reach reports.',not_enabled:'Enable reach reports once to request daily impression data.',waiting:'Reporting job exists. Google is preparing reports.',ready:'Available report days: '+r.first+' to '+r.last+'. Totals below cover current listed videos.',unavailable:'Reach reports could not be loaded. Use the setup links and refresh.'})[r.state]||'Not available');
  bars('#countryBars',report.sections.countries,'country','views',v=>fmt(v),country,8);
  bars('#trafficBars',report.sections.traffic,'insightTrafficSourceType','views',v=>fmt(v),traffic,8);
  bars('#ageBars',report.sections.ages,'ageGroup','viewerPercentage',pct,age,9);
  bars('#genderBars',report.sections.gender,'gender','viewerPercentage',pct,x=>x,5);
  compare(report);
 }
 function compare(report){
  const wrap=q('#seriesCompare');wrap.replaceChildren();const notes=q('#analysisNotes');notes.replaceChildren();
  const groups=['mother','country'].map(kind=>{
   const rows=report.videos.filter(v=>v.series===kind&&v.period?.views!=null);
   const views=rows.map(v=>v.period.views).sort((a,b)=>a-b);
   const median=views.length?(views[Math.floor((views.length-1)/2)]+views[Math.floor(views.length/2)])/2:null;
   const retention=rows.filter(v=>v.period.averageViewPercentage!=null).map(v=>v.period.averageViewPercentage);
   const mean=retention.length?retention.reduce((a,b)=>a+b,0)/retention.length:null;
   const card=el('div','','compare-item');card.append(el('b',story(kind)),el('strong',fmt(median)),el('span','Median period views / reported video','small'),el('p',rows.length+' reported videos · mean viewed '+pct(mean),'small'));wrap.append(card);
   return {kind,median,count:rows.length};
  });
  if(groups.every(g=>g.count>=3)){
   const [a,b]=groups;const lead=a.median>b.median?a:b;
   notes.append(el('p',a.median===b.median?'Both story types have the same median views in the available data.':story(lead.kind)+' has the higher median period views in the available data. Test more episodes before changing your mix.'));
  }else notes.append(el('p','At least three reported videos in each type are needed for a useful comparison.'));
  const list=report.videos.filter(v=>v.period?.views>0&&v.period.averageViewPercentage!=null);
  if(list.length){
   const high=list.slice().sort((a,b)=>b.period.averageViewPercentage-a.period.averageViewPercentage)[0];
   notes.append(el('p','Highest reported average viewed: '+high.title+' ('+pct(high.period.averageViewPercentage)+', '+fmt(high.period.views)+' views). Check its retention graph and opening scene.'));
  }
  notes.append(el('p','Only matched videos with available period data are compared. Different publish dates and small samples can affect results. These are observations, not predictions.','small muted'));
 }
 function filtered(){
  if(!data)return [];
  const s=q('#videoSearch').value.trim().toLowerCase(),v=q('#visibilityFilter').value,k=q('#seriesFilter').value,key=q('#videoSort').value;
  const rows=data.videos.filter(x=>(!s||x.title.toLowerCase().includes(s))&&(!v||v===x.state)&&(!k||k===x.series));
  return rows.sort((a,b)=>{
   let x=paths(a,key),y=paths(b,key);if(x==null&&y==null)return a.title.localeCompare(b.title);if(x==null)return 1;if(y==null)return -1;
   return key==='published'?String(y).localeCompare(String(x)):Number(y)-Number(x);
  });
 }
 function table(){
  const result=filtered(),out=q('#videoRows'),pages=Math.max(1,Math.ceil(result.length/20));pg=Math.max(0,Math.min(pg,pages-1));out.replaceChildren();
  for(const v of result.slice(pg*20,pg*20+20)){
   let tr=el('tr'),title=el('td'),btn=el('button',v.title,'video-title');btn.title='Inspect '+v.title;btn.onclick=()=>openDetail(v);
   title.append(btn,el('span',story(v.series)+' · '+(v.published?new Date(v.published).toLocaleDateString('en-GB',{timeZone:'Asia/Dhaka'}):'—'),'small video-meta'));
   let state=el('td');state.append(el('span',fState(v.state),'badge '+(v.state==='public'?'good':'')));
   tr.append(title,state);
   const p=v.period||{},reach=v.reach||{};
   for(let val of [fmt(v.views),fmt(p.views),fmt(p.engagedViews),fmt(v.likes),fmt(v.comments),pct(p.averageViewPercentage),p.estimatedMinutesWatched==null?'—':fmt(p.estimatedMinutesWatched/60,2),fmt(reach.impressions),pct(reach.ctr),fmt(p.subscribersGained)])tr.append(el('td',val));
   out.append(tr);
  }
  if(!result.length){let tr=el('tr'),td=el('td','No matching videos.','chart-empty');td.colSpan=12;tr.append(td);out.append(tr)}
  T('#tableCount',result.length?(pg*20+1)+'–'+Math.min(result.length,(pg+1)*20)+' of '+fmt(result.length)+' videos':'0 videos');
  q('#prevPage').disabled=pg===0;q('#nextPage').disabled=pg>=pages-1;q('#exportCsv').disabled=!result.length;
 }
 function exportRows(){
  const clean=v=>{let s=v==null?'':String(v);if(/^[\s]*[=+\-@\t\r]/.test(s)&&typeof v!=='number')s="'"+s;return '"'+s.replaceAll('"','""')+'"'};
  const keys=['id','title','state','series','published','views','likes','comments','period.views','period.engagedViews','period.averageViewDuration','period.averageViewPercentage','period.estimatedMinutesWatched','period.shares','period.subscribersGained','period.subscribersLost','reach.impressions','reach.ctr'];
  const rows=[keys,...filtered().map(v=>keys.map(k=>paths(v,k)))];
  const url=URL.createObjectURL(new Blob(['\ufeff'+rows.map(r=>r.map(clean).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
  const a=el('a');a.href=url;a.download='Your-Emotion-analytics-'+iso()+'days.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
 }
 function controls(){
  const busy=!!info?.task||commandBusy,live=studio?.running||studio?.external,acct=studio?.task;
  q('#refreshAnalytics').disabled=busy||!!acct;
  q('#connectAnalytics').disabled=busy||!!live||!!acct;
  q('#disconnectAnalytics').disabled=busy||!!live||!!acct;
  q('#disconnectAnalytics').hidden=!info?.connected;
  T('#connectAnalytics',info?.connected?'Reconnect Analytics':'Connect Analytics');
  // textContent removes icon; keep clear label and no fake connection badges.
  T('#analyticsGrant',info?.connected?'Permission saved':'Not connected');
  q('#analyticsGrant').className='badge '+(info?.connected?'good':'');
  q('#enableReach').disabled=busy||!info?.connected||!data?.advanced||['ready','waiting'].includes(data?.reach?.state);
  T('#enableReach',['ready','waiting'].includes(data?.reach?.state)?'Reporting enabled':'Enable reach reports');
 }
 function renderAnalytics(s){
  info=s;controls();
  T('#analyticsMessage',s.task?s.message||'Working…':s.message||(s.connected?'Analytics permission is saved. Refresh to fetch reports.':'Basic lifetime statistics use your existing YouTube connection.'));
  let error=[s.error,...(s.report?.errors||[])].filter(Boolean);
  if((studio?.running||studio?.external)&&!s.connected)error.push('Stop production briefly to authorize Analytics.');
  T('#analyticsError',error.join(' · '));q('#analyticsError').hidden=!error.length;
  const id=s.report?String(s.report.updated)+'-'+s.report.days:'';
  if(id!==lastKey){lastKey=id;pg=0;data=s.report||null;
   q('#analyticsContent').hidden=!data;q('#analyticsEmpty').hidden=!!data;
   if(data){summary(data);table()}
  }
 }
 async function status(){
  if(loading||q('#analytics').hidden)return;
  loading=true;const days=iso();
  try{const s=await api('insights-status',{days});if(days===iso()){renderAnalytics(s);if(!s.report&&!s.task&&!s.error&&!initial.has(days)){initial.add(days);await invoke('refresh',{force:false})}}}
  catch(e){T('#analyticsError',e.message);q('#analyticsError').hidden=false}
  finally{loading=false}
 }
 async function invoke(kind,extra={}){
  if(commandBusy)return;commandBusy=true;controls();
  try{await api('insights-'+kind,{days:iso(),...extra});if(kind==='disconnect'){data=null;lastKey='';q('#analyticsContent').hidden=true;q('#analyticsEmpty').hidden=false} }
  catch(e){msg(e.message);T('#analyticsError',e.message);q('#analyticsError').hidden=false}
  finally{commandBusy=false;controls();if(!loading)status()}
 }
 async function openDetail(v){
  detail=v;detailKey='';T('#detailTitle',v.title);T('#detailDate',data.first+' to '+data.last+' · '+story(v.series));
  const url=q('#detailStudio');url.href='https://studio.youtube.com/video/'+v.id+'/analytics';
  q('#videoDetail').showModal();detailRender(null);
  if(!data.advanced){T('#detailState','Connect Analytics to obtain this video’s full reports.');return}
  try{await api('insights-video',{days:iso(),video:v.id})}catch(e){T('#detailState',e.message)}
  detailStatus();
 }
 async function detailStatus(){
  if(detailPolling||!detail||!q('#videoDetail').open||!data?.advanced)return;
  detailPolling=true;const v=detail,days=iso();
  try{const s=await api('insights-status',{days,video:v.id});
   if(detail!==v||!q('#videoDetail').open)return;
   T('#detailState',s.error|| (s.task?'Loading private video reports…':s.report?s.report.errors?.join(' · ')||'Video report synced.':'No video report loaded. Close and reopen to retry.'));
   const key=s.report?String(s.report.updated):'';
   if(key&&key!==detailKey){detailKey=key;detailRender(s.report)}
  }catch(e){T('#detailState',e.message)}finally{detailPolling=false}
 }
 function detailRender(r){
  const p=r?.sections.summary?.[0]||detail.period||{},reach=detail.reach||{},wrap=q('#detailMetrics');wrap.replaceChildren();
  for(const [name,val] of [['Lifetime views',fmt(detail.views)],['Period views',fmt(p.views)],['Engaged views',fmt(p.engagedViews)],['Avg. viewed',pct(p.averageViewPercentage)],['Avg. watch',seconds(p.averageViewDuration)],['Watch hours',p.estimatedMinutesWatched==null?'—':fmt(p.estimatedMinutesWatched/60,2)],['Shares',fmt(p.shares)],['Subs gained',fmt(p.subscribersGained)],['Impressions',fmt(reach.impressions)],['CTR',pct(reach.ctr)]]){
   let e=el('div','','detail-metric');e.append(el('span',name,'small'),el('b',val));wrap.append(e);
  }
  chart('#retentionChart',r?.sections.retention,'elapsedVideoTimeRatio','audienceWatchRatio',{percentage:true});
  chart('#detailTrend',r?.sections.trend,'day','views');
  bars('#detailTraffic',r?.sections.traffic,'insightTrafficSourceType','views',v=>fmt(v),traffic,5);
  bars('#detailCountries',r?.sections.countries,'country','views',v=>fmt(v),country,5);
 }
 q('#refreshAnalytics').onclick=()=>invoke('refresh',{force:true});
 q('#connectAnalytics').onclick=()=>invoke('connect');
 q('#disconnectAnalytics').onclick=()=>{if(confirm('Remove the locally saved Analytics permission and cached reports? Upload access is unchanged.'))invoke('disconnect')};
 q('#enableReach').onclick=()=>invoke('reach');
 q('#range').onchange=()=>{data=null;lastKey='';pg=0;q('#analyticsContent').hidden=true;q('#analyticsEmpty').hidden=false;status()};
 q('#trendMetric').onchange=()=>{if(data)chart('#trendChart',data.sections.trend,'day',q('#trendMetric').value)};
 for(const s of ['#videoSearch','#visibilityFilter','#seriesFilter','#videoSort'])q(s).oninput=()=>{pg=0;table()};
 q('#prevPage').onclick=()=>{pg--;table()};q('#nextPage').onclick=()=>{pg++;table()};q('#exportCsv').onclick=exportRows;
 q('#closeDetail').onclick=()=>q('#videoDetail').close();
 q('#videoDetail').addEventListener('close',()=>{detail=null;detailKey=''});
 window.addEventListener('ye-analytics',status);
 document.addEventListener('ye-studio-status',e=>{studio=e.detail;controls()});
 window.addEventListener('resize',()=>{if(!q('#analytics').hidden&&data)chart('#trendChart',data.sections.trend,'day',q('#trendMetric').value)});
 status();setInterval(()=>{status();detailStatus()},2600);
 // Fetch period reports only when the Analytics tab is visible; page polling itself is local.
 setInterval(()=>{if(!q('#analytics').hidden&&!info?.task&&!commandBusy&&data&&Date.now()/1000-data.updated>600)invoke('refresh')},60000);
})();
