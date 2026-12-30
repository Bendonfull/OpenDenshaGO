"""Along-route track counts, directional mains and canonical crossover metadata."""
import bisect
import math

MAX_TRACKS = 64
MAX_CROSSOVERS = 2000
DEFAULTS = dict(count=1, spacing_m=4.5, forward_track='L1', backward_track='L1',
                auto_station_crossovers=True, transition_m=120, reference_track='center', shift_m=0)


def number(value, label, low, high, integer=False):
    if isinstance(value, bool):
        raise ValueError(f'{label}必須是數值')
    try:
        value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label}必須是數值') from exc
    if not math.isfinite(value) or not low <= value <= high or (integer and not value.is_integer()):
        raise ValueError(f'{label}必須介於 {low:g}～{high:g}' + (' 的整數' if integer else ''))
    return int(value) if integer else value


def track_index(value, count):
    if not isinstance(value, str) or not value.startswith('L') or not value[1:].isdigit():
        raise ValueError('主線軌道 ID 必須為 L1、L2…')
    index = int(value[1:])
    if value != f'L{index}' or not 1 <= index <= count:
        raise ValueError('指定軌道超出此線段的軌道數量')
    return index - 1


def settings(raw=None, inherited=None):
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError('沿線軌道配置必須是物件')
    cfg = dict(inherited or DEFAULTS)
    cfg.update(raw)
    cfg['count'] = number(cfg['count'], '軌道數量', 1, MAX_TRACKS, True)
    cfg['spacing_m'] = number(cfg['spacing_m'], '軌道中心間距', 3, 15)
    cfg['transition_m'] = number(cfg['transition_m'], '線段銜接長度', 10, 2000)
    cfg['shift_m'] = number(cfg['shift_m'], '整組水平位移', -1000, 1000)
    if cfg['reference_track'] != 'center':
        if inherited and 'reference_track' not in raw:
            index = min(track_index(cfg['reference_track'], inherited['count'])+1, cfg['count'])
            cfg['reference_track'] = f'L{index}'
        track_index(cfg['reference_track'], cfg['count'])
    if not isinstance(cfg['auto_station_crossovers'], bool):
        raise ValueError('月台自動橫渡軌必須是布林值')
    for key in ('forward_track', 'backward_track'):
        if inherited and key not in raw:
            # A reduced-count segment safely inherits the nearest existing main.
            index = min(track_index(cfg[key], inherited['count']) + 1, cfg['count'])
            cfg[key] = f'L{index}'
        track_index(cfg[key], cfg['count'])
    return {key: cfg[key] for key in DEFAULTS}


def group_shift(cfg):
    reference = cfg.get('reference_track', 'center')
    anchor = 0 if reference == 'center' else (track_index(reference, cfg['count'])-(cfg['count']-1)/2)*cfg['spacing_m']
    return cfg.get('shift_m', 0)-anchor


def lateral_offset(cfg, track):
    return (track_index(track, cfg['count'])-(cfg['count']-1)/2)*cfg['spacing_m']+group_shift(cfg)


class TrackNetwork:
    def __init__(self, data):
        self.enabled = ('track_layout' in data or 'track_crossovers' in data or
                        any('track_layout' in s for s in data.get('segments', [])) or
                        any('track_links' in (st.get('station_scene') or {}).get('mainline_connections', {}) for st in data.get('stations', []) + ([data['start_station']] if data.get('start_station') else [])))
        self.defaults = settings(data.get('track_layout'))
        self.sections, self.ends = [], []
        position = 0
        for segment in data.get('segments', []):
            cfg = settings(segment.get('track_layout'), self.defaults)
            end = position + float(segment['length'])
            self.sections.append(dict(start=position, end=end, **cfg))
            self.ends.append(end)
            position = end
        self.length = position
        self.window_starts, self.window_ends = [], []
        for a, b in zip(self.sections, self.sections[1:]):
            if all(a[k] == b[k] for k in ('count', 'spacing_m', 'forward_track', 'backward_track')) and group_shift(a) == group_shift(b):
                continue
            half = min(a['transition_m']/2, b['transition_m']/2,
                       (a['end']-a['start'])/3, (b['end']-b['start'])/3)
            self.window_starts.append(b['start']-half)
            self.window_ends.append(b['start']+half)
        rows = data.get('track_crossovers', [])
        if not isinstance(rows, list) or len(rows) > MAX_CROSSOVERS:
            raise ValueError(f'手動橫渡軌最多 {MAX_CROSSOVERS} 組')
        self.crossovers, used = [], set()
        platforms = []
        for station in data.get('stations', []) + ([data['start_station']] if data.get('start_station') else []):
            center = float(station.get('center', 0))
            length = float(station.get('platform') or 160)
            left, right = center-length/2, center+length/2
            scene = station.get('station_scene') or {}
            for deck in scene.get('platforms', []):
                half = float(deck.get('length_m') or length)/2
                shift = float(deck.get('center_shift_m', 0))
                left, right = min(left, center+shift-half), max(right, center+shift+half)
            platforms.append((left, right))
        ordered = sorted(zip(data.get('stations', []) + ([data['start_station']] if data.get('start_station') else []), platforms), key=lambda pair: pair[1][0])
        for index, (station, (left, right)) in enumerate(ordered):
            links = (station.get('station_scene') or {}).get('mainline_connections') or {}
            if not links.get('track_links'):
                continue
            before, after = self.station_distances(links, left, right,
                ordered[index-1][1][1] if index else None,
                ordered[index+1][1][0] if index+1 < len(ordered) else None)
            for tid, targets in links['track_links'].items():
                for end, position in [('start', left-before), ('end', right+after)]:
                    target = targets.get(end, 'auto')
                    if target not in ('auto', 'none'):
                        try: track_index(target, self.at(position)['count'])
                        except ValueError as exc: raise ValueError(f'{tid} 的 {end} 端指定 {target} 在銜接位置不存在') from exc
        # Automatic links remain derived until edited. Persist only edits or
        # deletion markers on their station, so repaint/load never recreates them.
        from station_scenery import validate_station_scene
        rows = list(rows)
        for station_index, (station, (left, right)) in enumerate(zip(data.get('stations', []) + ([data['start_station']] if data.get('start_station') else []), platforms)):
            scene = station.get('station_scene')
            if not scene or 'crossover_overrides' not in scene.get('mainline_connections', {}):
                continue
            overrides = validate_station_scene(scene)['mainline_connections']['crossover_overrides']
            for key, row in overrides.items():
                if row['disabled']:
                    continue
                if (row['s']+row['length_m'] > left+1e-7 if key.startswith('start:') else row['s'] < right-1e-7):
                    raise ValueError('自動橫渡軌必須位於對應月台端之外')
                rows.append(dict(row, id=f'A{station_index}:{key}'))
        boundary_edits = data.get('track_boundary_overrides', {})
        if not isinstance(boundary_edits, dict) or len(boundary_edits) > 4096:
            raise ValueError('線數交界橫渡軌覆寫必須是物件，最多 4096 組')
        for i, (key, row) in enumerate(boundary_edits.items()):
            if not isinstance(key, str) or not key.startswith('B:') or len(key) > 240 or not isinstance(row, dict) or not isinstance(row.get('disabled'), bool):
                raise ValueError('線數交界橫渡軌覆寫格式無效')
            if row['disabled']:
                continue
            if any(k not in row for k in ('s', 'length_m', 'from_track', 'to_track', 'double')):
                raise ValueError('線數交界橫渡軌覆寫欄位不完整')
            # Stable segment IDs survive save/reload, prepend and line reshaping.
            active = False
            for a, segment in enumerate(data.get('segments', [])):
                prefix = 'B:' + str(segment.get('id', a+1)) + ':'
                if not key.startswith(prefix):
                    continue
                rest = key[len(prefix):]
                for b in range(a, len(self.sections)):
                    suffix = str(data['segments'][b].get('id', b+1))
                    if rest not in (suffix+':start:forward', suffix+':start:backward', suffix+':end:forward', suffix+':end:backward'):
                        continue
                    section = self.sections[a]
                    if any(v['count'] != 3 or v['forward_track'] != section['forward_track'] or v['backward_track'] != section['backward_track'] for v in self.sections[a:b+1]):
                        continue
                    if section['forward_track'] == section['backward_track']:
                        continue
                    side = rest[len(suffix)+1:].split(':')[0]
                    neighbour = a-1 if side == 'start' else b+1
                    if not 0 <= neighbour < len(self.sections) or self.sections[neighbour]['count'] != 2:
                        continue
                    active = True
                    start = number(row['s'], '橫渡軌起點里程', 0, self.length)
                    length = number(row['length_m'], '橫渡軌長度', 10, 10000)
                    if start < section['start']-1e-7 or start+length > self.sections[b]['end']+1e-7:
                        raise ValueError('線數交界橫渡軌必須位於對應三線區間內')
                    break
                if active:
                    break
            if active:
                rows.append(dict(row, id=f'B{i}'))
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ValueError('橫渡軌設定必須是物件')
            cid = row.get('id', f'X{i+1}')
            if not isinstance(cid, str) or not 1 <= len(cid) <= 80 or cid in used:
                raise ValueError('橫渡軌 ID 不可重複且須為 1～80 字')
            used.add(cid)
            start = number(row.get('s', 0), '橫渡軌起點里程', 0, self.length)
            length = number(row.get('length_m', 60), '橫渡軌長度', 10, 10000)
            if start + length > self.length + 1e-7:
                raise ValueError(f'橫渡軌 {cid} 超出路線末端')
            if any(start < b and start + length > a for a, b in platforms):
                raise ValueError(f'橫渡軌 {cid} 與月台範圍重疊，請移至月台前後端之外')
            count = min((s['count'] for s in self.sections if s['start'] < start + length and s['end'] > start), default=1)
            a, b = row.get('from_track', 'L1'), row.get('to_track', 'L2')
            track_index(a, count)
            track_index(b, count)
            if a == b:
                raise ValueError('橫渡軌必須連接兩條不同軌道')
            double = row.get('double', False)
            if not isinstance(double, bool):
                raise ValueError('雙向交叉橫渡軌選項必須是布林值')
            self.crossovers.append(dict(id=cid, s=start, length_m=length,
                                        from_track=a, to_track=b, double=double))

    def station_distances(self, links, left, right, previous_end, next_start):
        """Usable canonical throat lengths after route, station and network clipping."""
        shared = links.get('transition_m', 160)
        before = min(float(links.get('start_transition_m', shared)), left)
        after = min(float(links.get('end_transition_m', shared)), self.length-right)
        if previous_end is not None:
            before = min(before, (left-previous_end)/2)
        if next_start is not None:
            after = min(after, (next_start-right)/2)
        idx = bisect.bisect_right(self.window_ends, left+1e-7)-1
        if idx >= 0:
            before = min(before, left-self.window_ends[idx])
        idx = bisect.bisect_left(self.window_starts, right-1e-7)
        if idx < len(self.window_starts):
            after = min(after, self.window_starts[idx]-right)
        return max(0, before), max(0, after)

    def at(self, s, direction='forward'):
        if not self.sections:
            return dict(DEFAULTS, enabled=self.enabled, active_track='L1', offset_m=0)
        if direction == 'backward':
            s = self.length - s
        index = min(len(self.sections)-1, (bisect.bisect_left if direction == 'backward' else bisect.bisect_right)(self.ends, s))
        cfg = self.sections[index]
        active = cfg[direction + '_track']
        offset = lateral_offset(cfg, active)
        return dict(cfg, enabled=self.enabled, active_track=active,
                    offset_m=offset*(-1 if direction == 'backward' else 1))

    def check_station_clearance(self, station, length, center):
        """Automatic platform lengths depend on the actual service's train."""
        left, right = center-length/2, center+length/2
        for deck in (station.get('station_scene') or {}).get('platforms', []):
            half = float(deck.get('length_m') or length)/2
            shift = float(deck.get('center_shift_m', 0))
            left, right = min(left, center+shift-half), max(right, center+shift+half)
        if any(c['s'] < right and c['s']+c['length_m'] > left for c in self.crossovers):
            raise ValueError(f"手動橫渡軌與 {station['name']} 的實際月台範圍重疊，請移至月台範圍外")
