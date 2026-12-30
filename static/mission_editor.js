'use strict';
(() => {
    const labels = {
        direction: {forward:'順向', backward:'逆向'},
        mode: {simple:'簡單', classic:'經典'},
        difficulty: {normal:'一般', hard:'困難', expert:'專家', master:'達人', precise:'精密'},
        weather: {route:'沿用路線', clear:'晴天', cloudy:'陰天', light_rain:'小雨', heavy_rain:'大雨', fog:'濃霧'},
        adhesion: {route:'沿用路線', normal:'正常', reduced:'降低', low:'低黏著'},
        demand: {route:'沿用路線', normal:'一般', peak:'尖峰', offpeak:'離峰', clock:'按時間'},
        safety: {route:'沿用路線', off:'關閉', 'ATS-S':'ATS-S', 'ATS-P':'ATS-P', ATC:'ATC', ATP:'ATP'},
        min_grade: Object.fromEntries(['S','A','B','C','D'].map(value => [value, value])),
    };
    const fields = {name:'任務名稱', train:'車型', direction:'方向', mode:'駕駛模式', start:'起始站',
        end:'終點站', difficulty:'時刻難度', weather:'天氣', adhesion:'黏著', demand:'載客需求',
        load_percent:'初始載客 %（留白沿用路線）', safety:'保安'};
    const rules = {min_grade:'最低進階成績等級', max_stop_error_m:'最大停準誤差 ±m',
        on_time:'沿用路線的準點容許（含過站）', max_early_s:'各站最多早到秒數', max_late_s:'各站最多晚到秒數',
        no_overspeed:'不得超速（容差 1 km/h）', max_overspeed_s:'最多超速秒數', max_ai_delay_s:'最多影響 AI 秒數', min_passes:'本車至少追越次數',
        no_intervention:'不得觸發保安制動', no_signal_violation:'不得越過停止號誌',
        no_driver_emergency:'不得手動使用緊急制動'};
    const toggles = new Set(['no_overspeed','no_intervention','on_time','no_signal_violation','no_driver_emergency']);
    const numericLimits = {load_percent:200, max_stop_error_m:100, max_early_s:86400, max_late_s:86400, max_overspeed_s:86400, max_ai_delay_s:86400, min_passes:1000};
    const gradeDefaults = {S:95, A:85, B:75, C:60};
    const gradeFields = Object.fromEntries(Object.keys(gradeDefaults).map(grade => ['grade_'+grade, grade+' 級最低分']));
    const keys = [...Object.keys(fields), ...Object.keys(rules)];
    const defaults = () => ({direction:'forward', mode:'simple', difficulty:'normal', train:workshopTrainId(),
        weather:'route', adhesion:'route', safety:'route', demand:'route', min_grade:'B'});
    const input = key => $('mission_' + key);
    const selected = $('missionSelect');
    const status = $('missionStatus');
    const form = $('missionForm');
    const customGrade = $('missionCustomGrade');
    const stops = $('missionStops');
    const working = () => Array.isArray(draft?.missions) ? draft.missions : [];
    let editing = '';
    let presets;
    let routeInForm;
    let savedSettings = '';

    function options(el, rows, selectedValue = el.value) {
        el.replaceChildren(...rows.map(([value, title]) => new Option(title, value)));
        el.value = selectedValue ?? '';
        if (el.selectedIndex < 0) el.selectedIndex = 0;
    }
    function buildFields(parent, definitions) {
        for (const [key, title] of Object.entries(definitions)) {
            const label = document.createElement('label');
            const checkbox = toggles.has(key);
            const grade = key.startsWith('grade_');
            const el = document.createElement(labels[key] || ['train','start','end'].includes(key) ? 'select' : 'input');
            el.id = 'mission_' + key;
            if (labels[key]) options(el, Object.entries(labels[key]));
            if (checkbox) el.type = 'checkbox';
            else if (grade || key in numericLimits) Object.assign(el, {
                type:'number', min:'0', max:String(grade ? 100 : numericLimits[key]), step:'any', required:grade,
            });
            else if (key === 'name') Object.assign(el, {required:true, maxLength:100});
            if (checkbox) label.append(el, title);
            else label.append(title, el);
            parent.append(label);
        }
    }
    buildFields($('missionFields'), fields);
    buildFields($('missionRules'), rules);
    buildFields($('missionGradeFields'), gradeFields);

    function stationsInDirection() {
        const rows = [...(draft?.start_station ? [draft.start_station] : []), ...(draft?.stations || [])];
        rows.sort((a,b) => Number(a.center) - Number(b.center));
        return input('direction').value === 'backward' ? rows.reverse() : rows;
    }
    function endpoints() {
        const rows = stationsInDirection();
        const implicit = draft.start_station ? 0 : -1;
        const start = input('start').value;
        const from = start ? rows.findIndex(st => st.id === start) : implicit;
        const end = input('end').value;
        const until = end ? rows.findIndex(st => st.id === end) : rows.length - 1;
        const valid = (!start || from >= 0) && until > from
            && (input('direction').value !== 'backward' || !!draft.start_station);
        return {rows, from, until, valid};
    }
    const stopBoxes = () => Array.from(stops.querySelectorAll('input'));
    const checkedStops = () => stopBoxes().filter(box => box.checked).map(box => box.value);

    function stationSummary() {
        const {rows, from, until, valid} = endpoints();
        const summary = $('missionStationSummary');
        const selectStops = $('missionStopMode').value === 'selected';
        $('missionStopsArea').hidden = !selectStops;
        if (!valid) {
            summary.textContent = input('direction').value === 'backward' && !draft.start_station
                ? '要建立逆向任務，請先設定原路線的起始站。' : '請選擇沿行駛方向有效的起訖站。';
            return;
        }
        const intermediate = rows.slice(from + 1, until);
        const count = selectStops ? stopBoxes().filter(box => box.checked && !box.dataset.invalid).length
            : intermediate.filter(st => st.stop_enabled !== false).length;
        summary.textContent = `${rows[from]?.name ?? '路線起點'} → ${rows[until].name} · 中途停 ${count} 站、過 ${intermediate.length-count} 站 · 終點必停`;
    }

    function fillStops(checked = checkedStops()) {
        const {rows, from, until, valid} = endpoints();
        const eligible = valid ? rows.slice(from + 1, until) : [];
        const known = new Set(eligible.map(st => st.id));
        const unavailable = checked.filter(id => !known.has(id));
        const selectedIds = new Set(checked);
        const children = document.createDocumentFragment();
        function add(id, title, invalid = false) {
            const label = document.createElement('label');
            const box = document.createElement('input');
            Object.assign(box, {type:'checkbox', value:id, checked:selectedIds.has(id)});
            if (invalid) box.dataset.invalid = 'true';
            label.append(box, title);
            children.append(label);
        }
        for (const {id, name} of eligible) add(id, name);
        const allNames = new Map(rows.map(({id, name}) => [id,name]));
        for (const id of unavailable) add(id, (allNames.get(id) ?? id) + '（已不在可選範圍，請取消勾選）', true);
        stops.replaceChildren(children);
        $('missionSelectAllStops').disabled = !eligible.length;
        $('missionClearStops').disabled = !eligible.length && !unavailable.length;
        stationSummary();
    }
    function fillStations(start = input('start').value, end = input('end').value, checked) {
        const rows = stationsInDirection();
        for (const [key, value] of [['start',start],['end',end]]) {
            const choices = rows.map(st => [st.id, st.name]);
            if (value && !choices.some(([id]) => id === value)) choices.push([value, '已刪除的站點']);
            options(input(key), [['', key === 'start' ? '依方向自動' : '末站'], ...choices], value);
        }
        fillStops(checked);
    }
    function showGradeFields() {
        $('missionGradeFields').hidden = !customGrade.checked;
        for (const key of Object.keys(gradeFields)) input(key).disabled = !customGrade.checked;
    }
    function readForm() {
        const raw = {};
        for (const key of keys) {
            const el = input(key);
            if (el.type === 'checkbox') raw[key] = el.checked;
            else if (el.type === 'number') raw[key] = el.value === '' ? null : Number(el.value);
            else if (key === 'start' || key === 'end') raw[key] = el.value || null;
            else raw[key] = el.value.trim();
        }
        raw.stops = $('missionStopMode').value === 'selected' ? checkedStops() : null;
        raw.grade_thresholds = customGrade.checked ? Object.fromEntries(Object.keys(gradeDefaults).map(grade => {
            const el = input('grade_'+grade);
            return [grade, el.value === '' ? null : Number(el.value)];
        })) : null;
        return raw;
    }
    function apply(row) {
        const data = {...defaults(), ...row};
        for (const key of keys) {
            const el = input(key);
            if (el.type === 'checkbox') el.checked = data[key] === true;
            else el.value = data[key] ?? '';
        }
        $('missionStopMode').value = data.stops == null ? 'route' : 'selected';
        customGrade.checked = !!data.grade_thresholds;
        for (const [grade, level] of Object.entries(gradeDefaults)) {
            input('grade_'+grade).value = data.grade_thresholds?.[grade] ?? level;
        }
        showGradeFields();
        fillStations(data.start ?? '', data.end ?? '', data.stops || []);
        savedSettings = JSON.stringify(readForm());
    }
    function updateStart() {
        const dirty = JSON.stringify(readForm()) !== savedSettings;
        $('startMission').disabled = !editing || dirty;
        $('startMission').title = dirty ? '請先儲存目前的任務設定' : '';
    }
    function fillList() {
        options(selected, [['', '未儲存的新任務'], ...working().map(row => [row.id,row.name])], editing);
        $('deleteMission').disabled = $('duplicateMission').disabled = !selected.value;
        updateStart();
    }

    window.refreshMissionEditor = () => {
        if (!draft?.segments || $('workshop-panel-missions').hidden) return;
        const train = input('train').value;
        const trainChoices = Object.entries(trains).map(([key, row]) => [key,row.name]);
        options(input('train'), trainChoices, train);
        if (routeInForm !== draft) {
            routeInForm = draft;
            editing = working().some(row => row.id === editing) ? editing : (working()[0]?.id || '');
            apply(working().find(row => row.id === editing));
        } else {
            fillStations();
        }
        fillList();
        if (!presets) {
            presets = api('mission-presets', undefined, {quiet:true}).then(rows => {
                options($('missionPreset'), [['','自訂'], ...rows.map((row,i) => [String(i),row.name])]);
                return rows;
            }).catch(error => {presets = null; status.textContent = error.message; return [];});
        }
    };
    selected.onchange = () => {
        editing = selected.value;
        apply(working().find(row => row.id === editing));
        fillList();
        status.textContent = '';
    };
    function newMission(row, message = '') {
        editing = '';
        apply(row);
        fillList();
        status.textContent = message;
        input('name').focus();
    }
    $('newMission').onclick = () => newMission();
    $('duplicateMission').onclick = () => {
        const row = working().find(item => item.id === editing);
        if (row) newMission({...row, name:row.name.slice(0,97)+' 副本'}, '已建立任務副本。請儲存以加入路線。');
    };
    $('missionPreset').onchange = async event => {
        const value = event.target.value;
        if (value === '') return;
        const row = (await presets)?.[Number(value)];
        if (!row || $('missionPreset').value !== value) return;
        newMission(row, '已套用範本。可修改後儲存任務。');
        $('missionPreset').value = '';
    };
    $('deleteMission').onclick = () => {
        if (!editing) return;
        if (mutate(() => {draft.missions = working().filter(row => row.id !== editing);})) {
            newMission(undefined, '已刪除任務，可使用復原。');
            void window.saveWorkshopDraft?.();
        }
    };

    function changed() {
        updateStart();
        if (editing && $('startMission').disabled) status.textContent = '設定已變更，試駕前請先儲存。';
        else status.textContent = '';
    }
    form.oninput = changed;
    form.onchange = changed;
    input('direction').onchange = () => {fillStations('', '', []); changed();};
    input('start').onchange = input('end').onchange = $('missionStopMode').onchange = () => {fillStops(); changed();};
    stops.onchange = stationSummary;
    customGrade.onchange = showGradeFields;
    function setStops(all) {
        for (const box of stopBoxes()) box.checked = all && !box.dataset.invalid;
        stationSummary();
        changed();
    }
    $('missionSelectAllStops').onclick = () => setStops(true);
    $('missionClearStops').onclick = () => setStops(false);

    form.onsubmit = async event => {
        event.preventDefault();
        const button = $('saveMission');
        if (button.disabled) return;
        const source = draft;
        const before = JSON.stringify(source);
        const selectedId = editing;
        const raw = readForm();
        const settings = JSON.stringify(raw);
        button.disabled = true;
        try {
            if (!selectedId && working().length >= 200) throw Error('每條路線最多保存 200 個營運任務');
            const row = await api('mission-check', {route:source, mission:{...raw,id:selectedId || crypto.randomUUID()}}, {quiet:true});
            if (draft !== source || JSON.stringify(draft) !== before || editing !== selectedId ||
                JSON.stringify(readForm()) !== settings) throw Error('任務或路線草稿已變更，請重新儲存');
            if (mutate(() => {
                const rows = [...working()];
                const index = rows.findIndex(prior => prior.id === row.id);
                if (index < 0) rows.push(row);
                else rows[index] = row;
                draft.missions = rows;
            })) {
                editing = row.id;
                apply(row);
                fillList();
                void window.saveWorkshopDraft?.();
                status.textContent = '任務已儲存，可開始試駕或下載路線 JSON。';
            }
        } catch (error) {
            status.textContent = error.message;
        } finally {
            button.disabled = false;
        }
    };
    $('startMission').onclick = async () => {
        if (!editing || $('startMission').disabled) return;
        try {
            if (window.flushAnnouncementEdits?.() === false) return;
            accept(await api('load', {route:draft, mission_id:editing}), false);
            await tab('drive');
            toast('任務班次已就緒，按 P 發車');
        } catch (error) {
            status.textContent = error.message;
            toast(error.message);
        }
    };
})();
