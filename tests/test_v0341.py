from pathlib import Path
import csv,io,json,tempfile,unittest,zipfile
from unittest.mock import patch
from drive_saves import DriveSaves
from engine import create_game
from test_operating033 import timed_route
from test_gsi_dem import route,xml_grid,ZIP,NAME
from gsi_dem import sample_gsi
from terrain_tools import export_route,convert_csv


class Drive341(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'progress.db'
        self.db=DriveSaves(self.path)
        self.addCleanup(self.db.close)
        self.g=create_game(timed_route(),record_detail=True)
        self.g.paused=False

    def test_interval_and_durability(self):
        self.assertEqual(self.db.interval,60)
        for bad in [0,-1,3601,True,3.5,'20']:
            with self.assertRaises(ValueError):self.db.set_interval(bad)
        for t in [1,60,61]:
            with patch('drive_saves.time.monotonic',return_value=t):
                self.g.t=t
                self.db.save(self.g)
        self.assertEqual([r['elapsed'] for r in self.db.list()],[61,1])
        self.db.set_interval(9)
        self.db.close()
        after=DriveSaves(self.path)
        self.addCleanup(after.close)
        self.assertEqual(after.interval,9)
        self.assertEqual(len(after.list()),2)

    def test_rolling_five_and_branch(self):
        db,g=self.db,self.g
        db.save(g,force=True)
        old=db.list()[0]
        for i in range(7):
            for _ in range(125):g.tick(.01)
            db.save(g,force=True)
        db.save(g,force=True)
        slots=db.list()
        self.assertEqual(len(slots),5)
        self.assertEqual(len({s['elapsed'] for s in slots}),5)
        with self.assertRaises(ValueError):db.load(old['slot'],recent_id=old['recent_id'])
        chosen=slots[3]
        prev=db.load(chosen['slot'],recent_id=chosen['recent_id'])
        self.assertTrue(prev.paused)
        self.assertEqual(prev.t,chosen['elapsed'])
        db.activate(prev,-1)
        self.assertEqual([i['recent_id'] for i in db.list()],[i['recent_id'] for i in slots])
        self.assertNotEqual(db.slot(prev),old['slot'])
        self.assertEqual(db.previous(prev)['point'],0)
        self.assertEqual(db.load(old['slot']).t,g.t)
        self.assertEqual(db.load(db.slot(prev)).driving_results.samples,prev.driving_results.samples)
        self.assertEqual(len(db.list()),5)


class Terrain341(unittest.TestCase):
    def test_gsi(self):
        with tempfile.TemporaryDirectory() as temp:
            with zipfile.ZipFile(Path(temp)/ZIP,'w') as z:z.writestr(NAME,xml_grid())
            result=sample_gsi(temp,route(),25)['route']
            self.assertGreater(result['terrain_sides']['count'],0)
            self.assertEqual(len(result['terrain_sides']['rows'][0]),9)
            self.assertTrue(all(z==130 for row in result['terrain_sides']['rows'] for z in row[1:] if z is not None))

    def test_qgis(self):
        pts=json.loads(export_route(route(),'corridor',25)['text'])['features']
        out=io.StringIO()
        writer=csv.writer(out)
        writer.writerow(['s','offset_m','z'])
        for f in pts:
            q=f['properties'];d=q['offset_m']
            writer.writerow([q['s'],d,None if d==-400 else 100+d/10])
        result=convert_csv(out.getvalue())
        self.assertEqual(result['terrain_sides']['rows'][0][1:],[None,82,92,97,103,108,118,140])
        self.assertEqual(convert_csv(result['csv']),result)
        self.assertTrue(all(z==100 for s,z in result['terrain']))

    def test_real_pack(self):
        routes=list((Path(__file__).resolve().parents[1]/'routes').glob('*.json'))
        self.assertEqual(len(routes),16)
        for file in routes:
            d=json.loads(file.read_text('utf-8'))
            self.assertTrue(d['landscape']['enabled'])
            self.assertEqual(d['version'],'0.4.2.1')
            self.assertEqual(d['terrain_sides']['offsets'],[-400,-180,-80,-30,30,80,180,400])
