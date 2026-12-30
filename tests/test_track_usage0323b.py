import copy, unittest
from engine import create_game
from station_scenery import validate_station_scene, resolve_stopping_track
from test_v026 import route


def scene():
    return dict(type='custom',style='canopy',main_track=dict(offset_m=0,level_m=0,usage='platform'),
        platforms=[dict(id='P1',offset_m=5.2,width_m=5)],
        tracks=[dict(id='T1',offset_m=-5,level_m=0,usage='pass')],
        stopping_tracks=dict(forward=['T0','T1'],backward=['T0','T1']),
        active_tracks=dict(forward='T0',backward='T0'),
        mainline_connections=dict(enabled=True,transition_m=300,track_links={t:dict(start='L1',end='L1') for t in ['T0','T1']}))


def game(stopping=True,kind=None,direction='forward'):
    d=route();d['operational_events']=dict(random_enabled=False)
    d['stations'][0].update(station_scene=scene(),stop_enabled=stopping)
    if kind:d['event_definitions']=[dict(id='change',kind=kind,station_id=d['stations'][0]['id'],trigger=dict(type='time',seconds=1))]
    g=create_game(d,direction=direction);g.t=1;g.paused=False;return g


class TrackUsage0323b(unittest.TestCase):
    def test_normal_stop_and_pass_filter_fixed_and_random_preferences(self):
        for direction in ['forward','backward']:
            for stopping,expected in [(True,'T0'),(False,'T1')]:
                for preference in ['T0','T1','random']:
                    cfg=validate_station_scene(scene());cfg['active_tracks'][direction]=preference
                    for _ in range(10):self.assertEqual(resolve_stopping_track(cfg,direction,stop_enabled=stopping),expected)
        for stopping in [False,True]:
            cfg=validate_station_scene(scene());cfg['main_track']['usage']='both'
            self.assertEqual(resolve_stopping_track(cfg,'forward',stop_enabled=stopping),'T0')

    def test_game_creation_honours_stop_flag_in_both_service_directions(self):
        for direction in ['forward','backward']:
            for stopping,want in [(True,'T0'),(False,'T1')]:
                g=game(stopping,direction=direction)
                st=next(s for s in g.route.stations if s['station_scene'])
                self.assertEqual(st['station_scene']['resolved_tracks'][direction],want)
                self.assertEqual(st['station_scene']['active_tracks'][direction],'T0')

    def test_temporary_hold_routes_a_pass_service_to_platform(self):
        g=game(False,'temporary_hold');g.s=1200;g.v=0
        st=g.route.stations[0];self.assertEqual(st['station_scene']['resolved_tracks']['forward'],'T1')
        g.incidents.update();self.assertEqual(g.incidents.records[0]['status'],'active')
        self.assertTrue(st['stop_enabled']);self.assertEqual(st['station_scene']['resolved_tracks']['forward'],'T0')
        self.assertEqual(st['track_revision'],1);self.assertEqual(st['platform_side'],'right')
        update=g.incidents.station_updates[st['center']]
        self.assertEqual(update['station_scene']['resolved_tracks']['forward'],'T0')
        self.assertFalse(g.route.data['stations'][0]['stop_enabled'])

    def test_skip_stop_routes_to_pass_track(self):
        g=game(True,'skip_stop');g.s=1200;g.v=0;g.incidents.update();st=g.route.stations[0]
        self.assertEqual(g.incidents.records[0]['status'],'active');self.assertFalse(st['stop_enabled'])
        self.assertEqual(st['station_scene']['resolved_tracks']['forward'],'T1')
        self.assertTrue(g.route.data['stations'][0]['stop_enabled'])

    def test_missing_or_late_track_change_leaves_stop_mode_and_route_unchanged(self):
        for kind,stopping in [('temporary_hold',False),('skip_stop',True)]:
            for late in [False,True]:
                g=game(stopping,kind);g.s=2400 if late else 1200;g.v=0;st=g.route.stations[0]
                if not late:st['station_scene']['stopping_tracks']['forward']=['T0'] if stopping else ['T1']
                before=copy.deepcopy(st);g.incidents.update()
                self.assertEqual(g.incidents.records[0]['status'],'skipped');self.assertEqual(st,before)

    def test_both_usage_keeps_current_track_when_event_changes_stop_mode(self):
        g=game(False,'temporary_hold');st=g.route.stations[0];st['station_scene']['tracks'][0]['usage']='both'
        g.s=2400;g.v=0;g.incidents.update()
        self.assertEqual(g.incidents.records[0]['status'],'active')
        self.assertEqual(st['station_scene']['resolved_tracks']['forward'],'T1')

    def test_normalization_legacy_invalid_usage_and_no_matching_candidates(self):
        raw=scene();saved=validate_station_scene(raw);self.assertEqual(saved['tracks'][0]['usage'],'pass')
        for value in ['invalid',None,True,0]:
            bad=scene();bad['main_track']['usage']=value
            with self.assertRaises(ValueError):validate_station_scene(bad)
        legacy=scene();legacy['main_track'].pop('usage');legacy['tracks'][0].pop('usage')
        self.assertNotIn('usage',validate_station_scene(legacy)['main_track'])
        self.assertEqual(resolve_stopping_track(validate_station_scene(legacy),'forward',stop_enabled=False),'T0')
        saved['stopping_tracks']['forward']=['T0']
        with self.assertRaisesRegex(ValueError,'過站軌道'):resolve_stopping_track(saved,'forward',stop_enabled=False)

    def test_backward_station_events_use_the_matching_track_usage(self):
        for kind,stopping,want in [('temporary_hold',False,'T0'),('skip_stop',True,'T1')]:
            g=game(stopping,kind,direction='backward')
            g.index=next(i for i,s in enumerate(g.route.stations) if s['station_scene'])
            st=g.route.stations[g.index];g.s=st['center']-800;g.v=0
            g.incidents.update();self.assertEqual(g.incidents.records[0]['status'],'active')
            self.assertEqual(st['station_scene']['resolved_tracks']['backward'],want)
            if kind=='temporary_hold':self.assertEqual(st['platform_side'],'left')

    def test_usage_only_layout_can_generate_a_direction_pool(self):
        cfg=scene();cfg.pop('stopping_tracks');cfg.pop('active_tracks')
        saved=validate_station_scene(cfg)
        self.assertEqual(resolve_stopping_track(saved,'forward',stop_enabled=False),'T1')

    def test_disconnected_pass_track_is_not_selected(self):
        cfg=validate_station_scene(scene());cfg['mainline_connections']['track_links']['T1']['start']='none'
        with self.assertRaisesRegex(ValueError,'過站軌道'):resolve_stopping_track(cfg,'forward',stop_enabled=False)
        self.assertEqual(resolve_stopping_track(cfg,'forward',entry=False,stop_enabled=False),'T1')
