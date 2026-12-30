'use strict';
(() => {
    const labels = {
        direction:{forward:'順向', backward:'逆向'},
        mode:{simple:'簡單', classic:'經典'},
        weather:{clear:'晴天', cloudy:'陰天', light_rain:'小雨', heavy_rain:'大雨', fog:'濃霧'},
        mission:{unscored:'不計分',passed:'達成', failed:'未達成', running:'進行中'},
    };
    const names = {route:'路線', train:'車型', direction:'方向', mode:'模式', weather:'初始天氣', mission:'任務'};
    const category = {stops:'停站與準點 35%', safety:'安全 30%', comfort:'舒適 20%', energy:'節能 15%'};
    const fmt = value => value == null ? '—' : escapeHTML(value);
    const title = (key, value) => key==='train' ? (trains[value]?.name || value) : (labels[key]?.[value] || value);
    const missionStatus = mission => {
        const status = title('mission', mission.status);
        return mission.grade ? status + ' · 任務評級 ' + mission.grade : status;
    };
    const score = $('advancedScore');
    const missionDisplay = $('activeMission');
    const detailed = $('recordDriveDetail');
    let lastScore = '';
    let detailPending = false;

    function reportHTML(result) {
        const {advanced:a, legacy, cumulative, mission} = result;
        const m = a.metrics;
        if(result.auto_used)return `<h4>自動駕駛 · 本班不計分</h4>
          <p>行駛 ${fmt(m.distance_km)} km · 最大停準誤差 ${fmt(m.max_stop_error_cm)} cm · 淨耗能 ${fmt(m.net_kwh)} kWh</p>
          <p>保安常用制動 ${fmt(m.safety_service)} 次 · 緊急制動 ${fmt(m.safety_emergency)} 次</p>`;
        const checks = mission?.checks || [];
        const metric=mission?.special==='test'?{stops:'停準',safety:'安全',comfort:'舒適',energy:'節能'}:
            mission?.special==='transfer'?{...category,stops:'停準 35%'}:category;
        return `<h4>本班次進階成績 <strong>${fmt(a.grade)} · ${fmt(a.score)} 分</strong></h4>
            ${mission?.special==='test'?'<p>以抵達秒數排名，分數依參考時間與安全表現計算。下列各項供參考。</p>':''}
            <dl class="driveScoreGrid">
                ${Object.entries(metric).map(([key,label]) => `<div><dt>${label}</dt><dd>${fmt(a.subscores[key])}</dd></div>`).join('')}
            </dl>
            <p>本班次舊分數 ${fmt(legacy)} 分${cumulative.runs>1 ?
                ` · 連續運轉 ${fmt(cumulative.runs)} 班平均 ${fmt(cumulative.grade)} / ${fmt(cumulative.score)} 分（舊制累積 ${fmt(cumulative.legacy)} 分）` : ''}</p>
            <details><summary>評分明細</summary>
                <ul>
                <li>${['transfer','test'].includes(mission?.special)?'':('準點 '+fmt(m.on_time)+'／'+fmt(m.scheduled_stations)+' 站 · ')}漏停或未達 ${fmt(m.missed)} 站 · 最大停準誤差 ${fmt(m.max_stop_error_cm)} cm</li>
                <li>超速 ${fmt(m.overspeed_seconds)} s / ${fmt(m.overspeed_distance_m)} m · 最大超限 ${fmt(m.peak_excess_kmh)} km/h</li>
                <li>保安制動 ${fmt(m.safety_service)} 次 · 保安緊急制動 ${fmt(m.safety_emergency)} 次 · 越過停止號誌 ${fmt(m.signal_violations)} 次</li>
                ${m.passes!=null ? `<li>本車追越 ${fmt(m.passes)} 次 · AI 追越 ${fmt(m.ai_passes)} 次</li>` : ''}
                ${m.traffic ? `<li>本車造成 AI 額外延誤 ${fmt(m.traffic.seconds)} 秒 · 扣 ${fmt(m.traffic.penalty)} 分
                    ${m.traffic.trains.map(a=>`<div>${fmt(a.name)} · 前車待匯流 ${fmt(a.front)} 秒 · 後車受阻 ${fmt(a.rear)} 秒</div>`).join('')}</li>` : ''}
                <li>加加速度 RMS ${fmt(m.jerk_rms_mps3)} / 峰值 ${fmt(m.jerk_peak_mps3)} m/s³ · 急加減速 ${fmt(m.harsh_seconds)} s</li>
                <li>牽引 ${fmt(m.traction_kwh)} · 回生 ${fmt(m.regen_kwh)} · 淨耗能 ${fmt(m.net_kwh)} kWh（模擬估算）</li>
                <li>惰行 ${fmt(m.coast_percent)}% · ${fmt(m.kwh_per_km)} kWh/km · ${fmt(m.kwh_per_passenger_km)} kWh/人公里</li>
                </ul>
            </details>
            ${mission ? `<h4>任務 ${fmt(mission.name)} · ${fmt(missionStatus(mission))}</h4>
                <ul>${checks.map(check => `<li>${check.passed ? '達成' : '未達成'} · ${fmt(check.name)}${check.actual != null ? ' · 實測 '+fmt(check.actual) : ''}</li>`).join('')}</ul>` : ''}`;
    }

    // Store one time per equipment, section and driving mode on this browser.
    // The full run and its weather are kept separately in the SQLite history.
    let lastTrial='', bestTime;
    function bestTrial(s,run){
        const id=s.session_id+'|'+s.done;
        if(id!==lastTrial){
            lastTrial=id;bestTime=null;
            const key='odg:trial:050:'+JSON.stringify([route.name,s.train_id,s.game_mode,run.direction,run.start,run.end,run.origin,run.destination]);
            try{
                const old=Number(localStorage.getItem(key));
                if(Number.isFinite(old)&&old>0)bestTime=old;
                const value=s.mission?.elapsed_seconds;
                if(s.done&&s.mission.status==='passed'&&value>0&&(!bestTime||value<bestTime)){
                    bestTime=value;localStorage.setItem(key,String(value));
                }
            }catch{}
        }
        return bestTime;
    }
    window.updateDrivingResults = s => {
        const active = !!s.mission;
        missionDisplay.hidden = !active;
        const goals=s.mission?.rules, status=[];
        const run=s.player_trip;
        if(run?.special){
            status.push(run.origin+' → '+run.destination);
            if(run.reference)status.push('參考 '+run.reference);
            if(run.special==='night')status.push('夜行上限 '+run.night_speed+' km/h');
            if(run.special==='transfer')status.push('首班 '+clock(run.deadline)+' · 剩餘 '+clock(Math.max(0,run.deadline-s.clock)));
            if(run.special==='test'){
                const best=s.auto_used?null:bestTrial(s,run);
                status.push('計時 '+(s.mission.elapsed_seconds??s.elapsed).toFixed(2)+' 秒 · 參考 '+run.reference_seconds+' 秒');
                if(best)status.push('個人最佳 '+best.toFixed(2)+' 秒');
            }
            if(['test','transfer'].includes(run.special))status.push('空車直達，終點停妥即結算');
        }
        if(goals?.min_passes)status.push('追越 '+(s.traffic?.passes||0)+' / '+goals.min_passes+' 次');
        if(goals?.max_ai_delay_s!=null)status.push('影響 AI '+(s.traffic?.impact?.seconds||0)+' / '+goals.max_ai_delay_s+' 秒');
        if(goals?.max_late_s!=null)status.push('各站晚到上限 '+goals.max_late_s+' 秒');
        missionDisplay.textContent = active ? ['營運任務',s.mission.name,missionStatus(s.mission),...status].join(' · ') : '';
        $('classicToggle').disabled = $('train').disabled = $('reverseService').disabled = active;
        if (active) $('startFromStation').disabled = true;
        detailed.disabled = detailPending || s.done || s.elapsed > 0;
        if (!detailPending) detailed.checked = !!s.record_detail;
        const error = $('historyError');
        error.hidden = !s.history_error;
        error.textContent = s.history_error || '';
        const key = s.result_summary ? JSON.stringify(s.result_summary) : '';
        if (key !== lastScore) {
            lastScore = key;
            score.hidden = !s.result_summary;
            score.innerHTML = s.result_summary ? reportHTML(s.result_summary) : '';
        }
    };
    detailed.onchange = async () => {
        const revision = serviceRevision;
        detailPending = true;
        detailed.disabled = true;
        try {
            const result = await api('record-detail', {session_id:state.session_id, enabled:detailed.checked}, {quiet:true});
            if (revision === serviceRevision) state = result;
        } catch (error) {
            toast(error.message);
        } finally {
            detailPending = false;
            if (state) window.update();
        }
    };

    const dialog = $('driveHistory');
    const rows = $('historyRows');
    const status = $('historyStatus');
    const detail = $('historyDetail');
    const compare = new Map();
    const filterNodes = {};
    let listRevision = 0, detailRevision = 0, page = 0, current = new Map();

    for (const [key,name] of Object.entries(names)) {
        const label = document.createElement('label');
        const select = document.createElement('select');
        select.add(new Option('全部',''));
        select.onchange = () => {page = 0;void refresh();};
        filterNodes[key] = select;
        label.append(name,select);
        $('historyFilters').append(label);
    }
    function parameters() {
        return new URLSearchParams(Object.entries(filterNodes).map(([key,select]) => [key,select.value]).filter(([,value]) => value));
    }
    function renderComparison() {
        const entries = [...compare.values()];
        const host = $('historyComparison');
        if (!entries.length) {host.replaceChildren();return;}
        const a = row => row.summary.advanced;
        const values = [
            ['車型', r => r.summary.train_name],
            ['方向／天氣', r => title('direction',r.direction)+'／'+title('weather',r.weather)],
            ['保安／初始載客', r => r.summary.safety+'／'+r.summary.initial_passengers+' 人'],
            ['本班次舊分數', r => r.summary.legacy],
            ['進階分數／等級', r => r.summary.auto_used?'自動駕駛 · 不計分':a(r).score+'／'+a(r).grade],
            ['行駛秒數',r=>r.summary.mission?.elapsed_seconds??r.summary.duration_seconds],
            ...Object.entries(category).map(([key,label]) => [entries.some(r=>r.summary.mission?.special)?label.replace(/ .*/,''):label,r => a(r).subscores[key]]),
            ['準點站數', r => a(r).metrics.on_time+'/'+a(r).metrics.scheduled_stations],
            ['最大停準誤差 cm', r => a(r).metrics.max_stop_error_cm],
            ['超速秒數', r => a(r).metrics.overspeed_seconds],
            ['淨耗能 kWh/km', r => a(r).metrics.kwh_per_km],
            ['任務', r => r.mission ? r.mission+' · '+missionStatus(r.summary.mission) : '自由試駕'],
        ];
        host.innerHTML = `<div class="row"><h3>班次比較（${entries.length}／3）</h3><button type="button" id="historyClearCompare">清除選取</button></div>
            <div class="scroll"><table><thead><tr><th>項目</th>${entries.map(r=>`<th>${fmt(r.route)}<br>${fmt(r.summary.start)} → ${fmt(r.summary.end)}<br>${fmt(new Date(r.finished_at).toLocaleString())}</th>`).join('')}</tr></thead>
            <tbody>${values.map(([label,get])=>`<tr><th>${label}</th>${entries.map(r=>`<td>${fmt(get(r))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
        $('historyClearCompare').onclick = () => {
            compare.clear();
            for (const box of rows.querySelectorAll('[data-compare]')) box.checked = false;
            renderComparison();
        };
    }
    async function refresh() {
        const revision = ++listRevision;
        status.textContent = '讀取紀錄…';
        const filters = parameters();
        $('historyExport').href = '/api/history/export?' + filters;
        filters.set('page',page);
        try {
            const data = await api('history?' + filters, undefined, {quiet:true});
            if (revision !== listRevision) return;
            const pages = Math.max(1, Math.ceil(data.total/20));
            if (page >= pages) {page = pages - 1;return refresh();}
            for (const [key,select] of Object.entries(filterNodes)) {
                const saved = select.value;
                const choices = data.options[key].map(value => key==='mission'&&value==='' ?
                    new Option('自由試駕','__free__') : new Option(title(key,value),value));
                select.replaceChildren(new Option('全部',''),...choices);
                select.value = saved;
                if (select.selectedIndex<0) select.selectedIndex = 0;
            }
            current = new Map(data.rows.map(row => [row.id,row]));
            rows.innerHTML = data.rows.map(r => {
                const s = r.summary;
                return `<tr><td><input type="checkbox" aria-label="比較此班次" data-compare="${fmt(r.id)}" ${compare.has(r.id)?'checked':''}></td>
                    <td>${fmt(new Date(r.finished_at).toLocaleString())}</td>
                    <td><button type="button" data-drive="${fmt(r.id)}">${fmt(r.route)}</button><br>${fmt(s.start)} → ${fmt(s.end)} · 第 ${fmt(r.run_number)} 班${r.result==='failed'?' · 中止':''}</td>
                    <td>${fmt(s.train_name)}</td><td>${fmt(title('direction',r.direction))} · ${fmt(title('mode',r.mode))} · ${fmt(title('weather',r.weather))}</td>
                    <td>${s.auto_used?'自動駕駛 · 不計分':fmt(s.advanced.grade)+' · '+fmt(s.advanced.score)}</td><td>${fmt(s.legacy)}</td>
                    <td>${r.mission ? fmt(r.mission)+' · '+fmt(missionStatus(s.mission)) : '自由試駕'}</td></tr>`;
            }).join('');
            status.textContent = data.total ? `第 ${page+1}／${pages} 頁 · ${data.total} 筆` : '沒有符合條件的紀錄';
            $('historyPrev').disabled = page === 0;
            $('historyNext').disabled = page + 1 === pages;
        } catch (error) {
            if (revision === listRevision) status.textContent = error.message;
        }
    }
    rows.onchange = event => {
        const id = event.target.dataset.compare;
        if (!id) return;
        if (event.target.checked) {
            if (compare.size >= 3) {event.target.checked = false;toast('一次可比較最多三筆');return;}
            compare.set(id,current.get(id));
        } else compare.delete(id);
        renderComparison();
    };
    rows.onclick = async event => {
        const id = event.target.closest('[data-drive]')?.dataset.drive;
        if (!id) return;
        const revision = ++detailRevision;
        detail.textContent = '讀取班次明細…';
        try {
            const r = await api('history/'+encodeURIComponent(id),undefined,{quiet:true});
            if (revision !== detailRevision) return;
            const s = r.summary;
            detail.innerHTML = `<h3>${fmt(r.route)} · ${fmt(s.start)} → ${fmt(s.end)}</h3>
                <p>${fmt(s.train_name)} · ${fmt(s.safety)} · ${fmt(title('weather',s.initial_weather))} → ${fmt(title('weather',s.final_weather))} · ${fmt(s.initial_passengers)} → ${fmt(s.final_passengers)} 人</p>
                ${reportHTML(s)}
                ${s.failure ? `<p>中止 · ${fmt(({derailed:'脫軌',buffer_collision:'撞擊止擋',track_obstruction_collision:'撞到軌道異物'})[s.failure.kind] || s.failure.kind)}</p>` : ''}
                ${s.incidents.length ? '<h4>營運事件</h4><ul>'+s.incidents.map(e=>`<li>${fmt(e.name)} · ${fmt(e.message)}</li>`).join('')+'</ul>' : ''}
                ${r.detail ? `<a download="OpenDenshaGO_drive_samples.csv" href="/api/history/${encodeURIComponent(id)}/samples">匯出速度與事件採樣 CSV</a>
                    ${r.detail.truncated ? '<p class="hint">採樣已達 20 萬筆上限。</p>' : ''}
                    <details><summary>逐站成績</summary><div class="scroll"><table><thead><tr><th>站名</th><th>停準 cm</th><th>到站差 秒</th><th>結果</th></tr></thead><tbody>
                    ${r.detail.stations.map(st=>`<tr><td>${fmt(st.station)}</td><td>${fmt(st.error_cm)}</td><td>${fmt(st.time_delta)}</td><td>${st.missed?'漏停':st.passed?'過站':st.ontime?'準點':'偏離時刻'}</td></tr>`).join('')}
                    </tbody></table></div></details>` : ''}`;
        } catch (error) {
            if (revision === detailRevision) detail.textContent = error.message;
        }
    };
    $('historyBtn').onclick = async () => {
        if (state && !state.paused && !state.done) await command('pause');
        dialog.showModal();
        await refresh();
    };
    $('historyRefresh').onclick = refresh;
    $('historyPrev').onclick = () => {if (page > 0) {page--;void refresh();}};
    $('historyNext').onclick = () => {page++;void refresh();};
})();
