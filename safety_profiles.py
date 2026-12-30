"""Game-only train protection profiles; values are editable simulation settings."""
import copy
import math

SYSTEMS = ('off', 'ATS-S', 'ATS-P', 'ATC', 'ATP')
DEFAULTS = dict(system='off', reaction_seconds=1.0, stop_margin_m=5.,
                warning_margin_kmh=2., service_margin_kmh=3., emergency_margin_kmh=10.,
                release_margin_kmh=1., ack_seconds=5., beacon_distance_m=600.,
                profile_mode='manual',
                aspect_speeds=dict(yellow=45., double_yellow=65., yellow_green=75., white=25.))


def settings(data):
    raw = data.get('safety', {})
    if not isinstance(raw, dict): raise ValueError('safety 必須為保安設定物件')
    result = copy.deepcopy(DEFAULTS)
    result.update(raw)
    if result['profile_mode'] not in ('manual','auto'): raise ValueError('保安設定模式必須為 manual 或 auto')
    if result['system'] not in SYSTEMS: raise ValueError('不支援的保安系統')
    bounds = dict(reaction_seconds=(0,5), stop_margin_m=(1,50), warning_margin_kmh=(0,10),
                  service_margin_kmh=(.5,15), emergency_margin_kmh=(2,40),
                  release_margin_kmh=(0,5), ack_seconds=(1,15), beacon_distance_m=(50,5000))
    for key, (lo,hi) in bounds.items():
        value = result[key]
        if isinstance(value,bool): raise ValueError('保安參數不可為布林值')
        try: value=float(value)
        except (TypeError,ValueError): raise ValueError('保安參數必須為數字：'+key)
        if not math.isfinite(value) or not lo<=value<=hi: raise ValueError(f'保安參數 {key} 必須介於 {lo:g}～{hi:g}')
        result[key]=value
    if not result['warning_margin_kmh']<result['service_margin_kmh']<result['emergency_margin_kmh']:
        raise ValueError('保安容差必須依序為：警告 < 常用制動 < 緊急制動')
    if result['release_margin_kmh']>=result['service_margin_kmh']: raise ValueError('解除容差必須小於常用制動容差')
    speeds=raw.get('aspect_speeds',{})
    if not isinstance(speeds,dict): raise ValueError('燈號速度必須為物件')
    result['aspect_speeds']=dict(DEFAULTS['aspect_speeds'],**speeds)
    for key,value in result['aspect_speeds'].items():
        if key not in DEFAULTS['aspect_speeds'] or isinstance(value,bool): raise ValueError('燈號速度設定無效')
        try: value=float(value)
        except (TypeError,ValueError): raise ValueError('燈號速度設定無效')
        if not math.isfinite(value) or not 5<=value<=400: raise ValueError('燈號速度必須為 5～400 km/h')
        result['aspect_speeds'][key]=value
    return result


def recommended(train_id):
    if train_id in ('tra','emu900','puyuma'): return 'ATP'
    if train_id=='e259': return 'ATS-P'
    if train_id in ('hsr','n700s','shinkansen','e235','metro','wenhu','osaka30000'): return 'ATC'
    return 'ATS-S'


def resolved_settings(data, train):
    """Legacy/custom values stay intact; auto follows the selected train on every load."""
    result=settings(data)
    if result['profile_mode']=='auto':
        result['system']=train['recommended_safety']
        result['aspect_speeds']=copy.deepcopy(train['safety_preset']['aspect_speeds'])
    return settings({'safety':result})


def warning_sequence(config):
    """Order caution lamps by this profile's actual speeds, including JR YY=25."""
    lamps=sorted(('yellow','double_yellow','yellow_green'),key=lambda a:config['aspect_speeds'][a])
    return dict(zip(['red']+lamps,lamps+['green']),off=lamps[0])


def validate_train(config,train):
    supported=train.get('safety_systems',list(SYSTEMS[1:]))
    if config['system']!='off' and config['system'] not in supported:
        raise ValueError('目前車型不支援 '+config['system'])
    return supported
