'use strict';
(() => {
 const on=$('aiOn'),count=$('aiCount'),before=$('aiBefore'),interval=$('aiInterval'),block=$('aiBlock');
 const rows=$('aiRows'),status=$('aiStatus'),monitor=$('trafficMonitor');
 const patterns={route:'依路線',all:'各站停車',express:'直達終點',custom:'指定停站'};
 const safe=value=>escapeHTML(String(value??''));
 const stamp=t=>new Date(((Math.round(t)%86400+86400)%86400)*1000).toISOString().slice(11,19);
 const field=(key,caption,value,attrs)=>'<label>'+caption+'<input data-key="'+key+'" value="'+safe(value)+'" '+attrs+'></label>';
 function options(items,current){
  return Object.entries(items).map(([id,name])=>'<option value="'+safe(id)+'" '+(current===id?'selected':'')+'>'+safe(name)+'</option>').join('');
 }
 function services(){return Array.isArray(draft?.traffic?.services)?draft.traffic.services:[];}
 const flags={single_line:$('aiSingle'),opposing:$('aiOpposing'),overtake:$('aiOvertake'),auto_adjust:$('aiAdjust')};
 const result=$('trafficPlan'),note=$('planStatus'),direction=$('aiDirection');
 let serial=0;
 function clear(){
  ++serial;result.replaceChildren();
  const enabled=draft?.traffic?.enabled;
  $('aiCheck').disabled=!enabled;
  note.textContent=enabled?'按「檢查時刻表」查看各站到發、股道與調整秒數。':'啟用 AI 營運後可檢查各車次。';
 }
 function showPlan(plan,page=0){
  const byCenter=new Map();
  const ordered=plan.columns.slice(1).sort((a,b)=>a.cells[0].departure-b.cells[0].departure);
  const cols=[plan.columns[0],...ordered.slice(page*16,page*16+16)].map(c=>{
   const index=new Map();
   for(const r of c.cells){byCenter.set(r.center,r.station);index.set(r.center,r);}
   return {...c,index};
  });
  const time=t=>{
   const x=Math.round(plan.start+t),day=Math.floor(x/86400)-Math.floor(plan.start/86400);
   return (day?(day>0?'+':'')+day+'日 ':'')+stamp(x);
  };
  function cell(r){
   if(!r)return '—';
   const when=r.arrival==null?(r.from_trip?'折返發 ':'始發 ')+time(r.departure):r.finish?'終到 '+time(r.arrival)+' · '+finishes[r.finish]+' '+time(r.departure):r.stop?time(r.arrival)+' → '+time(r.departure):'通過 '+time(r.arrival);
   return when+'<small>'+(r.from_trip?'接續 '+safe(r.from_trip)+' · ':'')+(r.platform?safe(r.platform)+' 月台 · ':'')+safe(r.track||'正線')+(r.arrival!=null&&r.stop?' · 停 '+Math.round(r.departure-r.arrival)+' 秒':'')+
    (r.run_delay?' <b>'+(plan.adjust?'':'建議')+(r.stop?'到站':'通過')+(r.run_delay<0?'提前 ':'順延 ')+Math.abs(r.run_delay)+' 秒 · '+safe(r.reason)+'</b>':'')+
    (r.extra?' <b>'+(plan.adjust?'已加':'建議加')+r.extra+' 秒 · '+safe(r.reason)+'</b>':'')+'</small>';
  }
  const n=plan.changes.length;
  note.textContent=(n?'發現 '+n+' 處需調整，'+(plan.adjust?'已自動排入':'僅提示，未套用'):'未發現時刻衝突')+'　'+plan.notes.join('　');
  const head=cols.map(c=>'<th class="'+(c.player?'own':c.opposing?'opposite':'')+'">'+safe(c.name)+'</th>').join('');
  result.innerHTML='<div class="planScroll"><table><thead><tr><th>站名 · 到 → 發</th>'+head+'</tr></thead><tbody>'+
   [...byCenter].sort(([a],[b])=>a-b).map(([x,name])=>'<tr><th>'+safe(name)+'</th>'+
    cols.map(c=>'<td class="'+(c.player?'own':c.opposing?'opposite':'')+'">'+cell(c.index.get(x))+'</td>').join('')+'</tr>').join('')+
   '</tbody></table></div>';
  pager(result,page,ordered.length,16,n=>showPlan(plan,n));
 }
 async function check(){
  if(!draft?.traffic?.enabled||typeof api!=='function')return;
  const ticket=++serial;
  result.replaceChildren();note.textContent='正在計算雙向班次與月台占用…';
  try{
   const plan=await api('traffic-plan',{route:draft,player_trip:window.TripPicker?.choice(),train:workshopTrainId(),direction:direction.value,mode:typeof classicMode!=='undefined'&&classicMode?'classic':'simple'},{quiet:true});
   if(ticket===serial)showPlan(plan);
  }catch(e){if(ticket===serial)note.textContent=e.message;}
 }
 $('aiCheck').onclick=check;
 direction.onchange=()=>{fill();check();};
 for(const [key,box] of Object.entries(flags))box.onchange=()=>{change(()=>config()[key]=box.checked);summary();};
 let internal=false,last;
 function change(fn){
  clear();internal=true;
  try{if(mutate(fn)){window.TripPicker?.fill();void window.saveWorkshopDraft?.();}}finally{internal=false;}
 }
 function config(){return draft.traffic??={enabled:false,services:[],block_m:400};}
 const source=$('aiSource'),reverseMode=$('aiReverseMode'),backRows=$('aiReverseRows');
 const backCount=$('aiReverseCount'),first=$('aiReverseFirst'),gap=$('aiReverseGap');
 const repeatTrain=$('aiRepeatTrain'),repeatPattern=$('aiRepeatPattern');
 const backs=()=>draft.traffic?.opposite_services||[];
 const pages=[0,0];
 function pager(el,page,total,step,go){
  if(total<=step)return;
  const nav=document.createElement('div');nav.className='trafficPager';
  const button=(label,index,disabled)=>{
   const b=document.createElement('button');b.type='button';b.textContent=label;b.disabled=disabled;
   b.onclick=()=>go(index);nav.append(b);
  };
  button('上一頁',page-1,page===0);
  nav.append(document.createTextNode((page*step+1)+'–'+Math.min(total,(page+1)*step)+' ／ '+total+' 班'));
  button('下一頁',page+1,(page+1)*step>=total);
  if(total>step*3){button('首頁',0,!page);button('末頁',Math.floor((total-1)/step),(page+1)*step>=total);}
  el.prepend(nav);
 }
 function summary(){
  clear();
  const table=draft.traffic?.weekday,rev=flags.opposing.checked;
  const forward=direction.value!=='backward';
  const n=services().length;
  const day=table?.day||'平日';
  const f=source.value==='weekday'?day+' '+(table?.[forward?'forward':'backward']?.length||0)+' 班':n+' 班';
  const r=rev?({weekday:day+' '+(table?.[forward?'backward':'forward']?.length||0)+' 班',manual:backs().length+' 班',mirror:'依同向',
   continuous:'每 '+(draft.traffic?.continuous?.interval??300)+' 秒持續發車'})[reverseMode.value]:'關閉';
  status.textContent=on.checked?'同向 '+f+'　／　對向 '+r:'單車模式 · 保留排班設定';
  status.classList.toggle('live',on.checked);
  $('aiManual').hidden=source.value!=='manual';
  reverseMode.disabled=!rev;
  $('aiIndependent').hidden=!rev||!['manual','continuous'].includes(reverseMode.value);
  $('aiEdition').hidden=!table||(source.value!=='weekday'&&(!rev||reverseMode.value!=='weekday'));
  drawPublished(false);drawPublished(true);drawRepeat();
  const repeat=reverseMode.value==='continuous';
  $('aiRepeat').hidden=!repeat;
  for(const el of [backRows,$('aiGenerateReverse'),$('aiReverseCountLabel')])el.hidden=repeat;
 }
 const finishes={clear:'終到出清',turnback:'折返原站',siding:'待避後出清'};
 const isBack=reverse=>(direction.value==='backward')!==reverse;
 const sideName=reverse=>isBack(reverse)?'backward':'forward';
 function linePoints(reverse){
  const pts=[draft.start_station||{id:'',name:'路線起點'},...(draft.stations||[])];
  return isBack(reverse)?pts.reverse():pts;
 }
 function limits(a,reverse,pts){
  const pair=a.section?[...a.section]:['',''];
  if(isBack(reverse))pair.reverse();
  const index=(id,d)=>id?pts.findIndex(st=>st.id===id):d;
  return [index(pair[0],0),index(pair[1],pts.length-1)];
 }
 function sectionEditor(host,a,reverse,save,pattern=false){
  const pts=linePoints(reverse);
  if(pts.length<2)return;
  const [start,end]=limits(a,reverse,pts);
  const valid=start>=0&&start<end&&end<pts.length;
  const panel=document.createElement('div');
  panel.className='serviceSection';
  const sel=(key,label,html)=>'<label>'+label+'<select data-section="'+key+'">'+html+'</select></label>';
  function choices(side){
   const current=side?end:start;
   return (current<0?'<option value="" disabled selected>請重選</option>':'')+
    pts.map((st,i)=>'<option value="'+safe(st.id)+'" '+(i===current?'selected ':'')+
     ((side?i===0:i===pts.length-1)?'disabled':'')+'>'+String(i+1).padStart(2,'0')+' '+safe(st.name)+'</option>').join('');
  }
  const finish=a.finish||'clear';
  panel.innerHTML=sel('origin','始發站',choices(0))+sel('terminal','終點站',choices(1))+
   sel('finish','終到處理',options(finishes,finish))+
   (finish==='clear'?'':'<label>'+(finish==='siding'?'待避':'整備')+'秒數<input type="number" data-section="hold_seconds" value="'+safe(a.hold_seconds??(finish==='siding'?180:60))+'" min="0" max="86400" required></label>')+
   (pattern?sel('pattern','停站方式',options(pattern==='weekday'?{'':'依原班表',...patterns}:patterns,a.pattern||(pattern==='weekday'?'':'route'))):'');
  for(const select of panel.querySelectorAll('select')){
   const chosen=select.querySelector('option[selected]');
   if(chosen)select.value=chosen.value;
  }
  const list=document.createElement('div');
  if(!valid){list.className='sectionWarning';list.textContent='請重新指定有效的起訖站。';}
  if(a.pattern==='custom'&&valid){
   list.className='trafficStops';
   pts.forEach((st,i)=>{
    const l=document.createElement('label'),box=document.createElement('input');
    const edge=i===start||i===end;
    box.type='checkbox';box.disabled=i<=start||i>=end;
    box.checked=edge||(!box.disabled&&(a.stops||[]).includes(st.id));
    box.dataset.station=st.id;
    if(box.disabled&&!edge)l.className='outside';
    if(edge)l.className='boundary';
    l.append(box,document.createTextNode(st.name+(edge?(i===start?'（始）':'（終）'):'')));list.append(l);
   });
  }
  panel.append(list);
  panel.onchange=e=>{
   e.stopPropagation();
   const el=e.target,key=el.dataset.section;
   if(!el.reportValidity()){
    if(key==='hold_seconds')el.value=a.hold_seconds??(a.finish==='siding'?180:60);
    return;
   }
   const next={...a};
   if(el.dataset.station!=null){
    next.stops=[...list.querySelectorAll('[data-station]:checked')].filter(n=>!n.disabled).map(n=>n.dataset.station);
   }else if(key==='origin'||key==='terminal'){
    let l=start,r=end;
    const n=pts.findIndex(st=>st.id===el.value);
    if(key==='origin'){l=n;if(l>=r)r=pts.length-1;}
    else{r=n;if(r<=l||l<0)l=0;}
    const both=[pts[l].id,pts[r].id];
    if(l===0&&r===pts.length-1)delete next.section;
    else next.section=isBack(reverse)?both.reverse():both;
    if(next.stops)next.stops=next.stops.filter(id=>pts.slice(l+1,r).some(st=>st.id===id));
   }else if(key==='finish'){
    next.finish=el.value;delete next.hold_seconds;
   }else if(key==='hold_seconds')next.hold_seconds=+el.value;
   else if(key==='pattern'){if(el.value)next.pattern=el.value;else delete next.pattern;}
   else return;
   a=next;save(next,el.dataset.station!=null||key==='hold_seconds');
  };
  host.append(panel);
 }
 function drawRepeat(){
  const host=$('aiRepeatSection');host.replaceChildren();
  const c=draft.traffic?.continuous||{};
  sectionEditor(host,c,true,(next,stay)=>{
   change(()=>config().continuous={...config().continuous,section:next.section,finish:next.finish,hold_seconds:next.hold_seconds,stops:next.stops});
   if(!stay)drawRepeat();
  });
 }
 function drawPublished(reverse){
  const host=$(reverse?'aiPublishedReverse':'aiPublished');
  const table=draft?.traffic?.weekday,dir=sideName(reverse);
  const mode=reverse?reverseMode.value:source.value;
  if(mode!=='weekday'||!table||!table[dir]?.length||(reverse&&!flags.opposing.checked)){
   host.hidden=true;host.replaceChildren();return;
  }
  host.hidden=false;
  const selection=host.querySelector('select')?.value;
  const data=table[dir],edits=table.edits?.[dir]||{},defaults=table.defaults?.[dir]||{};
  const names=new Map(linePoints(reverse).map(st=>[st.id,st.name]));
  const sectionLabel=k=>{
   const bounds=(edits[k]||defaults[k])?.section;
   if(!bounds)return '';
   const pair=bounds.map(x=>names.get(x)||'端站');
   return '　'+safe((isBack(reverse)?pair.reverse():pair).join(' → '));
  };
  const keys=data.map((t,i)=>table.keys?.[dir]?.[i]??(Array.isArray(t)?t[0]:t));
  const id=keys.includes(selection)?selection:keys.find(k=>edits[k])||keys[0];
  host.innerHTML='<summary>'+(reverse?'對向':'同向')+(table.day||'平日')+'班次區間 · 已調整 '+Object.keys(edits).length+' 班</summary>'+
   '<div class="trafficSetup"><label>原表發車時間<select>'+data.map((t,i)=>{
    const k=keys[i];return '<option value="'+safe(k)+'" '+(k===id?'selected':'')+'>'+safe(Array.isArray(t)?t[0]:t)+'　'+safe(Array.isArray(t)?t[1]:table.labels?.[dir]?.[i]||'')+sectionLabel(k)+(edits[k]?'　已調整':'')+'</option>';
   }).join('')+'</select></label><button type="button" '+(!edits[id]?'disabled':'')+'>還原此班</button></div>';
  host.querySelector('select').value=id;
  host.querySelector('select').onchange=()=>drawPublished(reverse);
  const save=(next,stay)=>{
   change(()=>{
    const all=table.edits??={},set=all[dir]??={};
    if(next)set[id]=next;else delete set[id];
   });
   if(!stay)drawPublished(reverse);
   else{
    host.querySelector('button').disabled=false;
    host.querySelector('summary').textContent=(reverse?'對向':'同向')+(table.day||'平日')+'班次區間 · 已調整 '+Object.keys(table.edits[dir]).length+' 班';
   }
  };
  host.querySelector('button').onclick=()=>save(null);
  sectionEditor(host,edits[id]||defaults[id]||{},reverse,save,'weekday');
  const p=document.createElement('p');p.className='hint';
  p.textContent='時間為原班表始發站的發車時刻。手動縮短區間時，依沿線時刻或地圖時分推算。變更停站方式後，沿線時刻依地圖重排。';host.append(p);
 }
 function drawRows(reverse){
  const target=reverse?backRows:rows,data=reverse?backs():services();
  const fleet={'':'沿用本車',...Object.fromEntries(Object.entries(trains).map(([id,v])=>[id,v.name]))};
  const side=+reverse;
  const page=pages[side]=Math.min(pages[side],Math.max(0,Math.floor((data.length-1)/12)));
  target.replaceChildren();
  pager(target,page,data.length,12,next=>{pages[side]=next;drawRows(reverse);});
  for(let index=page*12;index<Math.min(data.length,(page+1)*12);index++){
   const a=data[index],div=document.createElement('div');div.className='trafficRow';div.dataset.index=index;
   const offset=(Number(draft.start_time)||0)+a.offset,day=Math.floor(offset/86400);
   div.innerHTML=field('name','車次',a.name,'type="text" maxlength="24" required')+
    field('offset','發車秒差',a.offset,'type="number" required').replace('</label>','<small>'+(day?(day>0?'+':'')+day+' 日 ':'')+stamp(offset)+'</small></label>')+
    '<label>車型<select data-key="train">'+options(fleet,a.train||'')+'</select></label>'+
    '<label>停站方式<select data-key="pattern">'+options(patterns,a.pattern||'route')+'</select></label>'+
    (reverse?'<label>方向<small>對向</small></label>':'<label>站間進路<select data-key="routing">'+options({main:'正線',siding:'優先側線'},a.routing||'main')+'</select></label>')+
    field('pace','時分 %',a.pace??100,'type="number" min="70" max="160" required')+
    field('dwell','停留秒數',a.dwell,'type="number" min="0" max="600" placeholder="各站"');
   sectionEditor(div,a,reverse,(next,stay)=>{
    change(()=>{for(const k of ['section','hold_seconds','stops','finish']){if(next[k]===undefined)delete a[k];else a[k]=next[k];}});
    if(!stay)drawRows(reverse);
   });
   target.append(div);
  }
 }
 function fill(){
  if(!draft)return;
  const data=services(),cfg=draft.traffic||{},table=cfg.weekday;
  on.checked=cfg.enabled===true;
  for(const [key,box] of Object.entries(flags))box.checked=cfg[key]!==false;
  for(const sel of [source,reverseMode])sel.querySelector('[value="weekday"]').disabled=!table;
  source.value=cfg.mode||'manual';reverseMode.value=cfg.opposing_mode||'mirror';
  const edition=$('aiEdition');
  edition.hidden=!table;
  if(table){
   const detail=table.forward?.some(Array.isArray);
   for(const sel of [source,reverseMode])sel.querySelector('[value="weekday"]').textContent=(table.day||'平日')+'時刻表';
   edition.innerHTML='<strong>'+safe(table.day||'平日')+'時刻表 · '+safe(table.edition)+' 整理</strong>'+safe(table.note)+'<br>'+
    (detail?'依已收錄的到發時刻排班，其餘時分由遊戲估算。':'採用起站發車時間，沿線時分由遊戲路線推算。')+
    ' 指定車次時只移除相符的本車班次。';
   if(Array.isArray(cfg.alternate_days)&&cfg.alternate_days.length){
    const label=document.createElement('label'),sel=document.createElement('select');
    label.textContent=' 適用日 ';
    sel.id='aiDay';
    [table,...cfg.alternate_days].forEach((t,i)=>sel.add(new Option(t.day||'平日',String(i))));
    sel.onchange=()=>{
     const j=Number(sel.value)-1;
     if(j<0)return;
     change(()=>{cfg.weekday=cfg.alternate_days[j];cfg.alternate_days[j]=table;});
     fill();
    };
    label.append(sel);edition.prepend(label);
   }
  }
  block.value=cfg.block_m??400;
  count.value=cfg.services?data.length:2;
  before.value=data.filter(a=>a.offset<0).length||(!cfg.services?1:0);
  interval.value=cfg.interval??60;
  const c=reverseMode.value==='continuous'?cfg.continuous:cfg.opposite_setup;
  backCount.value=backs().length||4;
  first.value=c?.first??0;gap.value=c?.interval??300;
  repeatTrain.innerHTML=options({'':'沿用本車',...Object.fromEntries(Object.entries(trains).map(([id,v])=>[id,v.name]))},cfg.continuous?.train||'');
  repeatPattern.value=cfg.continuous?.pattern||'route';
  drawRows(false);drawRows(true);summary();window.TripPicker?.fill();
 }
 function generate(){
  const n=+count.value,early=+before.value,seconds=+interval.value;
  if(![count,before,interval,block].every(i=>i.value&&i.reportValidity())||early>n){
   toast('請檢查班次與間隔。先發數不可超過總數。');return fill();
  }
  const data=Array.from({length:n},(_,i)=>({...services()[i],name:services()[i]?.name||'AI-'+String(i+1).padStart(2,'0'),
    offset:(i-early+(i>=early?1:0))*seconds}));
  change(()=>draft.traffic={...config(),mode:'manual',enabled:true,services:data,block_m:+block.value,interval:seconds});
  pages[0]=0;fill();if(draft.segments?.length<200&&n>0)check();
 }
 function generateReverse(){
  if(![backCount,first,gap].every(i=>i.value&&i.reportValidity()))return;
  const data=Array.from({length:+backCount.value},(_,i)=>({...backs()[i],name:backs()[i]?.name||'R-'+String(i+1).padStart(2,'0'),offset:+first.value+i*(+gap.value)}));
  change(()=>Object.assign(config(),{opposing:true,enabled:true,opposing_mode:'manual',opposite_services:data,
      opposite_setup:{first:+first.value,interval:+gap.value}}));
  pages[1]=0;fill();
 }
 function setRepeat(){
  if(reverseMode.value!=='continuous'||![first,gap].every(i=>i.value&&i.reportValidity()))return;
  change(()=>config().continuous={...config().continuous,first:+first.value,interval:+gap.value,train:repeatTrain.value,pattern:repeatPattern.value});
  summary();
 }
 $('aiGenerate').onclick=generate;
 $('aiGenerateReverse').onclick=generateReverse;
 source.onchange=()=>{
  if(source.value==='manual'&&!draft.traffic?.services)return generate();
  change(()=>config().mode=source.value);fill();
 };
 reverseMode.onchange=()=>{
  if(reverseMode.value==='manual'&&!backs().length)return generateReverse();
  change(()=>{
   const c=config();c.opposing_mode=reverseMode.value;
   if(c.opposing_mode==='continuous')c.continuous??={first:0,interval:300};
  });fill();
 };
 for(const input of [first,gap,repeatTrain,repeatPattern])input.onchange=setRepeat;
 count.onchange=()=>{before.value=Math.min(+before.value,+count.value);};
 on.onchange=()=>{
  if(on.checked&&source.value==='manual'&&!services().length&&(!flags.opposing.checked||reverseMode.value==='mirror'))return generate();
  change(()=>config().enabled=on.checked);summary();
 };
 block.onchange=()=>{
  if(!block.value||!block.reportValidity())return fill();
  change(()=>config().block_m=+block.value);
 };
 for(const el of [rows,backRows])el.onchange=e=>{
  const reverse=el===backRows,item=e.target,row=item.closest('.trafficRow');
  if(!row)return;
  const a=(reverse?backs():services())[Number(row.dataset.index)],key=item.dataset.key;
  if(!item.reportValidity())return fill();
  if(key){
   change(()=>a[key]=item.type==='number'?(item.value===''?null:+item.value):item.value.trim());
   if(key==='pattern'||key==='offset')drawRows(reverse);
  }
 };
 const desk=$('routeDesk'),target=$('deskTrain'),report=$('deskNote'),body=$('deskRoutes');
 let deskSession,revision=-1,requestNo=0,busy=false,latest;
 const km=x=>(x/1000).toFixed(3)+' km';
 function deskUpdate(s){
  const t=s.traffic,r=t?.interlocking;
  desk.hidden=!r?.enabled;
  if(desk.hidden)return;
  if(s.session_id!==deskSession){
   deskSession=s.session_id;revision=-1;report.textContent='';body.replaceChildren();
   target.innerHTML='<option value="">本車</option>'+t.trains.filter(a=>!a.opposing).map(a=>'<option value="'+safe(a.name)+'">'+safe(a.name)+'</option>').join('');
  }
  if(t.scheduled>t.trains.length){
   const names=t.trains.filter(a=>!a.opposing).map(a=>a.name),prev=target.value;
   if(!names.includes(prev)&&prev)names.push(prev);
   const ids=JSON.stringify(names);
   if(target.dataset.names!==ids){
    target.dataset.names=ids;
    target.innerHTML='<option value="">本車</option>'+names.map(n=>'<option value="'+safe(n)+'">'+safe(n)+'</option>').join('');
    target.value=prev;
   }
  }
  const locks=Object.entries(r.locks).map(([k,v])=>k+' · '+(v||'本車'));
  $('deskReading').textContent=r.track+'　'+(r.reason?'停車 '+Math.max(0,Math.round(r.stop-s.s))+' m · '+r.reason:
    (locks.length?'鎖定 '+locks.join(' / '):'進路正常'))+(r.tokens?'　單線聯鎖 '+r.tokens+' 區':'');
  desk.classList.toggle('blocked',!!r.reason);
  if(desk.open&&!busy&&revision!==r.serial)loadDesk();
 }
 function diagram(p,on,hold){
  const active=hold?'#ff9374':'#5ee3ce',dim='#597680';
  return '<svg viewBox="0 0 216 42" width="216" height="42" aria-hidden="true"><g fill="none" stroke-width="3" stroke-linecap="round">'+
   '<path stroke="'+(on?dim:active)+'" d="M5 31 H211"/><path stroke="'+(on?active:dim)+'" d="M22 31 C45 31 45 10 68 10 H148 C171 10 171 31 194 31"/>'+
   '<path stroke="'+active+'" d="M5 31 H22 M194 31 H211"/></g><g fill="'+active+'"><circle cx="22" cy="31" r="4"/><circle cx="194" cy="31" r="4"/></g></svg>';
 }
 function drawDesk(d){
  latest=d;revision=d.serial;
  const action=(id,verb,label,track='',chosen=false)=>'<button type="button" data-route="'+id+'" data-action="'+verb+'" data-track="'+safe(track)+'" aria-pressed="'+chosen+'">'+safe(label)+'</button>';
  const rows=[];
  for(const p of d.pairs){
   if(p.end<d.s-600)continue;
   const chosen=d.selected.includes(p.key),holding=d.holds.includes(p.first);
   const title=p.main+' → '+p.via+' → '+p.main;
   const locked=[p.first,p.last].some(k=>Object.hasOwn(d.locks,k));
   rows.push([p.start,'<div><b>'+safe(title)+'</b><small>'+safe(p.first)+' ／ '+safe(p.last)+(p.shared?' · 借線':'')+' · '+km(p.start)+' – '+km(p.end)+'</small></div>'+
    diagram(p,chosen,holding)+'<div>'+action(p.key,'straight','直行','',!chosen)+action(p.key,'divert','分歧','',chosen)+
    action(p.key,holding?'release':'hold',holding?'解除封鎖':'封鎖入口','',holding)+'</div><em>'+(holding?'已封鎖':locked?'鎖定':chosen?'已排分歧':'正線')+'</em>']);
  }
  for(const st of d.stations){
   rows.push([st.s,'<div><b>'+safe(st.name)+'</b><small>'+km(st.s)+' · 站場股道</small></div><div class="deskTracks">'+
    st.choices.map(t=>action(st.id,'platform',t,t,t===st.track)).join('')+'</div><em>'+safe(st.track)+'</em>']);
  }
  body.innerHTML=rows.sort((a,b)=>a[0]-b[0]).map(([,r])=>'<section>'+r+'</section>').join('')||'<p>此段由聯鎖自動控制，沒有可手動切換的進路。</p>';
 }
 async function loadDesk(){
  if(!desk.open||desk.hidden)return;
  const n=++requestNo,session=deskSession;
  busy=true;
  try{
   const data=await api('interlocking',{action:'panel',train:target.value,session_id:session},{quiet:true});
   if(n===requestNo&&session===deskSession)drawDesk(data);
  }catch(e){revision=state?.traffic?.interlocking?.serial;report.textContent=e.message;}
  finally{if(n===requestNo)busy=false;}
 }
 desk.ontoggle=loadDesk;target.onchange=loadDesk;$('deskReload').onclick=loadDesk;
 body.onclick=async e=>{
  const el=e.target.closest('button[data-action]');
  if(!el||busy||!latest||target.value!==latest.train)return;
  const session=deskSession;
  busy=true;target.disabled=true;
  try{
   const result=await api('interlocking',{session_id:session,serial:latest.serial,train:target.value,id:el.dataset.route,
    action:el.dataset.action,track:el.dataset.track},{quiet:true});
   if(state.session_id!==session)return;
   acceptDispatch(result);report.textContent='已套用至本班次';
  }catch(e){report.textContent=e.message;}
  finally{target.disabled=false;busy=false;await loadDesk();}
 };

 let motionSession,orderKey='',submitting=false;
 function updateOrders(s){
  const t=s.traffic,sel=$('holdTrain');
  if(!sel||!t?.enabled)return;
  const goal=s.mission?.rules?.min_passes;
  $('passCount').textContent='本車追越 '+(t.passes||0)+(goal?' / '+goal:'')+' 次　AI 追越 '+(t.ai_passes||0)+' 次';
  if(!monitor.open)return;
  const entries=t.trains.filter(a=>a.order).map(a=>[JSON.stringify([a.name,a.order.index]),
   a.name+' · '+a.order.station+(a.order.siding?'（待避線）':'（正線）')+(a.order.seconds?' +'+a.order.seconds+' s':'')]);
  const key=JSON.stringify([s.session_id,entries,t.orders]);
  if(key===orderKey)return;
  orderKey=key;
  const current=sel.value;
  sel.replaceChildren(...entries.map(([v,n])=>Object.assign(document.createElement('option'),{textContent:n,value:v})));
  if(entries.some(([v])=>v===current))sel.value=current;
  if(!entries.length)sel.append(Object.assign(document.createElement('option'),{textContent:'暫無可延停班次',value:''}));
  $('holdSend').disabled=$('holdClear').disabled=!entries.length||s.done;
  $('dispatchLog').textContent=(t.orders||[]).slice(-3).reverse().map(e=>stamp(s.service_start_time+e.time)+'　'+e.text).join('\n');
 }
 async function order(seconds){
  const sel=$('holdTrain');
  if(submitting||!sel.value)return;
  const [train,index]=JSON.parse(sel.value),session=state.session_id;
  submitting=true;
  try{
   const result=await api('interlocking',{action:'hold_train',train,index,seconds,session_id:session},{quiet:true});
   if(state.session_id!==session)return;
   acceptDispatch(result);
   $('holdStatus').textContent=train+(seconds?' 已排定延停 '+seconds+' 秒':' 已撤銷延停')+'，仍須等候號誌放行。';
  }catch(e){$('holdStatus').textContent=e.message}finally{submitting=false;}
 }
 if($('holdSend')){
  $('holdSend').onclick=()=>{const n=$('holdDuration');if(n.value&&n.reportValidity())order(Number(n.value));};
  $('holdClear').onclick=()=>order(0);
 }

 const poses=new Map();
 // Interpolate snapshots only for drawing. Never extrapolate past a block.
 function frame(s,now){
  if(motionSession!==s.session_id){poses.clear();motionSession=s.session_id;}
  return {...s.traffic,trains:s.traffic.trains.map(a=>{
   if(!a.active){poses.delete(a.name);return a;}
   let prev=poses.get(a.name);
   if(!prev||s.paused||s.done||Math.abs(prev.target-a.s)>35){
    prev={from:a.s,target:a.s,x:a.s,start:now};
   }else if(prev.target!==a.s)prev={from:prev.x,target:a.s,x:prev.x,start:now};
   const t=Math.min(1,Math.max(0,(now-prev.start)/100));
   prev.x=prev.from+(prev.target-prev.from)*t;
   poses.set(a.name,prev);
   return {...a,s:prev.x};
  })};
 }
 function showShunting(trains){
  const host=$('shuntMonitor');
  if(!host)return;
  const active=trains.filter(a=>a.active&&a.shunt);
  host.hidden=!active.length;
  if(host.hidden){host.replaceChildren();return;}
  host.innerHTML=active.map(a=>{
   const p=a.shunt,n=Math.max(1,a.cars),length=a.length;
   const dir=a.opposing?-1:1,span=Math.abs(p.end-p.start);
   // Fit the whole movement, including the train standing behind the
   // first switch, so both cabs remain visible throughout the transfer.
   const approach=Math.max(0,p.approach||0),pitch=length/n;
   const scale=570/(p.storage?p.distance+length:approach+length*2+span);
   const point=s=>{
    const u=Math.max(0,Math.min(1,s/span)),x=15+(s+approach+length)*scale;
    return [dir>0?x:600-x,p.storage?(p.phase==='exit'?38:14)+24*u*u*(3-2*u):p.same?19:19+39*u*u*(3-2*u)];
   };
   const rail=Array.from({length:41},(_,i)=>point(span*i/40).join(',')).join(' ');
   const cars=Array.from({length:n},(_,i)=>{
    const h=dir*(a.s-p.start)-pitch*i,[x1,y1]=point(h-pitch*.16),[x2,y2]=point(h-pitch*.84);
    const angle=Math.atan2(y1-y2,x1-x2)*180/Math.PI;
    const width=Math.hypot(x1-x2,y1-y2)/.68*.93,w=width/2;
    return '<g transform="translate('+((x1+x2)/2)+' '+((y1+y2)/2)+') rotate('+angle+')">'+
     '<rect x="'+(-w)+'" y="-6" width="'+width+'" height="12" rx="2" stroke="#0a1821" fill="'+(i?'#5dd4cb':'#ffce75')+'"/>'+
     '<rect x="'+(-w*.64)+'" y="-3" width="'+width*.64+'" height="6" rx="1" fill="#183845"/>'+
     (i?'':'<path d="M'+(w-2)+' -4v8" stroke="white" stroke-width="2"/>')+'</g>';
   }).join('');
   const crossed=dir*(a.s-p.start);
   const phase=({entry:'入庫',park:'儲車軌整備',exit:'出庫'})[p.phase]||(crossed<0?'駛離月台':crossed<span?'車頭通過':'車尾出清中');
   return '<div class="shuntTitle"><b>'+safe(p.station)+'　'+safe(p.source)+' → '+safe(p.target)+'</b><span>'+
    safe(a.name)+' · '+safe(p.storage?p.storage+' 中央儲車軌':p.switch||(p.same?'原股道換端':'模擬橫渡線'))+' · '+Math.round(a.speed)+' km/h</span>'+
    '<strong>'+phase+' '+Math.floor(p.progress*100)+'%</strong></div>'+
    '<svg viewBox="0 0 600 76" width="100%" role="img" aria-label="跨股道調車位置示意">'+
    '<path d="' + (p.storage?'M9 14H591 M9 38H591 M9 62H591':'M9 19H591 M9 58H591') + '" stroke="#405765" stroke-width="7"/>'+
    '<path d="' + (p.storage?'M9 14H591 M9 38H591 M9 62H591':'M9 19H591 M9 58H591') + '" stroke="#122732" stroke-width="4"/>'+
    '<polyline points="'+rail+'" fill="none" stroke="#d9ae65" stroke-width="6"/>'+
    '<polyline points="'+rail+'" fill="none" stroke="#344446" stroke-width="3"/>'+cars+'</svg>';
  }).join('');
 }
 function showPassing(s,t){
  const panel=$('passingPanel'),rows=$('passingRows');
  panel.hidden=!t?.enabled;
  if(panel.hidden)return;
  const events=t.notices||[];
  const html=events.map(e=>{
   const wait=e.kind==='wait';
   const action=wait?(e.live?'待避中':'預定待避'):(e.live?'追越中':'預定追越');
   const time=e.live?'即時':stamp(s.service_start_time+e.at);
   const phrase=wait?(e.live?'請等 '+safe(e.train)+' 車尾出清':'停靠，等 '+safe(e.train)+' 通過'):'追越 '+safe(e.train);
   return '<div class="passRow '+(wait?'wait':'pass')+(e.live?' live':'')+'"><b>'+action+'</b><time>'+time+'</time>'+
     '<span><strong>'+safe(e.station)+'</strong>　'+phrase+'</span>'+
     '<small>本車 '+safe(e.track)+' · '+(wait?'通過':'待避')+' '+safe(e.other_track)+'</small></div>';
  }).join('')||'<div class="passEmpty">'+(t.overtaking===false?'本班未啟用追越':'前方暫無追越或待避安排')+'</div>';
  if(rows._display!==html){rows.innerHTML=html;rows._display=html}
 }
 function neighbor(label,train,distance){
  if(!train)return label==='前車'?'前車　前方無車':'後車　後方無車';
  return label+'　'+train.name+'　'+Math.max(0,Math.round(distance))+' m · '+Math.round(train.speed)+' km/h'+
   (train.location?'　｜　'+train.location:'');
 }
 function update(s){
  const t=s.traffic;
  deskUpdate(s);updateOrders(s);
  monitor.hidden=!t?.enabled;
  showPassing(s,t);
  const alert=$('closingAlert');
  alert.hidden=!t?.approach;
  if(alert.textContent!==(t?.approach?.message||''))alert.textContent=t?.approach?.message||'';
  monitor.classList.toggle('approaching',!!t?.approach);
  const cab=$('cabTraffic');
  if(!t?.enabled){cab.textContent=t?.interlocking?.reason||'OpenDenshaGO / DRIVER 01';cab.classList.toggle('guard',!!t?.guard);return;}
  $('followAdvice').textContent='補充閉塞 '+Math.round(t.block_m||400)+' m · 本車減速參考 '+Math.round(t.brake_distance||0)+' m'+
   (t.follow_kmh!=null?' · 跟車建議上限 '+t.follow_kmh+' km/h':'')+(t.density>0?' · 密集班次':'');
  cab.classList.toggle('guard',!!t.guard||!!t.approach);
  cab.textContent=(t.guard?'防護 B'+t.guard+' · ':'')+(t.interlocking?.reason||'')+(t.leader?'前車 '+Math.round(t.gap)+' m':t.behind?'後車 '+Math.round(t.rear_gap)+' m':'前方無車');
  if(t.approach&&!t.interlocking?.reason)cab.textContent=t.approach.message;
  const lead=t.trains.find(a=>a.name===t.leader&&!a.opposing);
  const rear=t.trains.find(a=>a.name===t.behind&&!a.opposing);
  $('trafficRear').textContent=neighbor('後車',rear,t.rear_gap);
  const text=neighbor('前車',lead,t.gap)+(lead&&t.stop!=null?'　｜　閉塞界線 '+Math.max(0,Math.round(t.stop))+' m':'');
  $('trafficLead').textContent=(t.start_hold>0?'調度待發 '+Math.ceil(t.start_hold)+' 秒　':'')+(t.guard?'防護制動 B'+t.guard+'　':'')+text;
  $('trafficCount').textContent='AI 在途 '+t.trains.filter(a=>a.active).length+' / '+(t.scheduled??t.trains.length)+(t.continuous?' · 對向持續發車':' · 對向 '+(t.opposing_count||0))+(t.impact?.seconds?' · 影響 '+t.impact.seconds+' 秒'+(s.auto_used?'':' −'+t.impact.penalty+' 分'):'')+(t.scheduled>t.trains.length?'　顯示在途與近期班次':'　查看全線');
  const shunting=t.trains.find(a=>a.active&&a.shunt);
  if(shunting)$('trafficLead').textContent+='　·　'+shunting.shunt.station+' 調車 '+Math.floor(shunting.shunt.progress*100)+'%';
  monitor.classList.toggle('guard',!!t.guard);
  if(last===s)return;
  last=s;
  const trains=monitor.open?t.trains.slice().sort((a,b)=>b.active-a.active||(a.active?b.s-a.s:a.offset-b.offset)):t.trains;
  const position=(x,label,cls)=>'<i class="'+cls+'" title="'+safe(label)+'" style="left:'+Math.max(0,Math.min(100,x/t.length*100))+'%"></i>';
  $('trafficRail').innerHTML=trains.filter(a=>a.active).map(a=>position(a.s,a.name,a.opposing?'opposite':'other')).join('')+position(s.s,'本車','self');
  $('trafficOrigin').textContent=s.service_direction==='backward'?'逆向起點':'順向起點';
  $('trafficEnd').textContent=s.terminal_station;
  if(!monitor.open)return;
  showShunting(trains);
  $('trafficList').innerHTML=trains.map(a=>{
   const waiting=a.status==='waiting',hold=a.release!=null;
   const action=waiting?'預定發車':a.status==='finished'?'已出清':a.status==='terminal'?'終到':hold?'停靠':a.stop?'下站':'通過';
   const due=waiting?a.offset:a.due;
   const delta=a.arrival==null?'—':(a.delay>0?'+':'')+Math.round(a.delay)+' s';
   return '<tr><td>'+safe(a.name)+(a.origin?'<small>'+safe(a.origin)+' → '+safe(a.terminal)+'</small>':'')+'<small>'+safe(a.model)+' · '+safe(a.line)+'</small></td><td>'+(a.active?(a.s/1000).toFixed(3):'—')+(a.active&&a.location?'<small>'+safe(a.location)+'</small>':'')+'</td><td>'+a.speed.toFixed(1)+'</td>'+
    '<td><i class="signalDot '+a.aspect+'"></i>'+safe(a.interlock||a.control)+(hold&&a.active?' '+Math.ceil(Math.max(0,a.release-s.elapsed))+'s':'')+'<small>減速參考 '+Math.round(a.brake_distance||0)+' m</small></td><td>'+action+(waiting?' '+safe(a.origin):' '+safe(a.station)+(a.track?' · '+safe(a.track):''))+'</td><td>'+stamp(s.service_start_time+due)+'</td><td>'+delta+'</td></tr>';
  }).join('');
 }
 monitor.ontoggle=()=>{last=null;if(state)update(state);};
 window.TrafficUI={fill,update,frame,changed(){if(!internal)fill();}};
 if(draft)fill();
})();
