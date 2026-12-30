"""0.3.2.1a station layouts, service-stable random rails and mainline connections.

The canonical coordinates are forward-route chainage and signed side offsets
(negative=left, positive=right). The renderer mirrors them for reverse services.
"""
import math
import random
import re

LAYOUT_TYPES = ('side', 'both_sides', 'island', 'double_island', 'stacked_side', 'custom')
STYLES = ('open', 'canopy', 'enclosed')
MAX_DECKS = 24
MAX_TRACKS = 24
MAX_STATION_OBJECTS = 96
STATION_OBJECT_KINDS = ('nameplate', 'platform_number', 'clock', 'bench', 'lamp')
PLATFORM_APPEARANCE = {
    'door_type': ('inherit', 'none', 'half', 'full'),
    'door_side': ('adjacent', 'left', 'right', 'both'),
    'canopy': ('auto', 'flat', 'gable', 'arch'),
    'columns': ('auto', 'none', 'square', 'round'),
    'floor': ('classic', 'concrete', 'tile', 'dark'),
    'safety_line': ('yellow', 'white', 'double', 'none'),
}


def _appearance(raw):
    if not isinstance(raw, dict):
        raise ValueError('月台外觀設定必須是物件')
    result = {}
    for key, choices in PLATFORM_APPEARANCE.items():
        if key not in raw:
            continue
        value = raw[key]
        if value not in choices:
            raise ValueError(f'月台外觀 {key} 設定無效')
        result[key] = value
    return result


def _station_objects(raw, platform_ids):
    if not isinstance(raw, list) or len(raw) > MAX_STATION_OBJECTS:
        raise ValueError(f'每站最多 {MAX_STATION_OBJECTS} 個車站物件')
    result, used = [], set()
    for row in raw:
        if not isinstance(row, dict):
            raise ValueError('車站物件須為物件格式')
        object_id = row.get('id')
        if not isinstance(object_id, str) or not 1 <= len(object_id) <= 40 or object_id in used:
            raise ValueError('車站物件 ID 不可重複且長度為 1～40 字')
        used.add(object_id)
        kind = row.get('kind')
        if kind not in STATION_OBJECT_KINDS:
            raise ValueError('未知的車站物件類型')
        platform_id = row.get('platform_id')
        if not isinstance(platform_id, str) or platform_id not in platform_ids:
            raise ValueError('車站物件須指定本站現有的月台 ID')
        text = row.get('text', '')
        if not isinstance(text, str) or len(text) > 40 or any(ord(c) < 32 for c in text):
            raise ValueError('車站標牌文字須為 0～40 字的單行文字')
        result.append(dict(
            id=object_id, kind=kind, platform_id=platform_id,
            position_m=_number(row.get('position_m', 0), '物件縱向位置', -500, 500),
            offset_m=_number(row.get('offset_m', 0), '物件橫向位置', -12, 12),
            height_m=_number(row.get('height_m', 0), '物件離地高度', 0, 12),
            rotation_deg=_number(row.get('rotation_deg', 0), '物件旋轉角', -180, 180),
            text=text,
        ))
    return result


def _structure(raw):
    if not isinstance(raw, dict):
        raise ValueError('站體與動態設備設定必須是物件')
    result = {}
    for key, label, choices in (
        ('type', '站體類型', ('none', 'auto', 'ground', 'elevated', 'underground')),
        ('access', '樓梯／電扶梯', ('none', 'stairs', 'escalator', 'both')),
        ('lighting', '車站照明', ('off', 'auto', 'always')),
    ):
        value = raw.get(key, choices[0])
        if value not in choices:
            raise ValueError(f'{label}設定無效')
        result[key] = value
    doors = raw.get('platform_doors', False)
    if not isinstance(doors, bool):
        raise ValueError('月台門開關必須為布林值')
    return dict(result, platform_doors=doors)


def _number(value, name, lo, hi):
    if isinstance(value, bool):
        raise ValueError(f'{name}必須是數值')
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{name}必須是數值') from exc
    if not math.isfinite(num) or not lo <= num <= hi:
        raise ValueError(f'{name}必須介於 {lo:g}～{hi:g}')
    return num


def track_usage(row):
    value=row.get('usage','both')
    if value not in ('both','platform','pass'):raise ValueError('軌道用途必須為 both、platform 或 pass')
    return value


def validate_station_scene(data):
    """Validate and normalize optional visual scenery, without adding to old routes."""
    if data is None:
        return None
    if not isinstance(data, dict):
        raise ValueError('車站場景配置必須是物件')
    layout = data.get('type', 'custom')
    if layout not in LAYOUT_TYPES:
        raise ValueError('未知的月台配置類型')
    style = data.get('style', 'canopy')
    if style not in STYLES:
        raise ValueError('未知的車站建築風格')
    decks = data.get('platforms', [])
    tracks = data.get('tracks', [])
    main = data.get('main_track', {})
    if not isinstance(main, dict):
        raise ValueError('主軌道設定必須是物件')
    main_usage=track_usage(main) if 'usage' in main else None
    main = dict(offset_m=_number(main.get('offset_m', 0), '主軌道橫向位置', -160, 160),
                level_m=_number(main.get('level_m', 0), '主軌道高度', -15, 30))
    if main_usage is not None:main['usage']=main_usage
    if not isinstance(decks, list) or not 1 <= len(decks) <= MAX_DECKS:
        raise ValueError(f'每站月台數量必須為 1～{MAX_DECKS} 座')
    if not isinstance(tracks, list) or len(tracks) > MAX_TRACKS:
        raise ValueError(f'附加軌道最多 {MAX_TRACKS} 條')
    ids = set()
    platforms = []
    for index, row in enumerate(decks):
        if not isinstance(row, dict):
            raise ValueError('月台設定必須是物件')
        pid = str(row.get('id', f'P{index+1}'))
        if not 1 <= len(pid) <= 40 or pid in ids:
            raise ValueError('月台 ID 不可重複且長度為 1～40 字')
        ids.add(pid)
        offset = _number(row.get('offset_m', 5.2), '月台橫向位置', -150, 150)
        width = _number(row.get('width_m', 5), '月台寬度', 1.5, 24)
        length = row.get('length_m')
        length = None if length in (None, '') else _number(length, '月台長度', 10, 1000)
        center = _number(row.get('center_shift_m', 0), '月台前後位移', -500, 500)
        level = _number(row.get('level_m', 0), '月台樓層高度', -15, 30)
        if abs(offset-main['offset_m']) - width / 2 < 2.1-1e-6 and abs(level-main['level_m']) < 3.0:
            raise ValueError('月台位置與中央軌道重疊；請向側邊移動、縮小月台或提高樓層')
        platform = dict(id=pid, offset_m=offset, width_m=width,
                        length_m=length, center_shift_m=center,
                        level_m=level, roof=row.get('roof', style != 'open') is True)
        if 'appearance' in row:
            platform['appearance'] = _appearance(row['appearance'])
        platforms.append(platform)
    result_tracks = []
    track_ids = {'T0'}
    for index, item in enumerate(tracks):
        if not isinstance(item, dict):
            raise ValueError('附加軌道設定必須是物件')
        offset = _number(item.get('offset_m', 0), '軌道橫向位置', -160, 160)
        height = _number(item.get('level_m', 0), '軌道樓層高度', -15, 30)
        if abs(offset-main['offset_m']) < 1.5 and abs(height-main['level_m']) < 1.5:
            raise ValueError('附加軌道不能重複中央軌道')
        tid = item.get('id', f'T{index+1}')
        if not isinstance(tid, str) or not 1 <= len(tid) <= 40 or tid in track_ids:
            raise ValueError('軌道 ID 不可重複，T0 為主軌道保留 ID')
        track_ids.add(tid)
        normalized_track=dict(id=tid, offset_m=offset, level_m=height)
        if 'usage' in item:normalized_track['usage']=track_usage(item)
        result_tracks.append(normalized_track)
    result = dict(type=layout, style=style, platforms=platforms, tracks=result_tracks)
    if 'objects' in data:
        result['objects'] = _station_objects(data['objects'], ids)
    if 'structure' in data:
        result['structure'] = _structure(data['structure'])
    if 'link_sides' in data:
        if not isinstance(data['link_sides'], bool):
            raise ValueError('側別連動選項必須是布林值')
        result['link_sides'] = data['link_sides']
    if 'main_track' in data:
        result['main_track'] = main
    if 'stopping_tracks' in data or main_usage is not None or any('usage' in t for t in result_tracks):
        ordered_ids=['T0']+[t['id'] for t in result_tracks]
        stops = data.get('stopping_tracks',{'forward':ordered_ids,'backward':ordered_ids})
        active = data.get('active_tracks', {})
        if not isinstance(stops, dict) or not isinstance(active, dict):
            raise ValueError('順逆向停靠軌道設定必須是物件')
        result['stopping_tracks'], result['active_tracks'] = {}, {}
        for direction in ('forward', 'backward'):
            rows = stops.get(direction)
            if (not isinstance(rows, list) or not rows or
                any(not isinstance(t, str) or t not in track_ids for t in rows) or len(set(rows)) != len(rows)):
                raise ValueError('每個方向須選至少一條存在且不重複的停靠軌道')
            chosen = active.get(direction, rows[0])
            if not isinstance(chosen, str) or chosen not in rows + ['random']:
                raise ValueError('試駕使用軌道必須包含在該方向的停靠軌道內')
            result['stopping_tracks'][direction] = list(rows)
            result['active_tracks'][direction] = chosen
        rails = [dict(id='T0', **main)] + result_tracks
        for i, rail in enumerate(rails):
            for other in rails[i+1:]:
                if abs(rail['offset_m']-other['offset_m']) < 1.5 and abs(rail['level_m']-other['level_m']) < 1.5:
                    raise ValueError('車站軌道重疊，請調整位置或樓層')
            for deck in platforms:
                if abs(deck['offset_m']-rail['offset_m'])-deck['width_m']/2 < 2.1-1e-6 and abs(deck['level_m']-rail['level_m']) < 3:
                    raise ValueError(f"月台 {deck['id']} 與軌道 {rail['id']} 重疊")
    if 'mainline_connections' in data or 'random' in result.get('active_tracks', {}).values():
        links = data.get('mainline_connections', {})
        if not isinstance(links, dict):
            raise ValueError('主線銜接設定必須是物件')
        enabled = links.get('enabled', True)
        if not isinstance(enabled, bool):
            raise ValueError('主線銜接啟用選項必須是布林值')
        if not enabled and 'random' in result.get('active_tracks', {}).values():
            raise ValueError('隨機停靠軌道必須啟用主線銜接')
        normalized = dict(enabled=enabled,
                          transition_m=_number(links.get('transition_m', 160), '單端銜接長度', 10, 10000))
        for key in ('start_transition_m', 'end_transition_m'):
            if key in links:
                normalized[key] = _number(links[key], '站端銜接長度', 10, 10000)
        for end in ('start_order','end_order'):
            if end in links:
                if links[end] not in ('legacy','height_first','lateral_first'):raise ValueError('銜接順序必須為 legacy、height_first 或 lateral_first')
                normalized[end]=links[end]
        for end in ('start_track', 'end_track'):
            tid = links.get(end, 'T0')
            if not isinstance(tid, str) or tid not in track_ids:
                raise ValueError('主線兩端銜接必須指定存在的軌道')
            normalized[end] = tid
        branches = links.get('branch_tracks', [])
        if (not isinstance(branches, list) or
            any(not isinstance(t, str) or t not in track_ids for t in branches) or
            len(set(branches)) != len(branches)):
            raise ValueError('回接主線軌道必須存在且不可重複')
        normalized['branch_tracks'] = list(branches)
        if 'track_links' in links:
            rows = links['track_links']
            if not isinstance(rows, dict) or any(t not in track_ids for t in rows):
                raise ValueError('逐軌主線銜接只能指定存在的 T 軌道')
            normalized['track_links'] = {}
            for tid in track_ids:
                item = rows.get(tid, {})
                if not isinstance(item, dict):
                    raise ValueError('每條軌道的兩端銜接必須是物件')
                normalized['track_links'][tid] = {}
                for end in ('start', 'end'):
                    target = item.get(end, 'auto')
                    if (not isinstance(target, str) or
                        target not in ('auto', 'none') and (not target.startswith('L') or
                        not target[1:].isdigit() or not 1 <= int(target[1:]) <= 64 or target != 'L'+str(int(target[1:])))):
                        raise ValueError('逐軌銜接目標必須是 auto、none 或 L1～L64')
                    normalized['track_links'][tid][end] = target
                    key=end+'_side'
                    if key in item:
                        if item[key] not in ('auto','left','right'):raise ValueError('外叉偏向必須為 auto、left 或 right')
                        normalized['track_links'][tid][key]=item[key]
        if 'crossover_overrides' in links:
            overrides = links['crossover_overrides']
            if not isinstance(overrides, dict) or len(overrides) > 4096:
                raise ValueError('車站自動橫渡軌覆寫必須是物件，最多 4096 組')
            normalized['crossover_overrides'] = {}
            for key, row in overrides.items():
                if (not isinstance(key, str) or not re.fullmatch(r'(start|end):L[1-9]\d*:L[1-9]\d*', key)
                        or not isinstance(row, dict) or not isinstance(row.get('disabled'), bool)):
                    raise ValueError('車站自動橫渡軌覆寫格式無效')
                pair = [int(t[1:]) for t in key.split(':')[1:]]
                if not 1 <= pair[0] < pair[1] <= 64:
                    raise ValueError('自動橫渡軌來源軌道必須為不同且依序的 L1～L64')
                item = dict(disabled=row['disabled'])
                if not row['disabled']:
                    item['s'] = _number(row.get('s'), '自動橫渡軌起點里程', 0, 1e8)
                    item['length_m'] = _number(row.get('length_m'), '自動橫渡軌長度', 10, 10000)
                    for field in ('from_track', 'to_track'):
                        value = row.get(field)
                        if not isinstance(value, str) or not re.fullmatch(r'L([1-9]|[1-5]\d|6[0-4])', value):
                            raise ValueError('自動橫渡軌必須指定 L1～L64')
                        item[field] = value
                    if item['from_track'] == item['to_track']:
                        raise ValueError('橫渡軌必須連接兩條不同軌道')
                    if not isinstance(row.get('double'), bool):
                        raise ValueError('雙交叉選項必須是布林值')
                    item['double'] = row['double']
                normalized['crossover_overrides'][key] = item
        result['mainline_connections'] = normalized
    return result


def resolve_stopping_track(scene, direction, entry=True, exit=True, stop_enabled=True, preserve=False):
    """Resolve the direction's candidate pool using this service's stop/pass mode."""
    if not scene or 'stopping_tracks' not in scene:return None
    rows={'T0':scene.get('main_track',{})}
    rows.update({row['id']:row for row in scene['tracks']})
    required='platform' if stop_enabled else 'pass'
    allowed=lambda tid:track_usage(rows[tid]) in ('both',required)
    pool=scene['stopping_tracks'][direction]
    chosen=scene['active_tracks'][direction]
    links=scene.get('mainline_connections',{}).get('track_links',{})
    incoming,outgoing=('start','end') if direction=='forward' else ('end','start')
    def connected(tid):
        targets=links.get(tid,{})
        return not ((entry and targets.get(incoming)=='none') or (exit and targets.get(outgoing)=='none'))
    previous=scene.get('resolved_tracks',{}).get(direction)
    if preserve and previous in pool and allowed(previous) and connected(previous):return previous
    candidates=[tid for tid in pool if allowed(tid) and connected(tid)]
    if chosen!='random' and chosen in pool and allowed(chosen):
        if not connected(chosen):raise ValueError(f'{chosen} 的本班次進出站端設為不連接；請在工坊 11 改選本線停靠軌道或調整該端銜接')
    else:
        if not candidates:
            label='月台軌道' if stop_enabled else '過站軌道'
            raise ValueError('本班次沒有可連通的'+label+'；請在工坊 11 勾選對應方向候選，並設定正確用途及進出站銜接')
        chosen=random.choice(candidates) if chosen=='random' else candidates[0]
    scene.setdefault('resolved_tracks',{})[direction]=chosen
    return chosen


def stopping_side(scene, direction):
    """Door side beside the direction's active rail; no neighbour keeps legacy side."""
    if not scene or 'stopping_tracks' not in scene or scene.get('link_sides') is False:
        return None
    tid = scene.get('resolved_tracks', {}).get(direction, scene['active_tracks'][direction])
    if tid == 'random':
        return None
    rails = [dict(id='T0', offset_m=0, level_m=0)]
    rails[0].update(scene.get('main_track', {}))
    rails.extend(scene['tracks'])
    rail = next(t for t in rails if t['id'] == tid)
    left = right = False
    for deck in scene['platforms']:
        if abs(deck['level_m']-rail['level_m']) > .6:
            continue
        a = deck['offset_m']-deck['width_m']/2-rail['offset_m']
        b = deck['offset_m']+deck['width_m']/2-rail['offset_m']
        left |= -4.5 <= b <= -2.1+1e-6
        right |= 2.1-1e-6 <= a <= 4.5
    if direction == 'backward':
        left, right = right, left
    return 'both' if left and right else 'left' if left else 'right' if right else None
