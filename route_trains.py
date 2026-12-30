"""Move the packaged route recommendations to the matching train models."""
import re
import unicodedata

# Route name prefixes after punctuation and variant characters are normalized.
# The final column lists the placeholder trains the earlier route packs used.
ROUTES = (
    (('jr西日本京都琵琶湖湖西線', 'jr西日本新大阪至近江鹽津京都琵琶湖湖西線'),
     'jr223_2000', ('tra', 'e259')),
    (('jr大阪環狀線', '大阪環狀線'), 'jr323', ('tra', 'e259')),
    (('jr東日本山手線', '山手線'), 'e235', ('tra',)),
    (('京成skyliner', '京成スカイライナー'), 'keisei_ae', ('e259',)),
    (('京濱東北根岸線', '京濱東北線'), 'e233_1000', ('emu900',)),
    (('高雄捷運紅線',), 'krtc', ('metro',)),
    (('臺北捷運板南線', '板南線'), 'c341', ('metro',)),
    (('臺北捷運淡水信義線', '淡水信義線'), 'metro', ()),
    (('臺灣高鐵',), 'hsr', ()),
    (('大阪metro御堂筋線', '御堂筋線'), 'osaka30000', ('metro',)),
    (('都營淺草線', '都営浅草線'), 'toei5500', ('metro', 'e259')),
    (('東海道山陽新幹線',), 'n700s', ()),
    (('東京地下鐵丸之內線', '東京metro丸之內線', '東京メトロ丸ノ内線'), 'marunouchi2000', ('metro', 'e259')),
    (('東京地下鐵銀座線', '東京metro銀座線', '東京メトロ銀座線'), 'ginza1000', ('metro', 'e259')),
    (('東北北海道新幹線',), 'e5_10', ('shinkansen',)),
    (('富士回遊',), 'e353', ('krtc', 'e259')),
)
VARIANTS = str.maketrans({'台':'臺', '状':'狀', '浜':'濱', '内':'內', '迴':'回', '塩':'鹽'})


def title_key(title):
    if not isinstance(title, str):
        return ''
    text = unicodedata.normalize('NFKC', title).translate(VARIANTS).casefold()
    text = re.sub(r'^\d+[_ .-]+', '', text.strip())
    return re.sub(r'[\W_]+', '', text)


def legacy_recommendation(route, filename=None):
    """Only replace a known pre-0.3.3.2 placeholder, or fill a blank old route."""
    version = route.get('version')
    if version:
        fields = re.match(r'^v?(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?', str(version))
        if fields is None or tuple(int(field or 0) for field in fields.groups()) > (0, 3, 3, 1):
            return None
    current = route.get('recommended_train')
    for name in (route.get('name'), filename):
        key = title_key(name)
        match = next(((train, old) for prefixes, train, old in ROUTES if key.startswith(prefixes)), None)
        if match:
            train, old = match
            return train if current in (None, '', *old) else None
    return None


def skyliner_terminal_extension(route, train_length):
    """Give the original Narita Airport route enough rail beyond the stop."""
    segments = route.get('segments') or []
    stations = route.get('stations') or []
    if not segments or segments[-1].get('id') != 'sky_seg_0322' or not stations:
        return None
    terminal = max(stations, key=lambda station: float(station['center']))
    if terminal.get('id') != 'sky_station_26':
        return None
    tail = sum(float(segment['length']) for segment in segments) - float(terminal['center'])
    length = train_length / 2 + 25 - tail
    if length <= .01:
        return None
    last = segments[-1]
    return dict(id='sky_airport_stop_buffer', length=round(length, 3), radius=0, heading=last['heading'],
                mode='absolute', offset=0, z_start=last['z_end'], z_end=last['z_end'], limit=last.get('limit'))
