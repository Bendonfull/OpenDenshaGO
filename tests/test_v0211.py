import math, unittest
from engine import Route, ReverseRoute, Game, TRAINS
from test_v016 import fixture


def route(parts):
    data = fixture()
    data['global_limit'] = 400
    data['segments'] = []
    for length, radius, limit in parts:
        count = max(1, math.ceil(length/(math.pi*abs(radius)))) if radius else 1
        data['segments'].extend(dict(length=length/count, radius=radius, mode='ground', limit=limit)
                                for _ in range(count))
    return Route(data, editing=True)


class CurveBands(unittest.TestCase):
    def test_haishan_gentle_and_sharp_separate(self):
        r = route([(1000, 2144.3, None), (200, 230.7, None),
                   (200, 245.7, None), (2600, 311.3, None)])
        t = TRAINS['metro']
        values = r.effective_limits(t)
        self.assertEqual(values[0], r.raw_speed_limit(500, t))
        self.assertGreater(values[0], values[1])
        self.assertEqual(values[1:], [r.raw_speed_limit(1100, t)] * (len(values)-1))
        g = Game(r); g.s = 600
        first = g.state()['restrictions'][0]
        self.assertEqual((first['distance'], first['limit'], first['release']),
                         (400, values[1], False))
        g.s = 999.99; self.assertEqual(g.limit(), values[0])
        g.s = 1000; self.assertEqual(g.limit(), values[1])

    def test_all_band_boundaries_and_both_turn_directions(self):
        for sign in (-1, 1):
            for boundary in (400, 1000, 2500):
                with self.subTest(sign=sign, boundary=boundary):
                    t = dict(length=100, vmax=80, lateral=(72 / 3.6)**2 / boundary)
                    split = route([(1000, sign*boundary, None), (3000, sign*boundary*.7, None)])
                    grouped = route([(1000, sign*boundary*1.2, None), (3000, sign*boundary, None)])
                    self.assertGreater(split.effective_limits(t)[0], split.effective_limits(t)[1])
                    self.assertGreater(grouped.raw_speed_limit(500, t), grouped.raw_speed_limit(1100, t))
                    self.assertEqual(grouped.effective_limits(t), [grouped.raw_speed_limit(1100, t)] * len(grouped.segments))

    def test_short_connector_cannot_bridge_different_bands(self):
        t = TRAINS['metro']
        r = route([(1000, 2144.3, None), (20, 0, None), (2980, 230.7, None)])
        self.assertGreater(r.speed_limit(500, t), r.speed_limit(1020, t))
        r = route([(1000, 311.3, None), (20, 0, None), (2980, 230.7, None)])
        self.assertEqual(r.effective_limits(t), [r.raw_speed_limit(1100, t)] * len(r.segments))

    def test_reverse_uses_same_physical_band_boundaries(self):
        r = route([(1000, 2144.3, None), (3000, 230.7, None)])
        t = TRAINS['metro']; rev = ReverseRoute(r)
        self.assertEqual(rev.effective_limits(t), list(reversed(r.effective_limits(t))))
        g = Game(rev); g.s = 3000+t['length']-.001
        self.assertEqual(g.limit(), rev.speed_limit(1000, t))
        g.s += .002
        self.assertEqual(g.limit(), rev.speed_limit(3500, t))

    def test_short_relief_hidden_and_long_relief_allowed(self):
        t = TRAINS['metro']
        for length, held in ((2*t['length']-.01, True), (2*t['length'], False), (800, False)):
            with self.subTest(length=length):
                r = route([(1000, 230.7, None), (length, 2144.3, None),
                           (3000-length, 150, None)])
                g = Game(r); g.s = 900
                rises = [x for x in g.state()['restrictions'] if x['release']]
                self.assertEqual(len(rises), 0 if held else 1)
                self.assertEqual(r.speed_limit(1001, t),
                                 r.raw_speed_limit(500 if held else 1001, t))

    def test_manual_lower_limit_never_raised(self):
        r = route([(1000, 2144.3, 25), (1000, 1800, None), (2000, 230.7, 20)])
        t = TRAINS['metro']
        self.assertEqual(r.effective_limits(t), [25, r.raw_speed_limit(1500, t)] + [20]*(len(r.segments)-2))
        for seg, limit in zip(r.segments, r.effective_limits(t)):
            self.assertLessEqual(limit, r.raw_speed_limit((seg['s']+seg['end'])/2, t))

    def test_long_straight_separates_same_band(self):
        t = TRAINS['metro']
        r = route([(1000, 311.3, None), (1000, 0, None), (2000, 230.7, None)])
        self.assertGreater(r.speed_limit(500, t), r.speed_limit(2500, t))
        self.assertEqual(r.speed_limit(1500, t), 80)


if __name__ == '__main__':
    unittest.main()
