"""Import Japan GSI Fundamental Geospatial Data DEM ZIP/XML into route ground profiles.

No temporary bulk GeoTIFF is required.  Scan GSI mesh codes before reading XML,
so hundreds of files in a local folder can be used without converting all tiles.
Handles both the inner FG-GML-<mesh>-DEM*.zip and the outer region Z00x.zip.
"""
from __future__ import annotations

import copy
import io
import math
import re
import zipfile
import zlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from engine import Route
from terrain_processing import samples, terrain_stats, side_points, store_sides

MAX_XML = 100 * 1024 * 1024
MAX_NESTED_ZIP = 384 * 1024 * 1024
MAX_INPUT_FILES = 12000
MAX_ZIP_MEMBERS = 12000
_PRIORITY = {'DEM1A': 0, 'DEM5A': 1, 'DEM5B': 2, 'DEM5C': 3,
             'DEM10A': 4, 'DEM10B': 5}
_MESH = re.compile(r'FG-GML-(\d{4})-?(\d{2})(?:-?(\d{2}))?-?(DEM(?:1A|5A|5B|5C|10A|10B))', re.I)
_DATE = re.compile(r'-(20\d{6})(?:\.(?:xml|zip)|$)', re.I)


@dataclass(frozen=True)
class Source:
    path: Path
    kind: str  # xml, zipxml or zipzip
    member: str
    name: str
    priority: int
    date: int


def mesh_bounds(name):
    """JIS X 0410 mesh extent, returned (west, south, east, north)."""
    match = _MESH.search(Path(name).name)
    if not match:
        return None
    primary, secondary, tertiary, _ = match.groups()
    p, q = int(primary[:2]), int(primary[2:])
    a, b = int(secondary[0]), int(secondary[1])
    if a > 7 or b > 7 or p < 0 or q > 80:
        return None
    south, west = p / 1.5 + a / 12, q + 100 + b / 8
    height, width = 1 / 12, 1 / 8
    if tertiary is not None:
        c, d = int(tertiary[0]), int(tertiary[1])
        if c > 9 or d > 9:
            return None
        south += c / 120
        west += d / 80
        height, width = 1 / 120, 1 / 80
    return west, south, west + width, south + height


def covers_area(bounds, area, pad=1e-7):
    if bounds is None:
        return True
    return (bounds[0] <= area[2] + pad and bounds[2] >= area[0] - pad and
            bounds[1] <= area[3] + pad and bounds[3] >= area[1] - pad)


def _source(path, kind, member, name):
    match = _MESH.search(Path(name).name)
    kind_name = match.group(4).upper() if match else 'unknown'
    date = _DATE.search(Path(name).name)
    return Source(path, kind, member, name, _PRIORITY.get(kind_name, 9),
                  int(date.group(1)) if date else 0)


class GsiCancelled(Exception):
    """Cooperative cancellation; must not be treated as a bad source tile."""


def _check_cancel(cancel):
    if cancel and cancel():
        raise GsiCancelled('已取消 GSI 匯入，原路線未變更')


def sources_from_path(location, area, progress=None, cancel=None, errors=None):
    folder = Path(str(location).strip().strip('"')).expanduser()
    if not folder.exists():
        raise ValueError('找不到本機路徑：請輸入 GSI DEM ZIP 所在的資料夾或單一 ZIP 完整路徑')
    if not (folder.is_dir() or folder.is_file() and folder.suffix.lower() in ('.zip', '.xml')):
        raise ValueError('路徑須是資料夾、GSI DEM ZIP 或 XML 檔案')
    paths = [folder] if folder.is_file() else (p for p in folder.rglob('*') if p.is_file() and not p.is_symlink() and p.suffix.lower() in ('.zip', '.xml'))
    manifest = []
    count = 0
    for p in paths:
        _check_cancel(cancel)
        count += 1
        if progress:
            progress(stage='scan', source_files=count, current=p.name)
        if count > MAX_INPUT_FILES:
            raise ValueError(f'資料夾內超過 {MAX_INPUT_FILES} 個 ZIP／XML；請選擇較小範圍')
        if p.suffix.lower() == '.xml':
            if 'DEM' in p.name.upper() and covers_area(mesh_bounds(p.name), area):
                manifest.append(_source(p, 'xml', '', p.name))
            continue
        # ZIP filenames with known meshes can be skipped without reading the archive.
        if not covers_area(mesh_bounds(p.name), area):
            continue
        try:
            with zipfile.ZipFile(p) as z:
                if len(z.infolist()) > MAX_ZIP_MEMBERS:
                    raise ValueError(f'ZIP 內檔案過多：{p.name}')
                for info in z.infolist():
                    if info.is_dir():
                        continue
                    name = info.filename
                    ext = Path(name).suffix.lower()
                    if ext not in ('.xml', '.zip') or 'DEM' not in Path(name).name.upper():
                        continue
                    if not covers_area(mesh_bounds(name), area):
                        continue
                    if ext == '.xml' and info.file_size > MAX_XML:
                        raise ValueError(f'XML 超過限制：{name}')
                    if ext == '.zip' and info.file_size > MAX_NESTED_ZIP:
                        raise ValueError(f'內層 ZIP 超過限制：{name}')
                    manifest.append(_source(p, 'zipxml' if ext == '.xml' else 'zipzip', name, name))
        except (OSError, EOFError, zlib.error, zipfile.BadZipFile, ValueError, RuntimeError, NotImplementedError) as exc:
            if errors is None:
                raise ValueError(f'無法讀取 ZIP：{p.name}：{exc}') from exc
            errors.append(f'{p.name}: {exc}')
    # Newer data wins within a quality tier. Higher-resolution ground fills first.
    manifest.sort(key=lambda s: (s.priority, -s.date, s.name))
    return manifest, count


def _read_limited(stream, limit):
    contents = stream.read(limit + 1)
    if len(contents) > limit:
        raise ValueError('解壓資料超過單一檔案限制；請縮小資料範圍')
    return contents


def _xml_bytes(source):
    if source.kind == 'xml':
        with source.path.open('rb') as f:
            yield source.name, _read_limited(f, MAX_XML)
        return
    with zipfile.ZipFile(source.path) as outer:
        if source.kind == 'zipxml':
            with outer.open(source.member) as f:
                yield source.name, _read_limited(f, MAX_XML)
        else:
            with outer.open(source.member) as f:
                raw = _read_limited(f, MAX_NESTED_ZIP)
            with zipfile.ZipFile(io.BytesIO(raw)) as inner:
                if len(inner.infolist()) > MAX_ZIP_MEMBERS:
                    raise ValueError('內層 ZIP 的檔案數量超過限制')
                for item in inner.infolist():
                    if not item.is_dir() and item.filename.lower().endswith('.xml') and 'DEM' in item.filename.upper():
                        if item.file_size > MAX_XML:
                            raise ValueError(f'XML 超過限制：{item.filename}')
                        with inner.open(item) as f:
                            yield item.filename, _read_limited(f, MAX_XML)


def _find_text(root, name, required=True):
    elem = root.find('.//{*}' + name)
    value = elem.text.strip() if elem is not None and elem.text else ''
    if not value and required:
        raise ValueError(f'不是有效的 GSI DEM XML：缺少 {name}')
    return value


def parse_grid(raw, filename, cancel=None):
    """Parse GSI GML DEM grid; x grows east and row grows south.

    A GSI grid may begin its tupleList at a non-zero startPoint and omit the
    leading/trailing NoData cells.  Never shift samples to row 0 by mistake.
    """
    _check_cancel(cancel)
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('DEM XML 不支援 DTD／實體宣告')
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, ValueError, LookupError, UnicodeError):
        # Pre-2016 releases may use cp932/Shift-JIS.
        try:
            decoded = raw.decode('cp932')
            decoded = re.sub(r'^\s*<\?xml[^>]*\?>', '', decoded)
            root = ET.fromstring(decoded)
        except (UnicodeError, ET.ParseError) as exc:
            raise ValueError(f'無法解析 GSI DEM XML：{filename}') from exc
    low = [int(v) for v in _find_text(root, 'low').split()]
    high = [int(v) for v in _find_text(root, 'high').split()]
    if len(low) != 2 or len(high) != 2:
        raise ValueError('DEM 網格必須是二維')
    cols, rows = high[0] - low[0] + 1, high[1] - low[1] + 1
    if not (1 <= cols <= 4000 and 1 <= rows <= 4000 and cols * rows <= 2_000_000):
        raise ValueError('DEM 網格尺寸不合理')
    start = _find_text(root, 'startPoint', False)
    start_x, start_y = [int(v) for v in start.split()] if start else low
    start_index = (start_y - low[1]) * cols + (start_x - low[0])
    if not 0 <= start_index < cols * rows:
        raise ValueError('DEM startPoint 超出網格')
    if not (low[0] <= start_x <= high[0] and low[1] <= start_y <= high[1]):
        raise ValueError('DEM startPoint 超出網格')
    order = root.find('.//{*}sequenceRule')
    if order is not None and order.get('order') not in (None, '+x-y'):
        raise ValueError('DEM 的網格掃描順序不支援，未套用地形')
    text = _find_text(root, 'tupleList')
    values = [None] * (cols * rows)
    i = start_index
    for entry in io.StringIO(text):
        if i % 16384 == 0:
            _check_cancel(cancel)
        entry = entry.strip()
        if not entry:
            continue
        if i >= len(values):
            raise ValueError('DEM 高程數據超出網格尺寸')
        try:
            v = float(entry.rsplit(',', 1)[-1])
        except ValueError:
            v = float('nan')
        if math.isfinite(v) and -500 <= v <= 9000 and not entry.startswith(('データなし', '欠測')):
            values[i] = v
        i += 1
    bounds = mesh_bounds(filename)
    if bounds is None:
        # GSI XML Envelope uses latitude, longitude order, not longitude, latitude.
        lower = [float(s) for s in _find_text(root, 'lowerCorner').split()]
        upper = [float(s) for s in _find_text(root, 'upperCorner').split()]
        if len(lower) != 2 or len(upper) != 2:
            raise ValueError('DEM 缺少有效的地理定位')
        bounds = (lower[1], lower[0], upper[1], upper[0])
    if not (all(math.isfinite(v) for v in bounds) and
            -180 <= bounds[0] < bounds[2] <= 180 and -90 <= bounds[1] < bounds[3] <= 90):
        raise ValueError('DEM 缺少有效的地理定位')
    del root
    return bounds, cols, rows, values


def _interpolate(grid, lat, lon, method, estimate_flag=None):
    """Sample GSI grid, ignoring NoData *only* among nearby valid pixels.

    A valid 5 m sample should not disappear merely because one of the other
    bilinear corners is NoData.  Never invent elevations when every local
    pixel is invalid; missing whole patches are handled separately below.
    """
    bounds, cols, rows, values = grid
    west, south, east, north = bounds
    if not (west - 1e-10 <= lon <= east + 1e-10 and south - 1e-10 <= lat <= north + 1e-10):
        return None
    x = (lon - west) / (east - west) * cols - .5
    y = (north - lat) / (north - south) * rows - .5

    def cell(row, col):
        return values[max(0, min(rows-1, row)) * cols + max(0, min(cols-1, col))]

    if method == 'nearest':
        c, r = math.floor(x + .5), math.floor(y + .5)
        result = cell(r, c)
        if result is not None:
            return result
        # A missing single grid pixel may be surrounded by valid DEM data.
        # Search only its direct neighbors, not across a real missing area.
        nearby = [(math.hypot((nc-x), (nr-y)), cell(nr, nc))
                  for nr in range(r-1, r+2) for nc in range(c-1, c+2)
                  if cell(nr, nc) is not None]
        if nearby:
            if estimate_flag is not None:
                estimate_flag[0] = True
            return min(nearby, key=lambda t: t[0])[1]
        return None

    c0, r0 = math.floor(x), math.floor(y)
    tx, ty = x-c0, y-r0
    neighbors = [((1-tx)*(1-ty), r0, c0), (tx*(1-ty), r0, c0+1),
                 ((1-tx)*ty, r0+1, c0), (tx*ty, r0+1, c0+1)]
    used = [(w, cell(r, c)) for w, r, c in neighbors if w > 1e-12]
    known = [(w, v) for w, v in used if v is not None]
    if not known:
        return None
    if len(known) < len(used) and estimate_flag is not None:
        estimate_flag[0] = True
    weight = sum(w for w, _ in known)
    return sum(w*v for w, v in known) / weight


def _missing_runs(ground):
    """Return contiguous half-open index intervals of absent ground samples."""
    runs = []
    first = None
    for i, value in enumerate(ground):
        if value is None and first is None:
            first = i
        if value is not None and first is not None:
            runs.append((first, i))
            first = None
    if first is not None:
        runs.append((first, len(ground)))
    return runs


def _fill_short_gaps(ss, ground, maximum_m, cancel=None):
    """Only estimate short *interior* gaps, bracketed by two observed heights.

    This is for a playable terrain preview, NOT a replacement for surveyed
    elevations.  No extrapolation at route ends, unbounded gaps, or cliffs.
    """
    filled = []
    for start, end in _missing_runs(ground):
        _check_cancel(cancel)
        left, right = start-1, end
        if left < 0 or right >= len(ground) or maximum_m <= 0:
            continue
        gap_span = ss[right] - ss[left]
        if not (0 < gap_span <= maximum_m + (ss[start]-ss[left]) + 1e-8):
            continue
        z0, z1 = ground[left], ground[right]
        if z0 is None or z1 is None or abs(z1-z0) / gap_span > .20:
            continue
        for i in range(start, end):
            ground[i] = z0 + (z1-z0) * (ss[i]-ss[left]) / gap_span
        filled.append((start, end))
    return filled


def _coverage_failure(ss, ground, points, rejected, checked_grids, filled):
    runs = _missing_runs(ground)
    missing = sum(end-start for start, end in runs)
    summary = '、'.join(f'{ss[start]:.0f}～{ss[end-1]:.0f} m（{end-start} 點）'
                       for start, end in runs[:6])
    coords = '；'.join(f'{ss[start]:.0f}m: {points[start]["lat"]:.6f}, {points[start]["lon"]:.6f}'
                      for start, end in runs[:3])
    detail = ('；略過的檔案：' + '；'.join(rejected[:2])) if rejected else ''
    return (f'ZIP 高程未完整覆蓋路線：{missing}／{len(ss)} 點缺值。'
            f'缺值區間 {summary}；缺值座標（緯度,經度）{coords}。'
            f'已讀取 {checked_grids} 個 XML；短缺值已內插 {sum(b-a for a,b in filled)} 點。'
            '可能為原始 DEM 空白區、缺少圖幅或資料解析失敗。'
            '請補充日本官方 DEM10B（10m，全國涵蓋）或檢查對應圖幅，'
            '也可以在路線工坊設定短缺值補點上限；原路線未變更' + detail)

def sample_gsi(location, data, spacing=25, method='bilinear', progress=None, cancel=None, gap_fill_max_m=300):
    if method not in ('nearest', 'bilinear'):
        raise ValueError('不支援的取樣方式')
    if isinstance(gap_fill_max_m, bool) or not isinstance(gap_fill_max_m, (int, float)) or not math.isfinite(gap_fill_max_m) or not 0 <= gap_fill_max_m <= 300:
        raise ValueError('短缺值補點上限必須在 0～300 公尺之間；0 表示不補點')
    route = Route(data, editing=True)
    ss = samples(route, spacing)
    points = [route.point(s) for s in ss]
    sides = list(side_points(route, spacing))
    points.extend(sides)
    area = (min(p['lon'] for p in points), min(p['lat'] for p in points),
            max(p['lon'] for p in points), max(p['lat'] for p in points))
    rejected = []
    sources, input_files = sources_from_path(location, area, progress, cancel, rejected)
    if not sources:
        detail = ('；資料錯誤：' + '；'.join(rejected[:2])) if rejected else ''
        raise ValueError('在指定位置找不到與這條路線相交的日本 GSI DEM ZIP／XML；請檢查路線座標與資料範圍' + detail)
    ground = [None] * len(points)
    from_files = 0
    checked_grids = 0
    near_nodata = set()
    pending = set(range(len(points)))
    # Index points in second-level mesh bins; avoid tiles inside the route's
    # bounding rectangle that never intersect any route sample.
    bins = {}
    for i, point in enumerate(points):
        bins.setdefault((math.floor(point['lon']*8), math.floor(point['lat']*12)), []).append(i)
    def candidates(bounds):
        if bounds is None:
            return list(pending)
        west, south, east, north = bounds
        west, south, east, north = max(west,area[0]), max(south,area[1]), min(east,area[2]), min(north,area[3])
        if west > east+1e-10 or south > north+1e-10:
            return []
        found = []
        for x in range(math.floor((west-1e-10)*8), math.floor((east+1e-10)*8)+1):
            for y in range(math.floor((south-1e-10)*12), math.floor((north+1e-10)*12)+1):
                found.extend(i for i in bins.get((x,y), ()) if i in pending and
                    west-1e-10 <= points[i]['lon'] <= east+1e-10 and
                    south-1e-10 <= points[i]['lat'] <= north+1e-10)
        return found
    def report(current=''):
        if progress:
            progress(stage='sample', current=current, source_files=input_files,
                     candidate_files=len(sources), xml_tiles=checked_grids,
                     used_tiles=from_files, covered=len(points)-len(pending), total=len(points),
                     skipped_errors=len(rejected))
    report()
    for source in sources:
        _check_cancel(cancel)
        if not pending:
            break
        if not candidates(mesh_bounds(source.name)):
            continue
        try:
            for filename, raw in _xml_bytes(source):
                _check_cancel(cancel)
                report(filename)
                if not candidates(mesh_bounds(filename)):
                    continue
                try:
                    grid = parse_grid(raw, filename, cancel)
                except (ValueError, TypeError, IndexError) as exc:
                    rejected.append(f'{filename}: {exc}')
                    continue
                checked_grids += 1
                if not covers_area(grid[0], area):
                    continue
                contributed = False
                for i in candidates(grid[0]):
                    if i % 256 == 0:
                        _check_cancel(cancel)
                    p = points[i]
                    estimate = [False]
                    z = _interpolate(grid, p['lat'], p['lon'], method, estimate)
                    if z is not None:
                        if estimate[0] and i < len(ss):
                            near_nodata.add(i)
                        ground[i] = z
                        pending.remove(i)
                        contributed = True
                if contributed:
                    from_files += 1
                report(filename)
                if not pending:
                    break
        except (OSError, EOFError, zlib.error, zipfile.BadZipFile, ValueError, RuntimeError, NotImplementedError) as exc:
            rejected.append(f'{source.name}: {exc}')
            continue
    lateral = ground[len(ss):]
    ground = ground[:len(ss)]
    filled = _fill_short_gaps(ss, ground, float(gap_fill_max_m), cancel)
    if any(z is None for z in ground):
        raise ValueError(_coverage_failure(ss, ground, points, rejected, checked_grids, filled))
    out = copy.deepcopy(data)
    values = [[s,z] for s,z in zip(ss,ground)]
    store_sides(out, sides, lateral, 'GSI_DEM_ZIP')
    out['terrain'] = values
    out['terrain_original'] = copy.deepcopy(values)
    out.pop('terrain_processing', None)
    out['terrain_source'] = dict(type='GSI_DEM_ZIP', filename=Path(str(location)).name,
                                 crs='GSI mesh (JGD geographic; treated as WGS84)',
                                 method=method, spacing=float(spacing),
                                 xml_tiles=checked_grids, used_tiles=from_files,
                                 filled_gap_points=sum(b-a for a,b in filled),
                                 partial_pixel_points=len(near_nodata),
                                 gap_fill_max_m=float(gap_fill_max_m),
                                 source='Geospatial Information Authority of Japan (GSI)')
    warnings = Route(out, editing=True).warnings
    filled_points = sum(b-a for a,b in filled)
    if filled_points:
        spans = '、'.join(f'{ss[a]:.0f}～{ss[b-1]:.0f}m' for a,b in filled[:6])
        warnings.append(f'GSI DEM 有 {filled_points} 個原始缺值點（{len(filled)} 段：{spans}），已用兩端高程線性內插；這些是估計值而非實測值，請檢查路線坡度及橋梁／河道。可將補點上限設為 0 停用。')
    if near_nodata:
        warnings.append(f'{len(near_nodata)} 點鄰近 DEM 無資料像素，已以相鄰有效像素取樣；屬近鄰估計值。')
    if rejected:
        warnings = warnings + [f'略過 {len(rejected)} 個損壞或不支援的資料：' + '；'.join(rejected[:3])]
    _check_cancel(cancel)
    return dict(route=out, count=len(values), metadata=dict(
        crs='GSI/Japan geographic mesh', source_files=input_files,
        candidate_files=len(sources), xml_tiles=checked_grids, used_tiles=from_files,
        skipped_errors=len(rejected), filled_gap_points=filled_points,
        filled_gap_sections=len(filled), partial_pixel_points=len(near_nodata)), stats=terrain_stats(values),
        warnings=warnings)
