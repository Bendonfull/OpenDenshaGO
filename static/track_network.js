/* 0.3.2.2: canonical left-to-right mainline rails, segment transitions and crossovers. */
(function(root){
'use strict';
const defaults={count:1,spacing_m:4.5,forward_track:'L1',backward_track:'L1',auto_station_crossovers:true,transition_m:120,reference_track:'center',shift_m:0};
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v)),ease=v=>{v=clamp(v,0,1);return v*v*v*(v*(v*6-15)+10);};
function number(v,label,a,b,integer=false){if(typeof v==='boolean'||v===null||v==='')throw Error(label+'必須是數值');v=Number(v);if(!Number.isFinite(v)||v<a||v>b||(integer&&!Number.isInteger(v)))throw Error(label+'必須介於 '+a+'～'+b+(integer?' 的整數':''));return v;}
function index(id,count){if(typeof id!=='string'||!/^L[1-9]\d*$/.test(id)||+id.slice(1)>count)throw Error('指定軌道超出此線段的軌道數量');return +id.slice(1)-1;}
function settings(raw={},inherited=null){if(raw===null)raw={};if(typeof raw!=='object'||Array.isArray(raw))throw Error('沿線軌道配置必須是物件');const c={...(inherited||defaults),...raw};c.count=number(c.count,'軌道數量',1,64,true);c.spacing_m=number(c.spacing_m,'軌道中心間距',3,15);c.transition_m=number(c.transition_m,'線段銜接長度',10,2000);c.shift_m=number(c.shift_m,'整組水平位移',-1000,1000);if(c.reference_track!=='center'){if(inherited&&raw.reference_track===undefined)c.reference_track='L'+Math.min(index(c.reference_track,inherited.count)+1,c.count);index(c.reference_track,c.count);}if(typeof c.auto_station_crossovers!=='boolean')throw Error('月台自動橫渡軌必須是布林值');for(const k of ['forward_track','backward_track']){if(inherited&&raw[k]===undefined)c[k]='L'+Math.min(index(c[k],inherited.count)+1,c.count);index(c[k],c.count);}return Object.fromEntries(Object.keys(defaults).map(k=>[k,c[k]]));}
function groupShift(c){const reference=c.reference_track??'center';return (c.shift_m??0)-(reference==='center'?0:(index(reference,c.count)-(c.count-1)/2)*c.spacing_m);}
function lateralOffset(c,id){return ((clamp(Number(String(id).slice(1))-1,0,c.count-1))-(c.count-1)/2)*c.spacing_m+groupShift(c);}
function ids(c){return Array.from({length:c.count},(_,i)=>'L'+(i+1));}
function canonicalSections(route){const base=settings(route.track_layout);let s=0;return (route.segments||[]).map((seg,i)=>{const start=s;s+=Number(seg.length);return {start,end:s,index:i,...settings(seg.track_layout,base)};});}
function validateCrossovers(route,sections){const errors=[],rows=route.track_crossovers||[],length=sections.at(-1)?.end||0,used=new Set(),result=[],platforms=stationRanges(route);if(!Array.isArray(rows)||rows.length>2000)return {errors:['手動橫渡軌最多 2000 組'],rows:[]};for(let i=0;i<rows.length;i++){const r=rows[i];try{if(!r||typeof r!=='object'||Array.isArray(r))throw Error('橫渡軌設定必須是物件');const id=r.id||'X'+(i+1);if(typeof id!=='string'||id.length>80||used.has(id))throw Error('橫渡軌 ID 無效或重複');used.add(id);const s=number(r.s??0,'橫渡軌起點里程',0,length),len=number(r.length_m??60,'橫渡軌長度',10,10000);if(s+len>length+1e-7)throw Error('橫渡軌超出路線末端');if(platforms.some(p=>s<p.end&&s+len>p.start))throw Error('橫渡軌與月台範圍重疊，請移至月台前後端之外');const count=Math.min(...sections.filter(p=>p.start<s+len&&p.end>s).map(p=>p.count));index(r.from_track||'L1',count);index(r.to_track||'L2',count);if((r.from_track||'L1')===(r.to_track||'L2'))throw Error('橫渡軌必須連接兩條不同軌道');if(r.double!==undefined&&typeof r.double!=='boolean')throw Error('雙交叉選項必須是布林值');result.push({...r,id,s,length_m:len,from_track:r.from_track||'L1',to_track:r.to_track||'L2',double:r.double===true});}catch(e){errors.push('橫渡軌 '+(i+1)+'：'+e.message);}}return {errors,rows:result};}
function stationRanges(route){return [...(route.start_station?[route.start_station]:[]),...(route.stations||[])].map(st=>{const center=Number(st.center)||0,length=Number(st.platform)||160;let start=center-length/2,end=center+length/2;for(const p of st.station_scene?.platforms||[]){const half=(Number(p.length_m)||length)/2,shift=Number(p.center_shift_m)||0;start=Math.min(start,center+shift-half);end=Math.max(end,center+shift+half);}return {start,end};});}
function autoOverrideIssues(route,sections){const errors=[],stations=[...(route.start_station?[route.start_station]:[]),...(route.stations||[])];for(const st of stations){const rows=st.station_scene?.mainline_connections?.crossover_overrides;if(rows===undefined)continue;if(!rows||typeof rows!=='object'||Array.isArray(rows)||Object.keys(rows).length>4096){errors.push('車站自動橫渡軌覆寫必須是物件，最多 4096 組');continue;}for(const [key,row] of Object.entries(rows)){if(!/^(start|end):L[1-9]\d*:L[1-9]\d*$/.test(key)||!row||typeof row!=='object'||Array.isArray(row)||typeof row.disabled!=='boolean'){errors.push('車站自動橫渡軌覆寫格式無效');continue;}const pair=key.split(':').slice(1).map(id=>Number(id.slice(1)));if(pair[0]>=pair[1]||pair[1]>64){errors.push('自動橫渡軌來源軌道必須為不同且依序的 L1～L64');continue;}if(row.disabled)continue;if(['s','length_m','from_track','to_track','double'].some(k=>row[k]===undefined)){errors.push('自動橫渡軌覆寫欄位不完整');continue;}const range=stationRanges({stations:[st]})[0],end=Number(row.s)+Number(row.length_m);if(key.startsWith('start:')?end>range.start+1e-7:Number(row.s)<range.end-1e-7)errors.push((st.name||'車站')+' 自動橫渡軌必須位於對應月台端之外');errors.push(...validateCrossovers({...route,track_crossovers:[{...row,id:key}]},sections).errors);}}return errors;}
function boundaryDefinitions(route,sections=canonicalSections(route)){
 const regions=[],platforms=stationRanges(route);
 for(let i=0;i<sections.length;i++){
  const a=sections[i];if(a.count!==3||a.forward_track===a.backward_track)continue;
  let j=i;while(j+1<sections.length&&sections[j+1].count===3&&sections[j+1].forward_track===a.forward_track&&sections[j+1].backward_track===a.backward_track)j++;
  const b=sections[j],siding=ids(a).find(id=>id!==a.forward_track&&id!==a.backward_track),first=String(route.segments[i].id||i+1),last=String(route.segments[j].id||j+1),region={key:'B:'+first+':'+last,start:a.start,end:b.end,first:i,last:j,siding,forward_track:a.forward_track,backward_track:a.backward_track,rows:[]};
  for(const [side,low,high] of [['start',sections[i-1],a],['end',sections[j+1],b]]){
   if(low?.count!==2||low.forward_track===low.backward_track)continue;
   let available=(b.end-a.start)/4;
   for(const p of platforms)if(side==='start'&&p.end>a.start&&p.start<b.end)available=Math.min(available,Math.max(0,p.start-a.start));else if(side==='end'&&p.start<b.end&&p.end>a.start)available=Math.min(available,Math.max(0,b.end-p.end));
   const length=Math.min(low.transition_m,high.transition_m,available);if(length<10)continue;
   for(const service of ['forward','backward']){
    const main=high[service+'_track'],key=region.key+':'+side+':'+service,defaults={s:side==='start'?a.start:b.end-length,length_m:length,from_track:side==='start'?main:siding,to_track:side==='start'?siding:main,double:false};
    region.rows.push({...defaults,id:'B'+(i+1)+'-'+(j+1)+':'+side+':'+service,key,boundary:true,auto:true,side,service,region,defaults,label:'第 '+(i+1)+'～'+(j+1)+' 段儲車軌 · '+(side==='start'?'起點端':'終點端')+' · '+(service==='forward'?'順向':'逆向')});
   }
  }
  if(region.rows.length)regions.push(region);i=j;
 }
 return regions;
}
function boundaryRows(route,sections){
 const regions=boundaryDefinitions(route,sections),rows=[],deleted=[],errors=[],overrides=route.track_boundary_overrides;
 if(overrides!==undefined&&(!overrides||typeof overrides!=='object'||Array.isArray(overrides)||Object.keys(overrides).length>4096))return {regions,rows,deleted,errors:['線數交界橫渡軌覆寫必須是物件，最多 4096 組']};
 for(const [key,value] of Object.entries(overrides||{}))if(!key.startsWith('B:')||key.length>240||!value||typeof value!=='object'||Array.isArray(value)||typeof value.disabled!=='boolean')errors.push('線數交界橫渡軌覆寫格式無效');
 for(const region of regions)for(const original of region.rows){
  const edit=overrides?.[original.key],patch=edit?Object.fromEntries(['disabled','s','length_m','from_track','to_track','double'].filter(k=>edit[k]!==undefined).map(k=>[k,edit[k]])):{},row={...original,...patch,modified:!!edit};
  if(edit&&!edit.disabled&&['s','length_m','from_track','to_track','double'].some(k=>edit[k]===undefined)){errors.push('線數交界橫渡軌覆寫欄位不完整');row.invalid=true;rows.push(row);continue;}
  if(row.disabled){deleted.push(row);continue;}
  const valid=validateCrossovers({...route,track_crossovers:[{...row,id:original.id}]},sections);
  if(valid.errors.length){errors.push(...valid.errors);row.invalid=true;rows.push(row);continue;}
  if(row.s<region.start-1e-7||row.s+row.length_m>region.end+1e-7){errors.push(row.label+' 必須位於對應三線區間內');row.invalid=true;rows.push(row);continue;}
  rows.push(row);
 }
 return {regions,rows,deleted,errors};
}
function issues(route){try{const sections=canonicalSections(route);return [...validateCrossovers(route,sections).errors,...autoOverrideIssues(route,sections),...boundaryRows(route,sections).errors];}catch(e){return [e.message];}}

function create(route,direction='forward',strict=true){
 const canonical=canonicalSections(route),length=canonical.at(-1)?.end||0,enabled=!!route.track_layout||(route.segments||[]).some(s=>s.track_layout)||!!route.track_crossovers||[...(route.stations||[]),...(route.start_station?[route.start_station]:[])].some(st=>st.station_scene?.mainline_connections?.track_links);
 const sign=direction==='backward'?-1:1,sections=direction==='backward'?canonical.map(s=>({...s,start:length-s.end,end:length-s.start})).reverse():canonical;
 const find=(rows,s,key='start')=>{let l=0,r=rows.length;while(l<r){const m=(l+r)>>1;if(rows[m][key]<=s)l=m+1;else r=m;}return rows[Math.max(0,l-1)];};
 const at=s=>find(sections,clamp(s,0,length))||{...defaults,start:0,end:length};
 const offset=(cfg,id)=>lateralOffset(cfg,id)*sign;
 const windows=[];
 for(let i=1;i<sections.length;i++){const a=sections[i-1],b=sections[i];if(a.count===b.count&&a.spacing_m===b.spacing_m&&a.forward_track===b.forward_track&&a.backward_track===b.backward_track&&groupShift(a)===groupShift(b))continue;const half=Math.min(a.transition_m/2,b.transition_m/2,(a.end-a.start)/3,(b.end-b.start)/3);const special=[a.count,b.count].sort().join(',')==='2,3'&&a.forward_track!==a.backward_track&&b.forward_track!==b.backward_track;const pairs=special?['forward','backward'].map(dir=>({from:a[dir+'_track'],to:b[dir+'_track']})):null;windows.push({start:b.start-half,end:b.start+half,boundary:b.start,a,b,pairs});}
 const transitionAt=s=>{const w=find(windows,s);return w&&s>=w.start&&s<=w.end?w:null;};
 const boundaries=boundaryRows(route,canonical);
 const regions=boundaries.regions.map(r=>direction==='backward'?{...r,start:length-r.end,end:length-r.start}:r);
 const visible=(id,s)=>{const region=regions.find(r=>s>=r.start-1e-7&&s<=r.end+1e-7&&r.siding===id);if(!region)return true;
  const canonicalS=direction==='backward'?length-s:s,limits={start:region.start,end:region.end};
  if(direction==='backward'){limits.start=length-region.end;limits.end=length-region.start;}
  for(const side of ['start','end']){const originals=region.rows.filter(row=>row.side===side);if(!originals.length)continue;const active=boundaries.rows.filter(row=>!row.invalid&&row.region.key===region.key&&row.side===side&&[row.from_track,row.to_track].includes(id)),selected=active.length?active:originals;const edge=side==='start'?Math.max(...selected.map(row=>row.s+row.length_m)):Math.min(...selected.map(row=>row.s));if(side==='start')limits.start=edge;else limits.end=edge;}
  return canonicalS>=limits.start-1e-7&&canonicalS<=limits.end+1e-7;
 };
 const pairPosition=(w,p,s)=>{const t=ease((s-w.start)/(w.end-w.start));return {offset:offset(w.a,p.from)*(1-t)+offset(w.b,p.to)*t,level:0};};
 const railOffset=(id,s)=>{const w=transitionAt(s);if(!w)return offset(at(s),id);if(w.pairs){const before=s<w.boundary,local=before?w.a:w.b;let p=w.pairs.find(p=>p[before?'from':'to']===id);if(!p&&+id.slice(1)>local.count)p=w.pairs.find(p=>p[before?'to':'from']===id);if(p)return pairPosition(w,p,s).offset;const high=w.a.count===3?w.a:w.b;return offset(high,id);}const t=ease((s-w.start)/(w.end-w.start));return offset(w.a,id)*(1-t)+offset(w.b,id)*t;};
 const drivingOffset=s=>{const w=transitionAt(s);if(!w){const c=at(s);return offset(c,c[direction+'_track']);}const t=ease((s-w.start)/(w.end-w.start));return offset(w.a,w.a[direction+'_track'])*(1-t)+offset(w.b,w.b[direction+'_track'])*t;};
 const railsAt=s=>{const w=transitionAt(s),c=at(s);if(w?.pairs){const before=s<w.boundary,result=w.pairs.map(pair=>({id:pair[before?'from':'to'],...pairPosition(w,pair,s),pair,window:w}));if(c.count===3){const extra=ids(c).find(id=>!w.pairs.some(p=>p[before?'from':'to']===id));if(visible(extra,s))result.push({id:extra,offset:offset(c,extra),level:0});}return result;}const count=w?Math.max(w.a.count,w.b.count):c.count;return Array.from({length:count},(_,i)=>({id:'L'+(i+1),offset:railOffset('L'+(i+1),s),level:0})).filter(t=>visible(t.id,s));};
 const railPosition=(rail,s)=>rail.pair?pairPosition(rail.window,rail.pair,s):{offset:railOffset(rail.id,s),level:0};
 const valid=validateCrossovers(route,canonical);valid.errors.push(...autoOverrideIssues(route,canonical),...boundaries.errors);if(strict&&valid.errors.length)throw Error(valid.errors[0]);
 const mapBoundary=r=>direction==='backward'?{...r,start:length-r.s-r.length_m,end:length-r.s,from_track:r.to_track,to_track:r.from_track}:{...r,start:r.s,end:r.s+r.length_m};
 const boundaryCrossovers=boundaries.rows.map(mapBoundary),deletedBoundaryCrossovers=boundaries.deleted.map(mapBoundary);
 const crossovers=valid.rows.map(r=>direction==='backward'?{...r,start:length-r.s-r.length_m,end:length-r.s,from_track:r.to_track,to_track:r.from_track}:{...r,start:r.s,end:r.s+r.length_m}).sort((a,b)=>a.start-b.start);
 let maxEnd=0;const prefix=crossovers.map(c=>maxEnd=Math.max(maxEnd,c.end));
 function crossoversAt(s){let l=0,r=crossovers.length;while(l<r){const m=(l+r)>>1;if(crossovers[m].start<=s)l=m+1;else r=m;}const found=[];for(let i=l-1;i>=0&&prefix[i]>=s;i--)if(crossovers[i].end>=s)found.push(crossovers[i]);return found;}
 const crossoverOffset=(c,s,opposite=false)=>{const a=opposite?c.to_track:c.from_track,b=opposite?c.from_track:c.to_track,t=ease((s-c.start)/(c.end-c.start));return railOffset(a,s)*(1-t)+railOffset(b,s)*t;};
 return {enabled,length,direction,sections,windows,at,railsAt,railOffset,railPosition,visible,regions,boundaryCrossovers,deletedBoundaryCrossovers,drivingOffset,transitionAt,crossovers,crossoversAt,crossoverOffset,errors:valid.errors};
}
const api={defaults,settings,ids,index,groupShift,lateralOffset,canonicalSections,boundaryDefinitions,boundaryRows,issues,create,ease};if(typeof module!=='undefined')module.exports=api;root.RailTrackNetwork=api;
})(typeof window==='undefined'?globalThis:window);
