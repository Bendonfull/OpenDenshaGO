'use strict';
(() => {
 const picker=$('tripPicker'), mode=$('tripMode'), days=$('tripDay'), dir=$('tripDirection'),
       scope=$('tripScope'), type=$('tripType'), query=$('tripFind'), row=$('tripRow'), time=$('start_time');
 let items=[], active=null, previous=null;
 const published=()=>!picker.hidden && mode.value==='published';
 const text=t=>String(t).normalize('NFKC').toLowerCase().replace(/\s/g,'');
 const fmt=m=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0');
 function show(){
  active=items.find(x=>x.key===row.value);
  $('tripStart').disabled=!active;
  time.disabled=published();
  time.value=published()&&active?fmt(active.minutes%1440)+':00':clock(draft.start_time??28800);
  $('tripCalls').replaceChildren();
  $('tripTitle').textContent=active?
    active.title+'　·　停靠 '+(active.stops.length-1)+' 站　·　通過 '+active.pass+' 站':
    '查無相符班次，請調整搜尋條件';
  $('tripNote').textContent=active?(active.timed?(draft.traffic.weekday.note?.includes('到發同分鐘')?'各站依序顯示到站與發車時分。同分鐘到發以停留 30 秒模擬，通過站由遊戲估算。':draft.traffic.weekday.note?.includes('末段')?'各站顯示發車時間，終到依同車種末段時分推估。':'顯示已收錄的發車或到站時分，缺漏與通過時分依路線估算。'):'依班表發車，沿線時分由遊戲估算。'):'';
  if(active?.timed && draft.running_times) $('tripNote').textContent='以下為原班表時分。N700S 依區間行駛時間補算秒數與通過時刻，停靠至少 30 秒。實際排程請看本班次時刻表。';
  if(active?.partner)$('tripNote').textContent+='　與 '+active.partner+' 併結，共線區間只派一列車。';
  if(active)for(const label of active.stops){
   const el=document.createElement('span');el.textContent=label;$('tripCalls').append(el);
  }
 }
 function filter(keep=row.value){
  const search=text(query.value);
  const matches=items.filter(x=>inScope(x,scope.value)&&(!type.value||x.type===type.value)&&(!search||x.search.includes(search)));
  row.replaceChildren(...matches.map(x=>new Option(x.brief,x.key)));
  if(matches.some(x=>x.key===keep))row.value=keep;
  row.disabled=!matches.length;
  show();
 }
 function inScope(x,v){
  if(!v)return true;
  if(v==='partial')return x.partial;
  if(v==='full')return !x.partial;
  if(v.startsWith('via:'))return x.via===v.slice(4);
  return x.range===v;
 }
 function scopes(el,rows){
  const pairs=new Map(),lines=new Map();
  for(const x of rows)if(x.via)lines.set(x.via,(lines.get(x.via)||0)+1);
  let count=0;
  for(const x of rows)if(x.partial){
   count++;
   if(!pairs.has(x.range))pairs.set(x.range,{name:x.ends,n:0});
   pairs.get(x.range).n++;
  }
  const entries=[new Option('全部區間（'+rows.length+'）','')];
  if(count<rows.length)entries.push(new Option('全程（'+(rows.length-count)+'）','full'));
  if(count)entries.push(new Option('部分區間（'+count+'）','partial'));
  for(const [name,n] of lines)entries.push(new Option(name+'（'+n+'）','via:'+name));
  for(const [id,p] of pairs)entries.push(new Option(p.name+'（'+p.n+'）',id));
  el.replaceChildren(...entries);el.disabled=!count&&!lines.size;el.value='';
 }
 function services(draft,t,side){
  const pts=[draft.start_station,...draft.stations].sort((a,b)=>a.center-b.center);
  const ids=new Map(pts.map((s,i)=>[s.id,i]));
  const names=new Map((t[side]||[]).map((r,i)=>[t.keys?.[side]?.[i]??(Array.isArray(r)?r[0]:r),Array.isArray(r)?r[1]:t.labels?.[side]?.[i]]));
  const partners=new Map(),variants=new Set();
  for(const [a,b] of Object.entries(t.variants?.[side]||{})){variants.add(a);variants.add(b)}
  for(const [a,b] of Object.entries(t.coupled?.[side]||{})){
   partners.set(a,names.get(b));partners.set(b,names.get(a));
  }
  return (t[side]||[]).map((r,i)=>{
   const timed=Array.isArray(r), stamp=timed?r[0]:r, [h,m]=stamp.split(':').map(Number);
   const key=t.keys?.[side]?.[i]??stamp;
   const name=timed?r[1]:t.labels?.[side]?.[i]||'普通';
   const kind=t.types?.[side]?.[i]||name.split(/[0-9 ]/)[0]||'普通';
   const spec=t.edits?.[side]?.[key]||t.defaults?.[side]?.[key]||{};
   const pair=spec.section||['',''];
   const a=pair[0]?ids.get(pair[0]):0,b=pair[1]?ids.get(pair[1]):pts.length-1;
   if(a==null||b==null||a>=b)return null;
   const path=pts.slice(a,b+1);if(side==='backward')path.reverse();
   const calls=new Map(timed?r[2].map(([k,arr,dep])=>[t.ids[k],dep??arr]):[]);
   const chosen=path.filter((st,j)=>{
    if(!j||j===path.length-1)return true;
    switch(spec.pattern){
     case 'express':return false;
     case 'route':return st.stop_enabled!==false;
     case 'custom':return spec.stops?.includes(st.id);
     case 'all':return true;
     default:return !calls.size||calls.has(st.id);
    }
   });
   const minutes=calls.get(path[0].id)??h*60+m;
   const partial=a!==0||b!==pts.length-1,range=a+'-'+b,ends=path[0].name+' → '+path.at(-1).name;
   const via=t.shared?.[side]?.[key]||'',partner=partners.get(key)||'';
   const km=(Math.abs(path[0].center-path.at(-1).center)/1000).toFixed(1);
   const brief=fmt(minutes)+'　'+name+'　'+ends;
   const title=brief+(via?'　· '+via:'')+(partial?'　〔區間〕':'')+(variants.has(key)?'〔擇日運行〕':'');
   const labels=new Map(timed?r[2].map(([k,arr,dep])=>[t.ids[k],arr!=null&&dep!=null?fmt(arr)+' → '+fmt(dep):fmt(dep??arr)]):[]);
   const stops=chosen.map((s,j)=>s.name+(!j?' '+fmt(minutes):!spec.pattern&&labels.has(s.id)?' '+labels.get(s.id):''));
   return {key,minutes,path,chosen,type:kind,title,brief,km,partial,range,ends,partner,via,stops,pass:path.length-stops.length,timed:timed&&!spec.pattern,search:text(title+kind+stops.join(' '))};
  }).filter(Boolean);
 }
 function fill(){
  if(!draft)return;
  const cfg=draft.traffic, t=cfg?.weekday, side=$('aiDirection').value||'forward';
  picker.hidden=!t||!draft.start_station||!(t.forward?.length||t.backward?.length);
  if(picker.hidden){time.disabled=false;mode.value='custom';active=null;previous=null;return}
  const different=previous!==t||dir.value!==side;
  if(different){query.value='';previous=t}
  dir.value=side;
  const options=[t,...(cfg.alternate_days||[])];
  days.replaceChildren(...options.map((v,i)=>new Option(v.day||'平日',String(i))));
  days.disabled=options.length<2;
  $('tripOptions').hidden=!published();
  if(!published()){time.disabled=false;time.value=clock(draft.start_time??28800);return}
  items=services(draft,t,side);
  const prevScope=scope.value;scopes(scope,items);if(!different&&[...scope.options].some(x=>x.value===prevScope))scope.value=prevScope;
  const old=type.value;
  type.replaceChildren(new Option('全部車種（'+items.length+'）',''),...[...new Set(items.map(x=>x.type))].map(k=>new Option(k,k)));
  if(items.some(x=>x.type===old))type.value=old;
  filter(different?'':row.value);
 }
 days.onchange=()=>{
  const other=$('aiDay');if(other){other.value=days.value;other.onchange()}
 };
 dir.onchange=()=>{
  $('aiDirection').value=dir.value;query.value='';row.replaceChildren();window.TrafficUI.fill();
 };
 mode.onchange=fill;
 scope.onchange=type.onchange=()=>filter();query.oninput=()=>filter();row.onchange=show;
 $('tripStart').onclick=()=>$('apply').click();
 window.TripPicker={services,scopes,inScope,fill,reset(){previous=null;mode.value='custom';active=null;row.replaceChildren();type.replaceChildren();query.value='';time.disabled=false},
  choice(){
   if(!published())return null;
   if(!active)throw Error('請選擇有效車次，或改用自訂時間');
   return {day:draft.traffic.weekday.day||'平日',direction:dir.value,key:active.key};
  }};
})();
