'use strict';
(()=>{
let current=null,dirty=false,earnDirty=false,initialized=false,busy=false,earnInit=false;
const fields={continuity:'v3Continuity',cinema:'v3Cinema',hooks:'v3Hooks',foley:'v3Foley',ai_music:'v3AiMusic',trends:'v3Trends',strict_rights:'v3Strict',performance:'v3Performance',region:'v3Region'};
const el=x=>document.querySelector('#'+x);
const set=(id,value)=>el(id).textContent=value;
const stamp3=x=>x?new Date(x*1000).toLocaleString('en-GB',{timeZone:'Asia/Dhaka'}):'Not checked';
function line(a,b){let d=node('div','','line');d.append(node('span',a),node('b',b));return d}
function progressbar(title,val,target){
 const d=node('div','','v3-earn');d.append(line(title,val==null?'— / '+target.toLocaleString():val.toLocaleString()+' / '+target.toLocaleString()));
 const p=node('progress');p.max=target;p.value=Math.min(target,val??0);d.append(p);return d;
}
function display(s){
 current=s;const cfg=s.settings;
 if(!dirty&&!initialized){for(const [k,id] of Object.entries(fields)){const input=el(id);if(typeof cfg[k]==='boolean')input.checked=cfg[k];else input.value=cfg[k]}initialized=true}
 set('v3Director',s.director.title?'Last accepted: '+s.director.title+' · '+s.director.shots+' shots · '+s.director.roles.length+' actors':'No new V3 draft yet.');
 set('v3FoleyStatus',s.foley.effects?s.foley.effects+' recent sound cues · '+s.foley.kinds.join(', '):'Effects will be selected from the new scene geometry.');
 set('v3Workers',s.workers);set('v3System','24 fps · native 1080p · '+s.cpu+' CPU threads'+(s.ram==null?'':' · '+(s.ram/1073741824).toFixed(1)+' GiB RAM free')+' · CPU only');
 set('v3BootState',cfg.startup?'On':'Off');set('v3Boot',cfg.startup?'Disable startup':'Enable startup');
 const tr=el('v3TrendRows');tr.replaceChildren(node('p',s.trends.status==='ok'?s.trends.region+' · '+stamp3(s.trends.updated):'No current chart data; production continues.','small'));
 (s.trends.categories||[]).forEach(r=>tr.append(line(r.name,r.count+' chart videos')));
 const earn=s.earn;el('v3EarnBars').replaceChildren(progressbar('Subscribers',earn.subscribers,1000),progressbar('Qualified watch hours',earn.hours,4000),progressbar('Qualified Shorts views',earn.short_views,10000000));
 set('v3EarnNote',(earn.at?'Manual Earn snapshot · '+stamp3(earn.at):'Enter eligible totals from Studio Earn.')+(s.actual_subscribers==null?'':' · Analytics subscriber count: '+s.actual_subscribers.toLocaleString()));
 if(!earnDirty&&!earnInit){el('v3Subs').value=earn.subscribers??'';el('v3Hours').value=earn.hours??'';el('v3Views').value=earn.short_views??'';earnInit=true}
 const long=s.long||{};let completed=(long.completed||[]).length;
 el('v3LongState').replaceChildren(line('Export',long.state||'Not started'),line('Completed chapters',completed+' / '+(long.count||'—')),line('Current stage',long.stage||'—'));
 set('v3LongFile',long.output?'Saved: '+long.output+(long.frames?' · '+Math.round(long.frames/24)+' sec':''):long.error||'');
 el('v3LongNew').disabled=s.busy||!!long.state&&long.state!=='complete';el('v3LongResume').disabled=s.busy||!long.state||long.state==='complete';el('v3LongStop').disabled=s.worker!=='landscape';
 el('v3TrendRefresh').disabled=s.busy;el('v3RightsRefresh').disabled=s.rights_busy;el('v3CreateProfile').disabled=s.busy;el('v3ProfileForm').hidden=true;
 set('v3RightsAudit',s.rights.status?'Last audit: '+s.rights.status+' · '+(s.rights.unreviewed||[]).length+' undocumented assets': 'No asset audit recorded yet.');
 const pr=el('v3Profiles');pr.replaceChildren(line('Current workspace',s.profile.handle));
 for(const p of s.profiles){let d=node('div','','line');let title=node('span',p.title+' · '+p.handle);let b=node('button','Open','soft');b.onclick=()=>perform('v3-profile-open',{id:p.id});d.append(title,b);pr.append(d)}
 // Keep existing license input drafts intact during polling. Rebuild only if the asset list changes.
 const rows=el('v3RightsRows'),sig=JSON.stringify(s.rights_assets);
 if(rows.dataset.sig!==sig){
 rows.dataset.sig=sig;rows.replaceChildren();
 for(const a of s.rights_assets){const r=node('tr'),name=node('td',a.name),finger=node('td',a.sha256.slice(0,12)+'…'),field=node('td'),act=node('td'),input=node('input');input.value=a.review||'';input.placeholder='License or proof location';input.maxLength=300;
 const button=node('button',a.reviewed?'Update note':'Document','soft');button.onclick=()=>{if(!confirm('Confirm you have rights to use this exact asset?'))return;perform('v3-rights-attest',{name:a.name,sha256:a.sha256,note:input.value})};
 field.append(input);act.append(button);r.append(name,finger,field,act);rows.append(r);
 }}
 for(const b of rows.querySelectorAll?rows.querySelectorAll('button'):[])b.disabled=s.rights_busy;
}
async function refresh3(){if(busy||location.hash!=='#production')return;busy=true;try{display(await api('v3-status'))}catch(e){msg(e.message)}finally{busy=false}}
async function perform(cmd,body={}){try{await api(cmd,body);msg('Request accepted. Check status or Activity.');await refresh3()}catch(e){msg(e.message)}}
for(const id of Object.values(fields))el(id).oninput=()=>dirty=true;
el('v3Settings').onsubmit=async e=>{e.preventDefault();const settings={};for(const [k,id] of Object.entries(fields))settings[k]=['performance','region'].includes(k)?el(id).value:el(id).checked;try{await api('v3-settings',{settings});dirty=false;initialized=false;msg('V3 settings saved.');refresh3()}catch(e){msg(e.message)}};
for(const id of ['v3Subs','v3Hours','v3Views'])el(id).oninput=()=>earnDirty=true;
el('v3EarnForm').onsubmit=async e=>{e.preventDefault();const n=id=>el(id).value.trim()===''?null:Number(el(id).value);try{await api('v3-earn',{values:{subscribers:n('v3Subs'),hours:n('v3Hours'),short_views:n('v3Views')}});earnDirty=false;earnInit=false;msg('Earn snapshot saved.');refresh3()}catch(e){msg(e.message)}};
el('v3Boot').onclick=()=>{if(current&&confirm(current.settings.startup?'Disable startup?':'Open Studio at Windows sign-in and resume Shorts only if previously running?'))perform('v3-startup',{enabled:!current.settings.startup})};
el('v3TrendRefresh').onclick=()=>perform('v3-trends');
el('v3RightsRefresh').onclick=()=>perform('v3-rights-refresh');
el('v3LongForm').onsubmit=e=>{e.preventDefault();if(confirm('Generate new stories as a local 16:9 video? This may take significantly longer than Shorts.'))perform('v3-long-new',{count:Number(el('v3LongCount').value),mode:el('v3LongMode').value})};
el('v3LongResume').onclick=()=>perform('v3-long-resume');
el('v3LongStop').onclick=()=>perform('stop');
el('v3ProfileForm').onsubmit=e=>{e.preventDefault();perform('v3-profile-create',{title:el('v3ChannelTitle').value.trim(),handle:el('v3Handle').value.trim(),share:el('v3Share').checked})};
window.addEventListener('ye-production',refresh3);setInterval(refresh3,3000);refresh3();
})();
