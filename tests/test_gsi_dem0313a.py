"""Regression: real GSI DEM may have holes even where a matching XML tile exists."""
import copy
import tempfile
import unittest
from pathlib import Path
from gsi_dem import _interpolate, _fill_short_gaps, _missing_runs, sample_gsi
from test_gsi_dem import NAME, ZIP, route, xml_grid, BOUNDS
from test_v0313 import write_zip


class GsiGapFixTests(unittest.TestCase):
    def test_bilinear_partial_nodata_uses_valid_neighbors_without_erasing_heights(self):
        bounds = (0, 0, 2, 2)
        # NW 10 valid; NE is an official NoData cell; SW/SE valid.
        grid = (bounds, 2, 2, [10, None, 30, 40])
        estimated = [False]
        self.assertAlmostEqual(_interpolate(grid, 1, 1, 'bilinear', estimated), 80/3)
        self.assertTrue(estimated[0])
        self.assertIsNone(_interpolate((bounds,2,2,[None]*4), 1, 1, 'bilinear'))

    def test_nearest_small_local_hole_vs_unmeasured_region(self):
        bounds = (0,0,3,3)
        grid = (bounds,3,3,[100]*9)
        grid[3][4] = None
        estimated = [False]
        self.assertEqual(_interpolate(grid,1.5,1.5,'nearest',estimated),100)
        self.assertTrue(estimated[0])
        self.assertIsNone(_interpolate((bounds,3,3,[None]*9),1.5,1.5,'nearest'))

    def test_short_interior_runs_fill_but_not_endpoint_missing_or_cliff(self):
        s = [25*i for i in range(30)]
        z = [100.] * len(s)
        for i in range(4,13):z[i]=None       # 225 m hole
        for i in range(21,25):z[i]=None      # abrupt cliff across 125 m
        z[20] = 100.;z[25] = 180.
        z[0] = None
        filled = _fill_short_gaps(s,z,300)
        self.assertEqual(filled,[(4,13)])
        self.assertEqual(len([v for v in z[4:13] if v is not None]),9)
        self.assertEqual(_missing_runs(z),[(0,1),(21,25)])

    def test_gap_limit_300_and_strict_zero(self):
        s = [i*25 for i in range(30)]
        z = [100.] * 30
        z[3:15] = [None] * 12
        self.assertEqual(_fill_short_gaps(s,z,275),[])
        self.assertEqual(_fill_short_gaps(s,z,300),[(3,15)])
        z2 = [100.,None,100.]
        self.assertEqual(_fill_short_gaps([0,25,50],z2,0),[])

    def test_end_to_end_zip_fills_short_missing_strip_and_marks_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            # The route begins ~column 72 and moves east to ~column 100.
            raw = xml_grid().decode('utf8')
            rows = raw.split('<gml:tupleList>')[1].split('</gml:tupleList>')[0].split('\n')
            self.assertEqual(len(rows),150*225)
            for y in range(150):
                for x in range(84,98):
                    rows[y*225+x] = 'データなし,-9999'
            raw = raw.split('<gml:tupleList>')[0] + '<gml:tupleList>' + '\n'.join(rows) + '</gml:tupleList>' + raw.split('</gml:tupleList>')[1]
            write_zip(Path(td)/ZIP, NAME, raw.encode('utf8'))
            before=route()
            result=sample_gsi(td,before,25,gap_fill_max_m=300)
            self.assertEqual(result['route']['segments'], before['segments'])
            self.assertTrue(all(v is not None for s,v in result['route']['terrain']))
            self.assertGreater(result['metadata']['filled_gap_points'],0)
            self.assertTrue(any('估計值' in w for w in result['warnings']))
            self.assertEqual(result['route']['terrain_source']['gap_fill_max_m'],300)
            self.assertEqual(before,route())
            with self.assertRaisesRegex(ValueError,'缺值區間'):
                sample_gsi(td,before,25,gap_fill_max_m=0)

    def test_large_missing_area_not_fabricated_and_invalid_limits(self):
        s = [25*i for i in range(30)]
        z = [10.] + [None]*20 + [11.]*9
        self.assertEqual(_fill_short_gaps(s,z,300),[])
        for value in (-1,301,float('nan'),float('inf'),True,'300'):
            with self.assertRaisesRegex(ValueError,'補點上限'):
                sample_gsi('nonexistent',route(),gap_fill_max_m=value)

if __name__=='__main__':unittest.main()
