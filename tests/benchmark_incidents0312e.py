"""Replay safe reaction + B7/B8/EB on a supplied route without editing it.

python tests/benchmark_incidents0312e.py route.json --train hsr --direction backward
Baseline restrictions are respected; requested and actually used speeds are reported.
"""
import argparse
import copy
import json
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('route',type=Path);parser.add_argument('--train',default='hsr')
    parser.add_argument('--direction',choices=['forward','backward'],default='backward')
    parser.add_argument('--position',type=float,default=20000);parser.add_argument('--speed',type=float,default=300)
    parser.add_argument('--brake',choices=['7','8','EB'],default='7')
    parser.add_argument('--kind',choices=['temporary_limit','construction','track_obstruction'],default='temporary_limit')
    args=parser.parse_args();sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from engine import create_game
    import runtime_planning
    runtime_planning.DEFER_SECONDS=1000000
    data=json.loads(args.route.read_text(encoding='utf-8-sig'))
    total=sum(s['length'] for s in data['segments'])
    data.setdefault('operational_events',{})['random_enabled']=False
    env=data.setdefault('environment',{});env.update(enabled=True,weather='fog',weather_changes=[],weather_random=dict(enabled=False))
    env.setdefault('passengers',{}).update(mode='fixed',enabled=True,initial=dict(mode='fixed',unit='count',value=457))
    data['event_definitions']=[dict(id='verification',kind=args.kind,start_s=total*.5,end_s=total*.5+500,
        speed_kmh=60,reaction_seconds=3,announce_m=1500,trigger=dict(type='time',seconds=86400))]
    g=create_game(data,args.train,direction=args.direction)
    if not g.train['length']<args.position<g.incidents.terminal():raise ValueError('測試位置不在班次行駛範圍')
    g.s=args.position;g.v=args.speed/3.6;g.t=1;g.paused=False;g.notch=5;g.safety.refresh(force=True)
    baseline=g.safety.permitted if g.safety.enabled else g.limit()
    used=args.speed if args.speed<=baseline else max(0,baseline-5)
    g.v=used/3.6
    saved=copy.deepcopy(g.route.data)
    e=g.incidents.records[0];e['random']=True;e['trigger']=dict(type='distance',s=g.s)
    g.incidents.update();g.safety.step()
    if e['status']!='active':raise ValueError('測試位置沒有足夠的事件制動距離')
    target=e['obstruction_s'] if args.kind=='track_obstruction' else e['start_s']
    report=dict(kind=args.kind,direction=args.direction,requested_speed_kmh=args.speed,baseline_permitted_kmh=baseline,
                used_speed_kmh=used,notice_distance_m=round(target-g.s,2),immediate_safety_eb=g.safety.emergency)
    for _ in range(300):g.tick(.01)
    if args.brake=='EB':g.command('emergency')
    else:g.notch=-int(args.brake)
    goal=0 if args.kind=='track_obstruction' else 60
    for _ in range(50000):
        g.tick(.01)
        if g.failure or g.safety.emergency or g.v*3.6<=goal+.002:break
    report.update(final_speed_kmh=round(g.v*3.6,3),remaining_distance_m=round(target-g.s,2),
                  safety_eb=g.safety.emergency,failure=g.failure,canonical_unchanged=g.route.data==saved)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if g.failure or g.safety.emergency or g.s>=target or g.v*3.6>goal+.002:raise SystemExit(1)


if __name__=='__main__':main()
