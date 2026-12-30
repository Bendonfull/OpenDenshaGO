/* OpenDenshaGO 0.3.2.3c: canonical left/right views and explicit T-to-L endpoint labels. */
(function(root){
'use strict';
const $=id=>document.getElementById(id),L=root.RailStationLayout,dirs=['forward','backward'];
let selected='origin',picked=null,dragging=null,viewport=null,viewKey='',zoom=1;
const clamp=(n,a,b)=>Math.max(a,Math.min(b,n)),round=n=>Math.round(n*10)/10;
const esc=s=>escapeHTML(String(s));
const structureDefaults={type:'none',access:'none',lighting:'off',platform_doors:false};
const usageLabel=value=>({both:'預設（月台／過站）',platform:'月台軌道',pass:'過站軌道'}[value??'both']||'未知用途');
const usageOptions=value=>['both','platform','pass'].map(v=>`<option value="${v}" ${v===(value??'both')?'selected':''}>${usageLabel(v)}</option>`).join('');
const metres=n=>(Math.abs(n)<1e-9?0:Number(n)).toFixed(2).replace(/\.?0+$/,'')+'m';
const orientation='面向原路線順向：左負（−m）｜右正（＋m）';
function railColor(cfg,id){const forward=cfg.stopping_tracks?.forward?.includes(id),backward=cfg.stopping_tracks?.backward?.includes(id);return forward&&backward?'#a2dfce':forward?'#72c9ff':backward?'#ffb68a':'#8197a8';}
function mainLabel(view,id,s){const c=view.model.at(s),f=c.forward_track===id,b=c.backward_track===id;return {text:id+(f&&b?' · 順／逆':f?' · 順向':b?' · 逆向':''),color:f&&b?'#a2dfce':f?'#72c9ff':b?'#ffb68a':'#8197a8'};}
// Read the same resolved frame used by scenery; displaying a link must not create or rewrite it.
function endpoint(view,id,end){
 const f=view.frame,c=f.connections,side=end==='start'?'before':'after',s=end==='start'?f.start-f.before:f.end+f.after;
 if(!c.enabled)return {short:'未啟用',text:'主線銜接未啟用'};
 if(c.track_links?.[id]?.[end]==='none')return {short:'他線',text:'不連接（他線軌道）'};
 if(!L.connectedTrackIds(view.station.station_scene).includes(id))return {short:'未回接',text:'未回接主線'};
 const target=f.linkTargets?.[side]?.[id],main=f[end==='start'?'mainBefore':'mainAfter'],tid=target?.id||view.model.at(s).forward_track||'L1',offset=target?.offset??main?.offset??view.model.railOffset(tid,s),label=mainLabel(view,tid,s);
 return {id:tid,offset,short:tid,text:label.text+' · '+metres(offset),color:label.color};
}
function linkSummary(view,id){return '起 '+endpoint(view,id,'start').short+' · 終 '+endpoint(view,id,'end').short;}

function station(){if(selected==='origin')return draft?.start_station||null;return draft?.stations?.[Number(selected)]||null;}
function options(){return '<option value="origin">S 起始站／逆向終點</option>'+(draft?.stations||[]).map((s,i)=>`<option value="${i}">${i+1} · ${esc(s.name)}</option>`).join('');}
function rowFor(cfg,kind,id){return kind==='deck'?cfg.platforms.find(p=>p.id===id):L.allTracks(cfg).find(t=>t.id===id);}
function railRow(cfg,id){return id==='T0'?cfg.main_track:cfg.tracks.find(t=>t.id===id);}
function mutation(fn){const st=station();if(!st)return;mutate(()=>{fn(st);if(st.station_scene?.stopping_tracks)L.syncSides(st);});refreshOrigin();}
function refreshOrigin(){if(selected==='origin'&&station())for(const dir of dirs)$('originSide'+(dir==='forward'?'Forward':'Backward')).value=station()['platform_side_'+dir]||'right';}
function input(value,label,attrs){return `<input aria-label="${label}" type="number" step="0.1" ${attrs} value="${value??''}">`;}
function stopControls(cfg){
 const linked=!!cfg.stopping_tracks&&cfg.link_sides!==false,hasStops=!!cfg.stopping_tracks;
 $('stationSceneLink').textContent=linked?'已啟用手拉與停靠連動':'啟用手拉與停靠連動';$('stationSceneLink').disabled=linked;
 const rails=L.allTracks(cfg);
 $('stationSceneStopping').innerHTML=dirs.map(dir=>{
  const chosen=cfg.stopping_tracks?.[dir]||[],active=L.activeTrack(cfg,dir),random=cfg.active_tracks?.[dir]==='random';
  const side=L.sideForTrack(cfg,active.id,dir),labels={left:'左側',right:'右側',both:'兩側'};
  return `<fieldset><legend>${dir==='forward'?'順向 →':'逆向 ←'} 停靠／過站候選軌道（可複選）</legend><div class="sceneRailChoices">${rails.map(t=>`<label><input type="checkbox" data-stop-dir="${dir}" data-rail="${esc(t.id)}" ${chosen.includes(t.id)?'checked':''} ${hasStops?'':'disabled'}>${esc(t.id)}${t.usage&&t.usage!=='both'?' · '+usageLabel(t.usage):''}</label>`).join('')}</div><label>試駕優先軌道<select data-active-dir="${dir}" ${hasStops?'':'disabled'}><option value="random" ${random?'selected':''}>隨機（從勾選軌道選一條）</option>${chosen.map(id=>`<option value="${esc(id)}" ${!random&&active.id===id?'selected':''}>${esc(id)}</option>`).join('')}</select></label><p class="hint">${linked?(random?'連動 04：隨機選軌，停站開門側依抽中軌道旁的月台決定；每班次先選一次，臨時停／過狀態改變且需換軌時再選。':side?`連動 04：${labels[side]}開門`:'使用軌道未鄰接同層月台，沿用 04 開門側'):'側別連動未啟用，保留 04 手動開門設定'}</p><p class="hint">方向候選請同時勾入所需的月台及過站軌道；固定指定不符合當次用途時，改選同方向合用候選。預設用途可停靠也可過站。</p></fieldset>`;
 }).join('');
}
const appearanceDefaults={door_type:'inherit',door_side:'adjacent',canopy:'auto',columns:'auto',
    floor:'classic',safety_line:'yellow'};
const objectNames={nameplate:'站名牌',platform_number:'月台編號',clock:'時鐘',bench:'座椅',lamp:'燈具'};
const maxStationObjects=96;
let appearanceDeck='', selectedObject='';

function stationDestinations(source){
    return [draft.start_station, ...draft.stations]
        .map((st,i)=>({st,key:i===0?'origin':String(i-1)}))
        .filter(({st})=>st?.station_scene && st!==source);
}

function renderDecor(st,cfg){
    $('stationAppearanceFields').disabled=!cfg;
    $('stationObjectFields').disabled=!cfg;
    const decks=cfg?.platforms || [], objects=cfg?.objects || [];
    const deckOptions=decks.map(p=>`<option value="${esc(p.id)}">${esc(p.id)}</option>`).join('');
    if(!decks.some(deck=>deck.id===appearanceDeck))appearanceDeck=decks[0]?.id || '';
    const selector=$('stationAppearanceDeck');
    selector.innerHTML=deckOptions;
    selector.value=appearanceDeck;
    const appearance=decks.find(row=>row.id===appearanceDeck)?.appearance || {};
    for(const control of $('stationAppearanceFields').querySelectorAll('[data-platform-look]')){
        const key=control.dataset.platformLook;
        control.value=appearance[key]??appearanceDefaults[key];
    }

    if(!objects.some(row=>row.id===selectedObject))selectedObject=objects[0]?.id || '';
    const list=$('stationObjectSelect');
    list.innerHTML=objects.map(row=>`<option value="${esc(row.id)}">${esc(
        row.id+' · '+(objectNames[row.kind]||row.kind)+' · '+row.platform_id+(row.text?' · '+row.text:'')
    )}</option>`).join('');
    list.value=selectedObject;
    $('stationObjectStatus').textContent=cfg ? `${objects.length} / ${maxStationObjects} 個設備` :
        '選擇月台配置後可新增設備。';
    $('stationObjectAdd').disabled=objects.length>=maxStationObjects;
    $('stationObjectDuplicate').disabled=objects.length>=maxStationObjects;
    const row=objects.find(item=>item.id===selectedObject);
    $('stationObjectProperties').hidden=!row;
    if(row){
        $('stationObjectDeck').innerHTML=deckOptions;
        for(const control of $('stationObjectProperties').querySelectorAll('[data-station-object]')){
            const key=control.dataset.stationObject;
            control.value=row[key]??(key==='text'?'':0);
        }
        $('stationObjectText').disabled=!['nameplate','platform_number'].includes(row.kind);
    }
    const targets=$('stationObjectDestinations'), previous=new Set(Array.from(targets.selectedOptions,o=>o.value));
    targets.innerHTML=stationDestinations(st).map(({st,key})=>
        `<option value="${key}" ${previous.has(key)?'selected':''}>${esc(st.name)}</option>`).join('');
    $('stationObjectCopySelectAll').disabled=!targets.options.length;
    $('stationObjectCopyBatch').disabled=!targets.options.length || !objects.length;
}

function appendStationObject(objects,row){
    const used=new Set(objects.map(item=>item.id));
    let i=1;
    while(used.has('O'+i))i++;
    const id='O'+i;
    objects.push({...row,id});
    return id;
}

$('stationAppearanceDeck').onchange=e=>{
    appearanceDeck=e.target.value;
    const st=station();
    if(st)renderDecor(st,st.station_scene);
};
$('stationAppearanceFields').onchange=e=>{
    const key=e.target.dataset.platformLook;
    if(!key)return;
    mutation(st=>{
        const deck=st.station_scene.platforms.find(row=>row.id===appearanceDeck);
        deck.appearance={...deck.appearance,[key]:e.target.value};
        if(e.target.value===appearanceDefaults[key])delete deck.appearance[key];
        if(!Object.keys(deck.appearance).length)delete deck.appearance;
    });
};
$('stationObjectSelect').onchange=e=>{
    selectedObject=e.target.value;
    render();
};
$('stationObjectAdd').onclick=()=>mutation(st=>{
    const cfg=st.station_scene, objects=cfg.objects??=[];
    if(objects.length>=maxStationObjects)return;
    const kind=$('stationObjectAddKind').value;
    selectedObject=appendStationObject(objects,{kind,platform_id:appearanceDeck||cfg.platforms[0].id,
        position_m:0,offset_m:0,height_m:0,rotation_deg:0,text:''});
});
$('stationObjectProperties').onchange=e=>{
    const control=e.target, key=control.dataset.stationObject;
    if(!key)return;
    const numeric=control.type==='number';
    const value=numeric?Number(control.value):control.value;
    if(numeric && (control.value==='' || !Number.isFinite(value) ||
        value<Number(control.min) || value>Number(control.max))){
        toast('請輸入範圍內的設備位置或角度');
        render();
        return;
    }
    mutation(st=>{st.station_scene.objects.find(row=>row.id===selectedObject)[key]=value;});
};
$('stationObjectRemove').onclick=()=>mutation(st=>{
    const cfg=st.station_scene;
    cfg.objects=cfg.objects.filter(row=>row.id!==selectedObject);
    if(!cfg.objects.length)delete cfg.objects;
});
$('stationObjectDuplicate').onclick=()=>mutation(st=>{
    const objects=st.station_scene.objects;
    if(objects.length>=maxStationObjects)return;
    selectedObject=appendStationObject(objects,objects.find(row=>row.id===selectedObject));
});
$('stationObjectCopySelectAll').onclick=()=>{
    for(const option of $('stationObjectDestinations').options)option.selected=true;
};
$('stationObjectCopyBatch').onclick=()=>{
    const selected=new Set(Array.from($('stationObjectDestinations').selectedOptions,o=>o.value));
    if(!selected.size){toast('請先選擇目的車站');return;}
    mutation(source=>{
        const from=source.station_scene;
        for(const {st,key} of stationDestinations(source)){
            if(!selected.has(key))continue;
            const target=st.station_scene, objects=target.objects??=[];
            if(objects.length+from.objects.length>maxStationObjects)throw Error(st.name+' 的設備將超出上限');
            for(const item of from.objects){
                const index=from.platforms.findIndex(p=>p.id===item.platform_id);
                const platform=target.platforms.find(p=>p.id===item.platform_id) || target.platforms[index];
                if(!platform)throw Error(st.name+' 缺少可對應的月台 '+item.platform_id);
                appendStationObject(objects,{...item,platform_id:platform.id});
            }
        }
    });
};
function render(){if(!$('stationSceneStation')||!draft)return;
 if(dragging&&dragging.st!==station())cancelDrag();
 const select=$('stationSceneStation');select.innerHTML=options();if(!station()&&draft.stations.length)selected='0';select.value=selected;
 const st=station(),cfg=st?.station_scene;
 $('stationCopyStatus').textContent='';
 $('stationSceneControls').hidden=!st;
 $('stationSceneStatus').textContent=!st?'請先在 04 建立 S 起始站或停靠站。':cfg?`${cfg.platforms.length} 座月台，${(cfg.tracks||[]).length+1} 條軌道。拖曳月台／軌道可移動，拖曳月台兩側圓點可調整寬度。`:'使用舊版月台外觀；選擇月台形式後可手拉編輯。';
 if(!st)return;
 renderDecor(st,cfg);
 for(const button of $('stationSceneControls').querySelectorAll('[data-copy-section]'))button.disabled=!cfg;
 const key=(st.id||st.name)+':'+selected;if(viewKey!==key){viewKey=key;viewport=null;zoom=1;picked=null;}
 $('stationSceneType').value=cfg?.type||'legacy';$('stationSceneStyle').value=cfg?.style||'canopy';
 $('stationSceneTools').hidden=!cfg;$('stationSceneStopping').hidden=!cfg;
 const structureEditor=$('stationStructureEditor');
 structureEditor.hidden=!cfg;
 for(const field of structureEditor.querySelectorAll('[data-structure]')){
  const key=field.dataset.structure,value=cfg?.structure?.[key]??structureDefaults[key];
  if(field.type==='checkbox')field.checked=value;
  else field.value=value;
 }
 $('stationScenePlatforms').innerHTML=(cfg?.platforms||[]).map((p,i)=>`<tr class="${picked?.kind==='deck'&&picked.id===p.id?'selectedRow':''}"><td><button data-pick-deck="${esc(p.id)}">${esc(p.id)}</button></td><td>${input(p.offset_m,'月台橫向位置',`min="-150" max="150" data-deck="${i}" data-key="offset_m"`)}</td><td>${input(p.width_m,'月台寬度',`min="1.5" max="24" data-deck="${i}" data-key="width_m"`)}</td><td>${input(p.length_m,'月台長度',`min="10" max="1000" placeholder="跟隨 04" data-deck="${i}" data-key="length_m"`)}</td><td>${input(p.center_shift_m||0,'前後位移',`min="-500" max="500" data-deck="${i}" data-key="center_shift_m"`)}</td><td>${input(p.level_m||0,'樓層高度',`min="-15" max="30" data-deck="${i}" data-key="level_m"`)}</td><td><input aria-label="遮棚" type="checkbox" data-deck="${i}" data-key="roof" ${p.roof?'checked':''}></td><td><button type="button" data-remove-deck="${i}">刪除</button></td></tr>`).join('');
 $('stationSceneTracks').innerHTML=(cfg?L.allTracks(cfg):[]).map(t=>`<tr><td><button data-pick-rail="${esc(t.id)}">${esc(t.id)}${t.id==='T0'?' 主軌':''}</button></td><td>${input(t.offset_m,'軌道橫向位置',`min="-160" max="160" data-rail-row="${esc(t.id)}" data-key="offset_m"`)}</td><td>${input(t.level_m,'軌道樓層高度',`min="-15" max="30" data-rail-row="${esc(t.id)}" data-key="level_m"`)}</td><td><select aria-label="${esc(t.id)} 軌道用途" data-track-usage="${esc(t.id)}">${usageOptions(t.usage)}</select></td><td>${t.id==='T0'?'主軌道保留':`<button type="button" data-remove-rail="${esc(t.id)}">刪除</button>`}</td></tr>`).join('');
 if(cfg)for(const t of L.allTracks(cfg)){const node=$('stationSceneTracks').querySelector('[data-track-usage="'+t.id+'"]');if(node)node.value=t.usage??'both';}
 $('stationSceneAddDeck').disabled=!cfg||cfg.platforms.length>=24;$('stationSceneAddTrack').disabled=!cfg||(cfg.tracks||[]).length>=24;
 if(cfg){const view=stationPlan(st,cfg);stopControls(cfg);connectionControls(st,cfg,view);crossSection(st,cfg,view);}else {$('stationSceneConnections').innerHTML='';$('stationScenePlan').innerHTML='';crossSection(st,cfg);}
}
function stationPlan(st,cfg){
 if(root.getEditorTrackPlan){try{const plan=getEditorTrackPlan(),station=plan?.scene.platforms.find(p=>Math.abs(p.center-st.center)<.001);if(station?._connectionFrame)return {plan,station,frame:station._connectionFrame,model:plan.scene.network};}catch{}}
 const station={...st,platform:Number(st.platform)||160},frame=L.connectionFrame(station),model=root.RailTrackNetwork?RailTrackNetwork.create(draft,'forward',false):{enabled:false,railsAt:()=>[{id:'L1',offset:0}],railOffset:()=>0,drivingOffset:()=>0,at:()=>({count:1,forward_track:'L1',backward_track:'L1'})};frame.mainBefore={offset:model.drivingOffset(frame.start-frame.before),level:0};frame.mainAfter={offset:model.drivingOffset(frame.end+frame.after),level:0};L.setFrameLinks(station,frame,model);return {plan:null,station,frame,model};
}
function rampEditor(view,c,rails){
 const f=view.frame,split=c.start_transition_m!=null||c.end_transition_m!=null;
 const input=(key,label)=>`<label>${label} m<input type="number" required min="10" max="10000" step="any" data-connection="${key}" value="${c[key]??c.transition_m}"></label>`;
 const signed=n=>(n>0?'+':'')+n.toFixed(2);
 function summary(rail,start){
  const endKey=start?'start':'end',span=start?f.before:f.after;
  if(!f.connections.enabled||c.track_links?.[rail.id]?.[endKey]==='none'||!L.connectedTrackIds(view.station.station_scene).includes(rail.id))return '未銜接';
  if(span<=0)return '無可用距離';
  const a=start?f.start-span:f.end,b=a+span;
  const height=s=>(view.plan?.world(s)?.z??0)+L.railPosition(view.station,rail.id,s,'forward',f).level;
  const dz=height(b)-height(a);
  return `${metres(span)} ／ ${signed(dz)} m ／ ${signed(100*dz/span)}%`;
 }
 return `<div class="row"><h4>站端變化距離與坡度</h4><button type="button" data-copy-section="ramps">複製到所有車站</button></div>
 <label class="check"><input type="checkbox" data-split-ramp="1" ${split?'checked':''}>兩端分開設定</label>
 <div class="fields">${split?input('start_transition_m','起點端距離')+input('end_transition_m','終點端距離'):input('transition_m','兩端共用距離')}</div>
 <div class="scroll"><table><caption>原路線順向 · 實際距離／軌面高差／平均坡度</caption><thead><tr><th>軌道</th><th>起點端 → 月台</th><th>月台 → 終點端</th></tr></thead><tbody>
 ${rails.map(t=>`<tr><th>${esc(t.id)}</th><td>${summary(t,true)}</td><td>${summary(t,false)}</td></tr>`).join('')}</tbody></table></div>`;
}
function connectionControls(st,cfg,view){
 const sideOptions=value=>[['auto','自動'],['left','向左偏（原路線順向）'],['right','向右偏（原路線順向）']].map(([v,label])=>`<option value="${v}" ${value===v?'selected':''}>${label}</option>`).join('');
 const orderOptions=value=>[['legacy','沿用舊版'],['height_first','先改高度，再分離軌道'],['lateral_first','先分離軌道，再改高度']].map(([v,label])=>`<option value="${v}" ${value===v?'selected':''}>${label}</option>`).join('');
 const c=L.connectionSettings(cfg),rails=L.allTracks(cfg),random=Object.values(cfg.active_tracks||{}).includes('random'),f=view.frame,model=view.model;
 const options=(end,value)=>{const s=end==='start'?f.start-f.before:f.end+f.after,rows=root.RailTrackNetwork?RailTrackNetwork.ids(model.at(s)):['L1'];return `<option value="auto" ${value==='auto'?'selected':''}>自動：最近主線</option><option value="none" ${value==='none'?'selected':''}>不連接（他線軌道）</option>`+(!rows.includes(value)&&!['auto','none'].includes(value)?`<option value="${esc(value)}" selected>${esc(value)}（此端不存在）</option>`:'')+rows.map(id=>`<option value="${id}" ${value===id?'selected':''}>${id}</option>`).join('');};
 const linked=!!c.track_links,required=new Set([c.start_track,c.end_track,...Object.values(cfg.stopping_tracks||{}).flat()]),connected=new Set(L.connectedTrackIds(cfg));
 let recommendation=null;try{if(root.RailConnectionGuidance)recommendation=RailConnectionGuidance.station(st,draft,trains,workshopTrainId());}catch{}
 const controls=root.RailGuidanceControls?RailGuidanceControls.form(draft,trains,workshopTrainId()):'';
 $('stationSceneConnections').innerHTML=`<div class="row"><h4>逐軌主線銜接</h4><button type="button" data-copy-section="connections" aria-label="逐軌主線銜接：複製到所有車站">複製到所有車站</button></div><label><input type="checkbox" data-connection="enabled" ${c.enabled?'checked':''} ${random?'disabled':''}>啟用主線銜接${random?'（隨機停靠自動啟用）':''}</label><p class="hint">每條 T 軌道可獨立指定兩端接入的 L 軌道；選擇「不連接」時，該端保留原位置與高度，作為不接入本線的他線軌道。名稱均以原路線順向為準。${linked?'目前使用逐軌銜接。':'目前沿用舊版共同端點；修改任一指定或按下方按鈕即改用逐軌銜接。'}</p><p class="hint">銜接順序以「從該端主線進入本站月台」為準；離站按相反順序。外叉左右均以原路線順向為準，兩端可獨立設定；同層相鄰分支請依斷面左右分別指定，避免繞行交叉。</p><div class="fields">${['start','end'].map(end=>`<label>${end==='start'?'起點端':'終點端'}進站銜接順序<select data-connection="${end}_order">${orderOptions(c[end+'_order']||'legacy')}</select></label>`).join('')}</div><div class="scroll"><table class="stationTrackLinks"><thead><tr><th>月台軌道</th><th>起點端連接主線</th><th>終點端連接主線</th></tr></thead><tbody>${rails.map(t=>`<tr><td>${esc(t.id)}</td>${['start','end'].map(end=>`<td><select aria-label="${esc(t.id)} ${end==='start'?'起點端':'終點端'}連接主線" data-station-link="${esc(t.id)}" data-link-end="${end}">${options(end,c.track_links?.[t.id]?.[end]||'auto')}</select><small class="stationResolvedLink" data-resolved-link="${esc(t.id)}" data-link-end="${end}">實際：${esc(endpoint(view,t.id,end).text)}</small><label>外叉偏向<select data-ramp-side="${esc(t.id)}" data-link-end="${end}">${sideOptions(c.track_links?.[t.id]?.[end+'_side']||'auto')}</select></label></td>`).join('')}</tr>`).join('')}</tbody></table></div><button type="button" data-nearest-station-links>依最近主線建立逐軌銜接</button>${controls}${rampEditor(view,c,rails)}${recommendation?`<div class="stationRecommendations"><strong>建議至少 ${recommendation.length_m}m</strong>｜${esc(recommendation.name)} · 車長 ${recommendation.train.length}m · 設計 ${recommendation.speed_kmh}km/h<button type="button" data-use-station-recommendation>套用車型建議長度</button><p class="hint">依車長、速度、橫移、高差及舒適度估算；此為遊戲建議值。${Math.min(c.start_transition_m??c.transition_m,c.end_transition_m??c.transition_m)<recommendation.length_m?'<span class="connectionWarning">目前設定短於車型建議。</span>':''}${Math.min(f.before,f.after)+.01<recommendation.length_m?`<span class="connectionWarning">本站兩端實際可用 ${Math.round(f.before)}／${Math.round(f.after)}m；受鄰站或路線邊界限制，無法完整容納建議長度。</span>`:''}</p></div>`:''}<details><summary>舊版共同端點設定（無逐軌指定時使用）</summary><div class="fields">${[['start_track','起點端 T 軌道'],['end_track','終點端 T 軌道']].map(([key,label])=>`<label>${label}<select data-connection="${key}">${rails.map(t=>`<option value="${esc(t.id)}" ${c[key]===t.id?'selected':''}>${esc(t.id)}</option>`).join('')}</select></label>`).join('')}</div></details><div class="sceneRailChoices">${rails.map(t=>`<label><input type="checkbox" data-branch="${esc(t.id)}" ${connected.has(t.id)?'checked':''} ${required.has(t.id)||linked?'disabled':''}>${esc(t.id)} 回接</label>`).join('')}</div>`;
 for(const node of $('stationSceneConnections').querySelectorAll('[data-station-link]'))node.value=c.track_links?.[node.dataset.stationLink]?.[node.dataset.linkEnd]||'auto';
 const automatic=view.plan?.scene.autoCrossovers.filter(c=>c.station===view.station)||[];
 const start=Math.min(f.start-f.before,...automatic.map(c=>c.start)),end=Math.max(f.end+f.after,...automatic.map(c=>c.end)),targets=Object.values(f.linkTargets||{}).flatMap(rows=>Object.values(rows)).filter(Boolean),positions=[0,...Object.values(f.rampTargets||{}).flatMap(rows=>Object.values(rows)).map(t=>t.offset),...rails.map(t=>t.offset_m),...targets.map(t=>t.offset),...model.railsAt(start).map(t=>t.offset),...model.railsAt(end).map(t=>t.offset),...(view.station._bypasses||[]).map(t=>t.offset),...cfg.platforms.flatMap(p=>[p.offset_m-p.width_m/2,p.offset_m+p.width_m/2])],lo=Math.min(...positions)-3,hi=Math.max(...positions)+3;
 // Lateral coordinate is horizontal in every workshop view. Forward travel is up in this plan.
 const X=x=>76+(x-lo)/(hi-lo)*748,Y=s=>350-(s-start)/Math.max(.001,end-start)*250;
 let svg=`<text x="450" y="22" text-anchor="middle" fill="currentColor" font-size="13">${orientation}</text><text x="16" y="70" fill="currentColor" font-size="12">終點端</text><text x="16" y="386" fill="currentColor" font-size="12">起點端</text><path d="M34 265V155l-5 10m5-10 5 10" fill="none" stroke="#98adba"/><text x="34" y="285" text-anchor="middle" fill="currentColor" font-size="11">順向 ↑</text><line x1="${X(0)}" y1="88" x2="${X(0)}" y2="356" stroke="#98adba" stroke-dasharray="5 5" opacity=".6"/><text x="${X(0)}" y="408" text-anchor="middle" fill="currentColor" font-size="11">0m 基準</text>`;
 for(const p of cfg.platforms){const length=p.length_m||view.station.platform||160,center=st.center+(p.center_shift_m||0);svg+=`<rect data-plan-platform="${esc(p.id)}" x="${X(p.offset_m-p.width_m/2)}" y="${Y(center+length/2)}" width="${X(p.offset_m+p.width_m/2)-X(p.offset_m-p.width_m/2)}" height="${Math.max(2,Y(center-length/2)-Y(center+length/2))}" fill="#a9aa91" opacity=".6"/><text x="${X(p.offset_m)}" y="${Y(center)+4}" text-anchor="middle" fill="currentColor" font-size="12">${esc(p.id)}</text>`;}
 if(view.plan){const scene=view.plan.scene;for(const item of view.station._bypasses||[]){let d='';for(let i=0;i<=120;i++){const s=start+(end-start)*i/120,p=scene.physicalRailPosition(item.id,s);d+=(d?' L':'M')+X(p.offset).toFixed(1)+' '+Y(s).toFixed(1);}svg+=`<path data-plan-bypass="${esc(item.id)}" d="${d}" fill="none" stroke="#8197a8" stroke-width="1.5"/>`;}}
 for(const t of rails){const isLinked=c.enabled&&connected.has(t.id);let d='';for(let i=0;i<=120;i++){const s=start+(end-start)*i/120;if(!isLinked&&(s<f.start||s>f.end)&&!(c.enabled&&L.disconnectedAt(view.station,t.id,s,'forward',f)))continue;const p=isLinked||c.enabled&&L.disconnectedAt(view.station,t.id,s,'forward',f)?L.railPosition(view.station,t.id,s,'forward',f):{offset:t.offset_m};d+=(d?' L':'M')+X(p.offset).toFixed(1)+' '+Y(s).toFixed(1);}const color=railColor(cfg,t.id),stack=rails.filter(u=>u.offset_m===t.offset_m&&u.level_m<t.level_m).length,labelY=Y(st.center)-12+stack*34;svg+=`<path data-plan-rail="${esc(t.id)}" data-offset-m="${t.offset_m}" data-level-m="${t.level_m}" d="${d}" fill="none" stroke="${color}" stroke-width="2" ${t.level_m?'stroke-dasharray="6 3"':''}><title>${esc(t.id)}：${esc(linkSummary(view,t.id))}</title></path><text data-plan-label="${esc(t.id)}" x="${X(t.offset_m)+7}" y="${labelY}" fill="${color}" font-size="12">${esc(t.id)}${t.level_m?'（高 '+metres(t.level_m)+'）':''}</text>`;}
 for(const [side,s,labelY] of [['start',start,370],['end',end,65]])for(const t of model.railsAt(s).filter(t=>!root.RailTrackNetwork||RailTrackNetwork.ids(model.at(s)).includes(t.id))){const label=mainLabel(view,t.id,s);svg+=`<text data-plan-main="${esc(t.id)}" data-plan-end="${side}" data-offset-m="${t.offset}" x="${X(t.offset)}" y="${labelY}" text-anchor="middle" fill="${label.color}" font-size="12">${esc(label.text)}</text><text x="${X(t.offset)}" y="${labelY+15}" text-anchor="middle" fill="currentColor" font-size="10">${metres(t.offset)}</text>`;}
 if(view.plan)for(const cross of automatic)for(const opposite of (cross.double?[false,true]:[false])){let d='';for(let i=0;i<=48;i++){const s=cross.start+(cross.end-cross.start)*i/48,p=view.plan.scene.crossoverPosition(cross,s,opposite);d+=(d?' L':'M')+X(p.offset).toFixed(1)+' '+Y(s).toFixed(1);}svg+=`<path data-scene-crossover="${esc(cross.key)}" d="${d}" fill="none" stroke="#ddadff" stroke-width="1.8"/>`;}
 for(const row of cfg.objects||[]){
  const deck=cfg.platforms.find(p=>p.id===row.platform_id);
  if(!deck)continue;
  const s=st.center+(deck.center_shift_m||0)+(Number(row.position_m)||0);
  const side=deck.offset_m+(Number(row.offset_m)||0);
  if(s<start||s>end||side<lo||side>hi)continue;
  const current=row.id===selectedObject;
  svg+=`<circle data-plan-object="${esc(row.id)}" cx="${X(side)}" cy="${Y(s)}" r="${current?6:4}" fill="${current?'#ffda85':'#7ee3ca'}" stroke="#13252e"><title>${esc(row.id+' · '+(objectNames[row.kind]||row.kind))}</title></circle>`;
 }
 $('stationScenePlan').setAttribute('viewBox','0 0 900 430');$('stationScenePlan').innerHTML=svg;
}
function fit(cfg){
 const rails=L.allTracks(cfg),xs=[-8,8,...rails.flatMap(t=>[t.offset_m-3,t.offset_m+3]),...cfg.platforms.flatMap(p=>[p.offset_m-p.width_m/2-2,p.offset_m+p.width_m/2+2])],ys=[-2,6,...rails.map(t=>t.level_m),...cfg.platforms.flatMap(p=>[p.level_m||0,(p.level_m||0)+5.5])];
 const left=Math.min(...xs),right=Math.max(...xs),bottom=Math.min(...ys),top=Math.max(...ys);
 return {cx:(left+right)/2,cy:(bottom+top)/2,scale:Math.min(800/(right-left),260/(top-bottom))};
}
function crossSection(st,cfg,view=cfg?stationPlan(st,cfg):null){
 const node=$('stationSceneCross');node.setAttribute('viewBox','0 0 900 360');
 if(!cfg){node.innerHTML='<text x="450" y="180" fill="currentColor" text-anchor="middle">舊版月台布局：使用 04 開門側</text>';return;}
 if(!viewport)viewport=fit(cfg);const scale=viewport.scale*zoom,x=v=>450+(v-viewport.cx)*scale,y=v=>180-(v-viewport.cy)*scale;
 const gridStep=scale>16?1:scale>6?5:10,items=[`<text x="450" y="14" text-anchor="middle" fill="currentColor" font-size="11">${orientation}</text>`];
 for(let v=Math.ceil((viewport.cx-450/scale)/gridStep)*gridStep;v<=viewport.cx+450/scale;v+=gridStep)items.push(`<line x1="${x(v)}" y1="18" x2="${x(v)}" y2="335" stroke="currentColor" opacity="${v===0?.3:.08}"/><text x="${x(v)}" y="351" text-anchor="middle" fill="currentColor" font-size="11">${v}m</text>`);
 for(let v=Math.ceil((viewport.cy-155/scale)/gridStep)*gridStep;v<=viewport.cy+155/scale;v+=gridStep)items.push(`<line x1="30" y1="${y(v)}" x2="880" y2="${y(v)}" stroke="currentColor" opacity="${v===0?.3:.08}"/><text x="5" y="${y(v)-3}" fill="currentColor" font-size="10">${v}m</text>`);
 const errors=L.issues(cfg),bad=errors.length>0;
 for(const p of cfg.platforms){const a=x(p.offset_m-p.width_m/2),b=x(p.offset_m+p.width_m/2),top=y((p.level_m||0)+.95),bottom=y(p.level_m||0),active=picked?.kind==='deck'&&picked.id===p.id;
  items.push(`<g tabindex="0" role="button" aria-label="月台 ${esc(p.id)}，方向鍵移動，Shift 方向鍵調整寬度" data-scene-kind="deck" data-id="${esc(p.id)}" class="sceneObject${active?' scenePicked':''}"><rect x="${a}" y="${top}" width="${b-a}" height="${Math.max(5,bottom-top)}" rx="2" fill="${bad?'#b99b7d':'#c3b9a1'}" stroke="${active?'#71d6fa':'#dfd2b1'}" stroke-width="${active?3:1}"/><rect x="${a}" y="${top-5}" width="${b-a}" height="${Math.max(18,bottom-top+10)}" fill="transparent"/><text x="${x(p.offset_m)}" y="${top-10}" text-anchor="middle" fill="currentColor" font-size="14">${esc(p.id)}</text>`);
  if(p.roof){
   const left=p.offset_m-p.width_m/2,right=p.offset_m+p.width_m/2;
   const roof=root.RailStationStructures?.roofProfile(left,right,p.appearance?.canopy)||[[left,0],[right,0]];
   const points=roof.map(([side,rise])=>x(side)+','+y((p.level_m||0)+4.75+rise)).join(' ');
   items.push(`<polyline points="${points}" fill="none" stroke="#82989a" stroke-width="4" pointer-events="none"/>`);
  }
  for(const [edge,X] of [['left',a],['right',b]])items.push(`<circle class="sceneWidthHandle" data-scene-kind="deck" data-id="${esc(p.id)}" data-edge="${edge}" cx="${X}" cy="${top+3}" r="6" fill="#71d6fa" stroke="#13252e"/>`);
  items.push('</g>');
 }
 for(const t of L.allTracks(cfg)){const X=x(t.offset_m),Y=y(t.level_m),forward=cfg.stopping_tracks?.forward?.includes(t.id),backward=cfg.stopping_tracks?.backward?.includes(t.id),active=picked?.kind==='rail'&&picked.id===t.id,color=railColor(cfg,t.id);
  const badges=[forward?'順'+(cfg.active_tracks?.forward==='random'?'?':L.activeTrack(cfg,'forward').id===t.id?'★':''):'',backward?'逆'+(cfg.active_tracks?.backward==='random'?'?':L.activeTrack(cfg,'backward').id===t.id?'★':''):''].filter(Boolean).join('／');
  items.push(`<g tabindex="0" role="button" aria-label="軌道 ${esc(t.id)}，${esc(linkSummary(view,t.id))}，方向鍵移動" data-scene-kind="rail" data-id="${esc(t.id)}" data-offset-m="${t.offset_m}" class="sceneObject${active?' scenePicked':''}"><rect x="${X-1.5*scale}" y="${Y-6}" width="${3*scale}" height="18" fill="${active?'#264b62':'transparent'}" stroke="${active?'#71d6fa':'none'}"/><line x1="${X-1.2*scale}" y1="${Y+4}" x2="${X+1.2*scale}" y2="${Y+4}" stroke="#657780" stroke-width="5"/><rect x="${X-.72*scale-2}" y="${Y-2}" width="4" height="7" fill="${color}"/><rect x="${X+.72*scale-2}" y="${Y-2}" width="4" height="7" fill="${color}"/><text x="${X}" y="${Y+28}" text-anchor="middle" fill="${color}" font-size="13">${esc(t.id)}${badges?' · '+badges:''}</text><text x="${X}" y="${Y+44}" text-anchor="middle" fill="${color}" font-size="9">${esc(linkSummary(view,t.id))}<title>起點端：${esc(endpoint(view,t.id,'start').text)}；終點端：${esc(endpoint(view,t.id,'end').text)}</title></text></g>`);
 }
 node.innerHTML=items.join('');
 $('stationSceneSelection').textContent=picked?`${picked.kind==='deck'?'月台':'軌道'} ${picked.id}｜拖曳移動；方向鍵每次 0.1m，Shift＋左右鍵調整月台寬度。`:'點選月台或軌道；滑鼠滾輪縮放，空白處拖曳平移；雙擊空白處顯示全部。';
 $('stationSceneWarnings').textContent=errors.length?'配置待修正：'+errors.slice(0,4).join('；')+'。重疊修正後才能試駕。':'';
}
function svgPoint(e){const box=$('stationSceneCross').getBoundingClientRect(),scale=Math.min(box.width/900,box.height/360)||1;return {x:(e.clientX-box.left-(box.width-900*scale)/2)/scale,y:(e.clientY-box.top-(box.height-360*scale)/2)/scale};}
function cancelDrag(){if(!dragging)return;dragging=null;render();}
const cross=$('stationSceneCross');
document.addEventListener('keydown',e=>{if(dragging&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();cancelDrag();}},true);
cross.addEventListener('pointerdown',e=>{
 const st=station();if(!st?.station_scene||e.button>0||dragging)return;
 const obj=e.target.closest('[data-scene-kind]'),pos=svgPoint(e);e.preventDefault();
 if(obj)picked={kind:obj.dataset.sceneKind,id:obj.dataset.id};else picked=null;
 const cfg=L.ensure(L.copy(st.station_scene));dragging={st,pointer:e.pointerId,start:pos,base:cfg,cfg:L.copy(cfg),view:{...viewport},kind:obj?.dataset.sceneKind,id:obj?.dataset.id,edge:e.target.dataset.edge,moved:false};
 cross.setPointerCapture?.(e.pointerId);crossSection(st,cfg);
});
cross.addEventListener('pointermove',e=>{
 const d=dragging;if(!d||e.pointerId!==d.pointer)return;const pos=svgPoint(e),dx=(pos.x-d.start.x)/(d.view.scale*zoom),dy=-(pos.y-d.start.y)/(d.view.scale*zoom);
 d.moved=d.moved||Math.hypot(pos.x-d.start.x,pos.y-d.start.y)>2;
 if(!d.kind){viewport={...d.view,cx:d.view.cx-dx,cy:d.view.cy-dy};crossSection(d.st,d.cfg);return;}
 d.cfg=L.copy(d.base);const original=rowFor(d.base,d.kind,d.id),row=d.kind==='deck'?rowFor(d.cfg,d.kind,d.id):railRow(d.cfg,d.id);
 if(d.edge){const opposite=original.offset_m+(d.edge==='left'?1:-1)*original.width_m/2;const width=clamp(original.width_m+(d.edge==='left'?-dx:dx),1.5,24);row.width_m=round(width);row.offset_m=round(opposite+(d.edge==='left'?-1:1)*row.width_m/2);row.offset_m=clamp(row.offset_m,-150,150);}
 else {row.offset_m=round(clamp(original.offset_m+dx,d.kind==='deck'?-150:-160,d.kind==='deck'?150:160));row.level_m=round(clamp(original.level_m+dy,-15,30));}
 d.cfg.type='custom';crossSection(d.st,d.cfg);
});
function finishDrag(e){const d=dragging;if(!d||e.pointerId!==d.pointer)return;dragging=null;cross.releasePointerCapture?.(e.pointerId);if(d.kind&&d.moved)mutation(st=>st.station_scene=d.cfg);else render();}
cross.addEventListener('pointerup',finishDrag);cross.addEventListener('pointercancel',cancelDrag);cross.addEventListener('lostpointercapture',()=>{if(dragging)cancelDrag();});
cross.addEventListener('wheel',e=>{if(!station()?.station_scene)return;e.preventDefault();zoom=clamp(zoom*(e.deltaY<0?1.2:1/1.2),.25,12);crossSection(station(),station().station_scene);},{passive:false});
cross.addEventListener('dblclick',e=>{if(!e.target.closest('[data-scene-kind]')){$('stationSceneFit').click();}});
cross.addEventListener('keydown',e=>{
 if(e.key==='Escape'){e.stopPropagation();cancelDrag();return;}
 const obj=e.target.closest('[data-scene-kind]');if(!obj||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;
 e.preventDefault();e.stopPropagation();picked={kind:obj.dataset.sceneKind,id:obj.dataset.id};
 mutation(st=>{const cfg=L.ensure(st.station_scene),row=picked.kind==='deck'?rowFor(cfg,'deck',picked.id):railRow(cfg,picked.id);if(e.shiftKey&&picked.kind==='deck'&&['ArrowLeft','ArrowRight'].includes(e.key))row.width_m=round(clamp(row.width_m+(e.key==='ArrowLeft'?-.1:.1),1.5,24));else {const k=['ArrowLeft','ArrowRight'].includes(e.key)?'offset_m':'level_m',delta=['ArrowLeft','ArrowDown'].includes(e.key)?-.1:.1;row[k]=round(clamp(row[k]+delta,k==='level_m'?-15:picked.kind==='deck'?-150:-160,k==='level_m'?30:picked.kind==='deck'?150:160));}cfg.type='custom';});
 cross.querySelector(`[data-scene-kind="${picked.kind}"][data-id="${CSS.escape(picked.id)}"]`)?.focus();
});
$('stationSceneStation').addEventListener('change',e=>{
 cancelDrag();selected=e.target.value;viewport=null;picked=null;appearanceDeck='';selectedObject='';
 for(const option of $('stationObjectDestinations').options)option.selected=false;
 render();
});
$('stationSceneType').addEventListener('change',e=>{
 const value=e.target.value,style=$('stationSceneStyle').value;
 viewport=null;
 mutation(st=>{
  if(value==='legacy'){delete st.station_scene;return;}
  const prior=st.station_scene;
  const cfg=L.ensure(L.preset(value,st.platform_side_forward==='left'?'left':'right',style));
  if(prior?.objects?.some(row=>!cfg.platforms.some(p=>p.id===row.platform_id))){
   throw Error('請先將受影響的設備移至保留的月台，再切換月台配置');
  }
  if(prior?.structure)cfg.structure=prior.structure;
  if(prior?.objects)cfg.objects=prior.objects;
  for(const deck of cfg.platforms){
   const appearance=prior?.platforms.find(p=>p.id===deck.id)?.appearance;
   if(appearance)deck.appearance=appearance;
  }
  st.station_scene=cfg;
  if(root.RailTrackNetwork)cfg.mainline_connections.track_links=L.nearestLinks(cfg,RailTrackNetwork.create(draft,'forward',false),st.center,Number(st.platform)||160);
  if(root.RailConnectionGuidance)cfg.mainline_connections.transition_m=Math.min(10000,RailConnectionGuidance.station(st,draft,trains,workshopTrainId()).length_m);
  for(const dir of dirs)if(st['platform_side_'+dir]==='random')L.fromLegacy(st,dir,'random');
 });
});
$('stationSceneStyle').addEventListener('change',e=>{const style=e.target.value;mutation(st=>{if(st.station_scene){st.station_scene.style=style;st.station_scene.platforms.forEach(p=>p.roof=style!=='open');}});});
$('stationSceneLink').onclick=()=>mutation(st=>{L.ensure(st.station_scene).link_sides=true;for(const dir of dirs)if(st['platform_side_'+dir]==='random')L.fromLegacy(st,dir,'random');});
$('stationSceneCenter').onclick=()=>{viewport=null;mutation(st=>{L.centerPlatforms(st.station_scene);if(L.allTracks(st.station_scene).some(t=>Math.abs(t.offset_m)>160)||st.station_scene.platforms.some(p=>Math.abs(p.offset_m)>150))throw Error('置中後超出允許範圍，請先調整配置');st.station_scene.type='custom';});};
$('stationSceneFit').onclick=()=>{viewport=null;zoom=1;if(station())crossSection(station(),station().station_scene);};
for(const [id,mult] of [['stationSceneZoomIn',1.25],['stationSceneZoomOut',.8]])$(id).onclick=()=>{zoom=clamp(zoom*mult,.25,12);crossSection(station(),station().station_scene);};
$('stationSceneControls').addEventListener('change',e=>{
 const d=e.target.dataset;
 if(d.structure){
  const value=e.target.type==='checkbox'?e.target.checked:e.target.value;
  mutation(st=>{
   const structure={...structureDefaults,...st.station_scene.structure,[d.structure]:value};
   if(Object.keys(structureDefaults).every(key=>structureDefaults[key]===structure[key]))delete st.station_scene.structure;
   else st.station_scene.structure=structure;
  });
  return;
 }
 if(d.trackUsage){const value=e.target.value;if(!['both','platform','pass'].includes(value))return;mutation(st=>{const cfg=L.ensure(st.station_scene);railRow(cfg,d.trackUsage).usage=value;});return;}
 if(d.rampSide){const value=e.target.value;mutation(st=>{const cfg=L.ensure(st.station_scene),c=cfg.mainline_connections;c.track_links??=root.RailTrackNetwork?L.nearestLinks(cfg,RailTrackNetwork.create(draft,'forward',false),st.center,Number(st.platform)||160):Object.fromEntries(L.allTracks(cfg).map(t=>[t.id,{start:'auto',end:'auto'}]));c.track_links[d.rampSide][d.linkEnd+'_side']=value;});return;}
 if(d.stationLink){const value=e.target.value;mutation(st=>{const cfg=L.ensure(st.station_scene),c=cfg.mainline_connections;if(!c.track_links)c.track_links=root.RailTrackNetwork?L.nearestLinks(cfg,RailTrackNetwork.create(draft,'forward',false),st.center,Number(st.platform)||160):Object.fromEntries(L.allTracks(cfg).map(t=>[t.id,{start:'auto',end:'auto'}]));c.track_links[d.stationLink][d.linkEnd]=value;c.enabled=true;});return;}
 if(d.stopDir){const checked=e.target.checked;mutation(st=>{const cfg=L.ensure(st.station_scene),list=cfg.stopping_tracks[d.stopDir];cfg.link_sides=true;if(checked&&!list.includes(d.rail))list.push(d.rail);if(!checked){if(list.length===1)throw Error('每個方向至少選一條停靠軌道');cfg.stopping_tracks[d.stopDir]=list.filter(id=>id!==d.rail);}L.ensure(cfg);});return;}
 if(d.activeDir){const id=e.target.value;mutation(st=>{const cfg=L.ensure(st.station_scene);cfg.active_tracks[d.activeDir]=id;cfg.link_sides=true;L.ensure(cfg);});return;}
 if(d.splitRamp){
  mutation(st=>{
   const c=L.ensure(st.station_scene).mainline_connections;
   c.transition_m=c.start_transition_m??c.transition_m??160;
   if(e.target.checked){c.start_transition_m=c.transition_m;c.end_transition_m=c.transition_m;}
   else {delete c.start_transition_m;delete c.end_transition_m;}
  });
  return;
 }
 if(d.connection){if(e.target.type==='number'&&!e.target.checkValidity()){toast('銜接長度須介於 10～10000m');render();return;}const value=d.connection==='enabled'?e.target.checked:e.target.type==='number'?Number(e.target.value):e.target.value;mutation(st=>{L.ensure(st.station_scene).mainline_connections[d.connection]=value;});return;}
 if(d.branch){const checked=e.target.checked;mutation(st=>{const links=L.ensure(st.station_scene).mainline_connections;links.branch_tracks=links.branch_tracks.filter(id=>id!==d.branch);if(checked)links.branch_tracks.push(d.branch);});return;}
 if(d.deck==null&&d.railRow==null)return;
 if(e.target.type==='number'&&!e.target.checkValidity()){toast('請輸入允許範圍內的數值');render();return;}
 const value=d.key==='roof'?e.target.checked:d.key==='length_m'&&e.target.value===''?null:Number(e.target.value);
 mutation(st=>{const cfg=L.ensure(st.station_scene),row=d.deck!=null?cfg.platforms[Number(d.deck)]:railRow(cfg,d.railRow);row[d.key]=value;cfg.type='custom';});
});
$('stationSceneControls').addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return;const d=b.dataset;
 if(d.copySection){copySection(d.copySection);return;}
 if(b.hasAttribute('data-nearest-station-links')){mutation(st=>{const cfg=L.ensure(st.station_scene);cfg.mainline_connections.track_links=L.nearestLinks(cfg,RailTrackNetwork.create(draft,'forward',false),st.center,Number(st.platform)||160);cfg.mainline_connections.enabled=true;});return;}
 if(b.hasAttribute('data-use-station-recommendation')){mutation(st=>{const rec=RailConnectionGuidance.station(st,draft,trains,workshopTrainId());const c=st.station_scene.mainline_connections;c.transition_m=Math.min(10000,rec.length_m);if(c.start_transition_m!=null||c.end_transition_m!=null){c.start_transition_m=c.end_transition_m=c.transition_m;}});return;}
 if(d.pickDeck||d.pickRail){picked={kind:d.pickDeck?'deck':'rail',id:d.pickDeck||d.pickRail};crossSection(station(),station().station_scene);return;}
 if(d.removeDeck!=null)mutation(st=>{
  const cfg=st.station_scene,index=Number(d.removeDeck);
  if(cfg.platforms.length<2)throw Error('每站至少保留一座場景月台；可改選舊版月台');
  if(cfg.objects?.some(row=>row.platform_id===cfg.platforms[index].id))throw Error('請先移動或刪除這座月台上的設備');
  cfg.platforms.splice(index,1);
  cfg.type='custom';
 });
 if(d.removeRail)mutation(st=>{const cfg=L.ensure(st.station_scene);cfg.tracks=cfg.tracks.filter(t=>t.id!==d.removeRail);L.ensure(cfg);cfg.type='custom';});
});
$('stationSceneAddDeck').onclick=()=>mutation(st=>{const cfg=L.ensure(st.station_scene);if(cfg.platforms.length>=24)throw Error('最多 24 座月台');let i=1;while(cfg.platforms.some(p=>p.id==='P'+i))i++;const edge=Math.max(0,...cfg.platforms.map(p=>p.offset_m+p.width_m/2),...L.allTracks(cfg).map(t=>t.offset_m+2.1));cfg.platforms.push({id:'P'+i,offset_m:round(Math.min(150,edge+4.6)),width_m:5,length_m:null,center_shift_m:0,level_m:0,roof:cfg.style!=='open'});cfg.type='custom';viewport=null;});
$('stationSceneAddTrack').onclick=()=>mutation(st=>{const cfg=L.ensure(st.station_scene);if(cfg.tracks.length>=24)throw Error('最多 24 條附加軌道');let i=1;while(L.allTracks(cfg).some(t=>t.id==='T'+i))i++;const edge=Math.max(0,...cfg.platforms.map(p=>p.offset_m+p.width_m/2),...L.allTracks(cfg).map(t=>t.offset_m+1.5));cfg.tracks.push({id:'T'+i,offset_m:round(Math.min(160,edge+2.7)),level_m:0});cfg.type='custom';viewport=null;});
const sectionNames={all:'整站配置',style:'車站外觀',structure:'站體與動態設備',appearance:'月台外觀與月台門',
 objects:'車站設備物件',stops:'停靠與過站軌道',connections:'逐軌主線銜接',ramps:'站端變化距離',platforms:'月台物件',tracks:'車站軌道'};
const rampKeys=['transition_m','start_transition_m','end_transition_m'];
function transferKeys(to,from,keys){
 for(const key of keys){
  if(from[key]===undefined)delete to[key];
  else to[key]=L.copy(from[key]);
 }
}
function matchingDeck(id,from,to){
 const i=from.findIndex(row=>row.id===id);
 return to.find(row=>row.id===id)||to[i]||to[0];
}
function copySettings(group,source,dest){
 const from=source.station_scene;
 // Decorative settings on legacy stations need a deck. Keep their original boarding side.
 let cfg=dest.station_scene;
 if(!cfg){
  if(['all','stops','connections','tracks','platforms'].includes(group)){
   cfg={type:from.type,style:'canopy'};
   transferKeys(cfg,from,['platforms','tracks','main_track']);
   for(const deck of cfg.platforms)delete deck.appearance;
  }else{
   const side=dest.platform_side_forward;
   cfg=L.preset(side==='both'?'both_sides':'side',side==='left'?'left':'right');
  }
 }
 if(group==='all')dest.station_scene=L.copy(from);
 else dest.station_scene=cfg;
 if(group==='style'){cfg.style=from.style;for(const p of cfg.platforms)p.roof=matchingDeck(p.id,cfg.platforms,from.platforms).roof;}
 if(group==='structure')transferKeys(cfg,from,['structure']);
 if(group==='appearance')for(const p of cfg.platforms)transferKeys(p,matchingDeck(p.id,cfg.platforms,from.platforms),['appearance']);
 if(group==='objects'){
  transferKeys(cfg,from,['objects']);
  for(const row of cfg.objects||[])row.platform_id=matchingDeck(row.platform_id,from.platforms,cfg.platforms).id;
 }
 if(group==='platforms'){
  const previous=cfg.platforms;
  cfg.platforms=L.copy(from.platforms);
  for(const p of cfg.platforms)transferKeys(p,matchingDeck(p.id,cfg.platforms,previous),['appearance']);
  for(const row of cfg.objects||[])row.platform_id=matchingDeck(row.platform_id,previous,cfg.platforms).id;
  cfg.type='custom';
 }
 if(group==='tracks'){transferKeys(cfg,from,['main_track','tracks']);L.ensure(cfg);cfg.type='custom';}
 if(group==='stops'){
  const ids=new Set(L.allTracks(cfg).map(t=>t.id));
  const missing=Object.values(from.stopping_tracks||{}).flat().find(id=>!ids.has(id));
  if(missing)throw Error('缺少 '+missing);
  transferKeys(cfg,from,['stopping_tracks','active_tracks','link_sides']);
  if(Object.values(cfg.active_tracks||{}).includes('random'))L.ensure(cfg);
 }
 if(group==='connections'){
  const old=L.connectionSettings(cfg);
  cfg.mainline_connections=L.connectionSettings(L.copy(from));
  transferKeys(cfg.mainline_connections,old,rampKeys);
  const c=cfg.mainline_connections,valid=new Set(L.allTracks(cfg).map(t=>t.id));
  if([c.start_track,c.end_track,...c.branch_tracks,...Object.keys(c.track_links||{})].some(id=>!valid.has(id)))throw Error('月台軌道 ID 不相符');
 }
 if(group==='ramps'){
  const c=cfg.mainline_connections??=L.connectionSettings(cfg);
  transferKeys(c,L.connectionSettings(from),rampKeys);
 }
 if(group==='all'||group==='connections'){
  for(const row of Object.values(dest.station_scene.mainline_connections?.crossover_overrides||{})){
   if(!row.disabled&&row.s!=null)row.s+=dest.center-source.center;
  }
 }
 if(['all','platforms','tracks','stops'].includes(group))L.syncSides(dest);
 if(group==='platforms'||group==='tracks'){
  const issues=L.issues(cfg);
  if(issues.length)throw Error(issues[0]);
 }
}
function copySection(group){
 const source=station();
 if(!source?.station_scene){toast('請先選擇月台配置');return;}
 const targets=[draft.start_station,...draft.stations].filter(st=>st&&st!==source);
 if(!targets.length){toast('沒有其他車站');return;}
 const changes=[],skipped=[];
 for(const dest of targets){
  const next={...dest,station_scene:dest.station_scene?L.copy(dest.station_scene):null};
  try{copySettings(group,source,next);}
  catch(err){skipped.push(dest.name+'（'+err.message+'）');continue;}
  if(JSON.stringify(next.station_scene)!==JSON.stringify(dest.station_scene)||
     dirs.some(dir=>next['platform_side_'+dir]!==dest['platform_side_'+dir]))changes.push({dest,next});
 }
 if(changes.length){
  const success=mutate(()=>{
   for(const {dest,next} of changes){
    dest.station_scene=next.station_scene;
    for(const dir of dirs){
     const key='platform_side_'+dir;
     if(next[key]!==undefined)dest[key]=next[key];
    }
   }
  });
  if(!success)return;
  if(draft.start_station)for(const dir of dirs){
   $('originSide'+(dir==='forward'?'Forward':'Backward')).value=draft.start_station['platform_side_'+dir]||'right';
  }
 }
 const outcome=changes.length?'已更新 '+changes.length+' 站，可按復原。':'其他相容車站已是相同設定。';
 $('stationCopyStatus').textContent=sectionNames[group]+outcome+(skipped.length?'未套用：'+skipped.join('、'):'');
}
$('stationSceneCopyAll').onclick=()=>copySection('all');
root.renderStationSceneEditor=render;
})(window);
