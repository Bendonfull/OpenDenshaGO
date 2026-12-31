'use strict';
const $=id=>document.getElementById(id), clone=o=>JSON.parse(JSON.stringify(o));
// Keep the route's canonical name for saves, workshop exports and sound banks.
const routeTitles=new Map([
 ['JR東日本山手線（東京起終點・一圈）','JR山手線'],
 ['JR西日本 京都・琵琶湖・湖西線（新大阪→近江塩津）','JR京都˙琵琶湖˙湖西線'],
 ['台北捷運_板南線_頂埔至南港展覽館','台北捷運板南線'],
 ['台灣高鐵 南港至左營 簡化版','台灣高鐵西部走廊（2027年3月14日終止）'],
 ['富士回遊（新宿→河口湖）','JR富士回遊'],
 ['都營淺草線','都營地下鐵淺草線'],
 ['高雄捷運_紅線_小港至岡山','高雄捷運紅線']
]);
function routeTitle(name){return routeTitles.get(name)??name}
let state, route, profile=[], trains={}, draft, preview=[], map;
let serviceRevision=0;
let pollBusy=false, currentTab='drive', lastResults='';
const platformSides={left:'左側',right:'右側',both:'兩側',random:'隨機'};
const modes={ground:'地面',underground:'地下',elevated:'高架',smooth:'緩坡（平滑升降）',transition:'切換坡道',absolute:'絕對高程／穿山'};
const escapeHTML=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function toast(s){$('toast').textContent=window.DriveControls?.hints(s)??s;$('toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').hidden=true,6500)}
async function api(path,data,{quiet=false}={}){if(data&&['load','demo','schedule'].includes(path))data={mode:classicMode?'classic':'simple',...(path==='schedule'?{}:{direction:state?.service_direction||'forward'}),...data};if(data&&path==='load')data={record_detail:state?.record_detail??false,...data};
const perform=async()=>{if(window.RailTimetable?.shouldDefer(path,data))return RailTimetable.run(path,data);const r=await fetch('/api/'+path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});const j=await r.json();if(!r.ok)throw Error(j.error||'請求失敗');return j};return !quiet&&window.RailLoading?RailLoading.request(path,data,perform):perform();}
function workshopTrainId(){
 const preferred=draft?.recommended_train;
 return typeof preferred==='string'&&Object.hasOwn(trains,preferred)?preferred:$('train').value;
}
const clock=t=>t==null?'—':new Date(Math.max(0,t)*1000).toISOString().slice(11,19);
function acceptDispatch(result){
 if(result.session_id!==state?.session_id)return;
 serviceRevision++;
 state=result;
 update();
}
function consentAuto(){
 return window.confirm('開啟自動駕駛後，本次任務將不計分，並在駕駛紀錄中標記為自動駕駛。即使中途關閉或讀取本班存檔，也不會恢復計分。\n\n確定要開啟自動駕駛嗎？');
}
let autoBusy=false;
if($('autoDrive'))$('autoDrive').onclick=async()=>{
 if(autoBusy||currentTab!=='drive'||!state||state.done)return;
 const enabled=!state.autopilot,session_id=state.session_id;
 if(enabled){
  const gap=getScenery().drivingRouteIssues?.[0];
  if(gap){toast(gap.from+' → '+gap.to+' 的指定軌道未接通，請檢查橫渡軌');return}
  if(!state.auto_used&&!consentAuto())return;
 }
 autoBusy=true;$('autoDrive').disabled=true;
 try{
  const s=await api('autopilot',{session_id,enabled,agreed:enabled});
  if(state.session_id===session_id){state=s;update()}
 }catch(e){toast(e.message)}
 finally{autoBusy=false;$('autoDrive').disabled=!!state.done;$('autoDrive').blur()}
};
function updateAutoCab(s){
 const btn=$('autoDrive');if(!btn)return;
 btn.disabled=autoBusy||s.done;
 btn.setAttribute('aria-pressed',String(!!s.autopilot));
 btn.textContent='自動駕駛　'+(s.autopilot?'開':'關');
 $('autoStatus').textContent=s.auto_used?((s.autopilot?(s.paused?'暫停':s.auto_status||'自動駕駛'):s.done?'自動駕駛紀錄':'手動接管')+' · 不計分'):'';
}
async function command(command){
 const revision=serviceRevision;
 try{
  if(command==='pause'&&state?.paused){
   const gap=getScenery().drivingRouteIssues?.[0];
   if(gap)throw Error(gap.from+' → '+gap.to+' 的指定軌道未接通，請檢查橫渡軌的方向與里程。');
  }
  const session_id=state?.session_id;
  const compact=!!session_id&&Array.isArray(state.service_stations)&&
   ['power','brake','coast','emergency','release','horn','reverse','safety_confirm'].includes(command);
  const result=await api('command',{command,session_id,...(compact?{include_stations:false}:{})});
  if(revision!==serviceRevision)return;
  // Keep the latest station list, including any incident updates received in flight.
  if(compact&&session_id===result.session_id&&!result.service_stations?.length)
   result.service_stations=state.service_stations;
  state=result;update();
 }catch(e){toast(e.message);}
}
async function init(){try{accept(await api('init'));await window.restoreWorkshopDraft?.();await syncMode();window.RailStart?.open();await poll()}catch(e){toast(e.message)}}
function accept(j,resetDraft=!draft){serviceRevision++;route=j.route;profile=j.profile;state=j.state;trains=j.trains||trains;window.trainModels=Object.fromEntries(Object.entries(trains).map(([k,t])=>[k,t.appearance]));if(state.mission)setClassic(state.game_mode==='classic',false);if($('train').options.length!==Object.keys(trains).length){$('train').replaceChildren();}if(!$('train').options.length){Object.entries(trains).sort((a,b)=>a[1].length-b[1].length).forEach(([id,t])=>{const o=new Option(t.name,id);$('train').add(o)})}$('train').value=state.train_id||Object.keys(trains).find(id=>trains[id].name===state.train.name)||$('train').value;renderTrainSpecs();renderServiceSchedule();renderStartStations();if(resetDraft){draft=clone(route);preview=profile;}lastResults='';$('routeName').textContent=routeTitle(route.name);window.railMedia?.accept(state,['台灣高鐵西部走廊（2027年3月14日終止）','台灣高鐵西部走廊（2027年3月15日起）'].includes(route.name)?'台灣高鐵 南港至左營 簡化版':route.name);update();if(resetDraft&&window.editorAccepted)editorAccepted();if(currentTab==='editor')fillEditor();if(state.platform_warnings?.length)toast(state.platform_warnings.join('；'))}
async function poll(){if(!pollBusy&&!window.RailLoading?.busy){pollBusy=true;try{const revision=serviceRevision,result=await api('state');if(revision===serviceRevision&&(result.session_id!==state?.session_id||(result.environment?.revision??0)>=(state?.environment?.revision??0))){state={...result,service_stations:state?.service_stations};$('connection').textContent='● Python 核心已連線';update();await window.railMedia?.poll()}}catch(e){$('connection').textContent='連線中斷：請確認 Python 程式';window.railMedia?.disconnect();}finally{pollBusy=false}}setTimeout(poll,80)}
function updateCornerGrade(s){
 const grade=s.point?.effective_grade_percent;
 let label='—';
 if(Number.isFinite(grade)){
  // The point grade follows service chainage, including a reversed service.
  const permille=grade*(s.reverse?-10:10);
  const magnitude=Math.abs(permille).toFixed(1);
  const sign=magnitude==='0.0'?'':permille<0?'−':'+';
  label=sign+magnitude+'‰';
 }
 const readout=$('cornerGrade');
 if(readout.textContent!==label)readout.textContent=label;
}
function update(){if(!state)return;window.TrafficUI?.update(state);window.DriveControls?.status(state);if(window.updateWayside)updateWayside(state);if(window.updateSafety)updateSafety(state);if(window.updateEnvironment)updateEnvironment(state);if(window.updateIncidents)updateIncidents(state);if(state.service_station_updates?.length&&state.service_stations){const stationUpdates=new Map(state.service_station_updates.map(item=>[item.center,item]));for(const item of state.service_stations){const changed=stationUpdates.get(item.center)??state.service_station_updates.find(x=>Math.abs(x.center-item.center)<.0001);if(changed){if(item.stop_enabled!==changed.stop_enabled||changed.track_revision!=null&&item.track_revision!==changed.track_revision){sceneryStations=null;idleFrame='';}Object.assign(item,changed);}}}const s=state;updateAutoCab(s);updateCornerGrade(s);window.updateDrivingResults?.(s);window.updateTractionGauges?.(s);$('resumeObstruction').hidden=!s.can_resume_obstruction;window.railMedia?.update(s);$('platformSide').textContent=s.doors?'車門開啟：'+(platformSides[s.door_side]||'右側'):s.target?(s.target.stop_enabled===false?'過站月台：':'下一站月台：')+(platformSides[s.target.platform_side]||'右側'):'班次完成';if(!s.doors&&s.target?.station_scene?.stopping_tracks){const cfg=s.target.station_scene,dir=s.service_direction||'forward',tid=cfg.resolved_tracks?.[dir]||cfg.active_tracks?.[dir];if(tid)$('platformSide').textContent+=' · '+tid+(cfg.active_tracks?.[dir]==='random'?'（隨機）':'');}$('turnbackService').disabled=!s.can_continue;$('nextLap').disabled=!s.can_continue||!s.is_loop||s.can_lap===false;const hold=s.dispatch_wait||0,skip=$('skipDwell'),notice=$('dwellNotice');
skip.disabled=s.done||Math.abs(s.speed)>0.0036||(!hold&&(!s.doors||s.wait<=5));
const hint=hold?(hold>5?'跳至始發前 5 秒':'跳至始發時間'):'跳至發車前 5 秒';
if(skip.lastElementChild.textContent!==hint)skip.lastElementChild.textContent=hint;
const showDwell=s.doors&&!s.done&&(s.skipped_dwell||s.wait<=5);notice.hidden=!showDwell&&!hold;
notice.textContent=hold?'始發待發 '+Math.ceil(hold)+' 秒｜按 '+skip.querySelector('kbd').textContent+' 跳過等待'+(s.paused?'（暫停中）':''):showDwell?(s.skipped_dwell?'已跳過停站時間｜':'發車倒數｜')+(s.wait>0?`將於${Math.ceil(s.wait)}秒後發車${s.paused?'（暫停中）':''}`:s.autopilot?'自動駕駛等候放行':'可發車，請按 Enter 關門並加速'):'';$('speed').textContent=s.speed.toFixed(1);$('cornerSpeed').textContent=s.speed.toFixed(1);$('cornerSpeed').classList.toggle('overspeed',s.speed>s.limit);const output=s.effective_notch??s.notch;$('cornerNotch').textContent=(s.effective_emergency??s.emergency)?'EB':output>0?'P'+output:output<0?'B'+(-output):'N';$('cornerNotch').className=(s.effective_emergency??s.emergency)||output<0?'brake':'';$('notch').textContent=s.emergency?'EB / 緊急制動':s.notch>0?'P'+s.notch+' / 牽引':s.notch<0?'B'+(-s.notch)+' / 制動':'N / 惰行';$('station').textContent=s.target?(s.target.stop_enabled===false?'過站 · ':'')+s.target.name:'行程結束';$('distance').textContent=s.distance==null?'—':Math.abs(s.distance)<10?(s.distance*100).toFixed(1)+' cm':s.distance.toFixed(1)+' m';$('position').textContent=s.distance==null?'所有站點已結算':s.distance>=0?'未達停車線':'已超過停車線';$('clock').textContent=clock(s.clock);const dep=s.departure;
$('scheduleLabel').textContent=dep?'本站預計離站出發':(s.target?.operational_delay_seconds>0?'調整後':'原定')+(s.target?.stop_enabled===false?'通過':'抵達');
$('schedule').textContent=clock(dep?dep.time:s.schedule);
$('timing').textContent=dep?dep.station+' · '+(dep.closed?'已關門，待起步':dep.ready?'等候出站':'停站中'):`容許早 ${route.early??30} 秒／晚 ${route.late??30} 秒`;
updatePredictionVisibility();$('limit').textContent=Math.floor(s.limit);document.querySelector('.speedSign').classList.toggle('over',s.speed>s.limit+1);$('mode').textContent=s.point.tunnel?'地下／穿山隧道':modes[s.point.mode];$('pauseMask').style.display=s.paused||s.done?'block':'none';$('pauseMask').querySelector('strong').textContent=s.failure?'遊戲結束':s.done?'行程完成':s.elapsed?'模擬暫停':'準備發車';$('pauseMask').querySelector('span').textContent=s.failure?s.message:s.done?(s.auto_used?'本班曾使用自動駕駛 · 不計分':`本次評分 ${s.score} 分`):'按 '+(window.DriveControls?.label('pause')||'P')+' 開始 / 暫停';updateRadar(s);$('braking').textContent=`常用全煞停距 ≈ ${Math.round(s.brake_distance)} m（平地估計）`;$('direction').textContent=s.reverse?'倒車微調 / 5 km/h':s.service_direction==='backward'?'逆向班次':'順向班次';if(s.mainline?.enabled)$('direction').textContent+=' · '+s.mainline.count+' 線 / '+s.mainline.active_track;$('reverseService').textContent=s.service_direction==='backward'?'恢復順向行駛':'反向行駛';$('message').textContent=(window.DriveControls?.hints(s.message)??s.message)+(s.doors&&!s.done?`｜車門開啟，待發車 ${Math.ceil(s.wait)} s`:'');$('penalties').textContent=s.auto_used?'曾啟用自動駕駛，保留駕駛紀錄，不列入成績':`超速 ${s.overspeed.toFixed(1)} s · 急煞 ${s.emergencies} 次 · 事件 ${(s.incident_score||0)>=0?'+':''}${s.incident_score||0} 分`;$('score').textContent=s.auto_used?'不計分':s.score+' 分';updateAssistance(s);const resultKey=JSON.stringify([classicMode,s.game_mode,s.results,s.service_index,s.service_result_offset,s.service_station_updates]);if(resultKey!==lastResults){lastResults=resultKey;renderServiceSchedule()}}
document.querySelectorAll('[data-cmd]').forEach(b=>b.onclick=()=>command(b.dataset.cmd));
$('helpBtn').onclick=()=>$('help').showModal();
$('resumeObstruction').onclick=()=>command('resume_obstruction');
$('restart').onclick=async()=>{if(!confirm('重新開始本條路線？目前成績將清除。'))return;try{accept(await api('load',{route,train:$('train').value,start_station:state.start_station_id??null,player_trip:state.player_trip,mission_id:state.player_trip?null:state.mission?.id??null}))}catch(e){toast(e.message)}};
$('train').onchange=async()=>{try{accept(await api('load',{route,train:$('train').value,start_station:state.start_station_id??null,player_trip:state.player_trip}))}catch(e){$('train').value=state.train_id||Object.keys(trains).find(id=>trains[id].name===state.train.name);toast(e.message)}};
$('demo').onclick=async()=>{if(!confirm('載入示範線並重設進度？'))return;try{accept(await api('demo',{train:$('train').value}),true);void window.saveWorkshopDraft?.()}catch(e){toast(e.message)}};
async function tab(which){if(currentTab==='editor'&&which!=='editor'&&window.leaveWorkshop?.()===false)return;currentTab=which;$('drive').hidden=which!=='drive';$('editor').hidden=which!=='editor';$('driveTab').classList.toggle('active',which==='drive');$('editTab').classList.toggle('active',which==='editor');if(which==='editor'){if(state&&!state.paused)await command('pause');fillEditor();setTimeout(()=>{drawMap();map?.invalidateSize()},100)}}
$('driveTab').onclick=()=>tab('drive');$('editTab').onclick=()=>tab('editor');

// Offline perspective renderer. Route coordinates and heights come from Python.
function pointAt(s,points=profile){if(!points.length)return null;let lo=0,hi=points.length-1;while(lo+1<hi){const m=(lo+hi)>>1;if(points[m].s<s)lo=m;else hi=m}const a=points[lo],b=points[hi],t=Math.max(0,Math.min(1,(s-a.s)/(b.s-a.s||1)));const out={...a};['x','y','z','h','ground','lat','lon'].forEach(k=>out[k]=a[k]+(b[k]-a[k])*t);out.h=a.h+Math.atan2(Math.sin(b.h-a.h),Math.cos(b.h-a.h))*t;return out}
const renderPresets={performance:{dpr:1,name:'效能'},balanced:{dpr:1.25,name:'平衡'},high:{dpr:2,name:'高畫質'}};
const googleLayerInputs=[...document.querySelectorAll('[data-google-layer]')];
const googleFollowGround=$('googleFollowGround');
let renderSettings={power:'high-performance',antialias:true,adaptive:true,lighting:'dynamic',backend:'auto',quality:'balanced',fps:60,camera:{height_m:3,side_m:0,pitch_deg:0,fov_deg:70},googleFollowGround:true,googleLayers:{}};
for(const input of googleLayerInputs)renderSettings.googleLayers[input.dataset.googleLayer]=false;
try{const saved=JSON.parse(localStorage.getItem('rail-render')||'null');if(saved&&['auto','canvas'].includes(saved.backend))renderSettings.backend=saved.backend;if(saved&&renderPresets[saved.quality])renderSettings.quality=saved.quality;if(saved&&[0,30,60].includes(saved.fps))renderSettings.fps=saved.fps;
 if(['default','high-performance','low-power'].includes(saved?.power))renderSettings.power=saved.power;
 if(typeof saved?.antialias==='boolean')renderSettings.antialias=saved.antialias;
 if(typeof saved?.adaptive==='boolean')renderSettings.adaptive=saved.adaptive;
 if(saved?.lighting==='flat')renderSettings.lighting='flat';
 if(typeof saved?.googleFollowGround==='boolean')renderSettings.googleFollowGround=saved.googleFollowGround;
 for(const name of Object.keys(renderSettings.googleLayers))renderSettings.googleLayers[name]=saved?.googleLayers?.[name]===true;
 if(saved?.camera){for(const [k,min,max] of [['height_m',1.5,10],['side_m',-2,2],['pitch_deg',-15,15],['fov_deg',45,100]]){const n=Number(saved.camera[k]);if(Number.isFinite(n)&&n>=min&&n<=max)renderSettings.camera[k]=n;}}}catch(e){}
let lastRenderTime=-Infinity,idleFrame='',idleScene=null;
let frameSource='',frameStart=null,frameCount=0,frameCost=0;
const frameStats=$('frameStats');

function resetFrameStats() {
 frameSource='';frameStart=null;frameCount=frameCost=0;
}

function countFrame(now,cost,source) {
 if(frameSource!==source){
  resetFrameStats();
  frameSource=source;
  frameStats.textContent=`FPS — · ${source}`;
 }
 if(frameStart===null){frameStart=now;return;}
 frameCount++;
 frameCost+=cost;
 const elapsed=now-frameStart;
 if(elapsed>=1000){
  frameStats.textContent=`${Math.round(1000*frameCount/elapsed)} FPS · ${(frameCost/frameCount).toFixed(1)} ms · ${source}`;
  frameStart=now;frameCount=frameCost=0;
 }
}

// Use delivered frame intervals as well as CPU time. Keep the route horizon,
 // track geometry and operating signs at their selected quality throughout.
const detailControl={
 level:0,
 reset(){this.level=0;this.restart()},
 restart(){this.last=0;this.span=0;this.cost=0;this.n=0;this.stable=0},
 sample(now,cost){
  const dt=now-this.last;
  if(!this.last||dt>350||dt<=0){this.restart();this.last=now;return}
  this.last=now;this.span+=dt;this.cost+=cost;this.n++;
  if(this.span<850)return;
  const target=1000/(renderSettings.fps||60),avg=this.span/this.n,work=this.cost/this.n;
  if(avg>1.22*target||work>.96*target){
   this.level=Math.min(2,this.level+1);this.stable=0;
  }else if(avg<1.08*target&&work<.70*target){
   if(++this.stable>=4){this.level=Math.max(0,this.level-1);this.stable=0}
  }else this.stable=0;
  this.span=0;this.n=0;this.cost=0;
 },
 quality(){
  const grades=['performance','balanced','high'];
  return grades[Math.max(0,grades.indexOf(renderSettings.quality)-this.level)];
 }
};
detailControl.reset();
function resetRenderTiming(){
 idleFrame='';lastRenderTime=-Infinity;resetFrameStats();
}
document.addEventListener('visibilitychange',resetRenderTiming);
const animateStationDoors=window.RailStationStructures?.doorAnimator();
function updatePlatformDoorDisplay(motion){
 const status=$('platformDoorStatus');
 if(!status)return;
 status.hidden=!motion;
 if(!motion)return;
 status.style.setProperty('--platform-door-travel',(motion.amount*75)+'%');
 const direction=motion.sides.size===2?'雙側':motion.sides.has('left')?'左側':'右側';
 const action=motion.target===0?'關閉中':motion.amount<1?'開啟中':'已開啟';
 const text=direction+'月台門'+action;
 const label=$('platformDoorText');
 if(label.textContent!==text)label.textContent=text;
}

function saveRenderSettings(){detailControl.reset();try{localStorage.setItem('rail-render',JSON.stringify(renderSettings))}catch(e){}resetRenderTiming();}
$('sceneLight').value=renderSettings.lighting;
$('sceneLight').onchange=()=>{renderSettings.lighting=$('sceneLight').value;saveRenderSettings()};
function gpuOptions(){
 const off=renderSettings.backend==='canvas';
 $('gpuPreference').disabled=$('renderAA').disabled=off;
 $('gpuRenderer').textContent=off?'已手動選擇 Canvas 2D':'等待內建場景繪製';
}
function reportRenderer(c,rendered,external=false){
 const name=rendered?.backend==='webgl'?window.RailWebGL?.renderer?.(c):'';
 const text=external?'實景模式 · GPU 偏好於下次開啟實景時套用':
   renderSettings.backend==='canvas'?'已手動選擇 Canvas 2D':
   !name?'WebGL 無法使用，暫用 Canvas 2D':
   (/SwiftShader|llvmpipe|Microsoft Basic Render|software rasterizer/i.test(name)?'軟體渲染 · ':'WebGL · ')+name;
 if($('gpuRenderer').textContent!==text)$('gpuRenderer').textContent=text;
}
for(const [id,field] of [['renderBackend','backend'],['gpuPreference','power'],['renderAA','antialias'],['renderAdaptive','adaptive']]){
 const el=$(id),flag=typeof renderSettings[field]==='boolean';
 el.value=flag?(renderSettings[field]?'on':'off'):renderSettings[field];
 el.onchange=()=>{
  renderSettings[field]=flag?el.value==='on':el.value;
  if(field!=='adaptive'){
   for(const target of ['scene','googleObjectsCanvas']){
    const ctx=$(target)?.getContext('2d');
    if(ctx)window.RailWebGL?.release?.(ctx);
   }
   gpuOptions();
  }
  saveRenderSettings();
 };
}
gpuOptions();
window.addEventListener('rail-gpu-change',resetRenderTiming);
$('renderQuality').value=renderSettings.quality;$('renderFps').value=String(renderSettings.fps);
$('renderQuality').onchange=()=>{if(renderPresets[$('renderQuality').value])renderSettings.quality=$('renderQuality').value;saveRenderSettings()};
$('renderFps').onchange=()=>{const fps=Number($('renderFps').value);if([0,30,60].includes(fps))renderSettings.fps=fps;saveRenderSettings()};
googleFollowGround.checked=renderSettings.googleFollowGround;
googleFollowGround.onchange=()=>{renderSettings.googleFollowGround=googleFollowGround.checked;saveRenderSettings()};
for(const input of googleLayerInputs){
 const name=input.dataset.googleLayer;
 input.checked=renderSettings.googleLayers[name];
 input.onchange=()=>{renderSettings.googleLayers[name]=input.checked;saveRenderSettings();};
}
const cameraInputs={cabEyeHeight:['height_m',1.5,10],cabEyeSide:['side_m',-2,2],cabEyePitch:['pitch_deg',-15,15],cabEyeFov:['fov_deg',45,100]};
function fillCameraControls(){for(const [id,[key]] of Object.entries(cameraInputs))$(id).value=renderSettings.camera[key];}
fillCameraControls();
for(const [id,[key,minimum,maximum]] of Object.entries(cameraInputs))$(id).onchange=()=>{const n=Number($(id).value);if(!Number.isFinite(n)||n<minimum||n>maximum){$(id).value=renderSettings.camera[key];toast('視角參數超出範圍');return;}renderSettings.camera[key]=n;saveRenderSettings();};
$('resetCameraView').onclick=()=>{renderSettings.camera={height_m:3,side_m:0,pitch_deg:0,fov_deg:70};fillCameraControls();saveRenderSettings()};

function fitCanvas(canvas){const dpr=Math.min(canvas.id==='scene'?renderPresets[renderSettings.quality].dpr:2,devicePixelRatio||1),w=canvas.clientWidth,h=canvas.clientHeight;if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)}const c=canvas.getContext('2d');c.setTransform(dpr,0,0,dpr,0,0);return[c,w,h]}
let sceneryProfile=null,sceneryStations=null,scenery=null;
const emptySceneryStations=[];
let sceneryRoute=null,scenerySession=null,sceneryDirection=null;
// A new JSON array does not mean that tracks or platforms have changed.
// Live track reassignments carry track_revision. update() also invalidates
// sceneryStations before applying a geometry change in place.
function sameStationGeometry(stations,direction){
 if(stations===sceneryStations)return true;
 if(!sceneryStations||stations.length!==sceneryStations.length)return false;
 return stations.every((st,i)=>{
  const old=sceneryStations[i];
  return st.station_id===old.station_id&&st.name===old.name&&st.center===old.center&&
   st.platform===old.platform&&st.platform_side===old.platform_side&&
   st.stop_enabled===old.stop_enabled&&st.track_revision===old.track_revision&&
   st.station_scene?.resolved_tracks?.[direction]===old.station_scene?.resolved_tracks?.[direction];
 });
}
function getScenery(){
 const stations=state?.service_stations||emptySceneryStations;
 const direction=state?.service_direction||'forward',session=state?.session_id;
 if(!scenery||profile!==sceneryProfile||route!==sceneryRoute||session!==scenerySession||
    direction!==sceneryDirection||!sameStationGeometry(stations,direction)){
  detailControl.reset();
  scenery=RailScenery.create(profile,stations,{direction,route});
  sceneryProfile=profile;sceneryRoute=route;scenerySession=session;sceneryDirection=direction;
 }
 sceneryStations=stations;
 scenery.setDispatchPath?.(state?.traffic?.interlocking?.path);
 return scenery;
}
// Interpolate the camera between server snapshots. Physics, HUD and events keep
// the authoritative Python position; no extrapolation beyond a received state.
let cameraState=null,cameraS=0,cameraFrom=0,cameraSince=0,cameraSession=null,cameraTarget=null,cameraRevision=-1,cameraStopped=false;
function scenePosition(now){
 const stopped=state.paused||state.done;
 if(!cameraState||cameraSession!==state.session_id||cameraTarget!==state.s||cameraRevision!==serviceRevision||stopped!==cameraStopped){
  const reset=!cameraState||cameraSession!==state.session_id||cameraRevision!==serviceRevision||state.paused||state.done||Math.abs(state.s-cameraS)>30;
  cameraFrom=reset?state.s:cameraS;cameraSince=now;cameraState=state;cameraSession=state.session_id;cameraTarget=state.s;cameraRevision=serviceRevision;cameraStopped=stopped;
 }
 cameraS=cameraFrom+(state.s-cameraFrom)*Math.max(0,Math.min(1,(now-cameraSince)/80));return cameraS;
}
function render(now=performance.now()){
 requestAnimationFrame(render);if(!state||currentTab!=='drive'||document.hidden){resetRenderTiming();return;}
 const interval=renderSettings.fps?1000/renderSettings.fps:0,delta=now-lastRenderTime;
 if(delta+0.1<interval)return;
 // Keep the frame cap aligned to its own cadence, including on high-refresh displays.
 lastRenderTime=interval&&Number.isFinite(delta)?lastRenderTime+Math.floor((delta+0.1)/interval)*interval:now;
 let visualState=window.RailWeatherVisual?{...state,environment:RailWeatherVisual.sample(state,now)}:state;
 if(window.RailSolar)visualState={...visualState,solar:RailSolar.frame(state,route)};
 const scene=getScenery(),s=scenePosition(now),p=scene.sample(s)||state.point,inside=!!scene.tunnelAt?.(s),shade=scene.shade(s);
 if(visualState.traffic?.enabled&&window.TrafficUI)
  visualState={...visualState,traffic:TrafficUI.frame(visualState,now)};
 const stationDoorMotion=animateStationDoors?.(scene.structures,state,now);
 updatePlatformDoorDisplay(stationDoorMotion);
 const googleBegin=performance.now();
 const googleVisible=googleScene?.frame(route,p,renderSettings.camera,inside,now,renderSettings.googleFollowGround);
 const googleCost=performance.now()-googleBegin;
 const surfaceVisible=googleVisible&&googleScene.surfaceView;
 const trainMarker=$('overviewTrainMarker');
 trainMarker.hidden=!surfaceVisible;
 if(surfaceVisible){
  const marker=googleScene.overviewPosition(route,p);
  trainMarker.style.left=marker?marker.x+'px':'50%';
  trainMarker.style.top=marker?marker.y+'px':'50%';
  trainMarker.style.setProperty('--train-heading',state.reverse?'180deg':'0deg');
 }
 window.RailDrivingMap?.draw(route,scene,visualState,s,p,now);
 const googleTunnel=googleVisible&&googleScene.tunnelView;
 const tunnelShade=googleTunnel||surfaceVisible?0:shade;
 $('viewport').classList.toggle('googleTunnel',!!googleTunnel);
 if(googleVisible&&visualState.solar){
  const light=visualState.solar;
  const filter=googleTunnel?'':'brightness('+(1-.66*light.night).toFixed(3)+') sepia('+(light.warm*.29).toFixed(3)+')';
  if($('cesium').style.filter!==filter)$('cesium').style.filter=filter;
 }
 const layers=renderSettings.googleLayers;
 const projection=googleVisible&&Object.values(layers).some(Boolean)&&googleScene.overlayProjection(route);
 const objectsCanvas=$('googleObjectsCanvas');
 objectsCanvas.hidden=$('googleObjectsBadge').hidden=!projection;
 if(projection){
  const [context,width,height]=fitCanvas(objectsCanvas);
  context.clearRect(0,0,width,height);
  RailScenery.draw(context,width,height,scene,{...visualState,s,stationDoorMotion},
   {backend:renderSettings.backend,power:renderSettings.power,antialias:renderSettings.antialias,quality:renderSettings.quality,camera:renderSettings.camera,overlay:{...projection,layers}});
 }
 if(window.drawWeather)drawWeather(visualState,inside&&(!surfaceVisible||googleTunnel),googleVisible);
 $('tunnel').style.display=tunnelShade>0?'block':'none';$('tunnel').style.opacity=tunnelShade;
 if(googleVisible){
  detailControl.restart();reportRenderer(null,null,true);
  countFrame(now,googleCost,googleScene.frameLabel);
  idleFrame='';
  return;
 }
 const canvas=$('scene'),[c,w,h]=fitCanvas(canvas);
 window.RailLandscape?.update(scene,s,now);
 const key=state.paused||state.done?JSON.stringify([scene.landscape?.revision,serviceRevision,state.traffic?.interlocking?.changes,s,w,h,canvas.width,canvas.height,renderSettings.quality,renderSettings.backend,renderSettings.lighting,visualState.solar?.ms,renderSettings.camera,state.train.length,state.traffic?.clock,state.wayside,stationDoorMotion?.amount,scene.structures?.active?state.clock:null,state.environment?.revision,visualState.environment?.visual_transition?now:null]):'';
 if(key&&key===idleFrame&&scene===idleScene)return;
 idleFrame=key;idleScene=scene;
 const adjust=renderSettings.adaptive&&!state.paused&&!state.done;
 const detail=adjust?detailControl.quality():renderSettings.quality;
 const begin=performance.now();const rendered=RailScenery.draw(c,w,h,scene,{...visualState,s,stationDoorMotion},{detail,backend:renderSettings.backend,power:renderSettings.power,antialias:renderSettings.antialias,quality:renderSettings.quality,lighting:renderSettings.lighting,camera:renderSettings.camera});const cost=performance.now()-begin;
 reportRenderer(c,rendered);
 if(adjust)detailControl.sample(now,cost);else detailControl.restart();
 const source=`${renderPresets[renderSettings.quality].name}${detail!==renderSettings.quality?' · 動態簡化':''} · ${rendered?.backend==='webgl'?'WebGL':'Canvas'}`;
 if(state.paused||state.done){
  frameStats.textContent=`${state.done?'完成':'暫停'} · ${cost.toFixed(1)} ms · ${source}`;
  resetFrameStats();
  return;
 }
 countFrame(now,cost,source);
}
requestAnimationFrame(render);

function css(url){const l=document.createElement('link');l.rel='stylesheet';l.href=url;document.head.append(l)}
function script(url){return new Promise((resolve,reject)=>{const s=document.createElement('script');s.src=url;s.onload=resolve;s.onerror=()=>{s.remove();reject(Error('外部資源載入失敗，請確認網路；仍可使用內建模式'))};document.head.append(s)})}
const googleScene=window.RailGoogleScene?.create({
 gpuPreference:()=>renderSettings.power,host:$('cesium'),credits:$('googleCredits'),label:$('viewLabel'),status:$('googleSceneStatus'),
 enable:$('realBtn'),disable:$('offlineBtn'),ortho:$('taiwanOrthoBtn'),viewMode:$('googleViewMode'),datum:$('googleHeightDatum'),
 adjustment:$('googleHeightAdjust'),correction:$('googleHeightCorrection'),notify:toast,loadScript:script,
});
window.addEventListener('resize',()=>{if(window.drawMap)drawMap()});window.addEventListener('DOMContentLoaded',init);

let classicMode=false;try{classicMode=localStorage.getItem('rail-classic')==='true'}catch(e){}
function setClassic(value,persist=true){classicMode=value;document.body.classList.toggle('classic',value);$('classicToggle').setAttribute('aria-checked',String(value));$('modeName').textContent=value?'經典模式':'簡單模式';if(state){updateAssistance(state);updateRadar(state);updatePredictionVisibility();renderServiceSchedule()}try{if(persist)localStorage.setItem('rail-classic',String(value))}catch(e){}}
async function syncMode(){if(state?.mission)return;try{const result=await api('mode',{mode:classicMode?'classic':'simple'});if(result.train){state=result;update();if(state.platform_warnings?.length)toast(state.platform_warnings.join('；'))}}catch(e){setClassic(state?.game_mode==='classic');toast(e.message)}}
$('classicToggle').onclick=async()=>{if($('classicToggle').disabled)return;$('classicToggle').disabled=true;setClassic(!classicMode);await syncMode();$('classicToggle').disabled=false};setClassic(classicMode);
$('reverseService').onclick=async()=>{const direction=state.service_direction==='backward'?'forward':'backward';if(!confirm('切換方向將從起始月台重新開始班次，清除本次駕駛成績。'))return;try{accept(await api('load',{route,train:$('train').value,direction}));toast(direction==='backward'?'逆向班次已就緒；時刻已重算，按 P 發車':'順向班次已就緒，按 P 發車')}catch(e){toast(e.message)}};
function updateRadar(s){
 const events=s.restrictions.slice(0,5).map(r=>({...r,label:String(r.limit),station:false}));
 if(s.traffic?.leader&&s.traffic.gap<=5000)events.push({distance:s.traffic.gap,label:s.traffic.leader,station:true,train:true});
 const obstruction=s.operational_events?.obstruction;if(obstruction&&obstruction.distance>=0&&obstruction.distance<=5000)events.push({distance:obstruction.distance,label:'軌道異物',station:true,obstruction:true});
 if(s.target&&s.distance<=5000&&s.distance>=-50)events.push({distance:s.distance,label:s.target.name,station:true,passing:s.target.stop_enabled===false});
 events.sort((a,b)=>b.distance-a.distance);
 let html='<path d="M38 12V242" stroke="#8dc4be" stroke-width="3"/><text x="5" y="248" fill="#91b5b1" font-size="10">0</text>';
 [1000,2000,3000,4000,5000].forEach(d=>{const y=240-d/5000*220;html+=`<path d="M32 ${y}h13" stroke="#66958f"/><text x="4" y="${y+4}" fill="#91b5b1" font-size="9">${d/1000}k</text>`});
 // Positions mark true distance. Labels are spaced independently with leader lines.
 const shown=events.slice(-6);let lastY=-18;const positions=shown.map(e=>{const target=240-Math.max(0,e.distance)/5000*220;const y=Math.max(target,lastY+34);lastY=y;return {e,target,y}});
 if(positions.length&&positions.at(-1).y>235){const excess=positions.at(-1).y-235;positions.forEach(p=>p.y-=excess)}
 positions.forEach(({e,target,y})=>{const color=e.train?'#ffb653':e.obstruction?'#ff7889':e.station?(e.passing?'#73db88':'#66c4ef'):e.temporary?(e.release?'#39ff14':'#ff78c8'):e.release?'#b8d7bd':'#ffd271';html+=`<path d="M38 ${target}L63 ${y}" stroke="${color}"/><circle cx="38" cy="${target}" r="3" fill="${color}"/>`;if(e.station){html+=`<rect x="64" y="${y-12}" width="29" height="23" rx="5" fill="${color}"/><text x="78" y="${y+4}" text-anchor="middle" fill="#10232a" font-size="13" font-weight="bold">${e.train?'車':e.obstruction?'障':e.passing?'過':'停'}</text><text x="99" y="${y-2}" fill="${color}" font-size="10">${escapeHTML(e.label.slice(0,8))}</text><text x="99" y="${y+11}" fill="#fff" font-size="11">${Math.round(e.distance)} m</text>`}else{html+=`<rect x="64" y="${y-12}" width="39" height="25" rx="3" fill="${color}"/><text x="83" y="${y+6}" text-anchor="middle" fill="#15242a" font-size="19" font-weight="bold">${e.label}</text><text x="110" y="${y+4}" fill="#fff" font-size="12">${Math.round(e.distance)} m</text>${e.release?`<text x="110" y="${y+16}" fill="#a9c2bd" font-size="8">${e.temporary?'臨時解限（已含車長）':'可提速點（已含車長）'}</text>`:e.temporary?`<text x="110" y="${y+16}" fill="#ff78c8" font-size="8">臨時限速</text>`:''}`}});
 html+='<path d="M32 252l6-10 6 10z" fill="#56dfcb"/><text x="54" y="257" fill="#bce0dc" font-size="10">列車前端</text>';
 if(s.target&&s.distance>5000)html+=`<text x="65" y="16" fill="${s.target.stop_enabled===false?'#73db88':'#66c4ef'}" font-size="11">${s.target.stop_enabled===false?'過':'停'} ${escapeHTML(s.target.name.slice(0,7))} ${Math.round(s.distance)} m ↑</text>`;
 const assist=!classicMode&&s.game_mode!=='classic'?s.assistance:null;
 if(assist?.active&&assist.brake_in_m>=0&&assist.brake_in_m<=5000){const y=240-assist.brake_in_m/5000*220;html+=`<g class="assistRadarMarker"><title>建議制動點：前方 ${Math.round(assist.brake_in_m)} m</title><path d="M23 ${y}H49" stroke="#ff9d85" stroke-width="2" stroke-dasharray="3 2"/><text x="17" y="${y+4}" fill="#ff9d85" font-size="10">B</text></g>`;}
 $('radar').innerHTML=html;
}

function renderTrainSpecs(){const t=state.train;if(!t.curve)return;const c=t.curve;const rows=[['車型／編組',t.name],['保安建議／遊戲支援',(t.recommended_safety||'由工坊設定')+'／'+(t.safety_systems||['ATS-S','ATS-P','ATC','ATP']).join('、')],['全長',t.length+' m'],['彎道分組半徑分界',state.curve_group_boundaries_m?state.curve_group_boundaries_m.map(r=>Number(r.toFixed(2)).toLocaleString('zh-TW',{maximumFractionDigits:2})).join(' / ')+' m（由小至大，四級）':'—'],['營運最高速度',t.operating_max_kmh+' km/h'],['理論最高速度',(t.theoretical_max_kmh??t.operating_max_kmh)+' km/h'],['P 檔上限',t.power_notch_limits_kmh?.length?t.power_notch_limits_kmh.map((v,i)=>'P'+(i+1)+' '+v).join(' · ')+' km/h':'—'],['起動加速度',t.acceleration_mps2.toFixed(3)+' m/s²'],['常用全煞車',t.service_brake_mps2+' m/s²'],['緊急煞車',t.emergency_brake_mps2+' m/s²'],['傾斜系統',c.tilt_system+'／'+(c.tilt_enabled?c.max_tilt_deg+'°':'關閉')],['事故門檻（遊戲設定）',t.derailment?`區段限速 × ${t.derailment.limit_ratio} 或 ＋${t.derailment.minimum_excess_kmh} km/h 取較高；再以營運上限 × ${t.derailment.absolute_speed_ratio} 封頂`:'—'],['曲線舒適／未平衡上限',c.comfort_lateral_mps2+' / '+c.max_unbalanced_mps2+' m/s²（模擬）']];$('trainSpecs').innerHTML='<dl>'+rows.map(([k,v])=>'<div><dt>'+escapeHTML(k)+'</dt><dd>'+escapeHTML(v)+'</dd></div>').join('')+'</dl><p>'+escapeHTML(t.notes)+'</p>';}

function updatePredictionVisibility(){const hidden=classicMode||state?.game_mode==='classic';$('eta').hidden=hidden;$('eta').textContent=hidden?'':state?.departure?'本站預計出發 '+clock(state.departure.time):('預測 '+clock(state?.predicted_schedule??state?.eta)+' · 等速 '+clock(state?.eta));}
function renderServiceSchedule(){
 const showPrediction=!classicMode&&state.game_mode!=='classic';
 const stops=state.service_stations||[], results=(state.results||[]).slice(state.service_result_offset||0);
 const hasOrigin=stops[0]?.arrival==null, current=state.service_index??results.length;
 $('serviceSchedule').innerHTML='<p>'+(state.player_trip?escapeHTML(state.player_trip.day+' · '+state.player_trip.name)+' · ':'')+ (state.service_direction==='backward'?'逆向班次':'順向班次')+' · 第 '+(state.run_number||1)+' 班</p><table class="'+(showPrediction?'withPrediction':'withoutPrediction')+'"><thead><tr><th>站名</th><th>類型</th><th>'+ (stops.some(st=>!!st.operational_delay_seconds)?'調整後':'原定')+'</th>'+  (showPrediction?'<th class="predictionOnly">預測</th>':'')+'<th>實際／誤差</th><th>分數</th></tr></thead><tbody id="results">'+stops.map((st,i)=>{
  const origin=hasOrigin&&i===0, idx=i-(hasOrigin?1:0), r=origin?null:results[idx];
  let actual=origin?(state.elapsed>0?'已出發':'準備發車'):idx===current&&!state.done?'待通過／停靠':'待行駛';
  if(r){
   const judgement=r.missed?'漏停':r.passed?'過站':r.time_delta==null?'停妥':r.ontime?'準點':r.time_delta<0?'早到':'晚點';
   actual=judgement+(r.arrival!=null?'<small>'+clock((state.service_start_time??route.start_time)+r.arrival)+'</small>':'');
   if(r.time_delta!=null)actual+='<small>'+(r.time_delta>=0?'晚 ':'早 ')+Math.abs(r.time_delta).toFixed(1)+' s</small>';
   if(!r.missed&&!r.passed&&r.error_cm!=null)actual+='<small>'+(r.error_cm>=0?'超過 ':'未達 ')+Math.abs(r.error_cm).toFixed(1)+' cm</small>';
  }
  return '<tr'+(!origin&&idx===current&&!state.done?' class="currentStation" aria-current="step"':'')+'><td>'+escapeHTML(st.name)+'</td><td>'+(origin?'起始站':st.stop_enabled===false?'過站':'停站')+'</td><td>'+clock((state.service_start_time??route.start_time)+(st.operational_arrival??st.scheduled_arrival??st.arrival??0))+(!!st.operational_delay_seconds?'<small>原定 '+clock((state.service_start_time??route.start_time)+(st.scheduled_arrival??st.arrival??0))+(st.operational_delay_seconds<0?' · 事件提前 ':' · 事件順延 ')+Math.round(Math.abs(st.operational_delay_seconds))+' s</small>':'')+(state.environment?.enabled&&!origin&&st.stop_enabled!==false&&st.planned_dwell!=null?'<small>停留 '+st.planned_dwell+' s'+(st.planned_passengers!=null?' · 預估 '+st.planned_passengers+' 人':'')+'</small>':'')+'</td>'+(showPrediction?'<td class="predictionOnly">'+(origin?'—':clock((state.service_start_time??route.start_time)+(r?.predicted_arrival??st.predicted_arrival??st.arrival??0)))+'</td>':'')+'<td>'+actual+'</td><td>'+(r?.score??'—')+'</td></tr>';
 }).join('')+'</tbody></table>';
}

function updateAssistance(s){
 const a=!classicMode&&s.game_mode!=='classic'?s.assistance:null, panel=$('drivingAssist');
 panel.hidden=!a;if(!a){$('brakeCurve').innerHTML='';return;}
 panel.dataset.status=a.status;$('assistMessage').textContent=a.message;
 const fields=['assistSpeed','assistNotch','assistTarget','assistPoint','assistMargin','assistError'];
 if(!a.active){fields.forEach(id=>$(id).textContent='—');$('brakeCurve').innerHTML='';return;}
 $('assistSpeed').textContent=a.allowed_speed_kmh.toFixed(1)+' km/h';
 $('assistNotch').textContent=a.recommended_notch?'B'+a.recommended_notch:a.status==='prepare'?'N / 惰行':'依限速操作';
 $('assistTarget').textContent=a.target?a.target.name+' · '+Math.round(a.target.distance)+' m':'前方限速';
 $('assistPoint').textContent=a.needs_reduction===false?'目前速度無須制動':a.brake_in_m==null?'範圍內無可用制動點':a.brake_in_m>0?'前方 '+Math.round(a.brake_in_m)+' m':'已到制動點'+(a.brake_in_m<0?'（已越過 '+Math.round(-a.brake_in_m)+' m）':'');
 $('assistMargin').textContent=a.full_brake_margin_m==null?'—':(a.full_brake_margin_m<0?'不足 ':'剩餘 ')+Math.round(Math.abs(a.full_brake_margin_m))+' m';
 $('assistPredictionLabel').textContent=(a.prediction_current?'目前 B':'若現在 B')+a.prediction_notch+' 停車誤差';
 $('assistError').textContent=a.stop_error_m==null?'預測範圍內無停車點':a.stop_station+' · '+(a.stop_error_m>=0?'超過 ':'未達 ')+Math.abs(a.stop_error_m).toFixed(1)+' m';
 const points=a.curve||[];if(!points.length){$('brakeCurve').innerHTML='';return;}
 const end=Math.max(1,a.curve_distance_m), max=Math.max(20,s.speed,...points.map(p=>p.speed))*1.12;
 const x=d=>36+Math.min(end,Math.max(0,d))/end*292, y=v=>126-Math.min(max,Math.max(0,v))/max*100;
 const path=points.map((p,i)=>(i?'L':'M')+x(p.distance).toFixed(1)+' '+y(p.speed).toFixed(1)).join(' ');
 let svg='<title>前方 B6 煞車曲線與目前車速，僅提供駕駛建議</title><path d="M36 20V126H328" fill="none" stroke="#57727d"/>';
 for(const ratio of [0,.5,1]){const v=max*ratio;svg+=`<text x="30" y="${y(v)+4}" text-anchor="end" fill="#91aebb" font-size="10">${Math.round(v)}</text>`;}
 svg+=`<text x="36" y="145" fill="#91aebb" font-size="10">0 m</text><text x="328" y="145" text-anchor="end" fill="#91aebb" font-size="10">${Math.round(end)} m</text><text x="36" y="12" fill="#91aebb" font-size="10">km/h</text><path d="${path}" fill="none" stroke="#55dfd0" stroke-width="2.5"/><circle cx="36" cy="${y(s.speed)}" r="4" fill="${s.speed>a.allowed_speed_kmh+.5?'#ff9d85':'#fff'}"/>`;
 if(a.brake_in_m>=0&&a.brake_in_m<=end)svg+=`<path d="M${x(a.brake_in_m)} 20V126" stroke="#ffca72" stroke-dasharray="3 4"/><text x="${Math.min(292,x(a.brake_in_m)+4)}" y="27" fill="#ffca72" font-size="10">制動</text>`;
 $('brakeCurve').innerHTML=svg;
}

function renderStartStations(){const all=[...(route.start_station?[{...route.start_station,station_id:-1}]:[]),...route.stations.map((s,i)=>({...s,station_id:i}))].sort((a,b)=>a.center-b.center);if(state.service_direction==='backward')all.reverse();const lastStop=all.findLastIndex(s=>s.stop_enabled!==false);const eligible=all.slice(0,Math.max(0,lastStop));$('startStation').innerHTML=eligible.map(s=>`<option value="${s.station_id}">${escapeHTML(s.name)}</option>`).join('');if(state.start_station_id!=null)$('startStation').value=String(state.start_station_id);$('startFromStation').disabled=!eligible.length||!!state.mission;}
$('startFromStation').onclick=async()=>{if(!confirm('從選取站重新開始，清除本次成績並重新計算後續時刻？'))return;try{accept(await api('load',{route,train:$('train').value,start_station:+$('startStation').value}));toast('已從選取站準備發車，按 P 開始')}catch(e){toast(e.message)}};
for(const [id,action] of [['turnbackService','turnback'],['nextLap','lap']])$(id).onclick=async()=>{try{accept(await api('continue',{action}));toast(state.message)}catch(e){toast(e.message)}};
