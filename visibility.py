"""Visual-only visibility variation, driven purely by elapsed simulation time."""
import copy
import math

DENSE_FOG_VISIBILITY_M = 50.
DENSE_FOG_SPEED_KMH = 25.
DENSE_FOG_MAX_SPEED_KMH = 30.

PRESETS={
    'light_rain':dict(min_m=1000.,max_m=2200.),
    'heavy_rain':dict(min_m=350.,max_m=1000.),
    'fog':dict(min_m=80.,max_m=300.),
}


def settings(raw, *, migrate=False):
    if not isinstance(raw,dict):raise ValueError('能見度設定必須為物件')
    enabled=raw.get('enabled',False);mode=raw.get('mode','auto')
    if not isinstance(enabled,bool) or mode not in ('auto','custom'):raise ValueError('能見度開關／範圍模式無效')
    def number(value,lo,hi,label):
        if isinstance(value,bool):raise ValueError(label+'不可為布林值')
        try:value=float(value)
        except (TypeError,ValueError):raise ValueError(label+'必須為數字') from None
        if not math.isfinite(value) or not lo<=value<=hi:raise ValueError(f'{label}需介於 {lo:g}～{hi:g}')
        return value
    period=number(raw.get('period_seconds',120),1,86400,'能見度週期秒數')
    ranges=raw.get('ranges',{})
    if not isinstance(ranges,dict) or any(k not in PRESETS for k in ranges):raise ValueError('能見度天氣範圍無效')
    parsed=copy.deepcopy(PRESETS)
    for weather,row in ranges.items():
        if not isinstance(row,dict):raise ValueError('能見度範圍必須為物件')
        lo=number(row.get('min_m'),1,20000,'能見度 MIN 公尺')
        hi=number(row.get('max_m'),1,20000,'能見度 MAX 公尺')
        if lo>hi:raise ValueError('能見度 MIN 不得大於 MAX')
        if weather=='fog' and lo<DENSE_FOG_VISIBILITY_M:
            if not migrate:raise ValueError(f'濃霧最低能見度不得低於 {DENSE_FOG_VISIBILITY_M:g} 公尺')
            lo,hi=max(lo,DENSE_FOG_VISIBILITY_M),max(hi,DENSE_FOG_VISIBILITY_M)
        parsed[weather]=dict(min_m=lo,max_m=hi)
    return dict(enabled=enabled,mode=mode,period_seconds=period,ranges=parsed)


def outdoor_visibility(weather,base,elapsed,config):
    if not config['enabled'] or weather not in PRESETS:return base
    bounds=(PRESETS if config['mode']=='auto' else config['ranges'])[weather]
    phase=2*math.pi*((elapsed%config['period_seconds'])/config['period_seconds'])
    return (bounds['min_m']+bounds['max_m'])/2+(bounds['max_m']-bounds['min_m'])/2*math.sin(phase)
