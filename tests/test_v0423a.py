"""Exercise both AI directions through the actual fixed-step physics loop."""
import unittest

from app import advance_physics
from engine import create_game
from simulation_world import Motion
from test_v0401 import sample
from test_v0411 import restore


def merge_case(direction='forward', through=False):
    # Use the short four-track test layout with dense two-way dispatch.
    data = sample()
    data['recommended_train'] = 'n700s'
    g = create_game(data, direction=direction)
    other = g.world.other
    other.services[0].motion = Motion(s=other.services[0].schedule[0][0],
                                      status='dwell', index=1, release=0)
    local = other.services[0]
    follower = other.services[2 if through else 1]
    follower.motion = Motion(s=local.motion.s-local.length-60, v=18, status='running')
    g.command('pause')
    g.command('power')
    return g


class OpposingMerge(unittest.TestCase):
    def test_merging_train_waits_and_rejoins(self):
        for direction in ('forward', 'backward'):
            with self.subTest(direction=direction):
                g = merge_case(direction)
                local, follower, _ = g.world.other.services
                self.assertTrue(local.parked(g.world.other.game.route))
                start = g.s
                advance_physics(g,.1,0,0)
                self.assertEqual(local.motion.control, '待匯流')
                self.assertEqual(local.motion.status, 'dwell')
                self.assertEqual(g.world.other.now,.1)
                follower.motion = Motion(s=follower.start)
                for _ in range(20):
                    advance_physics(g,.1,0,0)
                self.assertEqual(local.motion.status, 'running')
                self.assertGreater(g.s,start)
                self.assertGreater(g.t,2)

    def test_opposing_express_and_restore(self):
        g = merge_case(through=True)
        advance_physics(g,.1,0,0)
        local, _, express = g.world.other.services
        self.assertEqual(local.motion.yield_to, express.name)
        h = restore(g)
        h.command('pause')
        for game in (g,h):
            local, _, express = game.world.other.services
            express.motion.s = local.motion.s+express.length+60
            express.motion.index = 1
            advance_physics(game,.1,0,0)
            self.assertEqual(game.world.other.ai_passes,1)
            self.assertIsNone(local.motion.yield_to)
            self.assertEqual(local.motion.status,'running')

    def test_skip_dwell_advances_both_directions(self):
        g = merge_case()
        g.world.start_hold = 12
        g.command('skip_dwell')
        self.assertEqual((g.t,g.world.now,g.world.other.now),(7,7,7))
        self.assertEqual(g.dispatch_wait(),5)
