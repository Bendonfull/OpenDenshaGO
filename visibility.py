"""Visual-only visibility variation, driven purely by elapsed simulation time."""
import copy
import math
from functools import lru_cache
from random import Random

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
    pattern=raw.get('pattern','mixed')
    if pattern not in ('mixed','fixed','steps','drift','cycle'):
        raise ValueError('未知的能見度變化方式')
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
    return dict(enabled=enabled,mode=mode,pattern=pattern,period_seconds=period,ranges=parsed)


@lru_cache(maxsize=256)
def _fraction(seed, key):
    # Independent, repeatable samples. A rewind, jump or extra client poll
    # cannot change the weather/incident/passenger RNGs.
    return Random(f'{seed}/{key}').random()


def variation(weather,base,elapsed,config,seed=0,since=0.):
    if not config['enabled'] or weather not in PRESETS:
        return base,'off',base,base
    bounds=(PRESETS if config['mode']=='auto' else config['ranges'])[weather]
    lo,hi=bounds['min_m'],bounds['max_m']
    period=config['period_seconds']
    style=config.get('pattern','mixed')
    key=f'{seed}/{weather}'
    if style=='mixed':
        style=('fixed','steps','drift')[int(3*_fraction(key,'type'))]
    if lo==hi:return lo,'fixed',lo,hi
    if style=='cycle':
        phase=2*math.pi*((elapsed%period)/period)
        return lo+(hi-lo)*(.5+.5*math.sin(phase)),style,lo,hi
    progress=max(0.,elapsed-since)/period
    i=math.floor(progress)
    if style in ('fixed','steps'):
        value=lo+(hi-lo)*_fraction(key,0 if style=='fixed' else i)
        return max(lo,min(hi,round(value))),style,lo,hi
    # Draw a subrange per weather spell. Join successive random targets
    # with zero end slopes to avoid popping at interval boundaries.
    width=hi-lo
    a=lo+.35*width*_fraction(key,'low')
    b=hi-.35*width*_fraction(key,'high')
    t=progress-i
    blend=t*t*(3-2*t)
    value=(1-blend)*_fraction(key,i)+blend*_fraction(key,i+1)
    return a+(b-a)*value,style,a,b


def outdoor_visibility(weather,base,elapsed,config,seed=0,since=0.):
    return variation(weather,base,elapsed,config,seed,since)[0]
