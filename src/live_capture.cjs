'use strict';
// Tap the already-rendered RGB buffer in the parent process only.
// No renderer/WASM changes, no extra frames, and the original bytes go to FFmpeg unchanged.
const fs=require('node:fs'),path=require('node:path'),{isMainThread}=require('node:worker_threads');
if(isMainThread&&process.env.YE_LIVE_SESSION&&Number(process.argv[2])===1080){
 const root=path.resolve(__dirname,'..'),session=process.env.YE_LIVE_SESSION,render=process.env.YE_LIVE_RENDER;
 const first=Number(process.env.YE_LIVE_FIRST),data=path.join(root,'autopilot-data');
 if(/^[a-f0-9]{32}$/.test(session)&&/^[a-f0-9]{20}$/.test(render||'')&&Number.isSafeInteger(first)&&first>=0){
  const dir=path.join(data,'live-monitor'),lease=path.join(dir,'lease.json'),out=path.join(dir,'frame.bin');
  let index=0,lastCheck=0;
  const original=process.stdout.write;
  const width=1080,height=1920,w=360,h=640,stride=w*3;
  function capture(buf){
   index++;const now=Date.now();if(now-lastCheck<5000)return;
   lastCheck=now;
   try{
    if(fs.realpathSync(dir).toLowerCase()!==dir.toLowerCase()||fs.lstatSync(dir).isSymbolicLink()||fs.lstatSync(lease).isSymbolicLink())return;
    const st=fs.statSync(lease);if(!st.isFile()||st.size>4096)return;
    const l=JSON.parse(fs.readFileSync(lease,'utf8'));
    if(l.session!==session||!l.enabled||now/1000>l.until||l.until>now/1000+20)return;
    try{if(now-fs.statSync(out).mtimeMs<5000)return}catch{}
    // Nearest-neighbor 3:1 RGB downsample directly from the produced frame.
    // BMP needs no encoder, compression subprocess, GPU work, or extra render.
    const bmp=Buffer.alloc(54+stride*h);
    bmp.write('BM');bmp.writeUInt32LE(bmp.length,2);bmp.writeUInt32LE(54,10);
    bmp.writeUInt32LE(40,14);bmp.writeInt32LE(w,18);bmp.writeInt32LE(-h,22);
    bmp.writeUInt16LE(1,26);bmp.writeUInt16LE(24,28);bmp.writeUInt32LE(stride*h,34);
    for(let y=0;y<h;y++){let src=(y*3+1)*width*3+3,dst=54+y*stride;for(let x=0;x<w;x++,src+=9,dst+=3){bmp[dst]=buf[src+2];bmp[dst+1]=buf[src+1];bmp[dst+2]=buf[src];}}
    const header=Buffer.from(JSON.stringify({session,render,frame:first+index,at:now/1000,width:w,height:h}),'utf8');
    const len=Buffer.alloc(4);len.writeUInt32LE(header.length,0);
    const temp=path.join(dir,'frame-'+process.pid+'.tmp');
    try{fs.writeFileSync(temp,Buffer.concat([len,header,bmp]),{flag:'wx'});fs.renameSync(temp,out)}
    finally{try{fs.unlinkSync(temp)}catch{}}
   }catch{} // Monitoring is always best effort and must not stop production.
  }
  process.stdout.write=function(chunk,...args){
    if(Buffer.isBuffer(chunk)&&chunk.length===width*height*3)capture(chunk);
    return original.call(this,chunk,...args);
  };
 }
}
