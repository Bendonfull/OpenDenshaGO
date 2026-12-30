"""Compare runtime transitions on a supplied route, without editing its JSON.

python tests/benchmark_runtime0312c.py "route.json" --train hsr
Use --source with an older extracted game directory for a before/after run.
Timings cover publication plus the first driving-state update, not browser FPS.
"""
import argparse
import json
from pathlib import Path
import sys
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('route',type=Path)
    parser.add_argument('--train',default='hsr')
    parser.add_argument('--source',type=Path,default=Path(__file__).resolve().parents[1])
    args=parser.parse_args()
    sys.path.insert(0,str(args.source.resolve()))
    from engine import create_game
    from route_objects import migrate
    r=migrate(json.loads(args.route.read_text(encoding='utf-8-sig')))
    r.setdefault('operational_events',{})['random_enabled']=False
    speed_start,speed_end=(40000,41000) if sum(s['length'] for s in r['segments'])>41000 else (r['stations'][0]['center']*.5,r['stations'][0]['center']*.6)
    r['event_definitions']=[
        dict(id='bench-dwell',kind='extended_dwell',station_id=r['stations'][0]['id'],extra_dwell_seconds=30,trigger=dict(type='time',seconds=70000)),
        dict(id='bench-speed',kind='temporary_limit',start_s=speed_start,end_s=speed_end,speed_kmh=60,trigger=dict(type='time',seconds=70000)),
        dict(id='bench-obstacle',kind='track_obstruction',trigger=dict(type='time',seconds=70000))]
    signal=next((o for o in r['objects'] if o['kind']=='signal' and o['direction'] in ('both','forward') and o['s']>10000),None)
    if signal:r['event_definitions'].append(dict(id='bench-signal',kind='signal_fault',signal_id=signal['id'],trigger=dict(type='time',seconds=70000)))
    started=time.perf_counter();g=create_game(r,args.train);g.state()
    result=dict(route_length_m=round(g.route.length,2),initial_seconds=round(time.perf_counter()-started,3),weather_ms=[],event_ms={})
    for weather in ('heavy_rain','fog','clear'):
        started=time.perf_counter();g.environment.set_weather(weather);g.state()
        result['weather_ms'].append(dict(weather=weather,milliseconds=round((time.perf_counter()-started)*1000,2)))
    for key in ('dwell','signal','speed','obstacle'):
        event=next((e for e in g.incidents.records if e['id']=='bench-'+key),None)
        if event is None:continue
        if key=='obstacle':g.v=80/3.6
        started=time.perf_counter();g.incidents._activate(event);g.state()
        result['event_ms'][key]=dict(milliseconds=round((time.perf_counter()-started)*1000,2),status=event['status'])
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
