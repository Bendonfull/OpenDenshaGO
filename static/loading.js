/* Estimated progress across local reading, core requests and UI application. */
'use strict';
(function(){
const labels={init:'載入駕駛介面',load:'建立班次與駕駛介面',demo:'載入示範路線',continue:'建立續行班次',preview:'計算草稿線形與高程',schedule:'計算到站時刻',coordinates:'轉換路線座標',split:'計算區段分割','check-route':'檢查路線','generate-objects':'計算號誌與標誌配置','smooth-terrain':'計算高程平滑','simplify-route':'計算線形簡化','convert-terrain':'轉換地形資料','export-terrain':'建立地形採樣點','safety-preview':'計算保安預覽',environment:'更新天氣、載客與預測','dtm-start':'準備地形取樣'};
const durations={init:900,load:650,demo:900,continue:800,preview:140,schedule:500,coordinates:500,split:400,'check-route':400,'generate-objects':800,'smooth-terrain':350,'simplify-route':450,'convert-terrain':250,'export-terrain':250,'safety-preview':700,environment:500,'dtm-start':200};
const historyKey='rail-loading-durations-v1';let timings={},active=null,serial=0;
try{const rows=JSON.parse(localStorage.getItem(historyKey)||'{}');for(const [key,value] of Object.entries(rows))if(Number.isFinite(value)&&value>0&&value<=300000)timings[key]=value;}catch{}
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function units(data){const r=data?.route;if(!r)return 1;const length=(r.segments||[]).reduce((sum,s)=>sum+(Number(s.length)||0),0);return Math.min(1000,1+length/10000+(r.segments?.length||0)/300+(r.stations?.length||0)/5+(r.terrain?.length||0)/10000);}
function estimate(key,weight=1){return Math.max(300,Math.min(300000,(timings[key]||durations[key]||900)*weight));}
function remember(key,weight,elapsed){if(!Number.isFinite(elapsed)||elapsed<0)return;const next=Math.max(50,Math.min(300000,elapsed/Math.max(1,weight)));timings[key]=timings[key]?timings[key]*.65+next*.35:next;try{localStorage.setItem(historyKey,JSON.stringify(timings));}catch{}}
function paint(task){if(active!==task)return;
 if(task.live){
  $('loadingPercent').textContent=task.percent+'%';
  $('loadingBar').style.width=task.percent+'%';
  $('loadingProgress').setAttribute('aria-valuenow',String(task.percent));
  $('loadingEta').textContent=task.percent===100?'演算完成':'背景演算中';
  return;
 }
const elapsed=performance.now()-task.started;
 if(elapsed>=task.expected)task.expected=elapsed+Math.max(1000,task.expected*.2);
 const remaining=Math.max(1,Math.ceil((task.expected-elapsed)/1000));
 $('loadingPercent').textContent=Math.floor(task.percent)+'%';$('loadingBar').style.width=task.percent+'%';$('loadingProgress').setAttribute('aria-valuenow',String(Math.floor(task.percent)));
 $('loadingEta').textContent=task.percent===100?'處理完成':'預估剩餘 '+String(Math.floor(remaining/60)).padStart(2,'0')+':'+String(remaining%60).padStart(2,'0');
}
function stage(message,percent){const task=active;if(!task)return;if(message)$('loadingStage').textContent=message;if(percent!=null)task.percent=Math.max(task.percent,Math.min(99,percent));paint(task);}
function track(task,promise){task.pending.add(promise);promise.finally(()=>task.pending.delete(promise)).catch(()=>{});return promise;}
async function run(title,fn,options={}){
 if(active){const task=active;let promise;try{promise=Promise.resolve(fn());}catch(error){promise=Promise.reject(error);}return track(task,promise);}
 const task={id:++serial,started:performance.now(),percent:0,expected:estimate(options.key||title,options.units||1),pending:new Set(),failed:false};active=task;
 const focus=document.activeElement,inert=[...document.querySelectorAll('body > header,body > main')].map(el=>[el,el.inert]);
 $('loadingEstimate').textContent='進度與倒數為預估值，會依實際處理情況更新。';$('loadingTitle').textContent=title;$('loadingStage').textContent='準備資料';$('loadingOverlay').hidden=false;document.body.classList.add('app-is-loading');document.body.setAttribute('aria-busy','true');inert.forEach(([el])=>el.inert=true);
 const card=$('loadingOverlay').querySelector('.loadingCard');card.tabIndex=-1;card.focus();paint(task);
 const timer=setInterval(()=>{if(task.live)return;const elapsed=performance.now()-task.started,estimated=95*(1-Math.exp(-elapsed/Math.max(300,task.expected)*1.7));task.percent=Math.max(task.percent,Math.min(95,estimated));paint(task);},100);
 let result,problem;
 try{await sleep(20);result=await fn();while(task.pending.size)await Promise.allSettled([...task.pending]);}
 catch(error){task.failed=true;problem=error;}
 finally{
  clearInterval(timer);if(!task.failed){task.percent=100;$('loadingStage').textContent='作業完成';paint(task);}else $('loadingStage').textContent='作業結束，請檢查提示訊息';
  remember(options.key||title,options.units||1,performance.now()-task.started);await sleep(60);
  if(active===task){active=null;$('loadingOverlay').hidden=true;document.body.classList.remove('app-is-loading');document.body.removeAttribute('aria-busy');inert.forEach(([el,old])=>el.inert=old);if(focus?.isConnected)focus.focus();}
 }
 if(problem)throw problem;return result;
}
async function request(path,data,perform){if(!labels[path]||path==='environment'&&data?.action==='weather')return perform();if(!active)return run(labels[path],()=>request(path,data,perform),{key:path,units:units(data)});
 const task=active,weight=units(data),started=performance.now();task.expected=Math.max(task.expected,started-task.started+estimate(path,weight));stage(labels[path],25);
 const promise=(async()=>{try{const result=await perform();remember(path,weight,performance.now()-started);stage('資料已回傳，整理顯示',88);return result;}catch(error){task.failed=true;throw error;}})();return track(task,promise);
}
async function readJSON(file){if(!file)throw Error('請先選擇 JSON 檔案');stage('讀取 JSON 檔案',2);let text;
 try{
  if(typeof FileReader!=='undefined'&&file instanceof Blob){text=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onprogress=e=>{if(e.lengthComputable&&e.total>0)stage('讀取 JSON 檔案',2+e.loaded/e.total*18);};reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(Error('JSON 檔案讀取失敗'));reader.onabort=()=>reject(Error('JSON 檔案讀取已中止'));reader.readAsText(file);});}
  else text=await file.text();
  stage('解析 JSON 資料',22);await sleep(20);
  if(typeof Worker!=='undefined')return await new Promise((resolve,reject)=>{const worker=new Worker('json_worker.js?v=0.3.1.3a');const done=()=>worker.terminate();worker.onmessage=e=>{done();if(e.data.ok){stage('檢查路線資料',24);resolve(e.data.value);}else reject(Error(e.data.error));};worker.onerror=()=>{done();reject(Error('JSON 背景解析失敗，請重新讀取檔案'));};worker.postMessage(text);});
  const value=JSON.parse(text);stage('檢查路線資料',24);return value;
 }catch(error){if(active)active.failed=true;throw error;}
}
const bindings={click:{restart:'重新建立班次',demo:'載入示範路線',reverseService:'切換行駛方向',startFromStation:'切換起始站點',turnbackService:'建立折返班次',nextLap:'建立下一圈班次',apply:'匯入駕駛介面',editTab:'載入路線工坊',autoSchedule:'計算空白到站時刻',rescheduleAll:'重新計算全部時刻',previewSmooth:'計算高程平滑',previewSimplify:'計算線形簡化',restoreTerrain:'還原原始高程',applyProcessing:'套用草稿運算結果',checkRoute:'檢查路線',previewAutoObjects:'計算自動號誌配置',applyAutoObjects:'套用號誌配置',autoPlatforms:'計算自動月台'},change:{load:'讀取 JSON 路線',terrain:'匯入地形資料',geo:'匯入路線座標',sampledTerrain:'匯入高程採樣資料',dtmFile:'匯入 GeoTIFF',train:'切換列車與重新排時'}};
for(const [type,rows] of Object.entries(bindings))for(const [id,title] of Object.entries(rows)){const el=$(id),property='on'+type,previous=el?.[property];if(!previous)continue;el[property]=function(...args){return run(title,()=>previous.apply(this,args),{key:id,units:1+(args[0]?.target?.files?.[0]?.size||0)/2000000}).catch(error=>toast(error.message));};}
document.addEventListener('keydown',e=>{if(active&&e.target!==$('cancelTimetable')){e.preventDefault();e.stopImmediatePropagation();}},true);
function live(status){
 if(!active)return;
 active.live=true;
 active.percent=status.percent;
 $('loadingStage').textContent=status.stage;
 $('loadingEstimate').textContent='進度依演算階段更新。';
 paint(active);
}
window.RailLoading={run,request,readJSON,stage,live,get busy(){return !!active;}};
const originalInit=init;window.removeEventListener('DOMContentLoaded',originalInit);init=()=>run('載入駕駛介面',()=>originalInit(),{key:'init'});window.addEventListener('DOMContentLoaded',init);
})();
