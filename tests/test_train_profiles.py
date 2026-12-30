import copy,json,subprocess,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import TRAINS,Route,Game,automatic_schedule
from app import load_request
from route_trains import legacy_recommendation
ROOT=Path(__file__).resolve().parents[1]
class TrainProfiles(unittest.TestCase):
    def test_selected_formations(self):
        self.assertEqual([TRAINS[k]['cars'] for k in ('metro','tra','hsr','shinkansen')],[6,12,12,16])
        self.assertEqual([TRAINS[k]['vmax'] for k in ('metro','tra','hsr','shinkansen')],[80,130,300,320])
    def test_known_routes_change_legacy_placeholders_only(self):
        old = {'version':'0.3.3.1b','name':'富士回遊（新宿→河口湖）','recommended_train':'krtc'}
        self.assertEqual(legacy_recommendation(old), 'e353')
        self.assertIsNone(legacy_recommendation(dict(old, version='0.3.3.2')))
        self.assertIsNone(legacy_recommendation(dict(old, recommended_train='metro')))
        self.assertEqual(legacy_recommendation({'name':'未命名路線'}, '04_京成Skyliner_京成上野至成田空港.json'), 'keisei_ae')

    def test_new_prototypical_formations_fit_bundled_stations(self):
        japan = ROOT/'routes'
        for prefix, model in [('東北・北海道','e5_10'), ('富士回遊','e353'), ('京成 Skyliner','keisei_ae'), ('京濱東北','e233_1000')]:
            with self.subTest(model=model):
                path, = japan.glob(prefix+'*.json')
                route = json.loads(path.read_text(encoding='utf-8'))
                for direction in ('forward','backward'):
                    game = load_request({'route':route,'direction':direction})
                    self.assertEqual(game.train_id, model)
                    self.assertFalse(game.platform_warnings())
                if model == 'keisei_ae':
                    old = dict(route, version='0.3.2.7', recommended_train='e259', segments=route['segments'][:-1])
                    self.assertAlmostEqual(load_request({'route':old}).route.length, game.route.length)

    def test_tilt_changes_limit_but_obeys_caps(self):
        d=json.loads((ROOT/'routes/example/demo.json').read_text());d['segments']=[dict(length=2000,radius=1000,mode='ground',offset=0,limit=None)];d['stations']=[];d['global_limit']=320
        r=Route(d,editing=True);t=copy.deepcopy(TRAINS['shinkansen']);on=r.speed_limit(10,t)
        t['curve']['tilt_enabled']=False
        self.assertGreater(on,r.speed_limit(10,t))
        r.global_limit=87
        self.assertEqual(r.speed_limit(10,t),85)
    def test_frontend_backend_limits_agree(self):
        d=json.loads((ROOT/'routes/example/demo.json').read_text());d['stations']=[]
        cases=[];expected=[]
        for t in TRAINS.values():
            for radius in (0,15,300,-1000,4000,10000):
                for cap,cant in ((None,None),(55,None),(None,90),(55,60)):

                    seg=dict(length=10,radius=radius,cant_mm=cant,mode='ground',offset=0,limit=cap)
                    route=dict(d,segments=[seg]);cases.append([route,seg,t]);expected.append(Route(route,editing=True).speed_limit(1,t))
        script="const G=require('./static/geometry.js');let s='';process.stdin.on('data',x=>s+=x);process.stdin.on('end',()=>console.log(JSON.stringify(JSON.parse(s).map(x=>G.limit(...x)))));"
        actual=json.loads(subprocess.check_output(['node','-e',script],input=json.dumps(cases).encode(),cwd=ROOT))
        self.assertEqual(actual,expected)
    def test_all_train_schedules_and_braking(self):
        d=json.loads((ROOT/'routes/example/demo.json').read_text())
        d['terrain']=[[0,0],[100000,0]]
        for seg in d['segments']:seg.update(mode='ground',offset=0)
        for st in d['stations']:st['arrival']=None
        for key,t in TRAINS.items():
            result=automatic_schedule(d,key)
            self.assertTrue(all(leg['minimum_seconds']>0 for leg in result['legs']))
            r=Route(result['route']);service=Game(r,key);emergency=Game(r,key)
            for g in (service,emergency):g.paused=False;g.v=10;g.notch=-8
            emergency.command('emergency');service.tick(.1);emergency.tick(.1)
            self.assertLess(emergency.v,service.v)
