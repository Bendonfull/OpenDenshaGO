"""A turnback occupies both approaches until the trailing cab clears."""
import json
import unittest
from pathlib import Path
from engine import create_game
from test_v041 import dispatch
from test_v0411 import restore
from test_v0412 import run,short
from traffic_calendar import published
from shunting import plan

ROOT=Path(__file__).resolve().parents[1]/'routes'


def demo():
    return create_game(json.loads((ROOT/'example/營運與天氣/跨股道調車示範.json').read_text(encoding='utf-8')))


class ShuntingTests(unittest.TestCase):
    def test_crossing_and_resume(self):
        g=demo()
        w=g.world
        a=w.services[0]
        b=a.return_trip
        run(w,5)
        self.assertEqual(a.motion.status,'terminal')
        self.assertEqual(b.motion.status,'waiting')
        original=a.view()['s']
        run(w,.5)
        self.assertEqual(a.motion.status,'finished')
        self.assertAlmostEqual(original-b.length,b.view()['s'],delta=.25)
        p=b.view()['shunt']
        self.assertEqual((p['switch'],p['start'],p['end']),('X09',660,550))
        self.assertEqual(w.control.locks['X09'],b.name)
        self.assertLess(w.control.stops[''],550)
        run(w,43)
        self.assertLess(b.view()['s'],660)
        self.assertGreater(b.view()['s']+b.length,660)
        h=restore(g)
        self.assertEqual(h.world.state(),w.state())
        prev=0
        for _ in range(90):
            p=b.view()['shunt']
            if p is None:break
            self.assertGreater(p['progress'],prev)
            self.assertLessEqual(b.view()['speed'],25.01)
            self.assertIn('X09',w.control.locks)
            prev=p['progress']
            run(w,.5)
            run(h.world,.5)
        self.assertEqual(h.world.state(),w.state())
        self.assertIsNone(b.view()['shunt'])
        self.assertNotIn('X09',w.control.locks)
        self.assertLessEqual(b.view()['s']+b.length,550)
        run(w,90)
        self.assertEqual(b.motion.status,'finished')

    def test_blocked_transfer(self):
        g=demo()
        w=g.world
        a=w.services[0]
        b=a.return_trip
        g.s=575
        run(w,20)
        self.assertEqual(a.motion.status,'terminal')
        self.assertEqual(b.motion.status,'waiting')
        g.s=300
        run(w,2)
        self.assertTrue(b.view()['shunt'])
        self.assertEqual(a.motion.status,'finished')

    def test_virtual_both_directions(self):
        for direction in ('forward','backward'):
            for incoming in (True,False):
                row=short(finish='turnback',hold_seconds=20)
                data=dict(services=[row]) if incoming else dict(services=[],opposing_mode='manual',opposite_services=[row])
                g=create_game(dispatch(**data),direction=direction)
                w=g.world
                a=(w if incoming else w.other).services[0]
                b=a.return_trip
                for _ in range(400):
                    run(w,1)
                    if b.view()['shunt']:break
                p=b.view()['shunt']
                self.assertIsNotNone(p)
                self.assertEqual(p['start']>p['end'],incoming)
                self.assertNotEqual(p['source'],p['target'])
                self.assertIsNone(p['switch'])
                self.assertEqual(p['path'],{k:v for k,v in a.path.items() if k in p['path']})
                run(w,450)
                self.assertEqual(b.motion.status,'finished')

    def test_published_origin(self):
        d=dispatch(mode='weekday',opposing=False,auto_adjust=False,
                   weekday=dict(forward=[['08:06','短線',[[1,488,489],[2,491,None]]]],
                    ids=['station0','station1','station2'],defaults={'forward':{'08:06':dict(section=['station0','station2'])}}))
        w=create_game(d).world
        a=w.services[0]
        self.assertEqual((a.offset,a.first,a.end),(360,1,3))
        self.assertEqual(a.schedule[0][2:4],(480,60))
        self.assertEqual(a.schedule[1][2],660)
        t=d['traffic']['weekday']
        t['forward']=['08:06']
        self.assertEqual(published(w.game.route,t)[0]['offset'],360)

    def test_complete_catalog(self):
        totals=[0,0,0]
        for path in sorted(ROOT.glob('*.json')):
            d=json.loads(path.read_text(encoding='utf-8'))
            ids=[s['id'] for s in [d['start_station']]+d['stations']]
            cfg=d['traffic']
            for table in [cfg['weekday'],*cfg.get('alternate_days',[])]:
                for n,k in enumerate(('forward','backward')):
                    rows=table[k]
                    times=[x if isinstance(x,str) else x[0] for x in rows]
                    self.assertEqual(times,sorted(times))
                    keys=[table.get('keys',{}).get(k,{}).get(str(i),stamp) for i,stamp in enumerate(times)]
                    self.assertEqual(len(keys),len(set(keys)))
                    if table is cfg['weekday']:totals[n]+=len(rows)
                    for when,spec in table.get('defaults',{}).get(k,{}).items():
                        self.assertIn(when,keys)
                        if 'section' in spec:
                            lo,hi=map(ids.index,spec['section'])
                            self.assertLess(lo,hi)
                            if table is cfg['weekday']:totals[2]+=1
                        for uid in spec.get('stops',[]):self.assertIn(uid,ids)
                    if '板南線' in path.name and k=='backward' and table is cfg['weekday']:
                        self.assertEqual(table['defaults'][k]['08:02']['section'],[ids[4],ids[-1]])
                        self.assertNotIn('section',table['defaults'][k].get('08:06',{}))
                    if '淡水' in path.name and k=='backward' and table is cfg['weekday']:
                        self.assertEqual(table['defaults'][k]['07:13']['section'],[ids[6],ids[-1]])
        self.assertEqual(totals,[5306,5273,6811])
