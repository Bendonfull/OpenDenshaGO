"""One vehicle per JSON. Live installs are new files in the custom directory."""
import copy
import json
from pathlib import Path
import re
from environment import VEHICLE_RANGES, vehicle_model
from safety_profiles import SYSTEMS, resolved_settings
from traction import validate_power_notches

ROOT = Path(__file__).with_name('trains')
WARNINGS = []
DERIVED = ('name','accel','brake','emergency','vmax','lateral')


def valid_id(key):
    if (not isinstance(key,str) or not re.fullmatch('[a-z][a-z0-9_-]{0,47}',key)
            or re.fullmatch('con|prn|aux|nul|com[0-9]|lpt[0-9]|constructor|prototype',key)):
        raise ValueError('代碼請以小寫英文字母開頭，使用小寫英文、數字、底線或短橫線，最多 48 字')


def bounds(value, lo, hi, name, integer=False):
    if (type(value) not in (int,float) or not lo<=value<=hi
            or integer and type(value) is not int):
        raise ValueError(f'{name} 須介於 {lo}～{hi}'+('，限整數' if integer else ''))


def validate_mesh(mesh):
    vs,fs=mesh['vertices'],mesh['faces']
    if not isinstance(vs,list) or not 3<=len(vs)<=2500 or not isinstance(fs,list) or not 1<=len(fs)<=3000:
        raise ValueError('單節模型限 2,500 個頂點、3,000 個三角面')
    for vertex in vs:
        if not isinstance(vertex,list) or len(vertex)!=3:raise ValueError('頂點須為三維座標')
        for n,x in enumerate(vertex):
            bounds(x,0 if n==1 else -.5,1 if n==1 else .5,'模型座標')
    for f in fs:
        if not isinstance(f,list) or len(f)!=4:raise ValueError('模型面格式有誤')
        for x in f[:3]:bounds(x,0,len(vs)-1,'頂點索引',True)
        bounds(f[3],0,5,'材質代碼',True)


def prepare(raw):
    if not isinstance(raw,dict):raise ValueError('車型需為 JSON 物件')
    t=copy.deepcopy(raw)
    if any(k.startswith('_') for k in t):raise ValueError('不可使用執行期欄位')
    if not isinstance(t.get('model'),str) or not t['model'].strip() or len(t['model'])>80 or re.search('[<>]',t['model']):
        raise ValueError('請填寫車型名稱，最多 80 字')
    bounds(t['cars'],1,32,'節數',True)
    bounds(t['length'],3*t['cars'],min(1000,40*t['cars']),'編組長度')
    bounds(t['operating_max_kmh'],5,400,'營運速度')
    t.setdefault('theoretical_max_kmh',t['operating_max_kmh'])
    validate_power_notches(t)
    bounds(t['theoretical_max_kmh'],t['operating_max_kmh'],600,'理論速度')
    for key in ('acceleration_mps2','service_brake_mps2','emergency_brake_mps2'):
        bounds(t[key],.01,10,key)
    if t['emergency_brake_mps2']<t['service_brake_mps2']:raise ValueError('緊急制動不得弱於常用制動')
    curve=t['curve']
    if type(curve['tilt_enabled']) is not bool:raise ValueError('傾斜設定錯誤')
    bounds(curve['max_tilt_deg'],0,10,'傾斜角度')
    for k in ('comfort_lateral_mps2','max_unbalanced_mps2'):bounds(curve[k],.01,10,k)
    for k in ('absolute_speed_ratio','limit_ratio','minimum_excess_kmh'):
        bounds(t['derailment'][k],0 if k=='minimum_excess_kmh' else 1,400,k)
    if not isinstance(t['safety_systems'],list) or not t['safety_systems'] or any(x not in SYSTEMS for x in t['safety_systems']):
        raise ValueError('保安系統設定錯誤')
    if t['recommended_safety'] not in t['safety_systems']:raise ValueError('不支援所選保安系統')
    resolved_settings({'safety':{'profile_mode':'auto','system':t['recommended_safety']}},t)
    if not isinstance(t.get('sound_profile','metro'),str):raise ValueError('音效設定錯誤')
    bounds(t['adhesion_profile']['powered_fraction'],.05,1,'動力軸比例')
    t.update(name=f"{t['model']}・{t['cars']} 節編組",vmax=t['operating_max_kmh'],
             accel=t['acceleration_mps2'],brake=t['service_brake_mps2'],emergency=t['emergency_brake_mps2'],
             lateral=curve['comfort_lateral_mps2'])
    for key,(low,high) in VEHICLE_RANGES.items():
        if key in t:bounds(t[key],low,high,key)
    if not vehicle_model(t,{'vehicle_overrides':{}}):raise ValueError('請補齊車重與容量')
    for k in ('passenger_capacity','max_passengers','doors_per_side'):
        bounds(t[k],1,40000,k,True)
    ap=t['appearance']
    for c in ('body','roof','stripe'):
        if not re.fullmatch('#[a-fA-F0-9]{6}',ap[c]):raise ValueError('塗裝請使用 #RRGGBB')
    bounds(ap['width_m'],1,4,'車寬')
    bounds(ap['height_m'],1,5,'車高')
    bounds(ap['nose_m'],0,t['length']/t['cars']/2,'車鼻長度')
    bounds(ap['doors'],1,8,'單側車門',True)
    if 'mesh' in ap:validate_mesh(ap['mesh'])
    json.dumps(t,allow_nan=False)
    return t


def load_trains(root=ROOT):
    trains={}
    WARNINGS.clear()
    for directory in (root,root/'custom'):
        for path in sorted(directory.glob('*.json')):
            try:
                valid_id(path.stem)
                if path.stem in trains:raise ValueError('重複代碼')
                if path.stat().st_size>1024*1024:raise ValueError('檔案超過 1 MiB')
                trains[path.stem]=prepare(json.loads(path.read_text(encoding='utf-8-sig')))
            except (KeyError,TypeError,ValueError,OSError,OverflowError,AttributeError,RecursionError) as exc:
                if directory==root:raise ValueError(f'{path.name} 車型設定錯誤：{exc}') from exc
                WARNINGS.append(f'{path.name} 已略過：{exc}')
    return dict(sorted(trains.items(),key=lambda item:item[1]['length']))


def install(trains, key, raw, root=ROOT):
    valid_id(key)
    if key in trains:raise ValueError('此代碼已使用，請另取新代碼')
    try:
        train=prepare(raw)
        saved={k:v for k,v in train.items() if k not in DERIVED}
        content=json.dumps(saved,ensure_ascii=False,indent=2,allow_nan=False).encode('utf8')
    except (KeyError,TypeError,AttributeError,RecursionError) as exc:
        raise ValueError(f'車型欄位缺漏或格式錯誤：{exc}') from exc
    if len(content)>1024*1024:raise ValueError('車型檔超過 1 MiB')
    folder=root/'custom'
    folder.mkdir(exist_ok=True)
    path=folder/(key+'.json')
    try:
        with path.open('xb') as f:
            f.write(content)
    except FileExistsError as exc:
        raise ValueError('已有同名檔案，請另取新代碼') from exc
    trains[key]=train
    return train
