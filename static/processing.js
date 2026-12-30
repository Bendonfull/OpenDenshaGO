'use strict';
let processingPreview=null,processingBusy=false;
const processingButtons=['previewSmooth','restoreTerrain','previewSimplify','dtmFile','gsiPreview','gsiZipFile','gsiPath','gsiGapFillMax'];
function processingMessage(text){$('processingStatus').textContent=text;}
function processingLock(busy){processingBusy=busy;processingButtons.forEach(id=>$(id).disabled=busy);$('applyProcessing').disabled=busy;$('cancelProcessing').disabled=busy;}
function clearProcessing(){processingPreview=null;$('processingReview').hidden=true;drawMap();}
function showProcessing(result,before,kind,summary){
 if(JSON.stringify(draft)!==JSON.stringify(before)){processingMessage('處理期間路線已變更，結果未套用；請重新預覽。');return;}
 if(kind==='simplify'&&result.changed===false){processingMessage(result.warnings?.join('；')||'沒有可簡化的路段');return;}
 const geometry=G.geometry(result.route),profile=G.profile(result.route,geometry);
 processingPreview={route:result.route,signature:JSON.stringify(before),kind,geometry,profile};
 $('processingSummary').textContent=summary+(['gsi','dtm'].includes(kind)&&result.route.terrain_sides?' 兩側有效高程 '+result.route.terrain_sides.count+' 點。':'')+(result.warnings?.length?'\n需檢查：'+result.warnings.slice(0,4).join('；'):'');$('processingReview').hidden=false;
 processingMessage('預覽完成，檢查橘色虛線後再套用。');drawMap();
}
async function processingRequest(kind,endpoint,options,format){
 if(processingBusy)return;clearProcessing();const before=clone(draft);processingLock(true);processingMessage('正在計算預覽…');
 try{const result=await api(endpoint,{route:before,...options});showProcessing(result,before,kind,format(result));}
 catch(e){processingMessage(e.message);toast(e.message)}finally{processingLock(false)}
}
$('previewSmooth').onclick=()=>processingRequest('smooth','smooth-terrain',{width:+$('smoothWidth').value,strength:+$('smoothStrength').value},r=>`高程平滑：最大坡度 ${r.stats.before.max_grade_pct.toFixed(2)}% → ${r.stats.after.max_grade_pct.toFixed(2)}%；最大高程改動 ${r.stats.max_change.toFixed(2)} m；${r.stats.count} 點。這是地形平滑，不是自動鐵路坡度設計。`);
$('previewSimplify').onclick=()=>processingRequest('simplify','simplify-route',{tolerance:+$('simplifyTolerance').value},r=>`線段 ${r.stats.before} → ${r.stats.after}；全長改變 ${(r.stats.new_length-r.stats.old_length).toFixed(2)} m；線形偏差上界 ${r.stats.max_deviation.toFixed(2)} m；站點位置誤差 ${(r.stats.station_shift*1000).toFixed(3)} mm。套用後需重新計算時刻。`);
$('restoreTerrain').onclick=async()=>{
 if(processingBusy)return;if(!draft.terrain_original){toast('尚無保留的原始高程，請先匯入地形或執行一次平滑');return}
 clearProcessing();const before=clone(draft),candidate=clone(draft);candidate.terrain=clone(candidate.terrain_original);delete candidate.terrain_processing;processingLock(true);
 try{const result=await api('preview',{route:candidate});showProcessing({route:candidate,warnings:result.warnings},before,'restore','還原匯入／首次平滑前的原始高程；不改動線形與站點。');}
 catch(e){processingMessage(e.message)}finally{processingLock(false)}
};
$('dtmFile').onchange=async e=>{
 const file=e.target.files[0];if(!file||processingBusy)return;clearProcessing();const before=clone(draft);processingLock(true);processingMessage('正在傳送及取樣 GeoTIFF，檔案只送到本機 Python 程式…');
 try{
  if(file.size>2*1024**3)throw Error('GeoTIFF 超過 2 GiB，請先在 QGIS 裁切至路線範圍');
  const start=await api('dtm-start',{route:before,filename:file.name,spacing:+$('dtmSpacing').value,band:+$('dtmBand').value,method:$('dtmMethod').value,unit:$('dtmUnit').value,crs_override:$('dtmCrs').value});
  const response=await fetch('/api/dtm-upload/'+encodeURIComponent(start.token),{method:'POST',headers:{'Content-Type':'image/tiff'},body:file});const r=await response.json();if(!response.ok)throw Error(r.error||'DTM 匯入失敗');
  showProcessing(r,before,'dtm',`GeoTIFF：${file.name}；${r.metadata.crs}；${r.count} 個高程點；${r.stats.min_z.toFixed(2)}～${r.stats.max_z.toFixed(2)} m；最大地形坡度 ${r.stats.max_grade_pct.toFixed(2)}%。請確認高程單位及垂直基準正確。`);
 }catch(err){processingMessage(err.message);toast(err.message)}finally{processingLock(false);e.target.value=''}
};
let gsiTask=null;
function gsiProgress(progress){
 const bar=$('gsiProgress'),text=$('gsiProgressText');
 if(progress.stage==='scan'){
  bar.removeAttribute('value');text.textContent=`掃描 ZIP／XML：已檢查 ${progress.source_files||0} 個來源檔案。${progress.current||''}`;
 }else if(progress.total){
  bar.max=progress.total;bar.value=progress.covered||0;
  text.textContent=`沿線高程 ${progress.covered||0}／${progress.total} 點；讀取 ${progress.xml_tiles||0} 個 XML，使用 ${progress.used_tiles||0} 個圖幅`+
   (progress.skipped_errors?`；略過 ${progress.skipped_errors} 個異常檔案`:'')+`。${progress.current||''}`;
 }else{bar.removeAttribute('value');text.textContent='正在將 ZIP 傳送至本機程式…';}
}
async function gsiWait(task){
 while(true){
  if(task.cancelled)throw Error('已取消 GSI 匯入，原路線未變更');
  const job=await api('gsi-status/'+encodeURIComponent(task.token));
  gsiProgress(job.progress||{});
  if(job.state==='done')return job.result;
  if(job.state==='error')throw Error(job.error||'GSI 匯入失敗');
  if(['cancelled','cancelling'].includes(job.state))throw Error('已取消 GSI 匯入，原路線未變更');
  await new Promise(resolve=>setTimeout(resolve,400));
 }
}
async function gsiImport(file=null){
 if(processingBusy)return;
 const path=$('gsiPath').value.trim();
 if(!file&&!path){processingMessage('請填入 GSI ZIP／XML 或資料夾完整路徑');toast('請填入 GSI ZIP 或資料夾完整路徑');return;}
 clearProcessing();const before=clone(draft),task={token:null,cancelled:false,controller:new AbortController()};gsiTask=task;processingLock(true);
 $('gsiProgressPanel').hidden=false;$('gsiCancel').disabled=false;gsiProgress({stage:file?'upload':'scan'});
 processingMessage('正在讀取 GSI 地形，完成後可檢查預覽再套用。');
 try{
  if(file&&file.size>2*1024**3)throw Error('GSI ZIP 超過 2 GiB；請改填本機路徑');
  const start=await api(file?'gsi-start':'gsi-preview',{route:before,path,filename:file?.name,
   spacing:+$('dtmSpacing').value,method:$('dtmMethod').value,
   gap_fill_max_m:+$('gsiGapFillMax').value});task.token=start.token;
  if(task.cancelled){await api('gsi-cancel',{token:task.token});throw Error('已取消 GSI 匯入，原路線未變更');}
  if(file){
   const response=await fetch('/api/gsi-upload/'+encodeURIComponent(task.token),{
    method:'POST',headers:{'Content-Type':'application/zip'},body:file,signal:task.controller.signal});
   const result=await response.json();if(!response.ok)throw Error(result.error||'GSI ZIP 上傳失敗');
  }
  const result=await gsiWait(task);
  if(task.cancelled)throw Error('已取消 GSI 匯入，原路線未變更');
  showProcessing(result,before,'gsi',`GSI ZIP：${file?.name||path}；讀取 ${result.metadata.xml_tiles} 個 XML，使用 ${result.metadata.used_tiles} 個圖幅；`+
   `${result.count} 個高程點；短缺值內插 ${result.metadata.filled_gap_points||0} 點；鄰近有效像素估計 ${result.metadata.partial_pixel_points||0} 點；${result.stats.min_z.toFixed(2)}～${result.stats.max_z.toFixed(2)} m；最大地形坡度 ${result.stats.max_grade_pct.toFixed(2)}%。請檢查高架、隧道與軌道坡度。`);
 }catch(error){
  const message=task.cancelled?'已取消 GSI 匯入，原路線未變更':error.message;processingMessage(message);if(!task.cancelled)toast(message);
  if(task.token)try{await api('gsi-cancel',{token:task.token});}catch{}
 }finally{
  gsiTask=null;$('gsiProgressPanel').hidden=true;processingLock(false);$('gsiZipFile').value='';
 }
}
$('gsiPreview').onclick=()=>gsiImport();
$('gsiZipFile').onchange=e=>e.target.files[0]?gsiImport(e.target.files[0]):undefined;
$('gsiCancel').onclick=async()=>{
 const task=gsiTask;if(!task)return;task.cancelled=true;task.controller.abort();$('gsiCancel').disabled=true;
 $('gsiProgressText').textContent='正在取消，原路線未變更…';
 if(task.token)try{await api('gsi-cancel',{token:task.token});}catch(error){processingMessage(error.message);}
};
$('applyProcessing').onclick=()=>{
 if(!processingPreview||processingBusy)return;
 if(JSON.stringify(draft)!==processingPreview.signature){clearProcessing();processingMessage('原路線已變更，預覽失效；請重新處理。');return;}
 const before=clone(draft),kind=processingPreview.kind;draft=clone(processingPreview.route);processingPreview=null;$('processingReview').hidden=true;
 selectedNode=selectedSegment=-1;elevationView=null;elevationCursor=null;transaction(before);fillEditor();
 processingMessage(kind==='simplify'?'已簡化；抵達秒數已清空，請自動重算時刻。':'已套用高程；請檢查軌道坡度與高度銜接，可復原或預覽還原原始高程。');
};
$('cancelProcessing').onclick=()=>{clearProcessing();processingMessage('已取消預覽，原資料未變更。')};
$('exportTerrainCsv').onclick=()=>download(routeFilename()+'_地形.csv','\ufeffs,z\r\n'+(draft.terrain||[]).map(p=>p.join(',')).join('\r\n'),'text/csv;charset=utf-8');
function activeProcessing(){return processingPreview&&processingPreview.signature===JSON.stringify(draft)?processingPreview:null;}
function drawProcessingMap(c,drawPiece){const p=activeProcessing();if(!p||p.kind!=='simplify')return;c.save();c.setLineDash([8,5]);p.geometry.pieces.forEach(g=>drawPiece(g,'#ffad55',3,p.route));c.restore();}
function drawProcessingElevation(c,x,y,start,end){const p=activeProcessing();if(!p||p.kind==='simplify')return;c.save();c.strokeStyle='#ffad55';c.lineWidth=2.5;c.setLineDash([7,4]);c.beginPath();let first=true;for(const v of p.profile){if(v.s<start||v.s>end)continue;first?c.moveTo(x(v.s),y(v.ground)):c.lineTo(x(v.s),y(v.ground));first=false;}c.stroke();c.restore();}
