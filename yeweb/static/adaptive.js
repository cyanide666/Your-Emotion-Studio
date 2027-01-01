'use strict';
(()=>{
let dirty=false,initialized=false,busy=false;
const e=id=>document.querySelector('#'+id);
const set=(id,value)=>e(id).textContent=value;
const fields={smart_render:'v4Smart',director:'v4Director',preview:'v4Preview',thumbnail:'v4Thumb',retention:'v4Retention',friendly:'v4Friendly',worker_cap:'v4Cap',reserve_ram:'v4Reserve'};
function show(s){
 if(!dirty&&!initialized){for(const [k,id] of Object.entries(fields)){if(typeof s.settings[k]==='boolean')e(id).checked=s.settings[k];else e(id).value=String(s.settings[k])}initialized=true}
 set('v4Workers',String(s.workers));set('v4CPU',String(s.cpu));set('v4RAM',s.available_ram==null?'Unavailable':(s.available_ram/1073741824).toFixed(1)+' GiB');set('v4Disk',s.disk_gib+' GiB · '+s.minimum_disk_gib+' GiB minimum');
 const r=s.render||{};set('v4Speed',r.fps==null?'—':r.fps+' frames/s');set('v4Render',r.title?r.title+' · '+r.new_frames+' new / '+r.resumed_frames+' reused frames · '+r.seconds+' seconds':'Waiting for first V4 render.');
 const p=s.preview||{};set('v4PreviewState',p.passed?'Passed · '+p.shots+' shots':'—');set('v4PreviewDetail',p.title?p.title+' · '+p.seconds+' seconds':'');
 const t=s.thumbnail||{};set('v4ThumbTime',t.second==null?'—':t.second+' sec');set('v4ThumbPath',t.file||'');
 const c=s.cleanup||{};set('v4Clean',c.at?c.files+' files · '+(c.bytes/1048576).toFixed(1)+' MiB recovered':'Not checked');
 e('v4CleanButton').disabled=s.busy;
 const box=e('v4RetentionRows');box.replaceChildren();
 let groups=s.retention?.groups||{};
 if(!Object.keys(groups).length)box.append(node('p','No measured retention curve cached yet.','small'));
 else for(const [key,g] of Object.entries(groups)){
   const label=key==='country'?'Informational':'Mother stories';
   const line=node('div','','line');line.append(node('span',label+' · '+g.n+' videos'),node('b',g.n>=3?'Can guide new drafts':'More samples needed'));box.append(line);
   const detail=node('p','Early '+Math.round(g.early*100)+'% · middle '+Math.round(g.middle*100)+'% · late '+Math.round(g.late*100)+'%','small');box.append(detail);
 }
}
async function refresh(){if(busy||location.hash!=='#optimizer')return;busy=true;try{show(await api('v4-status'))}catch(err){msg(err.message)}finally{busy=false}}
for(const id of Object.values(fields))e(id).oninput=()=>dirty=true;
e('v4Form').onsubmit=async event=>{event.preventDefault();const settings={};for(const [k,id] of Object.entries(fields))settings[k]=['worker_cap','reserve_ram'].includes(k)?Number(e(id).value):e(id).checked;try{await api('v4-settings',{settings});dirty=false;initialized=false;msg('PC Optimizer settings saved.');await refresh()}catch(err){msg(err.message)}};
e('v4CleanButton').onclick=async()=>{if(!confirm('Remove only eligible stale cache files from confirmed uploads?'))return;try{await api('v4-clean');msg('Verified cache cleanup completed.');await refresh()}catch(err){msg(err.message)}};
window.addEventListener('ye-optimizer',refresh);setInterval(refresh,3000);refresh();
})();
