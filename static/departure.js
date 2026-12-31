'use strict';
(()=>{
 const menu=$('departure'),val=k=>$(k).value,put=(k,v)=>$(k).textContent=v;
 const options=(k,rows)=>$(k).replaceChildren(...rows.map(([value,title])=>new Option(title,value)));
 const levels={normal:[90,120],hard:[60,75],expert:[30,45],master:[15,25],precise:[5,10]};
 const palette=['#6ee3cf','#7db2ff','#f3c26c','#ff8886','#ce9dfd','#90d983','#ff99cb'];
 const regionOf=r=>!r||r.data?'local':['metro','c341','krtc','hsr'].includes(r.train)?'tw':'jp';
 const short=s=>s.startsWith('台灣高鐵西部走廊') || s==='台灣高鐵 南港至左營 簡化版'?routeTitle(s):routeTitle(s).replace(/[（(].*$/,'').replace(/_(?:一圈|含.*|.*至.*)$/,'').replaceAll('_',' ').replace(' 簡化版','');
 let lines=[],region='all',selected,line,tables=[],items=[],active,generation=0,busy=false;
 function hint(s,error=false){put('qHint',s);$('qHint').classList.toggle('error',error)}
 function list(){
  const box=$('qLines');box.replaceChildren();
  for(const b of $('qTabs').children)b.setAttribute('aria-pressed',b.dataset.region===region);
  lines.forEach((r,i)=>{
   const area=regionOf(r);if(region!=='all'&&area!==region)return;
   const button=document.createElement('button');
   button.style.setProperty('--lineColor',palette[i%palette.length]);
   button.setAttribute('aria-pressed',r===selected);button.title=routeTitle(r.title);
   button.innerHTML='<i></i><div><b>'+escapeHTML(short(r.title))+'</b><span>'+escapeHTML(r.start+' → '+r.end)+'　·　'+r.km+' km</span></div><em>'+({jp:'JP',tw:'TW',local:'JSON'})[area]+'</em>';
   const title=short(r.title), split=title.indexOf('（2027年');
   if(split>0){
    const text=button.querySelector('b'),date=document.createElement('small');
    text.textContent=title.slice(0,split);date.textContent=title.slice(split);
    date.className='qEdition';text.append(date);
   }
   button.onclick=()=>pick(r);box.append(button);
  });
  put('qCount',box.childElementCount+' 條');
 }
 function vehicle(id){
  options('qTrain',Object.entries(trains).map(([k,t])=>[k,t.name]));
  $('qTrain').value=Object.hasOwn(trains,id)?id:Object.keys(trains)[0];paint();
 }
 function paint(){
  const t=trains[val('qTrain')];
  const speed=operation()==='test'?'理論上限 '+t.theoretical_max_kmh:t.vmax;
  put('qStats',t.model+'　/　'+t.cars+' 節　·　'+speed+' km/h');
  Garage.paint($('qArt'),t);
 }
 async function pick(r){
  const n=++generation;
  line=null;selected=r;list();$('qStart').disabled=true;
  document.querySelector('.q-config').inert=true;
  hint('載入路線與班表…');
  try{
   const data=r.data||await api('route-file?file='+encodeURIComponent(r.file));
   if(n!==generation)return;
   line=data;tables=[data.traffic?.weekday,...(data.traffic?.alternate_days||[])].filter(Boolean);
   put('qName',short(r.title));put('qMeta','');
   options('qDir',[['forward',r.start+' → '+r.end],...(data.start_station?[['backward',r.end+' → '+r.start]]:[])]);
   $('qClock').value=clock(data.start_time??28800);$('qDay').replaceChildren();
   $('qLoad').value='';$('qChance').value=data.operational_events?.probability_percent??10;
   $('qOperation').disabled=!data.start_station;
   if(!data.start_station)$('qOperation').value='';
   vehicle(r.train);days();document.querySelector('.q-config').inert=false;
  }catch(e){if(n===generation){line=null;$('qStart').disabled=true;hint('無法載入路線　'+e.message,true)}}
 }
 function days(){
  if(!line)return;
  const prev=val('qDay'),side=val('qDir');
  const choices=tables.map((t,i)=>[String(i),t.day||'平日']).filter(([i])=>line.start_station&&tables[i][side]?.length);
  options('qDay',operation()&&choices.length?choices:[...choices,['custom','自訂時間']]);
  if((prev==='custom'&&!operation())||choices.some(([i])=>i===prev))$('qDay').value=prev;
  put('qEnds',side==='forward'?selected.start+'　→　'+selected.end:selected.end+'　→　'+selected.start);
  fill();
 }
 const custom=()=>val('qDay')==='custom';
 const operation=()=>val('qOperation');
 const emptyRun=()=>['transfer','test'].includes(operation());
 const automatic=()=>operation()==='extra'&&val('qPattern')==='auto'&&!custom();
 let points=[],calls=new Set(),reference;
 const second=v=>v?v.split(':').reduce((n,x,i)=>n+(+x)*[3600,60,1][i],0):NaN;
 const morning=()=>{
  const t=tables[val('qDay')];
  const times=['forward','backward'].flatMap(k=>(t?.[k]||[]).map(r=>second(Array.isArray(r)?r[0]:r))).filter(x=>x>=14400&&x<43200);
  return times.length?Math.min(...times):21600;
 };
 function setBounds(a,b){
  options('qFrom',points.slice(0,-1).map((s,i)=>[i,s.name]));
  $('qFrom').value=String(a);setEnd(b);
 }
 function setEnd(b){
  const a=+val('qFrom');
  options('qTo',points.slice(a+1).map((s,i)=>[a+1+i,s.name]));
  $('qTo').value=String(b>a?b:points.length-1);
  drawCalls();
 }
 function drawCalls(){
  const box=$('qCalls');box.replaceChildren();
  if(operation()!=='extra'||automatic())return;
  for(let i=+val('qFrom')+1;i<+val('qTo');i++){
   const el=document.createElement('label'),input=document.createElement('input');
   input.type='checkbox';input.checked=calls.has(i);
   input.onchange=()=>{if(input.checked)calls.add(i);else calls.delete(i);show()};
   el.append(input,document.createTextNode(points[i].name));box.append(el);
  }
  if(!box.childElementCount)box.textContent='相鄰兩站，途中直達';
 }
 function controls(){
  const op=operation(),extra=op==='extra',auto=automatic(),hide=!!op&&!auto;
  $('qSpecial').hidden=!op;$('qPatternLabel').hidden=!extra;$('qPattern').disabled=custom();
  $('qRule').hidden=extra;$('qBounds').hidden=!hide;$('qManual').hidden=!extra||auto;
  $('qSearch').hidden=hide;$('qTripLabel').hidden=$('qScopeLabel').hidden=hide||custom();
  $('qTimeLabel').hidden=!!op||!custom();put('qTripRole',extra?'參考班次':'發車班次');
  for(const [id,v] of Object.entries({qAI:'off',qDemand:'none',qEvents:'off',qLevel:''})){
   const el=$(id);
   if(emptyRun()&&!el.disabled){el.dataset.previous=el.value;el.value=v}
   if(!emptyRun()&&el.disabled){el.value=el.dataset.previous||'';delete el.dataset.previous}
   el.disabled=emptyRun();
  }
 }
 function specialView(ref){
  const op=operation(),auto=automatic(),p=selected.night||{speed:65,dwell:{}};
  if(auto&&!ref)return;
  if(auto&&reference!==ref){
   reference=ref;
   const a=points.indexOf(ref.path[0]),b=points.indexOf(ref.path.at(-1));
   calls=new Set(ref.chosen.map(st=>points.indexOf(st)));
   setBounds(a,b);
   const next=Math.min(ref.minutes+10,...items.filter(x=>x.path[0]===ref.path[0]&&x.minutes>ref.minutes).map(x=>x.minutes));
   $('qDeparture').value=clock((ref.minutes+next)*30);
  }
  const a=+val('qFrom'),b=+val('qTo'),d=second(val('qDeparture'));
  const stops=[points[a].name],middle=[],end=points[b];
  let note='',rule='';
  if(op==='extra'){
   for(let i=a+1;i<b;i++)if(calls.has(i))middle.push(points[i].name);
   note=auto?'自動帶入參考班次的區間與停站，另排發車時間。原班次照常行駛。':'起訖站固定停靠，可勾選中途站。其餘班次依所選班表調度。';
  }else if(op==='night'){
   const cap=Math.min(p.speed,line.global_limit||400,trains[val('qTrain')].vmax);
   for(let i=a+1;i<b;i++){const n=points[i].name;if(p.dwell[n])middle.push(n+' · '+p.dwell[n]+' 秒')}
   if(!middle.length&&b-a>=3)middle.push(points[Math.floor((a+b)/2)].name+' · 60 秒');
   rule='夜行上限 '+cap+' km/h';
   note='模擬夜行班次，20:00 至翌日 04:59 發車。主要站停留較久，必要時延長上下客時間。';
  }else if(op==='transfer'){
   rule='首班 '+clock(morning());note='午夜後空車直達，須在雙向最早首班發車前停妥。空車任務免開門。';
  }else{
   rule='空車直達 · 計時';note='20:00 至翌日 04:59 發車。以車輛理論最高速度為上限，彎道、坡度、牽引力、號誌與制動仍會影響實際速度。終點停妥即結算。';
  }
  put('qRule',rule);
  stops.push(...middle,end.name);
  const ends=points[a].name+' → '+end.name;
  const error=!Number.isFinite(d)?'請選擇發車時間':op==='transfer'&&d>=morning()?'請於午夜至首班發車前出發':['night','test'].includes(op)&&d>=18000&&d<72000?'請於 20:00 至翌日 04:59 發車':'';
  const choice={special:op,start:a,end:b,departure:d,direction:val('qDir'),day:tables[val('qDay')]?.day||'平日'};
  if(auto)choice.template=ref.key;
  else if(op==='extra')choice.stops=[...calls].filter(i=>i>a&&i<b);
  const title=val('qDeparture')+'　'+$('qOperation').selectedOptions[0].text+'　'+ends;
  return {choice,title,ends,stops,pass:b-a+1-stops.length,partial:true,km:(Math.abs(points[a].center-end.center)/1000).toFixed(1),note,error};
 }
 function fill(){
  if(!line)return;
  const side=val('qDir'),manual=custom();
  $('qTimeLabel').hidden=!manual;$('qTripLabel').hidden=manual;
  $('qFind').disabled=$('qType').disabled=manual;$('qFind').value='';
  items=manual?[]:TripPicker.services(line,tables[val('qDay')],side);
  $('qScopeLabel').hidden=manual;TripPicker.scopes($('qScope'),items);
  options('qType',[['',manual?'依路線停站':'全部車種（'+items.length+'）'],...[...new Set(items.map(x=>x.type))].map(v=>[v,v])]);
  if(operation()){
   points=[line.start_station,...line.stations].sort((a,b)=>a.center-b.center);
   if(side==='backward')points.reverse();
   reference=null;
   calls=new Set(points.map((s,i)=>s.stop_enabled===false?-1:i));setBounds(0,points.length-1);
   if(manual)$('qPattern').value='manual';
   $('qDeparture').value=({night:'22:30:00',transfer:'00:00:00',test:'01:00:00',extra:'08:15:00'})[operation()];
  }
  controls();
  filter(val('qTrain')==='n700s'&&side==='forward'?'08:12':'');
 }
 function filter(keep=val('qTrip')){
  const find=val('qFind').normalize('NFKC').toLowerCase().replace(/\s/g,'');
  const rows=items.filter(x=>TripPicker.inScope(x,val('qScope'))&&(!val('qType')||x.type===val('qType'))&&x.search.includes(find));
  options('qTrip',rows.map(x=>[x.key,x.brief]));
  if(rows.some(x=>x.key===keep))$('qTrip').value=keep;
  show();
 }
 function show(){
  if(!line)return;
  const manual=custom(),clock=val('qClock');
  active=items.find(x=>x.key===val('qTrip'));
  if(operation())active=specialView(active);
  else if(manual&&clock){
   const all=[line.start_station,...line.stations].filter(Boolean);
   if(val('qDir')==='backward')all.reverse();
   const stops=all.filter((s,i)=>s.stop_enabled!==false||!i||i===all.length-1).map(s=>s.name);
   active={title:clock+'　'+$('qDir').selectedOptions[0].text,stops,pass:all.length-stops.length};
  }
  $('qChance').disabled=emptyRun()||!['single','multi'].includes(val('qEvents'));
  $('qLoad').disabled=emptyRun()||val('qDemand')==='none';
  $('qStart').disabled=busy||!active||!!active.error;
  put('qMeta',(selected.title.includes('2027年3月15日起')?'第一階段預告班表　':'')+(active?.partial?active.km+' km　 /　'+(active.stops.length+active.pass)+' 站':selected.km+' km　 /　'+selected.stations+' 站')+'　 /　'+(line.gauge_mm||1435)+' mm');
  put('qEnds',active?.ends||(val('qDir')==='forward'?selected.start+'　→　'+selected.end:selected.end+'　→　'+selected.start));
  put('qSummary',active?.title||'請選擇發車時間或班次');
  put('qService',active?'停靠 '+active.stops.length+' 站（含起站）　·　通過 '+active.pass+' 站':'無符合的班次');
  const [early,late]=levels[val('qLevel')]||[line.early??30,line.late??30];
  put('qTolerance',emptyRun()?'中途不停站　/　終點自動結算':'容許早到 '+early+' 秒　/　晚到 '+late+' 秒');
  const box=$('qStops');box.replaceChildren();
  for(const label of active?.stops||[]){const el=document.createElement('span');el.textContent=label;box.append(el)}
  box.scrollLeft=0;
  if(active?.choice){hint(active.error||active.note,!!active.error);return}
  hint(!active?'請調整班次或搜尋條件':active.partner?'與 '+active.partner+' 併結，共線區間只派一列車。':active.timed?'保留班表時分，難度影響準點判定。實際到發以排班結果為準。':'沿線時分依路線與排班設定計算。進入駕駛室後按 P 開始。',!active);
 }
 function request(){
  const r=clone(line),direction=val('qDir'),train=val('qTrain'),mode=val('qMode'),level=val('qLevel');
  const sky=val('qSky'),demand=val('qDemand'),ai=val('qAI'),events=val('qEvents');
  const result={route:r,direction,train,mode};
  if(level&&!emptyRun()){r.schedule_difficulty=level;[r.early,r.late]=levels[level]}
  if(custom()&&!operation()){
   const [h,m,s=0]=val('qClock').split(':').map(Number);r.start_time=h*3600+m*60+s;
   if(level||train!==line.recommended_train)for(const st of r.stations)st.arrival=null;
  }else if(!custom()){
   const day=+val('qDay'),t=tables[day];
   r.traffic.weekday=clone(t);r.traffic.alternate_days=tables.filter((_,i)=>day!==i).map(clone);
   result.player_trip={day:t.day||'平日',direction,key:active.key};
  }
  if(operation())result.player_trip=active.choice;
  if(operation()==='night'&&!demand&&r.environment?.enabled&&r.environment.passengers?.mode==='auto'){
   r.environment.passengers.demand='offpeak';
  }
  if(sky||!emptyRun()&&(demand||val('qLoad')!=='')){
   const env=r.environment??={};env.enabled=true;
   if(sky){
    env.weather_changes=[];env.weather_random={...env.weather_random,enabled:sky==='random'};
    if(sky!=='random')env.weather=sky;
   }
   if(!emptyRun()&&(demand||val('qLoad')!=='')){
    const p=env.passengers??={};p.enabled=demand!=='none';
    if(demand&&p.enabled){p.mode=demand==='fixed'?'fixed':'auto';if(p.mode==='auto')p.demand=demand}
    if(p.enabled&&val('qLoad')!==''){
     p.initial_load_percent=+val('qLoad');p.initial={mode:'fixed',unit:'percent',value:p.initial_load_percent};
    }
   }
  }
  if(ai&&!emptyRun()){
   const cfg=r.traffic??={};cfg.enabled=ai!=='off';cfg.opposing=ai==='both';
   if(cfg.enabled&&cfg.weekday){cfg.mode='weekday';cfg.opposing_mode=cfg.opposing?'weekday':'off'}
   else if(cfg.opposing&&cfg.opposing_mode==='off')cfg.opposing_mode='mirror';
  }
  if(events&&!emptyRun()){
   const config=r.operational_events??={};config.random_enabled=events!=='off';
   if(events==='off')r.event_definitions=[];
   else{config.multi_task=events==='multi';config.probability_percent=+val('qChance')}
  }
  return result;
 }
 function close(){
  menu.hidden=true;document.body.classList.remove('at-departure');
  for(const el of document.querySelectorAll('body > header,body > main'))el.inert=false;
 }
 async function start(){
  if(busy||!active||active.error||!line)return;
  for(const k of ['qLoad','qChance'])if(!$(k).reportValidity())return;
  busy=true;$('qStart').disabled=true;menu.inert=true;
  try{
   const data=request();
   if($('qAuto').checked){
    if(!consentAuto())return;
    data.autopilot=true;data.agreed=true;
   }
   const j=await api('load',data);
   accept(j,false);setClassic(data.mode==='classic');close();await tab('drive');
   toast((state.autopilot?'已啟動自動駕駛，本班不計分。':'班次已就緒，按 P 開始行駛。')+(state.platform_warnings||[]).join('；'));
  }catch(e){hint(e.message,true)}finally{busy=false;$('qStart').disabled=false;menu.inert=false}
 }
 async function open(){
  if(currentTab==='editor'){await tab('drive');if(currentTab!=='drive')return}
  if(state&&!state.paused)await command('pause');
  $('qAuto').checked=false;
  $('qMode').value=classicMode?'classic':'simple';
  document.body.classList.add('at-departure');menu.hidden=false;
  if(lines.length)return;
  try{
   const catalog=await api('route-menu');lines=catalog.routes;
   lines.sort((a,b)=>Number(b.train==='n700s')-Number(a.train==='n700s'));
   if(lines.length)await pick(lines[0]);else hint('請匯入路線 JSON');
   if(catalog.warnings.length)hint(catalog.warnings.join('　'),true);
  }catch(e){hint(e.message,true)}
 }
 $('qTabs').onclick=e=>{
  const tab=e.target.dataset.region;if(!tab)return;region=tab;list();
  if(tab!=='all'&&regionOf(selected)!==tab)$('qLines').firstChild?.click();
 };
 $('qImport').onclick=()=>$('qFile').click();
 $('qFile').onchange=async e=>{
  const f=e.target.files[0];e.target.value='';if(!f)return;
  try{
   const data=JSON.parse(await f.text()),a=data.start_station,b=data.stations.at(-1);
   if(!b||!Array.isArray(data.segments))throw Error('缺少車站或軌道');
   const r={data,title:String(data.name||f.name),train:data.recommended_train,start:a?.name||'起點',end:b.name,
    stations:data.stations.length+Number(!!a),km:+((b.center-(a?.center||0))/1000).toFixed(1)};
   r.night=lines.find(x=>x.train===r.train&&x.night)?.night;
   region='all';lines.unshift(r);await pick(r);
  }catch(err){hint('路線匯入失敗　'+err.message,true)}
 };
 $('qOperation').onchange=()=>{paint();days()};
 $('qDeparture').oninput=show;
 $('qPattern').onchange=()=>{reference=null;controls();drawCalls();show()};
 $('qFrom').onchange=()=>{setEnd(+val('qTo'));show()};
 $('qTo').onchange=()=>{drawCalls();show()};
 $('qEvery').onclick=()=>{calls=new Set(points.keys());drawCalls();show()};
 $('qDirect').onclick=()=>{calls.clear();drawCalls();show()};
 $('qDir').onchange=days;$('qDay').onchange=fill;$('qTrain').onchange=()=>{paint();show()};
 $('qFind').oninput=$('qScope').onchange=$('qType').onchange=()=>filter();
 for(const id of ['qLevel','qTrip','qDemand','qEvents','qClock'])$(id).onchange=show;
 $('qChance').required=true;
 $('qStart').onclick=start;
 $('qBuild').onclick=()=>Garage.open(val('qTrain'),vehicle);
 $('qExit').onclick=close;$('qWorkshop').onclick=()=>{close();tab('editor')};
 $('qResume').onclick=()=>{close();$('resumeDrive').click()};
 $('openStart').onclick=open;
 window.addEventListener('keydown',e=>{if(!menu.hidden&&$('loadingOverlay').hidden)e.stopPropagation()},true);
 document.addEventListener('focusin',e=>{
  if(!menu.hidden&&$('loadingOverlay').hidden&&!menu.contains(e.target)&&!$('builder').open)$('qExit').focus();
 });
 window.RailStart={open};
})();
