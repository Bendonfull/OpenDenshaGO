"""Fault recovery at a stopped train, including real protection/resumption."""
import copy
import unittest

from engine import create_game
from safety import SafetyController
from test_safety030 import route, run


def fault_route(system='ATP', section=False, duration=3600, control='manual'):
    d=route(system, aspect='green', control=control)
    e=dict(id='fault', kind='signal_fault', signal_id='signal1', name='號誌故障',
           trigger=dict(type='time', seconds=0), announce_m=10000,
           duration_seconds=duration)
    if section:
        d['objects'].append(dict(d['objects'][0], id='signal2', s=2400))
        d['objects'][-1].pop('anchor', None)
        e.update(kind='signal_section_fault', start_s=1900, end_s=2500)
    d['event_definitions']=[e]
    return d


def stopped(d=None, distance=5, **kwargs):
    g=create_game(d or fault_route(), **kwargs)
    first=min(o['s'] for o in g.incidents.signals.values())
    g.s=first-distance;g.v=0.;g.notch=0;g.paused=False
    g.safety=SafetyController(g);g.tick(.01)
    return g


def aspect(g, key='signal1'):
    return next(o['aspect'] for o in g._signal_controller.evaluate(g, all_objects=True) if o['id']==key)


class FaultRecovery0311(unittest.TestCase):
    def test_short_stop_repairs_long_authored_fault_in_every_system_and_mode(self):
        for system in ('off', 'ATS-S', 'ATS-P', 'ATC', 'ATP'):
            for mode in ('simple', 'classic'):
                with self.subTest(system=system, mode=mode):
                    g=stopped(fault_route(system), mode=mode)
                    self.assertEqual(aspect(g), 'off')
                    run(g, 1)
                    self.assertEqual(g.incidents.records[0]['status'], 'active')
                    run(g, 1.1)
                    self.assertEqual(g.incidents.records[0]['status'], 'completed')
                    self.assertEqual(aspect(g), 'green')
                    self.assertFalse(g.safety.emergency)
                    g.command('power');run(g, 1)
                    self.assertGreater(g.v, 0)

    def test_stop_must_be_near_signal_and_moving_train_cannot_repair(self):
        for distance in (1, 5, 10):
            with self.subTest(distance=distance):
                g=stopped(distance=distance);run(g, 2.1)
                self.assertEqual(g.incidents.records[0]['status'], 'completed')
        g=stopped(distance=10.1);run(g, 3)
        self.assertEqual(aspect(g), 'off')
        g.s=1995;g.v=.1;g.notch=0
        for _ in range(300):
            g.v=.1;g.tick(.01)
        self.assertEqual(aspect(g), 'off')

    def test_configured_stop_margin_is_included(self):
        d=fault_route();d['safety']['stop_margin_m']=50
        g=stopped(d, distance=51);run(g, 2.1)
        self.assertEqual(aspect(g), 'green')

    def test_leaving_or_moving_resets_continuous_stop_confirmation(self):
        for move in ('position', 'speed'):
            with self.subTest(move=move):
                g=stopped();run(g, 1.2)
                if move=='position':g.s=1900
                else:g.v=.1
                g.tick(.01);g.s=1995;g.v=0
                run(g, 1.2);self.assertEqual(aspect(g), 'off')
                run(g, 1);self.assertEqual(aspect(g), 'green')

    def test_pause_and_reads_do_not_advance_repair(self):
        g=stopped();run(g, .5);g.paused=True
        before=copy.deepcopy(g.incidents.records)
        for _ in range(10):g.tick(1);g.state()
        self.assertEqual(g.incidents.records, before)
        self.assertEqual(aspect(g), 'off')
        g.paused=False;run(g, 1.6)
        self.assertEqual(aspect(g), 'green')

    def test_repair_countdown_is_visible_and_read_only(self):
        g=stopped();run(g, .5)
        before=copy.deepcopy(g.incidents.records)
        row=g.state()['operational_events']['active'][0]
        self.assertEqual(row['repair_signal_id'], 'signal1')
        self.assertGreater(row['remaining_seconds'], 1)
        self.assertLess(row['remaining_seconds'], 2)
        self.assertIn('停妥', row['message'])
        self.assertEqual(g.incidents.records, before)

    def test_section_repairs_only_current_head_in_both_directions(self):
        for direction in ('forward', 'backward'):
            with self.subTest(direction=direction):
                g=stopped(fault_route(section=True), direction=direction)
                ids=sorted(g.incidents.signals, key=lambda k:g.incidents.signals[k]['s'])
                run(g, 2.1)
                # The restored head still warns about the next extinguished head.
                self.assertEqual(aspect(g, ids[0]), 'yellow')
                self.assertEqual(aspect(g, ids[1]), 'off')
                self.assertEqual(g.incidents.records[0]['status'], 'active')
                g.s=g.incidents.signals[ids[1]]['s']-5;g.v=0
                run(g, 2.1)
                self.assertEqual(g.incidents.records[0]['status'], 'completed')
                self.assertEqual(aspect(g, ids[1]), 'green')

    def test_fault_recovery_restores_control_and_keeps_route_data(self):
        for control in ('fixed', 'manual', 'automatic'):
            with self.subTest(control=control):
                d=fault_route(control=control);g=stopped(d)
                saved=copy.deepcopy(g.route.data)
                g.signal_overrides={'signal1':'white'} if control=='manual' else {}
                run(g, 2.1)
                self.assertNotEqual(aspect(g), 'off')
                if control=='manual':self.assertEqual(aspect(g), 'white')
                self.assertEqual(g.route.data, saved)
                self.assertEqual(d['objects'][0]['aspect'], 'green')

    def test_independent_fault_and_authored_stop_remain_effective(self):
        d=fault_route();d['objects'][0]['aspect']='red'
        g=stopped(d);run(g, 2.1)
        self.assertEqual(g.incidents.records[0]['status'], 'completed')
        self.assertEqual(aspect(g), 'red')
        self.assertTrue(any(t['id']=='signal1' and t['speed']==0 for t in g.safety.targets))
        d=fault_route(section=True)
        d['event_definitions'].append(dict(d['event_definitions'][0], id='other', kind='signal_fault', signal_id='signal2'))
        g=stopped(d);run(g, 2.1)
        self.assertEqual(aspect(g, 'signal2'), 'off')
        self.assertEqual(g.incidents.records[1]['status'], 'active')

    def test_eb_can_reset_after_repair_but_passed_stop_lock_cannot(self):
        g=stopped();g.safety._emergency('測試保安 EB')
        g.command('safety_confirm');self.assertTrue(g.safety.emergency)
        run(g, 2.1);self.assertEqual(aspect(g), 'green')
        self.assertTrue(g.safety.emergency)
        g.command('safety_confirm');self.assertFalse(g.safety.emergency)
        g.command('power');run(g, 1);self.assertGreater(g.v, 0)
        g=stopped();g.safety.last_reason='passed_stop';g.safety._emergency('冒進')
        run(g, 2.1);g.command('safety_confirm')
        self.assertTrue(g.safety.emergency)
        self.assertIn('重新開始', g.message)

    def test_protected_temporary_red_keeps_authored_wait(self):
        d=fault_route(duration=5);d['event_definitions'][0].update(kind='signal_change', aspect='red')
        g=stopped(d);run(g, 2.1);self.assertEqual(aspect(g), 'red')
        run(g, 3.1);self.assertEqual(aspect(g), 'green')

    def test_real_braking_and_resumption_with_weather_and_both_directions(self):
        for system in ('ATS-P', 'ATC', 'ATP'):
            for direction in ('forward', 'backward'):
                with self.subTest(system=system, direction=direction):
                    d=fault_route(system, control='automatic')
                    d['environment']=dict(enabled=True, weather='heavy_rain', adhesion='low',
                                          passengers=dict(mode='fixed', initial_load_percent=200))
                    g=stopped(d, distance=500, direction=direction)
                    point=g.incidents.signals['signal1']['s']
                    g.v=35/3.6;g.notch=5;g.safety=SafetyController(g)
                    stop_position=None
                    for _ in range(20000):
                        g.tick(.01)
                        if g.v<=.001 and stop_position is None:stop_position=g.s
                        if g.incidents.records[0]['status']=='completed':break
                    self.assertIsNotNone(stop_position)
                    self.assertLess(stop_position, point)
                    self.assertEqual(g.incidents.records[0]['status'], 'completed')
                    self.assertFalse(g.failure)
                    if g.safety.emergency:
                        g.command('coast');g.command('safety_confirm');g.command('power')
                    run(g, 20)
                    self.assertGreater(g.s, point)
                    self.assertNotEqual(g.safety.last_reason, 'passed_stop')


if __name__=='__main__':unittest.main()
