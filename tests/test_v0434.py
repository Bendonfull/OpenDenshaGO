"""Track-local signal aspects and isolation from the driving authority."""
import copy
import unittest
from engine import create_game
from test_v041 import dispatch,request
from test_v0411 import restore
from test_v0433a import platform_case
from simulation_world import Motion
from traffic_dispatch import active
from route_indications import view


def heads(game,**query):
    return [o for o in game.state()['wayside'] if 'track_id' in o and
            all(o.get(k)==v for k,v in query.items())]


class TrackSignals(unittest.TestCase):
    def test_tracks_in_both_directions(self):
        for direction in ('forward','backward'):
            g=create_game(dispatch(enabled=False),direction=direction)
            raw=copy.deepcopy(g.route.data)
            before=copy.deepcopy(g.world.snapshot())
            for st in [g.route.origin]+g.route.stations[:-1]:
                role='departure' if st==g.route.origin else 'entry'
                g.s=max(0,st['center']-260)
                lamps=heads(g,type=role,station_center=st['center'])
                self.assertEqual(set(st['station_scene']['stopping_tracks'][direction]),
                                 {lamp['track_id'] for lamp in lamps})
                self.assertTrue(all(lamp['direction']==direction for lamp in lamps))
                self.assertEqual([o['track_id'] for o in lamps if o['on_path']],[active(st,direction)])
                self.assertTrue(all(o['aspect']=='red' for o in lamps if not o['on_path']))
            self.assertEqual(g.route.data,raw)
            self.assertEqual(g.world.snapshot(),before)

    def test_ai_first_exit_restore_and_no_extra_authority(self):
        g,w,a=platform_case()
        st=g.route.stations[0]
        g.station_action()
        def exits(game):
            return {o['on_path']:o for o in heads(game,type='departure',station_center=st['center'])}
        self.assertEqual([o['aspect'] for o in exits(g).values()],['red','red'])
        w.step(.1)
        g.t=w.now
        w.observe()
        lamps=exits(g)
        self.assertEqual(lamps[True]['aspect'],'red')
        self.assertNotIn(lamps[False]['aspect'],('red','off'))
        self.assertIn(a.name,lamps[False]['aspect_reason'])
        self.assertEqual(lamps,exits(restore(g)))
        self.assertEqual(w.wait_for_exit(),a.name)
        g.safety.refresh(force=True)
        self.assertFalse(any(t['id'].startswith('@rail:') for t in g.safety.targets))
        self.assertFalse(any(o['id'].startswith('@rail:') for o in g._signal_controller.main))
        self.assertEqual(w.impact()['penalty'],0)

    def test_divert_hold_and_release(self):
        for direction in ('forward','backward'):
            g=create_game(dispatch(enabled=False),direction=direction)
            c=g.world.control
            p=c.pairs[0]
            def split():
                return heads(g,switch_id=p['first'],type='split')[0]
            def merge():
                return {o['track_id']:o for o in heads(g,switch_id=p['last'],type='merge')}
            self.assertEqual(split()['destination'],p['main'])
            if p['shared']:self.assertNotIn(p['via'],merge())
            else:self.assertEqual(merge()[p['via']]['aspect'],'red')
            request(g,'divert')
            self.assertEqual(split()['destination'],p['via'])
            self.assertEqual(merge()[p['main']]['aspect'],'red')
            self.assertTrue(merge()[p['via']]['on_path'])
            self.assertEqual(merge()[p['via']]['aspect'],'green')
            request(g,'straight')
            self.assertEqual(split()['destination'],p['main'])
            request(g,'divert')
            request(g,'hold')
            self.assertEqual(split()['aspect'],'red')
            request(g,'release')
            self.assertEqual(split()['aspect'],'green')
            self.assertEqual(split()['destination'],p['via'])

    def test_overtake_and_changed_platform(self):
        g=create_game(dispatch(enabled=False))
        st=g.route.stations[0]
        request(g,'platform',track='T0')
        g.s=st['center']-300
        self.assertEqual([o['track_id'] for o in heads(g,type='entry',station_center=st['center'],on_path=True)],['T0'])
        g,w,a=platform_case()
        st=g.route.stations[0]
        st['stop_enabled']=False
        g.s=st['center']-260
        a.motion.yield_to=''
        a.motion.control='待避 本車'
        w.observe()
        lamps=heads(g,type='departure',station_center=st['center'])
        self.assertEqual({o['on_path']:o['aspect'] for o in lamps},{True:'green',False:'red'})
        self.assertIn('待避',next(o['aspect_reason'] for o in lamps if not o['on_path']))

    def test_merge_follows_ai_route_lock(self):
        g=create_game(dispatch())
        w=g.world
        p=w.control.pairs[0]
        a=w.control.fleet['普通 101']
        a.motion=Motion(status='running',index=1,s=p['leave']-30,v=11)
        g.s=p['enter']+2
        w.control.update()
        w.observe()
        self.assertEqual(w.control.locks[p['last']],a.name)
        lamps=heads(g,type='merge',switch_id=p['last'])
        self.assertEqual({o['track_id']:o['aspect'] for o in lamps},{p['main']:'red',p['via']:'green'})
        self.assertIn(a.name,next(o['aspect_reason'] for o in lamps if o['track_id']==p['via']))

    def test_automatic_main_shift(self):
        from test_v040 import line
        d=line()
        d['track_layout']=dict(count=2,forward_track='L1',backward_track='L2')
        d['segments']=[dict(length=3000),dict(length=6000,track_layout=dict(
            count=2,forward_track='L2',backward_track='L1'))]
        for direction in ('forward','backward'):
            g=create_game(d,direction=direction)
            g.s=(3000 if direction=='forward' else 6000)-300
            lamp=heads(g,type='points')[0]
            self.assertEqual((lamp['track_id'],lamp['destination']),('L1','L2'))

    def test_nonpaired_switch_and_window(self):
        data=dispatch(enabled=False)
        data['track_crossovers']=data['track_crossovers'][:1]
        g=create_game(data)
        self.assertFalse(g.world.control.pairs)
        self.assertEqual(heads(g,type='points')[0]['track_id'],'L2')
        for s in [100,2400,5400]:
            g.s=s
            rows=view(g,[])
            self.assertTrue(all(g.s-50<=o['s']<=g.s+5000 for o in rows))
            self.assertEqual(len(rows),len({o['id'] for o in rows}))
