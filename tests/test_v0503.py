"""0.5.0.3 public release, weather persistence and THSR calendar."""
import json
import unittest
from pathlib import Path
from visibility import variation, settings
from test_v031 import route
from test_v0411 import restore
from engine import create_game


def config(style='mixed',lo=100,hi=1000):
    return settings(dict(enabled=True,mode='custom',pattern=style,period_seconds=180,
                         ranges={'fog':dict(min_m=lo,max_m=hi)}))


class VisibilityTests(unittest.TestCase):
    def test_mixed_and_fixed(self):
        c=config()
        self.assertEqual({variation('fog',180,0,c,i)[1] for i in range(60)}, {'steps','fixed','drift'})
        for i in range(16):
            vals={variation('fog',180,t,config('fixed'),i)[0] for t in (0,180,900,3600)}
            self.assertEqual(len(vals),1)
            self.assertTrue(100<=vals.pop()<=1000)

    def test_steps_and_rewind(self):
        pick=lambda t:variation('fog',180,t,config('steps'),31,20)[0]
        self.assertEqual(pick(20),pick(199.99))
        self.assertNotEqual(pick(199.99),pick(200))
        self.assertEqual(pick(379),pick(200))

    def test_random_band_and_continuity(self):
        c=config('drift')
        at=lambda t:variation('fog',180,t,c,526)
        _,_,a,b=at(0)
        self.assertTrue(100<a<b<1000)
        for i in range(1,20):
            self.assertAlmostEqual(at(i*180-.001)[0],at(i*180+.001)[0],places=5)
        values=[at(t)[0] for t in range(0,3600,10)]
        self.assertTrue(all(a<=v<=b for v in values))
        self.assertGreater(max(values)-min(values),20)

    def test_limits_and_defaults(self):
        self.assertEqual(variation('fog',180,10,config('drift',220,220))[0],220)
        self.assertEqual(variation('clear',5000,10,config())[0],5000)
        self.assertEqual(variation('fog',180,10,settings({}))[0],180)
        self.assertEqual(settings({'enabled':True})['pattern'],'mixed')
        with self.assertRaises(ValueError):config('invalid')
        with self.assertRaises(ValueError):config(lo=49)

    def test_resume(self):
        r=route('fog')
        r['environment']['visibility']=config('drift')
        g=create_game(r)
        g.t=81
        saved=restore(g)
        self.assertEqual(g.sky_epoch,saved.sky_epoch)
        for t in (81,195,440):
            g.t=saved.t=t
            for field in ('visibility_m','visibility_pattern','visibility_band'):
                self.assertEqual(g.environment.state()[field],saved.environment.state()[field])


class TimetableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def load(suffix):
            name='台灣高鐵西部走廊（'+suffix+'）'
            d=json.loads((Path(__file__).resolve().parents[1]/'routes'/(name+'.json')).read_text('utf-8'))
            assert d['name']==name
            return d
        cls.old=load('2027年3月14日終止')
        cls.new=load('2027年3月15日起')

    def test_same_line(self):
        def physical(d):
            return {k:v for k,v in d.items() if k not in ('traffic','name')}
        self.assertEqual(physical(self.old),physical(self.new))
        self.assertEqual(len(self.old['traffic']['weekday']['forward']),74)

    def test_calendar(self):
        t=self.new['traffic']
        days=[t['weekday'],*t['alternate_days']]
        self.assertEqual([(len(day['forward']),len(day['backward'])) for day in days],
                         [(77,78),(92,100),(86,80),(80,81),(77,78),(80,82),(94,90)])
        count=0
        for day in days:
            self.assertEqual(day['edition'],'2027-03-15')
            for direction in ('forward','backward'):
                rows=day[direction]
                self.assertEqual(len({r[1] for r in rows}),len(rows))
                for hhmm,name,calls in rows:
                    count+=1
                    section=day['defaults'][direction].get(hhmm,{}).get('section',day['ids'][::11])
                    a,b=[day['ids'].index(s) for s in section]
                    step=1 if direction=='forward' else -1
                    if step<0:a,b=b,a
                    h,m=map(int,hhmm.split(':'))
                    prev=h*60+m
                    for idx,arr,dep in calls:
                        self.assertGreater((idx-a)*step,0)
                        minute=dep if dep is not None else arr
                        self.assertGreater(minute,prev)
                        prev,a=minute,idx
                    self.assertEqual(a,b)
        self.assertEqual(count,1175)
        self.assertEqual(next(r for r in days[1]['backward'] if r[1]=='高鐵 1338')[2][-1],[0,1445,None])
        self.assertIn('06:25',days[0]['defaults']['forward'])
