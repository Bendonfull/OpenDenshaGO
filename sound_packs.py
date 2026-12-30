"""Read-only, data-only sound banks. No simulation or audio device dependencies."""
import json
import re
from pathlib import Path

ID = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}')
FILE = re.compile(r'(?:[\w-]+/)*[\w-]+\.(?:wav|mp3|ogg)', re.ASCII | re.I)
SLOTS = set(('traction brake rolling horn notch emergency '
             'doors_open doors_close safety_warning music_open music_close '
             'music_departure music_broadcast music_approach music_arrival music_terminal').split())
MAX_CLIP = 20 * 1024 * 1024
BASE = Path(__file__).resolve().parent / 'soundpacks'


def resolve_clip(bank, name):
    if not ID.fullmatch(bank) or len(name) > 180 or not FILE.fullmatch(name):
        raise ValueError('路徑無效')
    root = BASE / bank
    target = root / name
    if target.resolve() != target or not target.is_file() or not 0 < target.stat().st_size <= MAX_CLIP:
        raise ValueError('音檔不存在或超過 20 MiB')
    return target


def read_bank(folder):
    path = folder / 'pack.json'
    if path.resolve() != path or path.stat().st_size > 512 * 1024:
        raise ValueError('無法讀取清單')
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or data.get('format') != 1:
        raise ValueError('不支援的音效包格式')
    tracks = data.get('trains', {})
    if not isinstance(tracks, dict) or len(tracks) > 256:
        raise ValueError('車型設定有誤')
    checked = {}
    def clips(mapping):
        if not isinstance(mapping, dict):
            raise ValueError('音效欄位格式有誤')
        out = {}
        for slot, name in mapping.items():
            if slot not in SLOTS or not isinstance(name, str):
                continue
            if name not in checked:
                try:
                    resolve_clip(folder.name, name)
                    checked[name] = True
                except (ValueError, RuntimeError, OSError):
                    checked[name] = False
            if checked[name]:
                out[slot] = '/api/soundpacks/' + folder.name + '/' + name
        return out
    default = clips(data.get('common', {}))
    trains = {key: clips(value) for key, value in tracks.items() if ID.fullmatch(key)}
    def short(value):
        return value if isinstance(value, str) and len(value) <= 180 else ''
    operators = data.get('operators', {})
    rules = data.get('rules', [])
    if not isinstance(operators, dict) or not isinstance(rules, list) or len(rules) > 2048:
        raise ValueError('音源規則格式有誤')
    operators = {k:short(v) for k,v in operators.items() if ID.fullmatch(k) and short(v)}
    matches = []
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError('比對條件格式有誤')
        when = rule.get('when')
        if not isinstance(when, dict) or not when or any(
                key not in ('station', 'route', 'direction', 'mission', 'train', 'operator')
                or not short(v) for key,v in when.items()):
            raise ValueError('無效的比對條件')
        matches.append(dict(when=when, clips=clips(rule.get('clips'))))
    if not default and not any(trains.values()) and not any(m['clips'] for m in matches):
        raise ValueError('找不到可用音檔')
    def label(key, default=''):
        value = data.get(key)
        return value[:80] if isinstance(value, str) and value.strip() else default
    return dict(id=folder.name, name=label('name', folder.name), version=label('version'),
                source=label('source'), operators=operators, rules=matches,
                common=default, trains=trains, count=sum(checked.values()),
                missing=list(checked.values()).count(False))


def catalog():
    packs, invalid = [], []
    try:
        folders = sorted(BASE.iterdir()) if BASE.is_dir() else []
    except OSError:
        folders = []
        invalid.append('soundpacks')
    for folder in folders:
        try:
            if ID.fullmatch(folder.name) and folder.is_dir():
                packs.append(read_bank(folder))
        except (OSError, ValueError, RuntimeError, OverflowError):
            invalid.append(folder.name)
    return dict(packs=packs, invalid=invalid)
