"""Generated departure/block indications and intentional off compatibility."""
import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import create_game
from wayside_generator import generate_objects
from dynamic_signals import set_signal
from test_v024 import route


def generated(direction='forward'):
    data=generate_objects(route(), options={'direction':'both'})['route']
    return create_game(data, mode='classic', direction=direction)


def lights(game):
    return [o for o in game.state()['wayside'] if o['kind']=='signal']


class SignalDisplayLifecycle(unittest.TestCase):
    def test_generated_departure_before_dwell_at_release_and_after_closing_both_directions(self):
        for direction in ('forward','backward'):
            with self.subTest(direction=direction):
                game=generated(direction)
                source=copy.deepcopy(game.route.data)
                stop=game.target()
                game.paused=False;game.s=stop['stop'];game.v=0;game.t=stop['arrival']
                game.command('doors')
                exit=next(o for o in lights(game) if o['type']=='departure' and o.get('station_name')==stop['name'])
                self.assertGreater(exit['s'],game.s)
                def aspect():return next(o['aspect'] for o in lights(game) if o['id']==exit['id'])
                self.assertEqual(aspect(),'red')
                game.t=game.release-.01;self.assertEqual(aspect(),'red')
                game.t=game.release;self.assertEqual(aspect(),'red')
                game.command('doors');self.assertFalse(game.doors)
                self.assertIn(aspect(),('green','yellow','double_yellow','yellow_green'))
                self.assertEqual(game.route.data,source)

    def test_automatic_blocks_never_default_to_off_when_running_stopped_or_emergency(self):
        for direction in ('forward','backward'):
            game=generated(direction)
            seen=False
            for position in (game.s,1000,2000,3000):
                for velocity,emergency in ((0,False),(20,False),(0,True)):
                    game.s=position;game.v=velocity;game.emergency=emergency
                    blocks=[o for o in lights(game) if o['type']=='block']
                    seen|=bool(blocks)
                    for signal in blocks:
                        self.assertEqual(signal['aspect_source'],'automatic')
                        self.assertNotEqual(signal['aspect'],'off')
            self.assertTrue(seen)

    def test_explicit_off_controls_remain_intentional_and_auto_override_expiry_relights(self):
        for mode in ('fixed','manual','automatic'):
            game=generated()
            data=copy.deepcopy(game.route.data)
            obj=next(o for o in data['objects'] if o['kind']=='signal' and o['direction']=='forward' and o['s']>game.s)
            obj.update(control=mode,aspect='off')
            game=create_game(data,mode='classic')
            def aspect():return next(o['aspect'] for o in lights(game) if o['id']==obj['id'])
            if mode=='automatic':
                self.assertNotEqual(aspect(),'off')
                set_signal(game,obj['id'],'off',seconds=5)
                self.assertEqual(aspect(),'off')
                game.t+=5
                self.assertNotEqual(aspect(),'off')
            else:
                self.assertEqual(aspect(),'off')


if __name__=='__main__':unittest.main()
