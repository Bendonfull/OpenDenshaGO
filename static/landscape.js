// Per-scene corridor. A tile worker never runs on the physics server or render loop.
(function(root){
'use strict';
const distances=[30,80,180,400],clamp=(x,l,h)=>Math.max(l,Math.min(h,x));
const colors=['#819965','#afa997','#a39d93','#b6b362','#91b465','#426c50','#bcab85','#508ca3'];
const shadeCache=new Map();
function shade(color,slope){
 const step=Math.round(clamp(slope,-.7,.7)*10);
 if(!step)return color;
 const key=color+step;
 if(!shadeCache.has(key))shadeCache.set(key,'#'+[1,3,5].map(i=>
  clamp(parseInt(color.slice(i,i+2),16)+step*3,0,255).toString(16).padStart(2,'0')).join(''));
 return shadeCache.get(key);
}
function pair(rows,s,local){
 if(!rows?.length)return;
 const key=p=>local?p[0]:p.s;
 if(s<key(rows[0])-.01||s>key(rows.at(-1))+.01)return;
 let i=0,j=rows.length-1;
 while(i+1<j){const m=(i+j)>>1;if(key(rows[m])<=s)i=m;else j=m;}
 const a=rows[i],b=rows[j],t=clamp((s-key(a))/(key(b)-key(a)||1),0,1);
 return {a,b,t};
}
function lookup(span,k,local){
 if(!span)return null;
 const {a,b,t}=span,x=local?a[k+1]:a.z[k],y=local?b[k+1]:b.z[k];
 if(Number.isFinite(x)&&Number.isFinite(y))return x*(1-t)+y*t;
 return t<.5&&Number.isFinite(x)?x:t>=.5&&Number.isFinite(y)?y:null;
}
function create(scene,route,direction){
 if(!route?.landscape?.enabled&&!route?.terrain_sides?.count)return;
 const reverse=direction==='backward',sides=route.terrain_sides;
 const local=Array.isArray(sides?.rows)&&sides.rows.every(r=>Array.isArray(r)&&r.length===9&&Number.isFinite(r[0]))?sides.rows:[];
 let buildingCache=new WeakMap();
 let samples=[],shapes=[],profiles=new Map(),revision=0;
 function profile(p){
  if(profiles.has(p.s))return profiles.get(p.s);
  const a=pair(local,reverse?scene.last-p.s:p.s,true),b=pair(samples,p.s,false);
  const z=[];
  for(let i=0;i<8;i++){
   const lateral=lookup(a,reverse?7-i:i,true),online=lookup(b,i,false);
   let v=sides?.source==='nearby_route_dem_20m'?online??lateral:lateral??online;
   if(v!=null&&(v< -500||v>9000))v=null;
   z.push(v);
  }
  const localShift=a&&scene.drivingPosition&&(!b||sides?.source!=='nearby_route_dem_20m')?scene.drivingPosition(p.s).offset:0;
  const land=b&&(b.t<.5?b.a:b.b).cover;
  function height(d){
   d+=localShift;
   let x=0,y=p.ground;
   for(let i=0;i<4;i++){
    const v=z[d<0?3-i:i+4];if(v==null)continue;
    if(Math.abs(d)<=distances[i])return y+(v-y)*(Math.abs(d)-x)/(distances[i]-x);
    x=distances[i];y=v;
   }
   return y;
  }
  const out={height,cover:d=>land?.[clamp(Math.round(d/4)+100,0,200)]||0};
  if(profiles.size>3500)profiles.clear();
  profiles.set(p.s,out);return out;
 }
 function install(data){
  samples=data?.samples||[];shapes=data?.shapes||[];
  buildingCache=new WeakMap();
  profiles.clear();revision++;
 }
 function surface(a,b,edgeA,edgeB,side,world,paint,quality,near){
  const A=profile(a),B=profile(b);
  // Limit the inside width on sharp bends so strips never fold back across the rails.
  const limit=p=>p.radius*side>0?Math.min(400,Math.abs(p.radius)*.82):400;
  const end=Math.max(1,Math.min(limit(a)-edgeA,limit(b)-edgeB));
  const point=(p,P,e,d)=>{
   const offset=side*(e+d);
   const z=P.height(offset),mix=Math.min(1,d/22);
   return world(p,offset,p.ground-p.z+mix*(z-p.ground));
  };
  let l=0,U=point(a,A,edgeA,0),V=point(b,B,edgeB,0);
  const coarse=quality==='performance'||a.s-near>500;
  const widths=coarse?[16,42,85,180,400]:[7,15,26,40,60,82,112,150,190,245,315,400];
  for(const w of widths){
   const r=Math.min(w,end),u=point(a,A,edgeA,r),v=point(b,B,edgeB,r);
   const d=side*(edgeA+(l+r)/2),kind=A.cover(d);
   let color=colors[kind]??colors[0];
   if(kind===0)color=['#809865','#869e6d','#8ca474','#91a67c'][l<40?0:l<100?1:l<200?2:3];
   if(kind===3&&Math.floor(a.s/48)%2)color='#9ba954';
   if(kind===5&&Math.floor(a.s/30)%2)color='#4b7856';
   if(kind!==7){
    const eastSlope=((u.z-U.z)+(v.z-V.z))*side/(2*(r-l));
    const alongSlope=(V.z+v.z-U.z-u.z)/(2*Math.max(3,b.s-a.s));
    color=shade(color,eastSlope*(a.ch*.8+a.sh*.45)+alongSlope*(a.sh*.8-a.ch*.45));
   }
   paint([U,u,v,V],color);
   U=u;V=v;l=r;if(r>=end)break;
  }
 }
 function objects(near,far,quality,paint,stroke,sample,section){
  const low=quality==='performance',max=low?95:quality==='balanced'?175:280;
  let houses=0,lines=0;
  function ground(p){
   const q=sample(p.s);return profile(q).height(p.d);
  }
  function clear(p,margin){
   if(p.s<scene.first||p.s>scene.last||scene.tunnelAt(p.s))return false;
   const e=section(p.s).edges;
   return p.d<e[0].x-margin||p.d>e[1].x+margin;
  }
  for(const f of shapes){
   const {kind,p,value,box,b}=f;
   if(p.s<near-70||p.s>far+25||Math.abs(p.d)>(p.s-near+110)*1.35)continue;
   if(kind==='building'){
    if(houses>=max||p.s-near>600&&value<12)continue;
    let mesh=buildingCache.get(f);
    if(mesh===undefined){
     if(!box.every(q=>clear(q,1))){buildingCache.set(f,null);continue}
     const bottom=box.map(ground),z=Math.max(...bottom)+value;
     const base=box.map((q,i)=>({...q,z:bottom[i]-1})),top=box.map(q=>({...q,z}));
     const tint=Math.abs(Math.round(p.x*1.7+p.y))%3,walls=[];
     for(let i=0;i<4;i++){
      const j=(i+1)%4;
      const color=i%2?['#a29e94','#9ca2a3','#a29886'][tint]:['#d4ccb7','#c7c8c4','#cbbba2'][tint];
      walls.push({points:[base[i],base[j],top[j],top[i]],color});
     }
     walls.push({points:top,color:'#848883'});
     buildingCache.set(f,mesh={walls,bottom,z});
    }
    if(!mesh)continue;
    houses++;
    const {walls,bottom,z}=mesh;
    if(paint.visible&&!paint.visible(walls))continue;
    const windows=!low&&p.s-near<185&&Math.abs(p.d)<90;
    if(windows&&!mesh.bands){
     mesh.bands=box.map((_,i)=>{
      const j=(i+1)%4,panels=[];
      for(let h=z-2;h>Math.max(bottom[i],bottom[j])+1&&h>z-35;h-=3.5){
       const band=(k,d)=>({...box[k],z:h+d});
       panels.push([band(i,0),band(j,0),band(j,-1.1),band(i,-1.1)]);
      }
      return panels;
     });
    }
    for(let i=0;i<4;i++){
     paint(walls[i].points,walls[i].color);
     if(windows)for(const band of mesh.bands[i])paint(band,'#627780',null,false,.025);
    }
    paint(walls[4].points,walls[4].color);
   }else{
    if(houses>=max&&lines>=max*2)break;
    if(lines>=max*2||!clear(p,value/2)||!clear(b,value/2))continue;
    lines++;
    const dx=b.x-p.x,dy=b.y-p.y,m=value*.5/Math.hypot(dx,dy);
    const A={...p,z:ground(p)+.28},B={...b,z:ground(b)+.28};
    const edge=(q,k)=>({...q,x:q.x+dy*m*k,y:q.y-dx*m*k});
    paint([edge(A,1),edge(A,-1),edge(B,-1),edge(B,1)],kind==='stream'?'#5199af':'#686e72');
    if(kind==='road'&&value>=8&&!low)stroke({...A,z:A.z+.04},{...B,z:B.z+.04},'#e4ddbd',1.15);
   }
  }
 }
 // Trees belong to absolute railway chainage, never to the moving render cells.
 function trees(near,far,sample,section,paint,quality,light){
  const stride=quality==='performance'?24:12,range=quality==='performance'?240:quality==='high'?440:350;
  for(let s=Math.ceil(near/stride)*stride;s<Math.min(far,near+range);s+=stride){
   const a=sample(s);
   if(!a||scene.tunnelAt(s))continue;
   const A=profile(a),edges=section(s).edges;
   for(const side of [-1,1]){
    const edge=Math.abs(edges[side<0?0:1].x)+.35;
    for(const d of [18,37,65,103,150]){
     const n=(s/12*2654435761+d*151+side*223)>>>0,offset=side*(d+n%9);
     if(Math.abs(offset)<edge+5||A.cover(offset)!==5||
        (side*a.radius>0&&Math.abs(offset)>Math.abs(a.radius)*.79))continue;
     const y=a.ground+Math.min(1,(Math.abs(offset)-edge)/22)*(A.height(offset)-a.ground);
     const size=smoothStep((near+range-s)/45),h=(7+n%7)*size,r=(2.75+(n%5)*.25)*size;
     if(h<.18)continue;
     const pt=(x,z,t=0)=>({s:s+t,x:a.x+(offset+x)*a.ch+t*a.sh,y:a.y-(offset+x)*a.sh+t*a.ch,z:y+z});
     const broad=quality!=='performance'&&n%5<2;
     const tip=pt(((n>>5)%7-3)*.11,h),base=pt(0,h*.17);
     const ring=[pt(-r,h*.36),pt(0,h*.31,r),pt(r,h*.36),pt(0,h*.31,-r)];
     if(light&&quality!=='performance'&&light.day>.12){
      const dx=-light.x*a.ch+light.y*a.sh,dt=-light.x*a.sh-light.y*a.ch;
      const ground=(x,t)=>pt(x,.09+(A.height(offset+x)-A.height(offset)),t);
      paint([ground(-r,0),ground(0,-r),ground(r,0),ground(dx*h*.64,dt*h*.64+r)],'#345840',null,false,.00012);
     }
     paint([pt(-.27,-1),pt(.27,-1),pt(.27,h*.34),pt(-.27,h*.34)],'#74573c');
     for(let i=0;i<4;i++){
      const p=ring[i],q=ring[(i+1)%4];
      if(broad){
       const high=p=>({x:p.x*.8+tip.x*.2,y:p.y*.8+tip.y*.2,z:y+h*.81,s:p.s*.8+s*.2});
       const u=high(p),v=high(q);
       paint([p,q,v,u],['#467841','#57833e','#578938','#446d35'][i]);
       paint([u,v,tip],['#6c9346','#789c4f','#699441','#578039'][i]);
       paint([q,p,base],'#324e29');
       continue;
      }
      paint([p,q,tip],(n%3?['#42734a','#53905d','#518758','#376341']:['#416c54','#4a8162','#508565','#315843'])[i]);
      if(quality!=='performance')paint([q,p,base],'#284e38');
     }
    }
   }
  }
 }
 function smoothStep(v){v=clamp(v,0,1);return v*v*(3-2*v)}
 return {profile,surface,trees,objects,install,route,get revision(){return revision;}};
}
let active,worker,token=0,last=-Infinity,retry=0,pending=false;
function update(scene,s,now){
 const box=document.getElementById('landscapeTools'),select=document.getElementById('mapMode');
 const status=document.getElementById('landscapeStatus'),data=scene.landscape;
 if(!box||!status||!select)return;
 function reset(){
  token++;worker?.terminate();worker=null;pending=false;last=-Infinity;retry=0;
 }
 if(active!==scene){
  reset();active=scene;box.hidden=!data;
  if(!data){select.onchange=null;document.getElementById("mapRetry").onclick=null;return;}
  try{select.value=localStorage.getItem('odgo-map-mode')==='offline'?'offline':'online';}catch{}
  select.onchange=()=>{
   reset();data.install(null);
   try{localStorage.setItem('odgo-map-mode',select.value);}catch{}
  };
  document.getElementById('mapRetry').onclick=reset;
 }
 if(!data||pending&&Math.abs(s-last)<850||Math.abs(s-last)<240&&now<retry)return;
 if(pending)reset();
 const offline=select.value==='offline',route=data.route;
 const prefix=route.terrain_sides?.count?'路線含側向高程':'路線中心線高程';
 const error=()=>{status.textContent=prefix+' · 背景讀取失敗，可重試';reset();last=s;retry=performance.now()+60000;};
 try{
  worker??=new Worker('landscape_worker.js?v=0.5.0.2');
  const rows=[],start=Math.max(scene.first,Math.floor((s-90)/12)*12),end=Math.min(scene.last,s+1590);
  for(let i=start;i<end+12;i+=12){
   const v=Math.min(end,i),p=scene.sample(v),edges=scene.crossSection(v).edges;
   rows.push({s:v,x:p.x,y:p.y,h:p.h,left:edges[0].x,right:edges[1].x,tunnel:!!scene.tunnelAt(v)});
   if(v>=end)break;
  }
  const id=++token;
  status.textContent=offline?'讀取本機環境包與快取…':'同步沿線地形與地圖…';
  pending=true;last=s;
  worker.onerror=error;
  worker.onmessage=e=>{
   if(id!==token||e.data.id!==id)return;
   if(e.data.error)return error();
   const {maps,dem,total,packed=0}=e.data;
   if(e.data.partial){if(!data.revision)data.install(e.data);status.textContent=prefix+' · 已讀取 '+(maps+dem)+' / '+total+' 張圖磚…';return;}
   pending=false;retry=maps+dem<total&&!offline?performance.now()+60000:Infinity;
   data.install(e.data);
   status.textContent=prefix+' · '+(!total?'前方為隧道':('地形 '+dem+' 張 · 地圖 '+maps+' 張'+(packed?' · 本機環境包 '+packed+' 張':'')+
    (maps+dem<total?(offline?' · 本機資料未完整':' · 缺圖，稍後重試'):'')));
  };
  worker.postMessage({id,localPacks:true,lat:route.lat,lon:route.lon,projection_lat:route.projection_lat,rows,mode:select.value});
 }catch{error();}
}
function refreshPacks(){
 token++;worker?.terminate();worker=null;pending=false;last=-Infinity;retry=0;
 // Preserve visible geometry until the worker delivers replacement data.
}
root.RailLandscape={create,update,refreshPacks};
if(typeof module!=='undefined')module.exports=root.RailLandscape;
})(globalThis);
