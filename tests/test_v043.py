import json
import shutil
import tempfile
import unittest
from pathlib import Path

from engine import Route, ReverseRoute, TRAINS
from running_times import line_key
from train_catalog import ROOT, WARNINGS, install, load_trains

ROUTES=ROOT.parent/'routes'


def read(file):
    return json.loads(file.read_text(encoding='utf-8'))


class Superelevation(unittest.TestCase):
    def test_all_bundled_files(self):
        files=list(ROUTES.rglob('*.json'))
        self.assertGreaterEqual(len(files),59)
        for path in files:
            with self.subTest(path=path):
                raw=read(path)
                self.assertIn(raw['gauge_mm'],(1067,1435))
                route=Route(raw,editing=True)
                train=TRAINS[raw.get('recommended_train','metro')]
                for s,limit in zip(raw['segments'],route.effective_limits(train)):
                    self.assertTrue(0<=s['cant_mm']<=raw['cant_source']['max_mm'])
                    if not s.get('radius'):self.assertEqual(s['cant_mm'],0)
                    self.assertLessEqual(limit,min(s.get('limit') or 400,train['vmax']))
                if route.origin:
                    rev=ReverseRoute(route)
                    for s in route.segments[::23]:
                        x=(s['s']+s['end'])/2
                        self.assertEqual(rev.point(route.length-x)['cant_mm'],s['cant_mm'])
                        self.assertEqual(route.raw_speed_limit(x,train),rev.raw_speed_limit(route.length-x,train))

    def test_calibration_and_edit(self):
        raw=read(next(ROUTES.glob('東海道*.json')))
        route=Route(raw)
        train=TRAINS['n700s']
        self.assertEqual(route._curve_speed_limit(2500,train,200),270)
        self.assertEqual(route._curve_speed_limit(-2500,train,200),270)
        self.assertEqual(route._curve_speed_limit(2500,train,0),160)
        self.assertEqual(route._curve_speed_limit(2500,train,None),270)
        self.assertLess(route._curve_speed_limit(2500,train,60),route._curve_speed_limit(2500,train,120))
        self.assertEqual(line_key(raw),raw['running_times']['line_key'])
        raw['segments'][0]['cant_mm']=222
        self.assertNotEqual(line_key(raw),raw['running_times']['line_key'])
        with self.assertRaises(ValueError):Route(raw)


class VehicleFiles(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.addCleanup(WARNINGS.clear)
        shutil.copy(ROOT/'metro.json',self.folder)
        self.raw=read(ROOT/'metro.json')
        self.registry=load_trains(self.folder)

    def test_catalog_and_restart(self):
        self.assertEqual(len(list(ROOT.glob('*.json'))),25)
        mesh={'vertices':[[-.5,0,-.5],[0,1,0],[.5,0,.5]],'faces':[[0,1,2,1]]}
        self.raw['appearance']['mesh']=mesh
        t=install(self.registry,'my_train',self.raw,self.folder)
        self.assertEqual(t['vmax'],self.raw['operating_max_kmh'])
        self.assertEqual(load_trains(self.folder)['my_train']['appearance']['mesh'],mesh)
        self.assertNotIn('vmax',read(self.folder/'custom/my_train.json'))
        for key in ['../new','metro','my_train','con','constructor']:
            with self.assertRaises(ValueError):install(self.registry,key,self.raw,self.folder)

    def test_invalid_models_and_recovery(self):
        self.raw['appearance']['mesh']={'vertices':[[0,0,0]]*3,'faces':[[0,1,3,0]]}
        with self.assertRaises(ValueError):install(self.registry,'oops',self.raw,self.folder)
        sub=self.folder/'custom'
        sub.mkdir(exist_ok=True)
        (sub/'bad.json').write_text('{')
        self.assertEqual(set(load_trains(self.folder)),{'metro'})
        self.assertIn('bad.json',WARNINGS[0])
