"""Service classes, direction-specific boundaries and single-consist AI."""
from pathlib import Path
import json
import unittest
from engine import create_game
from traffic_calendar import trip_key, trip_label

ROOT = Path(__file__).resolve().parents[1]/'routes'

def route(pattern):
    return json.loads(next(ROOT.glob('*'+pattern+'*.json')).read_text(encoding='utf8'))

def services(t, side):
    return {trip_key(t, side, i, row):trip_label(t, side, i, row)
            for i, row in enumerate(t[side])}

class SharedLines(unittest.TestCase):
    def test_all_mappings(self):
        for file in ROOT.glob('*.json'):
            cfg=json.loads(file.read_text(encoding='utf8'))['traffic']
            for t in [cfg['weekday'], *cfg['alternate_days']]:
                for side in ['forward','backward']:
                    names=services(t,side)
                    self.assertEqual(len(t['types'][side]),len(names))
                    self.assertTrue(t['shared'][side].keys()<=names.keys())
                    links={**t['coupled'][side], **t['variants'][side]}
                    for key, parent in links.items():
                        self.assertIn(parent,names)
                        self.assertNotIn(parent,links)
                        self.assertIn(key,names)
                    for row in t[side]:
                        if isinstance(row,list):
                            indexes=[x[0] for x in row[2]]
                            self.assertEqual(sorted(set(indexes),reverse=side=='backward'), indexes)

    def test_corridors(self):
        cfg=route('東北・北海道')['traffic']
        for t in [cfg['weekday'], *cfg['alternate_days']]:
            for side in ['forward','backward']:
                types=t['types'][side]
                self.assertTrue(set('こまち つばさ あさま かがやき はくたか とき たにがわ'.split())<=set(types.values()))
                self.assertEqual(len(t['coupled'][side]),29)
                for i,row in enumerate(t[side]):
                    typ=types[str(i)]
                    if typ in ['はやぶさ','はやて','なすの','やまびこ']:continue
                    key=trip_key(t,side,i,row)
                    end={'こまち':17,'つばさ':8}.get(typ,2)
                    self.assertEqual(t['defaults'][side][key]['section'],[t['ids'][0],t['ids'][end]])
                    self.assertEqual(row[2][-1][0],end if side=='forward' else 0)
        for pattern,required in [('大阪環狀','はるか くろしお らくラクやまと 大和路快速'),
                                 ('京成','通勤特急 アクセス特急 特急モーニングライナー Skyliner'),
                                 ('東海道・山陽','のぞみ ひかり こだま さくら みずほ つばめ'),
                                 ('淺草','通勤特急 エアポート快特 急行'),
                                 ('富士回遊','普通 むさしの号 中央特快 あずさ かいじ 富士回遊')]:
            t=route(pattern)['traffic']['weekday']
            self.assertFalse(set(required.split())-{v for x in t['types'].values() for v in x.values()},pattern)

    def test_reverse_hokuriku(self):
        r=route('東北・北海道')
        t=r['traffic']['weekday']
        key=next(k for k,n in services(t,'backward').items() if n.startswith('かがやき'))
        g=create_game(r,'e5_10',player_trip=dict(day=t['day'],direction='backward',key=key))
        self.assertEqual(g.route.origin['name'],'大宮')
        self.assertEqual(g.terminal_station,'東京')
        for _ in range(25):g.tick(.01)

    def test_coupled_slot(self):
        r=route('東北・北海道')
        t=r['traffic']['weekday']
        names=services(t,'forward')
        key=next(k for k,n in names.items() if n=='こまち1号')
        main=t['coupled']['forward'][key]
        self.assertEqual(names[main],'はやぶさ1号')
        r['traffic'].update(mode='weekday',enabled=True,opposing=False)
        g=create_game(r,'e5_10',player_trip=dict(day=t['day'],direction='forward',key=key))
        self.assertEqual(g.terminal_station,'盛岡')
        self.assertGreater(len(g.world.services),0)
        self.assertFalse({names[key],names[main]} & {a.name for a in g.world.services})
