import unittest
import app
import test_safety_http030 as base
from test_v0303 import route


class HTTP0303(unittest.TestCase):
    setUp=base.SafetyHTTP030.setUp
    tearDown=base.SafetyHTTP030.tearDown
    post=base.SafetyHTTP030.post

    def test_preview_explains_train_leg_stages_without_changing_service(self):
        current=app.GAME
        result=self.post('generate-objects',dict(route=route(),train='hsr'))
        plans=result['stats']['station_approaches']
        self.assertTrue(plans)
        self.assertGreater(result['stats']['progressive_signals'],0)
        self.assertTrue(all(p['peak_kmh']<300 for p in plans))
        self.assertIs(app.GAME,current)

    def test_load_and_schedule_accept_both_direction_generated_stages(self):
        d=self.post('generate-objects',dict(route=route(),train='metro'))['route']
        for direction in ('forward','backward'):
            loaded=self.post('load',dict(route=d,train='metro',direction=direction))
            self.assertEqual(loaded['route']['version'],'0.4.2.1')
            self.assertEqual(loaded['route']['objects'],d['objects'])
            self.assertTrue(self.post('schedule',dict(route=d,train='metro',direction=direction,recompute=True))['legs'])


if __name__=='__main__':unittest.main()
