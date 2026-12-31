'use strict';
importScripts('landscape_tiles.js?v=0.5.0.3');
const {decode,origin,height}=LandTiles;
const size=1024,cacheName='odgo-map-341',tiles=new Map(),failed=new Map();
let catalog,latest,busy=false;
async function download(url){
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),12000);
 try{
  const r=await fetch(url,{signal:ctrl.signal,credentials:'omit',referrerPolicy:'no-referrer'});
  if(!r.ok)throw Error('HTTP '+r.status);
  const data=await r.arrayBuffer();
  if(!data.byteLength||data.byteLength>16000000)throw Error('Tile size');
  return data;
 }finally{clearTimeout(timer);}
}
async function template(){
 const json=JSON.parse(new TextDecoder().decode(await download('https://tiles.openfreemap.org/planet')));
 const t=json.tiles[0];
 if(!/^https:\/\/tiles\.openfreemap\.org\//.test(t)||!t.includes('{x}')||!t.includes('{y}'))throw Error('TileJSON');
 return t;
}
async function remote(key){
 const [z,x,y]=key.split('/');
 if(z==='13')return download('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/'+key+'.png');
 catalog??=template().catch(e=>{catalog=null;throw e;});
 return download((await catalog).replace('{z}',z).replace('{x}',x).replace('{y}',y));
}
function raster(n){
 return new OffscreenCanvas(n,n).getContext('2d',{willReadFrequently:true});
}
async function parse(key,data){
 if(key.startsWith('13/')){
  const bitmap=await createImageBitmap(new Blob([data],{type:'image/png'}),{colorSpaceConversion:'none'});
  if(bitmap.width!==256||bitmap.height!==256)throw Error('DEM size');
  const c=raster(256);c.drawImage(bitmap,0,0);bitmap.close();
  return {dem:c.getImageData(0,0,256,256).data};
 }
 let b=new Uint8Array(data);
 if(b[0]===31&&b[1]===139)b=new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
 const shapes=[],land=[],c=raster(size);
 decode(b,(kind,value,rings)=>{
  if(kind==='road'||kind==='stream'||kind==='building'){
   for(const ring of rings){
    if(ring.length<2)continue;
    if(kind==='building'){
     let area=0;
     for(let i=0,j=ring.length-1;i<ring.length;j=i++)area+=ring[j][0]*ring[i][1]-ring[i][0]*ring[j][1];
     if(area<=0)continue;
    }
    shapes.push({kind,value,ring});
   }
  }else land.push({value,rings});
 });
 for(const {value,rings} of land.sort((a,b)=>a.value-b.value)){
  c.fillStyle='rgb('+value*30+',0,0)';c.beginPath();
  for(const ring of rings){
   ring.forEach(([x,y],i)=>i?c.lineTo(x*size,y*size):c.moveTo(x*size,y*size));c.closePath();
  }
  c.fill('evenodd');
 }
 const rgba=c.getImageData(0,0,size,size).data,mask=new Uint8Array(size*size);
 // Ignore faint antialiased edges. Unpremultiplying their RGB can yield a
 // value outside the eight land classes on some Canvas implementations.
 for(let i=0;i<mask.length;i++)if(rgba[4*i+3]>=128)mask[i]=Math.min(7,Math.round(rgba[4*i]/30));
 return {mask,shapes};
}
async function load(key,mode,localPacks){
 if(tiles.has(key))return;
 if(failed.get(key)>Date.now())return;
 // The local server resolves fixed XYZ keys even when browser storage is empty.
 if(localPacks){
  try{
   const res=await fetch('/api/packs/tile/'+key,{cache:'no-store'});
   if(res.status===200){
    const value=await parse(key,await res.arrayBuffer());
    value.local=true;tiles.set(key,value);return;
   }
  }catch{} // Cached or online tiles remain usable if local storage is unavailable.
 }
 const url=new URL('/landscape-cache/'+key,location.href).href;
 let cache,entry;
 try{cache=await caches.open(cacheName);entry=await cache.match(url);}catch{}
 const stale=entry&&Date.now()-Number(entry.headers.get('saved'))>30*86400000;
 if(mode==='offline'&&!entry)return;
 let value;
 if(!entry||stale&&mode!=='offline'){
  try{
   const raw=await remote(key);
   value=await parse(key,raw);
   if(cache)try{
    await cache.put(url,new Response(raw,{headers:{saved:String(Date.now())}}));
    const keys=await cache.keys();
    if(keys.length>480)await Promise.all(keys.slice(0,32).map(k=>cache.delete(k)));
   }catch{}
  }catch(e){if(!entry)throw e;}
 }
 if(!value&&entry){
  try{value=await parse(key,await entry.arrayBuffer());}
  catch(e){await cache.delete(url);throw e;}
 }
 tiles.set(key,value);
}
function collect(job){
 const geo=origin(job),keys=new Set();
 for(const z of [13,14]){
  for(const p of job.rows){
   if(p.tunnel)continue;
   const [x,y]=geo.tile(p.x,p.y,z),[x2,y2]=geo.tile(p.x+450,p.y+450,z);
   for(let a=Math.floor(x-(x2-x));a<=Math.floor(x2);a++)
    for(let b=Math.floor(y2);b<=Math.floor(y+(y-y2));b++)keys.add([z,a,b].join('/'));
  }
 }
 return {keys,geo};
}
// Project vector features to the nearest visible portion of this service.
// The train profile, including the position on its selected track, comes from the game.
function build(job,keys,geo){
 let maps=0,dem=0,packed=0;
 const shapes=[],rows=job.rows,seen=new Set();
 const samples=rows.map(p=>{
  const z=[],cover=new Uint8Array(202);
  if(!p.tunnel){
   const ch=Math.cos(p.h),sh=Math.sin(p.h);
   for(const d of [-400,-180,-80,-30,30,80,180,400]){
    const [x,y]=geo.tile(p.x+ch*d,p.y-sh*d,13),a=Math.floor(x),b=Math.floor(y);
    const t=tiles.get('13/'+a+'/'+b);
    z.push(t?height(t.dem,x-a,y-b):null);
   }
   for(let i=0;i<=200;i++){
    const d=(i-100)*4,[x,y]=geo.tile(p.x+ch*d,p.y-sh*d,14),a=Math.floor(x),b=Math.floor(y);
    const t=tiles.get('14/'+a+'/'+b);
    if(t)cover[i]=t.mask[Math.floor((y-b)*size)*size+Math.floor((x-a)*size)];
   }
  }
  return {s:p.s,z,cover};
 });
 function nearest(x,y,limit){
  let best=limit*limit,p;
  for(const q of rows){
   const dx=x-q.x,dy=y-q.y,l=dx*dx+dy*dy;
   if(l<best){p=q;best=l;}
  }
  if(!p||p.tunnel)return;
  const dx=x-p.x,dy=y-p.y,ch=Math.cos(p.h),sh=Math.sin(p.h);
  const along=dx*sh+dy*ch,d=dx*ch-dy*sh;
  if(Math.abs(along)>20||d>=p.left-1&&d<=p.right+1)return;
  return {s:p.s+along,d,x,y};
 }
 for(const key of keys){
  const tile=tiles.get(key);if(!tile)continue;
  if(tile.local)packed++;
  if(tile.dem){dem++;continue;}
  maps++;
  const [,tx,ty]=key.split('/').map(Number);
  for(const {kind,value,ring} of tile.shapes){
   const local=([x,y])=>geo.local(tx+x,ty+y,14);
   if(kind==='building'){
    // A rectangle aligned with the longest facade bounds the actual footprint.
    let x=0,y=0,l=0,u,v;
    for(let i=0,j=ring.length-1;i<ring.length;j=i++){
     const dx=ring[i][0]-ring[j][0],dy=ring[i][1]-ring[j][1],len=dx*dx+dy*dy;
     if(len>l){l=len;u=j;v=i;}
     x+=ring[i][0];y+=ring[i][1];
    }
    x/=ring.length;y/=ring.length;
    if(!l||x<0||y<0||x>=1||y>=1)continue;
    const p=nearest(...local([x,y]),value>24?340:205);if(!p)continue;
    const [ax,ay]=local(ring[u]),[bx,by]=local(ring[v]),h=Math.atan2(by-ay,bx-ax);
    const c=Math.cos(h),s=Math.sin(h);
    let min=Infinity,max=-Infinity,lo=Infinity,hi=-Infinity;
    for(const point of ring){
     const [a,b]=local(point),dx=a-p.x,dy=b-p.y,m=c*dx+s*dy,n=c*dy-s*dx;
     min=Math.min(min,m);max=Math.max(max,m);lo=Math.min(lo,n);hi=Math.max(hi,n);
    }
    if(max-min<2||hi-lo<2||max-min>180||hi-lo>180)continue;
    const box=[[min,lo],[max,lo],[max,hi],[min,hi]].map(([m,n])=>nearest(p.x+c*m-s*n,p.y+s*m+c*n,410));
    if(box.every(q=>q&&q.d*p.d>0&&Math.abs(q.s-p.s)<170))shapes.push({kind,p,box,value});
   }else for(let i=1;i<ring.length;i++){
    const [x,y]=local(ring[i-1]),[X,Y]=local(ring[i]);
    const len=Math.hypot(X-x,Y-y);if(len<.3||len>5000)continue;
    const n=Math.ceil(len/15);
    let a=nearest(x,y,340);
    for(let j=1;j<=n;j++){
     const b=nearest(x+(X-x)*j/n,y+(Y-y)*j/n,340);
     if(a&&b&&a.d*b.d>0&&Math.abs(a.s-b.s)<42){
      const id=[kind,Math.round(a.x),Math.round(a.y),Math.round(b.x),Math.round(b.y)].join(',');
      if(!seen.has(id)){shapes.push({kind,p:a,b,value});seen.add(id);}
     }
     a=b;
    }
   }
  }
 }
 shapes.sort((a,b)=>Math.abs(a.p.d)-Math.abs(b.p.d));
 return {samples,shapes:shapes.slice(0,5000),maps,dem,packed,total:keys.size};
}
async function sync(job){
 const {keys,geo}=collect(job);
 for(const key of tiles.keys())if(!keys.has(key))tiles.delete(key);
 const queue=[...keys];
 // Keep already available maps visible if a different provider times out.
 const preview=setTimeout(()=>{
  if(!latest&&tiles.size&&tiles.size<keys.size){
   postMessage({...build(job,keys,geo),id:job.id,partial:true});
  }
 },1750);
 async function next(){
  while(queue.length&&!latest){
   const key=queue.shift();
   try{await load(key,job.mode,job.localPacks);}catch{failed.set(key,Date.now()+60000);}
  }
 }
 await Promise.all([next(),next(),next()]);
 clearTimeout(preview);
 if(!latest)postMessage({...build(job,keys,geo),id:job.id});
}
self.onmessage=async e=>{
 latest=e.data;if(busy)return;
 busy=true;
 try{
  while(latest){
   const job=latest;latest=null;
   try{await sync(job);}catch{postMessage({id:job.id,error:true});}
  }
 }finally{busy=false;}
};
