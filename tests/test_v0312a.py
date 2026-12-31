import copy
import unittest
from engine import create_game
from route_objects import migrate,inspect_route
from visibility import settings,outdoor_visibility,PRESETS
from test_v031 import route
from test_v0312 import sheltered


def visibility(enabled=True,mode='custom',period=10):
    return dict(enabled=enabled,mode=mode,pattern="cycle",period_seconds=period,
                ranges={k:dict(min_m=100,max_m=500) for k in PRESETS})


class Visibility0312a(unittest.TestCase):
    def test_disabled_preserves_fixed_weather_visibility(self):
        for weather,expected in [('clear',5000),('cloudy',3500),('light_rain',1600),('heavy_rain',650),('fog',180)]:
            g=create_game(route(weather));g.t=123.5
            self.assertEqual(g.environment.state()['visibility_m'],expected)
            self.assertFalse(g.environment.state()['visibility_variation_active'])

    def test_custom_smooth_cycle_hits_limits_and_stays_in_range(self):
        c=settings(visibility())
        for elapsed,expected in [(0,300),(2.5,500),(5,300),(7.5,100),(10,300)]:
            self.assertAlmostEqual(outdoor_visibility('fog',180,elapsed,c),expected)
        values=[outdoor_visibility('fog',180,i/10,c) for i in range(201)]
        self.assertGreaterEqual(min(values),100);self.assertLessEqual(max(values),500)
        self.assertLess(max(abs(b-a) for a,b in zip(values,values[1:])),13)

    def test_auto_uses_weather_specific_presets_and_clear_is_unchanged(self):
        c=settings(visibility(mode='auto'))
        for weather,bounds in PRESETS.items():
            self.assertAlmostEqual(outdoor_visibility(weather,1,2.5,c),bounds['max_m'])
            self.assertAlmostEqual(outdoor_visibility(weather,1,7.5,c),bounds['min_m'])
        self.assertEqual(outdoor_visibility('clear',5000,1,c),5000)
        self.assertEqual(outdoor_visibility('cloudy',3500,1,c),3500)

    def test_pause_and_reads_freeze_variation_and_do_not_draw_randomness(self):
        d=route('fog');d['environment']['visibility']=visibility();g=create_game(d)
        rng=(g.environment.weather_rng.getstate(),g.environment.passenger_rng.getstate(),g.incidents.rng.getstate())
        before=g.environment.state()['visibility_m']
        for _ in range(4):g.state();g.tick(2)
        self.assertEqual(g.environment.state()['visibility_m'],before)
        self.assertEqual(rng,(g.environment.weather_rng.getstate(),g.environment.passenger_rng.getstate(),g.incidents.rng.getstate()))
        g.paused=False
        for _ in range(250):g.tick(.01)
        self.assertEqual(g.environment.state()['visibility_m'],500)

    def test_live_configuration_is_visual_only_and_does_not_change_saved_route(self):
        g=create_game(route('heavy_rain',system='ATP'));saved=copy.deepcopy(g.route.data)
        train=copy.deepcopy(g.train);patterns=g.safety.patterns;times=copy.deepcopy(g.route.stations)
        g.safety._emergency('測試');revision=g.environment.revision
        g.environment.set_visibility(visibility());g.t=2.5
        self.assertEqual(g.environment.state()['visibility_m'],500)
        self.assertEqual(g.train,train);self.assertIs(g.safety.patterns,patterns)
        self.assertEqual(g.route.stations,times);self.assertEqual(g.route.data,saved)
        self.assertTrue(g.safety.emergency);self.assertGreater(g.environment.revision,revision)
        g.environment.set_visibility(visibility(enabled=False))
        self.assertEqual(g.environment.state()['visibility_m'],650)

    def test_invalid_config_rejected_before_route_or_session_is_changed(self):
        bad=[None,dict(enabled=1),dict(mode='oops'),dict(period_seconds=0),
             dict(ranges={'fog':dict(min_m=500,max_m=100)}),dict(ranges={'fog':dict(min_m=float('nan'),max_m=100)}),
             dict(ranges={'clear':dict(min_m=1,max_m=2)})]
        g=create_game(route('fog'));before=copy.deepcopy(g.environment.visibility_config)
        for config in bad:
            with self.subTest(config=config):
                with self.assertRaises(ValueError):g.environment.set_visibility(config)
                self.assertEqual(g.environment.visibility_config,before)
                d=route();d['environment']['visibility']=config
                self.assertFalse(inspect_route(d)['ok'])

    def test_weather_change_keeps_time_phase_and_tunnel_shelter(self):
        d=sheltered('heavy_rain');d['environment']['visibility']=visibility()
        g=create_game(d);g.t=2.5;g.environment.set_weather('fog')
        self.assertEqual(g.environment.state()['outdoor_visibility_m'],500)
        g.s=4000;g.environment.apply_position()
        self.assertEqual(g.environment.state()['visibility_m'],5000)
        self.assertEqual(g.environment.state()['rain'],0)
        g.s=2005;g.environment.apply_position()
        e=g.environment.state();self.assertGreater(e['visibility_m'],500);self.assertLess(e['visibility_m'],5000)

    def test_live_weather_keeps_signal_sign_ids_controls_and_overrides(self):
        d=route();d['objects']=[dict(id='sig',kind='signal',type='block',name='號誌',s=1100,direction='both',control='manual',aspect='green'),
                              dict(id='board',kind='sign',type='speed_limit',name='速限標',s=1150,value=45,direction='both')]
        d=migrate(d);g=create_game(d);saved=copy.deepcopy(g.route.data);g.signal_overrides={'sig':'yellow'}
        expected=[o['id'] for o in g.state()['wayside']]
        for weather in ('fog','heavy_rain','light_rain','clear'):
            g.environment.set_weather(weather);state=g.state()
            self.assertEqual([o['id'] for o in state['wayside']],expected)
            self.assertEqual(next(o['aspect'] for o in state['wayside'] if o['id']=='sig'),'yellow')
            self.assertEqual(g.route.data,saved)


if __name__=='__main__':unittest.main()
