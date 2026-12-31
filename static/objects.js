/* Stable editor IDs and anchors; no runtime train-control rules. */
(function(root){
'use strict';
const signals={departure:'出發號誌',entry:'進站號誌',block:'閉塞號誌',shunting:'調車號誌',distant:'預告號誌'};
const signs={speed_limit:'速度限制',speed_warning:'限速預告',speed_release:'提速牌',kilometer:'公里標',hectometer:'百公尺標',gradient:'坡度標',stop_position:'停車位置',whistle:'鳴笛標',station_boundary:'站界標',construction:'施工標誌'};
const aspects={red:'紅燈',yellow:'黃燈',double_yellow:'雙黃燈',green:'綠燈',yellow_green:'黃綠燈',white:'白燈',off:'熄燈'};
const aspectMeanings={red:'停止：在號誌機前停車。',yellow:'注意／減速：降低速度，準備在下一架號誌前停車。',double_yellow:'減速預告：前方進入限制區，提早減速並準備停車。',green:'進行：依本路段允許速度行駛，仍須遵守限速與停站。',yellow_green:'減速進行：以較低速度通過，留意下一架號誌。',white:'調車／引導示意：低速目視行駛，確認前方進路。',off:'無有效指示：未取得通行許可，停車確認。'};
function id(prefix){return prefix+'_'+(root.crypto?.randomUUID?.().replaceAll('-','')||Date.now().toString(36)+Math.random().toString(36).slice(2));}
function anchorAt(route,s){let start=0;for(let i=0;i<route.segments.length;i++){const seg=route.segments[i],end=start+(+seg.length);if(s<end||i===route.segments.length-1)return {segment_id:seg.id,offset_m:s-start};start=end;}return {segment_id:'',offset_m:s,orphaned:true};}
const eventKinds=new Set(['temporary_limit','construction','dense_fog','extended_dwell','skip_stop','temporary_hold','signal_change','signal_fault','signal_section_fault','track_obstruction']);
function eventPositions(e){const p={};for(const k of ['start_s','end_s'])if(e[k]!=null)p[k]=e[k];if(e.trigger?.type==='distance')p.trigger_s=e.trigger.s;return p;}
function anchorEvents(route){for(const e of route.event_definitions||[]){if(!eventKinds.has(e.kind))continue;e.anchors??={};for(const [k,v] of Object.entries(eventPositions(e)))e.anchors[k]??=anchorAt(route,v);}}
function ensure(route){if(route.schema_version!=null&&![1,2].includes(route.schema_version))throw Error('不支援的路線資料版本');route.schema_version=2;route.version='0.5.0.3';for(const [rows,prefix] of [[route.segments||[],'seg'],[route.stations||[],'station'],[route.start_station?[route.start_station]:[],'station'],[route.objects||[],'obj']])for(const row of rows)row.id??=id(prefix);route.objects??=[];route.event_definitions??=[];let locate;for(const o of route.objects){o.direction??='forward';o.side??='left';o.height??=o.kind==='signal'?3:2;o.name??=o.type;if(o.kind==='signal'){o.aspect??='red';o.control??='fixed';}o.anchor??=(locate??=segmentLookup(route))(o.s);}anchorEvents(route);return route;}
function segmentLookup(route){
 const ends=[];let end=0;
 for(const seg of route.segments||[])ends.push(end+=+seg.length);
 return s=>{
  if(!ends.length)return anchorAt(route,s);
  let lo=0,hi=ends.length-1;
  while(lo<hi){const i=(lo+hi)>>1;if(s<ends[i])hi=i;else lo=i+1}
  return {segment_id:route.segments[lo].id,offset_m:s-(lo?ends[lo-1]:0)};
 };
}
function reconcile(before,after){
 const locate=segmentLookup(after),prior=segmentLookup(before);
 ensure(after);const oldObjects=new Map((before.objects||[]).map(o=>[o.id,o]));
 const oldSegs=new Map((before.segments||[]).map(s=>[s.id,s]));let start=0;const segs=new Map(after.segments.map(s=>{const pair=[s.id,{start,length:+s.length}];start+=+s.length;return pair}));
 for(const o of after.objects){const old=oldObjects.get(o.id);if(!old)continue;
  if(o.s!==old.s||JSON.stringify(o.anchor)!==JSON.stringify(old.anchor)){if(!o.anchor?.orphaned)o.anchor=locate(o.s);continue;}
  const a=old.anchor,seg=segs.get(a?.segment_id),previous=oldSegs.get(a?.segment_id);
  if(a?.orphaned||!seg||!previous){o.anchor={...a,orphaned:true};continue;}
  o.s=seg.start+a.offset_m/(+previous.length)*seg.length;o.anchor=locate(o.s);
 }
 // Reposition edited boundary links with their stable segment anchors.
 for(const [key,row] of Object.entries(after.track_boundary_overrides||{})){
  const old=before.track_boundary_overrides?.[key];if(!old||row.disabled||old.disabled||row.s!==old.s||row.length_m!==old.length_m)continue;
  const mapPosition=value=>{const anchor=prior(value),previous=oldSegs.get(anchor.segment_id),seg=segs.get(anchor.segment_id);return previous&&seg?seg.start+anchor.offset_m/(+previous.length)*seg.length:value;};
  const end=mapPosition(old.s+old.length_m);row.s=mapPosition(old.s);row.length_m=end-row.s;
 }
 const oldEvents=new Map((before.event_definitions||[]).map(e=>[e.id,e]));
 for(const e of after.event_definitions||[]){const old=oldEvents.get(e.id);if(!old||!eventKinds.has(e.kind))continue;for(const [k,value] of Object.entries(eventPositions(e))){
  const oldValue=eventPositions(old)[k];if(value!==oldValue){e.anchors[k]=locate(value);continue;}
  const a=old.anchors?.[k],seg=segs.get(a?.segment_id),previous=oldSegs.get(a?.segment_id);
  if(a?.orphaned||!seg||!previous){e.anchors[k]={...a,orphaned:true};continue;}
  const mapped=seg.start+a.offset_m/(+previous.length)*seg.length;if(k==='trigger_s')e.trigger.s=mapped;else e[k]=mapped;e.anchors[k]=locate(mapped);
 }}
 return after;
}
const api={signals,signs,aspects,aspectMeanings,id,anchorAt,ensure,reconcile};root.RailObjects=api;if(typeof module!=='undefined')module.exports=api;
})(typeof window==='undefined'?globalThis:window);
