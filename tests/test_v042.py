"""Live dispatch and completed passes, including save / resume."""
import unittest,json
from pathlib import Path
from engine import create_game
from test_v0401 import sample
from test_v0411 import restore
from test_v0412 import run
from dispatch_orders import issue,info
from simulation_world import Motion
from missions import normalize

ROOT=Path(__file__).resolve().parents[1]/'routes'
def scenario():
    d=json.loads(next(ROOT.rglob('快速追越任務.json')).read_text(encoding='utf8'))
    return create_game(d,mission_id='pass-042')

class Dispatch042(unittest.TestCase):
    def test_automatic_clearance(self):
        g=scenario()
        w=g.world
        a=w.services[0]
        run(w,40)
        self.assertTrue(a.parked(g.route))
        self.assertEqual(a.view()['door_fraction'],1)
        g.v=16
        g.s=a.motion.s-410
        run(w,.5)
        self.assertEqual(a.motion.yield_to,'')
        h=restore(g)
        self.assertEqual(h.world.state(),w.state())
        for game in (g,h):
            world=game.world
            game.s=a.motion.s+2
            run(world,.5)
            self.assertEqual(world.passes,0)
            game.s+=game.train['length']+10
            run(world,2)
            self.assertEqual(world.passes,1)
            self.assertTrue(world.orders)
            self.assertEqual(world.impact()['seconds'],0)
            game.done=True
            result=game.result_summary()
            self.assertTrue(any(c['passed'] and '追越' in c['name'] for c in result['mission']['checks']))
    def test_dispatch_order(self):
        g=scenario()
        w=g.world
        a=w.services[0]
        note=dict(train=a.name,index=0,seconds=120)
        issue(w,note)
        with self.assertRaises(ValueError):issue(w,dict(note,index=2))
        with self.assertRaises(ValueError):issue(w,dict(note,seconds=1801))
        run(w,160)
        self.assertEqual(a.motion.control,'調度延停')
        self.assertEqual(a.view()['order']['seconds'],120)
        self.assertEqual(restore(g).world.state(),w.state())
        issue(w,dict(note,seconds=0))
        run(w,3)
        self.assertIsNone(a.motion.yield_to)
        self.assertEqual(a.motion.status,'running')
        self.assertEqual(a.view()['door_fraction'],0)
    def test_ai_pass(self):
        g=create_game(sample(services=[dict(name='普通',offset=-60,dwell=130),dict(name='急行',offset=45,pattern='express')],opposing=False,auto_adjust=False))
        w=g.world
        a,b=w.services
        x=a.schedule[0][0]
        a.motion=Motion(s=x,status='dwell',release=10,index=1,arrival=0)
        b.motion=Motion(s=x-270,v=12,status='running')
        run(w,1)
        self.assertEqual(a.motion.yield_to,b.name)
        b.motion.s=x+b.length+5
        run(w,1)
        self.assertEqual((w.passes,w.ai_passes),(0,1))
    def test_expire(self):
        g=scenario()
        w=g.world
        a=w.services[0]
        run(w,100)
        g.v=14;g.s=a.motion.s-570
        run(w,1)
        self.assertEqual(a.motion.yield_to,'')
        g.v=0
        run(w,145)
        self.assertNotEqual(a.motion.status,'dwell')
        self.assertEqual(w.passes,0)
    def test_valid_missions(self):
        from engine import TRAINS
        for p in ROOT.glob('*.json'):
            d=json.loads(p.read_text(encoding='utf8'))
            m=next(m for m in d['missions'] if m['id']=='service-042')
            self.assertEqual(normalize(m,TRAINS)['train'],d['recommended_train'])
            with self.assertRaises(ValueError):normalize(dict(m,min_passes=-1),TRAINS)
