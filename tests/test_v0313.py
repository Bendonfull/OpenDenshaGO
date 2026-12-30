"""GSI format, fallback, batch scanning and cooperative cancellation regressions."""
import copy
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from test_gsi_dem import NAME, ZIP, BOUNDS, route, xml_grid
from engine import Route
from gsi_dem import GsiCancelled, _interpolate, mesh_bounds, parse_grid, sample_gsi


def write_zip(path, name=NAME, raw=None):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, xml_grid() if raw is None else raw)


class GsiReleaseTests(unittest.TestCase):
    def test_grid_orientation_and_bilinear_pixel_centers(self):
        raw = xml_grid(rows=2, cols=2).replace(
            b'130\n', b'10\n', 1).replace(b'130\n', b'20\n', 1).replace(b'130\n', b'30\n', 1)
        # Use explicit asymmetric values: NW 10, NE 20, SW 30, SE 40.
        raw = raw.replace(b'130</', b'40</')
        grid = parse_grid(raw, NAME)
        west, south, east, north = BOUNDS
        self.assertAlmostEqual(_interpolate(grid, north-(north-south)*.25, west+(east-west)*.25, 'nearest'), 10)
        self.assertAlmostEqual(_interpolate(grid, south+(north-south)*.25, east-(east-west)*.25, 'nearest'), 40)
        self.assertAlmostEqual(_interpolate(grid, (north+south)/2, (east+west)/2, 'bilinear'), 25)

    def test_current_dem1a_dimensions_and_nonzero_start(self):
        grid = parse_grid(xml_grid(rows=750, cols=1125, start=(1124,749)), NAME.replace('DEM5A','DEM1A'))
        self.assertEqual(grid[3][-1], 130)
        self.assertTrue(all(v is None for v in grid[3][:-1]))

    def test_latest_same_tier_wins_then_quality_over_newer_coarse(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            write_zip(p/ZIP, raw=xml_grid(value=110))
            write_zip(p/ZIP.replace('20250620','20260616'), NAME.replace('20250620','20260616'), xml_grid(value=140))
            write_zip(p/ZIP.replace('DEM5A','DEM5B').replace('20250620','20261001'),
                      NAME.replace('DEM5A','DEM5B').replace('20250620','20261001'), xml_grid(value=160))
            result=sample_gsi(p,route())
            self.assertTrue(all(abs(z-140)<1e-6 for s,z in result['route']['terrain']))

    def test_nodata_filled_by_dem10b_without_converting_tiles(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            write_zip(p/ZIP, raw=xml_grid(broken=True))
            write_zip(p/ZIP.replace('DEM5A','DEM10B'), NAME.replace('DEM5A','DEM10B'), xml_grid(value=75))
            result=sample_gsi(p,route())
            self.assertTrue(all(abs(z-75)<1e-6 for s,z in result['route']['terrain']))
            self.assertEqual(result['metadata']['xml_tiles'],2)

    def test_corrupt_archive_and_bad_xml_do_not_block_valid_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            (p/'broken.zip').write_bytes(b'not zip')
            with zipfile.ZipFile(p/ZIP,'w') as archive:
                archive.writestr(NAME,b'<broken>')
                archive.writestr('fallback/'+NAME,xml_grid(value=90))
            result=sample_gsi(p,route())
            self.assertEqual(result['metadata']['skipped_errors'],2)
            self.assertTrue(any('略過' in w for w in result['warnings']))
            self.assertTrue(all(abs(z-90)<1e-6 for s,z in result['route']['terrain']))

    def test_330_file_folder_scans_without_opening_unrelated_bad_archives(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'nested').mkdir()
            write_zip(p/'nested'/ZIP)
            for i in range(329):
                (p/f'FG-GML-603547-DEM5A-{20250000+i}.zip').write_bytes(b'bad outside route')
            events=[]
            result=sample_gsi(p,route(),progress=lambda **p:events.append(p))
            self.assertEqual(result['metadata']['source_files'],330)
            self.assertEqual(result['metadata']['candidate_files'],1)
            self.assertEqual(result['metadata']['xml_tiles'],1)
            self.assertEqual(events[-1]['covered'],events[-1]['total'])

    def test_missing_data_keeps_input_and_reports_mileages(self):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td)/ZIP,raw=xml_grid(broken=True))
            data=route();before=copy.deepcopy(data)
            with self.assertRaisesRegex(ValueError,'缺值.*0 m'):
                sample_gsi(td,data)
            self.assertEqual(data,before)

    def test_cancel_during_scan_keeps_input(self):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td)/ZIP)
            data=route();before=copy.deepcopy(data);stop=[]
            with self.assertRaises(GsiCancelled):
                sample_gsi(td,data,progress=lambda **p:stop.append(True),cancel=lambda:bool(stop))
            self.assertEqual(data,before)

    def test_roundtrip_preserves_geometry_and_replaces_stale_smoothing(self):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td)/ZIP)
            data=route();data['terrain_processing']={'method':'old'}
            before=copy.deepcopy(data);result=sample_gsi(td,data)
            out=json.loads(json.dumps(result['route']))
            self.assertEqual(out['segments'],data['segments'])
            self.assertEqual(out['stations'],data['stations'])
            self.assertNotIn('terrain_processing',out)
            self.assertEqual(out['terrain_original'],out['terrain'])
            self.assertAlmostEqual(Route(out,editing=True).terrain(50),130)
            self.assertEqual(data,before)

    def test_shift_jis_unknown_filename_uses_envelope(self):
        raw=xml_grid(rows=2,cols=2).decode('utf-8').replace('UTF-8','Shift_JIS').encode('cp932')
        grid=parse_grid(raw,'日本DEM.xml')
        self.assertEqual(grid[0],BOUNDS)
        self.assertEqual(grid[3],[130]*4)

    def test_invalid_startpoint_order_and_dtd_are_rejected(self):
        raw=xml_grid(rows=2,cols=2)
        with self.assertRaisesRegex(ValueError,'startPoint'):
            parse_grid(raw.replace(b'<gml:startPoint>0 0',b'<gml:startPoint>2 0'),NAME)
        with self.assertRaisesRegex(ValueError,'掃描順序'):
            parse_grid(raw.replace(b'+x-y',b'-x+y'),NAME)
        with self.assertRaisesRegex(ValueError,'DTD'):
            parse_grid(b'<!DOCTYPE x>'+raw,NAME)


if __name__=='__main__':unittest.main()
