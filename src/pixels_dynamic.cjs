'use strict';
// One independent WebAssembly instance per worker. No imports, no network.
const fs = require('node:fs');
const path = require('node:path');
const {Worker,isMainThread,parentPort,workerData} = require('node:worker_threads');

if (!isMainThread) {
  const {module:mod,width:w} = workerData;
  const {memory,_initialize,draw,scene_buffer,scene_set} = new WebAssembly.Instance(mod).exports;
  _initialize();
  parentPort.on('message', ([index, time, variant, jaw=0, round=0, teeth=0, scene]) => {
    if (!Array.isArray(scene) || scene.length<39 || scene.length>237 || !scene.every(Number.isFinite))
      throw Error('Invalid bounded 3D scene data');
    const input=new Float32Array(memory.buffer,scene_buffer(),scene.length);
    input.set(scene);
    if (!scene_set(scene.length)) throw Error('3D scene data rejected');
    const ptr = draw(w,index,time,variant,jaw,round,teeth);
    if (!ptr) throw Error("Frame rejected by the 3D engine");
    const bytes = memory.buffer.slice(ptr,ptr+w*(w*16/9)*3);
    parentPort.postMessage([index,bytes],[bytes]);
  });
} else {
  const width=Number(process.argv[2]), threads=Number(process.argv[3]);
  const frames=JSON.parse(fs.readFileSync(process.argv[4],'utf8'));
  if (![270,360,540,720,1080].includes(width)||!Number.isInteger(threads)||threads<1||threads>8||
        frames.length<1||frames.length>24*300) throw Error('Invalid render parameters');
  const module3d=new WebAssembly.Module(fs.readFileSync(path.join(__dirname,'film_dynamic.wasm')));
  if (WebAssembly.Module.imports(module3d).length) throw Error('Expected standalone renderer');
  const ready = new Map(), workers = [];
  let next=0, emit=0, busy=false, ended=false;
  function fail(err) {
    if (!ended) { ended=true; console.error(err.message); process.exit(1); }
  }
  process.stdout.on('error',fail);
  function assign(worker) {
    if(next<frames.length){
      const index=next++;
      worker.postMessage([index,...frames[index]]);
    }
  }
  function flush(){
    if(busy||ended)return;
    const pair=ready.get(emit);
    if(!pair)return;
    ready.delete(emit++);
    busy=true;
    const [worker,buf]=pair;
    assign(worker);
    process.stdout.write(buf,err=>{
      if(err) return fail(err);
      busy=false;
      if (emit % 12 === 0 || emit===frames.length || emit===1) console.error("FRAME "+emit);
      if(emit===frames.length){
        ended=true;
        for(const w of workers)w.terminate();
      } else flush();
    });
  }
  for(let i=0;i<Math.min(threads,frames.length);++i){
    const w=new Worker(__filename,{workerData:{module:module3d,width}});
    workers.push(w);
    w.on('error',fail);
    w.on('exit',code=>{if(!ended)fail(Error('Renderer worker stopped, exit '+code));});
    w.on('message',([idx,pixels])=>{ready.set(idx,[w,Buffer.from(pixels)]);flush();});
    assign(w);
  }
}
