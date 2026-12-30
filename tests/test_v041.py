"""Physical rail occupancy and approach locking, without a graphics device."""
import json
from pathlib import Path
import tempfile
import unittest

from drive_history import DriveHistory
from drive_saves import DriveSaves
from engine import TRAINS,create_game
from headway import envelope,follow_speed
from route_objects import inspect_route
from simulation_world import Motion,GAP,ACTIVE
from test_operating033 import timed_route
from test_v040 import line

SAMPLE=Path(__file__).resolve().parents[1]/'routes/example/營運與天氣/四線道岔與聯鎖.json'


def dispatch(**changes):
    d=json.loads(SAMPLE.read_text())
    d['traffic'].update(changes)
    return d


def request(g,action,index=0,**extra):
    c=g.world.control
    c.change(dict(action=action,id=str(index),serial=c.serial,**extra))


def mixed():
    d=line(20)
    d['track_layout']=dict(count=2,forward_track='L1',backward_track='L2')
    d['segments']=[dict(length=3000,radius=0),dict(length=1000,radius=0,track_layout=dict(count=1)),
                   dict(length=5000,radius=0)]
    return d


class InterlockingTests(unittest.TestCase):
    def test_direction_and_real_switch_pairs(self):
        self.assertTrue(inspect_route(dispatch())['ok'])
        for direction,keys in [('forward',['X01','X03','X05']),('backward',['X06','X08'])]:
            g=create_game(dispatch(),direction=direction)
            c=g.world.control
            self.assertEqual([x['first'] for x in c.pairs],keys)
            self.assertTrue(c.path('普通 101'))
            self.assertFalse(c.path('區間 103'))
            request(g,'divert',1)
            p=c.path('')[0]
            self.assertEqual(c.track('',p['enter']+5),p['via'])
            self.assertEqual(c.track('',p['end']+5),p['main'])
            request(g,'straight',1)
            self.assertFalse(c.path(''))

    def test_automatic_boundary_pair_and_deletion(self):
        d=mixed()
        d['segments'][1]['id']='middle'
        d['segments'][1]['track_layout']=dict(count=3,forward_track='L1',backward_track='L3')
        c=create_game(d).world.control
        self.assertEqual(c.pairs[0]['via'],'L2')
        d['track_boundary_overrides']={'B:middle:middle:start:forward':{'disabled':True}}
        self.assertEqual(create_game(d).world.control.pairs,[])

    def test_locked_route_rejects_rethrow_and_stale_request(self):
        g=create_game(dispatch(enabled=False))
        c=g.world.control
        request(g,'divert')
        with self.assertRaises(ValueError):
            c.change(dict(action='straight',id='0',serial=0))
        g.s=1780
        c.update()
        self.assertEqual(c.locks['X01'],'')
        with self.assertRaises(ValueError):request(g,'straight')
        g.s=1920+g.train['length']+GAP
        c.update()
        self.assertIn('X01',c.locks)
        g.s+=1
        c.update()
        self.assertNotIn('X01',c.locks)
        with self.assertRaises(ValueError):request(g,'straight')

    def test_approach_station_and_track_reassignment(self):
        g=create_game(dispatch(services=[dict(name='Q',offset=50,pattern='all')]))
        c=g.world.control
        request(g,'platform',1,track='T0')
        self.assertEqual(c.panel()['stations'][1]['track'],'T0')
        request(g,'platform',1,track='T1',train='Q')
        self.assertEqual(c.fleet['Q'].tracks[1],'T1')
        self.assertIn(1,c.fleet['Q'].sidetrack)
        with self.assertRaises(ValueError):request(g,'platform',1,track='T3')
        g.s=2505
        c.update()
        with self.assertRaises(ValueError):request(g,'platform',1,track='T1')
        g.s=2800
        self.assertEqual(c.track('',g.s),'T0')

    def test_parallel_trains_release_and_merge_order(self):
        g=create_game(dispatch(services=[dict(name='local',offset=-65,routing='siding')]))
        w=g.world
        c=w.control
        a=w.services[0]
        g.s=1950
        a.motion=Motion(status='running',s=2010,index=1)
        w.observe()
        self.assertIsNotNone(w.front)
        a.motion.s=2190
        w.observe()
        self.assertIsNone(w.front)
        self.assertNotIn('local',w.rows)
        g.s=2325
        a.motion.s=2360
        c.update();w.observe()
        self.assertIn('',c.stops)
        self.assertEqual(c.locks['X02'],'local')
        self.assertLess(w.target()['s'],2350)
        a.motion.s=2470+a.length+GAP+1
        c.update()
        self.assertNotIn('',c.stops)

    def test_against_direction_full_tail_release(self):
        g=create_game(dispatch(services=[dict(name='Q',offset=90)]))
        c=g.world.control
        request(g,'divert',2)
        a=g.world.other.services[0]
        a.motion=Motion(status='running',s=g.route.length-5200)
        g.s=4700
        c.update()
        self.assertIn('',c.stops)
        self.assertEqual(c.locks['借線 2'],a.name)
        a.motion.s=g.route.length-4720+a.length+GAP
        c.update()
        self.assertIn('',c.stops)
        a.motion.s+=2
        c.update()
        self.assertNotIn('',c.stops)

    def test_direction_token(self):
        g=create_game(mixed())
        c=g.world.control
        self.assertEqual(len(c.tokens),1)
        g.s=3200
        a=g.world.other.services[0]
        a.motion=Motion(status='running',s=g.route.length-4015)
        c.update()
        self.assertIn(a.name,c.stops)
        g.s=4000+g.train['length']+GAP+1
        c.update()
        self.assertNotIn(a.name,c.stops)
        self.assertEqual(c.locks['單線 1'],a.name)

    def test_stop_order_with_safety_off(self):
        d=dispatch(enabled=False)
        d['safety']=dict(system='off')
        g=create_game(d)
        request(g,'hold')
        g.s=1600;g.v=12;g.notch=4;g.paused=False
        for _ in range(360):g.tick(.1)
        self.assertEqual(g.v,0.)
        self.assertLess(g.s,1800)
        self.assertEqual(g.world.guard,8)
        request(g,'release')
        for _ in range(15):g.tick(.1)
        self.assertGreater(g.v,0.)

    def test_point_settings_restore_after_restart(self):
        for enabled in (True,False):
            g=create_game(dispatch(enabled=enabled))
            request(g,'divert',1)
            request(g,'platform',1,track='T0')
            request(g,'hold',0)
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'save'
                db=DriveSaves(path)
                db.save(g,force=True,wait=True)
                db.close()
                db=DriveSaves(path)
                try:h=db.load(db.slot(g))
                finally:db.close()
                self.assertEqual(g.world.control.panel(),h.world.control.panel())
                self.assertEqual(g.world.control.state(),h.world.control.state())

    def test_headway_preserves_stopping_distance(self):
        dense=create_game(line(-20,20,40)).world
        regular=create_game(line(-120,120,240)).world
        self.assertLess(dense.block,regular.block)
        for key in ('metro','hsr','e5_10','emu900'):
            t=TRAINS[key]
            speed=t['vmax']/3.6
            f=envelope(t,speed,-.01,dense.density)
            slow=envelope(t,speed,-.01,regular.density)
            self.assertLess(f[3],slow[3])
            self.assertEqual(f[0],slow[0])
            self.assertGreater(f[3],GAP+speed**2/(2*f[0]))
            self.assertAlmostEqual(follow_speed(f[3],f),speed)
            self.assertGreater(f[3],envelope(t,speed,0,dense.density)[3])
        self.assertGreater(envelope(TRAINS['emu900'],20,0)[3],envelope(TRAINS['metro'],20,0)[3])

    def test_peak_service_traffic(self):
        # Isolate following behaviour: put the player clear of the terminal.
        for gap in (90,30,15):
            for model in ('metro','emu900'):
                with self.subTest(gap=gap,model=model):
                    d=dispatch(services=[dict(name='班'+str(i),offset=gap*(i+1),
                        train=model,pattern='all',dwell=10,routing='siding' if i%2==0 else 'main')
                        for i in range(7)])
                    g=create_game(d)
                    w=g.world
                    g.s=g.route.length+g.train['length']+500.
                    groups=(w,w.other)
                    for _ in range(6600):
                        w.step(.2)
                        for group in groups:
                            live=sorted((a for a in group.services if a.motion.status in ACTIVE),
                                        key=lambda a:a.motion.s)
                            for a,b in zip(live,live[1:]):
                                if w.control.separate(a.name,b.name):continue
                                if b.parked(group.game.route) and a.tracks[b.motion.index-1]!=b.tracks[b.motion.index-1]:continue
                                if a.parked(group.game.route) and b.tracks[a.motion.index-1]!=b.tracks[a.motion.index-1]:continue
                                self.assertGreaterEqual(b.motion.s-b.length-a.motion.s,GAP-.01)
                    for group in groups:
                        self.assertEqual(sum(a.motion.status=='finished' for a in group.services),7)

    def test_side_terminal_releases_next_service(self):
        g=create_game(dispatch(services=[dict(name='local',offset=-65,pattern='all')]))
        a=g.world.services[0]
        self.assertIn(len(a.schedule)-1,a.sidetrack)
        a.motion=Motion(status='terminal',s=a.schedule[-1][0],index=len(a.schedule),release=1.)
        self.assertTrue(a.parked(g.route))
        g.world.now=1.
        g.world.step(.1)
        self.assertEqual(a.motion.status,'finished')

    def test_denied_approach_and_reverse_protection(self):
        g=create_game(mixed())
        c=g.world.control
        a=g.world.other.services[0]
        a.motion=Motion(status='running',s=g.route.length-3750)
        g.s=2850
        g.v=23
        c.update()
        self.assertIn('',c.stops)
        g.v=3
        c.update()
        self.assertIn('',c.stops)
        a.motion.s=g.route.length-3000+a.length+GAP+2
        c.update()
        self.assertNotIn('',c.stops)
        g.s=4000+g.train['length']+GAP+1
        g.reverse=True
        c.update()
        g.world.protect()
        self.assertEqual(g.world.guard,8)
        self.assertGreater(g.world.constrain(g.s-10,1)[0],g.s-1)

    def test_mission_and_history(self):
        d=dispatch()
        g=create_game(d,mission_id='meet',record_detail=True)
        g.world.impacts={'Q':[5.,11.]}
        g.done=True
        summary=g.result_summary()
        self.assertTrue(any('影響 AI' in x['name'] and not x['passed'] for x in summary['mission']['checks']))
        with tempfile.TemporaryDirectory() as tmp:
            h=DriveHistory(Path(tmp)/'db')
            h.save(g)
            key=g.journal.session_id
            self.assertNotIn('samples',h.get(key)['detail'])
            self.assertIn('samples',h.get(key,True)['detail'])
            self.assertIn('AI 延誤秒數',h.summary_csv({}).decode('utf-8-sig'))
            with h.connection() as db:db.execute('DELETE FROM drive_stations')
            self.assertNotIn('samples',h.get(key)['detail'])

    def test_short_limit_anomaly(self):
        d=timed_route()
        d['segments']=[dict(length=3000,radius=0),dict(length=20,radius=0,limit=25),dict(length=5980,radius=0)]
        dips=[i for i in inspect_route(d)['issues'] if i.get('code')=='short_speed_dip']
        self.assertEqual({i['direction'] for i in dips},{'forward','backward'})
        self.assertTrue(all(i['s']==3000 for i in dips))

if __name__=='__main__':unittest.main()
