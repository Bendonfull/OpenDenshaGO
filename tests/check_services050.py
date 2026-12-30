"""Slow integration check. Run from the game folder with python tests/check_services050.py."""
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import create_game
from traffic_calendar import clock, trip_key
from special_services import allow_through_platform
from station_scenery import validate_station_scene,resolve_stopping_track


def check(d,side):
    points=[d['start_station'],*d['stations']]
    if side=='backward':points.reverse()
    for i,st in enumerate(points):
        scene=validate_station_scene(st.get('station_scene'))
        for entry,exit in [(False,True),(True,False),(True,True)]:
            if (entry and i==0) or (exit and i==len(points)-1):continue
            resolve_stopping_track(scene,side,entry=entry,exit=exit)
        if 0<i<len(points)-1:
            allow_through_platform(scene,side)
            resolve_stopping_track(scene,side,stop_enabled=False)
    t=d['traffic']['weekday']
    rows=t[side]
    i=len(rows)//3
    stamp=rows[i][0] if isinstance(rows[i],list) else rows[i]
    for mode,departure in [('transfer',0),('test',3600),('night',81000),('extra',(clock(stamp)+90)%86400)]:
        req=dict(special=mode,direction=side,departure=departure)
        if mode=='extra':req['template']=trip_key(t,side,i,rows[i])
        g=create_game(d,d['recommended_train'],player_trip=req)
        assert g.state()['mission']['special']==mode
        assert g.route.stations[-1]['stop_enabled']
        if mode in ('transfer','test'):
            assert not any(s['stop_enabled'] for s in g.route.stations[:-1])
            assert not g.world.services and not g.environment.passengers
        g.command('pause')
        g.command('power')
        for _ in range(12):g.tick(.01)
        assert g.t>0 and not g.failure
        print('OK',d['name'],side,mode,flush=True)
        del g


if __name__=='__main__':
    files=sorted((ROOT/'routes').glob('*.json'))
    for path in files:
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        for direction in ('forward','backward'):check(data,direction)
    print(len(files)*8,'services checked')
