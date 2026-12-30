'use strict';
(()=>{
 // Orthographic preview, using the same car geometry as the driving scene.
 function paint(canvas,t,angle=.49){
  const ctx=canvas.getContext('2d',{willReadFrequently:true}),w=canvas.width,h=canvas.height,banner=canvas.id==='qArt';
  const rect=(x,y,a,b,c)=>{ctx.fillStyle=c;ctx.fillRect(x,y,a,b)};
  function path(points,color,width=0){
   ctx.beginPath();for(const [x,y] of points)ctx.lineTo(x,y);
   if(width){ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke()}
   else{ctx.closePath();ctx.fillStyle=color;ctx.fill()}
  }
  const sky=ctx.createLinearGradient(0,0,0,h);
  for(const [k,c] of [[0,'#3473a0'],[.39,'#91c8d7'],[.63,'#ffd59c'],[1,'#4a7484']])sky.addColorStop(k,c);
  rect(0,0,w,h,sky);
  ctx.beginPath();ctx.arc(.642*w,h*.31,53,0,Math.PI*2);ctx.fillStyle='#fff3c5';ctx.fill();
  for(let j=0;j<3;j++){
   const ridge=[[0,h]];
   for(let i=0;i<=84;i++)ridge.push([i*w/84,h*(.39+j*.12+.09*Math.cos(i*.35+j)+.043*Math.sin(i*.83+j)+.012*Math.sin(i*4))]);
   path([...ridge,[w,h]],['#7399ac','#527993','#315874'][j]);
  }
  for(let i=0;i<90;i++){
   const x=i*20,y=h*(.68+.065*Math.sin(i*84)+.074*Math.sin(i*.45));
   rect(x,y,19,h,'#24455b');rect(x,y,2,h,'#436170');
   for(let k=0;k<5;k++)rect(x+5,y+6+k*9,9,3,k%3?'#527484':'#e4b680');
  }
  if(banner){
   for(const x of [705,1450]){
    rect(x,0,10,h,'#253f54');rect(x+15,0,4,h,'#253f54');
    path([[x-105,40],[x,40],[x-105,4]],'#253f54',5);
   }
   path([[500,31],[1170,64],[1450,40],[w,28]],'#203e51',3);
   path([[500,47],[w,89]],'#203e51',2);
  }
  const pitch=t.length/t.cars,cs=Math.cos(angle),sn=Math.sin(angle);
  const scale=banner?49:Math.min(51,1220/(pitch*Math.abs(cs)+4*Math.abs(sn)),285/(t.appearance.height_m+.14*(pitch*Math.abs(sn)+4)));
  const x0=banner?w*.535:w*.5,y0=banner?h*.9:h*.5+t.appearance.height_m*scale/2;
  const project=(u,x,z)=>[x0+(u*cs-x*sn)*scale,y0-(z+.14*(u*sn+x*cs))*scale,u*sn+x*cs];
  const slope=banner?.14*Math.tan(angle):0;
  const rail=(x,z)=>y0-(x-x0)*slope+z;
  path([[0,rail(0,-16)],[w,rail(w,-16)],[w,h],[0,h]],'#102a3c');
  for(const z of [0,11,33])path([[0,rail(0,z)],[w,rail(w,z)]],z===0?'#91aeb8':'#456378',z===33?13:4);
  const ai={appearance:t.appearance,cars:t.cars,opposing:true};
  // Depth per pixel keeps curved noses, windscreens and inset doors in
  // the right order, even while rotating an imported mesh past the camera.
  const image=ctx.getImageData(0,0,w,h),depth=new Float32Array(w*h).fill(Infinity);
  function triangle([x,y,z],[u,v,d],[s,t,e],color){
   const left=Math.max(0,Math.ceil(Math.min(x,u,s))),right=Math.min(w-1,Math.floor(Math.max(x,u,s)));
   const top=Math.max(0,Math.ceil(Math.min(y,v,t))),bottom=Math.min(h-1,Math.floor(Math.max(y,v,t)));
   const det=(u-x)*(t-y)-(s-x)*(v-y);
   if(Math.abs(det)<.0001)return;
   const rgb=parseInt(color.slice(1),16);
   for(let j=top;j<=bottom;j++)for(let i=left;i<=right;i++){
    const a=((i-x)*(t-y)-(j-y)*(s-x))/det,b=((u-x)*(j-y)-(v-y)*(i-x))/det;
    if(a<-.00001||b<-.00001||a+b>1.00001)continue;
    const k=j*w+i,dist=z+a*(d-z)+b*(e-z);
    if(dist>depth[k]+.00001)continue;
    depth[k]=dist;
    image.data[k*4]=rgb>>16;image.data[k*4+1]=(rgb>>8)&255;image.data[k*4+2]=rgb&255;
   }
  }
  for(let i=(banner?Math.min(3,t.cars):1)-1;i>=0;i--){
   RailScenery.carBody(ai,{},(u,x,z)=>project((i+u-(banner?0:.5))*pitch,x,z),i,pitch,true,(points,color)=>{
    for(let j=2;j<points.length;j++)triangle(points[0],points[j-1],points[j],color);
   });
  }
  ctx.putImageData(image,0,0);
 }
 function obj(text){
  const vertices=[],faces=[],colors=['body','stripe','roof','glass','wheel','light'];
  let color=0;
  for(const line of text.split(/\r?\n/)){
   const [tag,...cols]=line.split('#')[0].trim().split(/\s+/);
   if(tag==='v'){
    const v=cols.slice(0,3).map(Number);
    if(v.length!==3||!v.every(Number.isFinite))throw Error('OBJ 頂點格式有誤');
    vertices.push(v);
   }else if(tag==='usemtl')color=Math.max(0,colors.indexOf(cols[0]));
   else if(tag==='f'){
    const ids=cols.map(x=>Number(x.split('/')[0])).map(x=>x<0?vertices.length+x:x-1);
    if(ids.length<3||ids.some(x=>!Number.isInteger(x)||x<0||x>=vertices.length))throw Error('OBJ 面索引有誤');
    if(faces.length+ids.length-2>3000)throw Error('模型超過 3,000 面');
    for(let j=2;j<ids.length;j++)faces.push([ids[0],ids[j-1],ids[j],color]);
   }
   if(vertices.length>2500)throw Error('模型超過 2,500 點');
  }
  if(!faces.length)throw Error('OBJ 沒有可用的面');
  for(const axis of [0,1,2]){
   const a=vertices.map(v=>v[axis]),lo=Math.min(...a),d=Math.max(...a)-lo;
   if(!d||!isFinite(d))throw Error('請使用立體車體模型');
   for(const v of vertices)v[axis]=+((v[axis]-lo)/d-(axis===1?0:.5)).toFixed(6);
  }
  return {vertices,faces};
 }
 const specs={cars:'編組節數',length:'總長 m',operating_max_kmh:'營運上限 km/h',acceleration_mps2:'加速度 m/s²',service_brake_mps2:'常用制動 m/s²',emergency_brake_mps2:'緊急制動 m/s²',empty_mass_t:'空重 t',reference_mass_t:'參考重量 t',passenger_capacity:'額定人數',max_passengers:'上限人數',doors_per_side:'全列單側門數',flow_per_door:'每門人流 人/s'};
 const shape={body:'車身',stripe:'腰帶',roof:'車頂',width_m:'車寬 m',height_m:'車高 m',nose_m:'車鼻 m',doors:'單節單側門數'};
 let base,angle,done,dirty=false;
 const art=$('bArt'),msg=s=>$('bMsg').textContent=s;
 function fields(id,list){
  const box=$(id);let row;
  Object.entries(list).forEach(([key,label],i)=>{
   if(i%3===0){row=document.createElement('div');row.className='b-row';box.append(row)}
   const el=document.createElement('label'),input=document.createElement('input');
   input.id='b_'+key;input.required=true;
   input.type=['body','stripe','roof'].includes(key)?'color':'number';input.step='any';
   el.append(label,input);row.append(el);
  });
 }
 fields('bSpecs',specs);fields('bPaint',shape);
 function collect(){
  const t=clone(base);
  for(const k of Object.keys(specs))t[k]=+$('b_'+k).value;
  for(const k of Object.keys(shape)){const el=$('b_'+k);t.appearance[k]=el.type==='color'?el.value:+el.value}
  t.model=$('bName').value.trim();
  t.power_notch_limits_kmh=$('bNotches').value.split(/[,，]/).map(Number);
  t.theoretical_max_kmh=t.power_notch_limits_kmh.at(-1);
  return t;
 }
 function draw(){
  const t=collect();
  if(!dirty)$('bRaw').value=JSON.stringify(t,null,2);
  $('bModel').textContent=t.appearance.mesh?'OBJ · '+t.appearance.mesh.faces.length+' 面':'參數模型';
  if(t.cars>0&&t.length>0)paint(art,t,angle);
 }
 function fill(t){
  t=clone(t);
  for(const k of ['name','accel','brake','emergency','vmax','lateral'])delete t[k];
  t.appearance??=clone(trains[$('bBase').value].appearance);
  if(!t.model||!Array.isArray(t.power_notch_limits_kmh)||!t.appearance.body)throw Error('車型檔格式有誤');
  const mesh=t.appearance.mesh;
  if(mesh&&(!Array.isArray(mesh.faces)||!Array.isArray(mesh.vertices)||mesh.faces.length>3000||mesh.vertices.length>2500||
    mesh.vertices.some(v=>!Array.isArray(v)||v.length!==3||!v.every(Number.isFinite))||
    mesh.faces.some(f=>!Array.isArray(f)||f.length!==4||f.some((x,i)=>!Number.isInteger(x)||x<0||x>=(i===3?6:mesh.vertices.length)))))throw Error('請檢查模型頂點與三角面');
  base=t;dirty=false;msg('');
  $('bName').value=t.model;$('bNotches').value=t.power_notch_limits_kmh.join(', ');
  for(const k of Object.keys(specs))$('b_'+k).value=t[k];
  for(const k of Object.keys(shape))$('b_'+k).value=t.appearance[k];
  draw();
 }
 function check(){if(dirty)throw Error('請先按「套用 JSON 至表單」')}
 $('bForm').oninput=e=>{if(e.target.id==='bRaw'){dirty=true;return}draw()};
 $('bApply').onclick=()=>{try{fill(JSON.parse($('bRaw').value))}catch(e){msg(e.message)}};
 $('bBase').onchange=()=>fill(trains[$('bBase').value]);
 $('bClose').onclick=()=>$('builder').close();
 $('bReset').onclick=()=>{try{check();delete base.appearance.mesh;draw()}catch(e){msg(e.message)}};
 for(const [button,input] of [['bObj','bMesh'],['bImport','bFile']]){
  $(button).onclick=()=>$(input).click();
  $(input).onchange=async e=>{
   const f=e.target.files[0];e.target.value='';if(!f)return;
   try{
    if(f.size>2097152)throw Error('檔案超過 2 MiB');
    const contents=await f.text();
    if(input==='bFile'){fill(JSON.parse(contents));$('bId').value=f.name.replace(/\.json$/i,'')}
    else{check();base.appearance.mesh=obj(contents);msg('');draw()}
   }catch(err){msg(err.message)}
  };
 }
 $('bExport').onclick=()=>{
  try{
   check();const a=document.createElement('a');
   a.download=($('bId').value||'custom')+'.json';a.href=URL.createObjectURL(new Blob([JSON.stringify(collect(),null,2)],{type:'application/json'}));
   a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }catch(e){msg(e.message)}
 };
 $('bForm').onsubmit=async e=>{
  e.preventDefault();$('bSave').disabled=true;
  try{
   check();const id=$('bId').value;
   const result=await api('train-add',{id,train:collect()});
   trains[id]=result.train;window.trainModels[id]=result.train.appearance;
   $('train').add(new Option(result.train.name,id));done(id);$('builder').close();
  }catch(err){msg(err.message)}finally{$('bSave').disabled=false}
 };
 art.onpointerdown=e=>art.setPointerCapture(e.pointerId);
 art.onpointermove=e=>{if(art.hasPointerCapture(e.pointerId)){angle+=e.movementX*.014;draw()}};
 window.Garage={paint,open(id,callback){
  done=callback;angle=.32;$('bId').value='';
  $('bBase').replaceChildren(...Object.entries(trains).map(([k,t])=>new Option(t.name,k)));
  $('bBase').value=id;fill(trains[id]);$('builder').showModal();$('builder').scrollTop=0;
 }};
})();
