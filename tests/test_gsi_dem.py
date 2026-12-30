"""Small synthetic GSI XML/ZIP fixtures: no downloads required."""
import io
import json
import math
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gsi_dem import mesh_bounds, parse_grid, sample_gsi

NAME = 'FG-GML-5235-47-00-DEM5A-20250620.xml'
ZIP = 'FG-GML-523547-DEM5A-20250620.zip'
BOUNDS = mesh_bounds(NAME)


def xml_grid(rows=150,cols=225,value=130,start=(0,0),broken=False):
    values = '\n'.join(f'地表面,{value}' for _ in range(cols*rows-start[1]*cols-start[0]))
    if broken:values='データなし,-9999\n'*(cols*rows)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Dataset xmlns:gml="http://www.opengis.net/gml/3.2"><DEM>
<coverage><gml:boundedBy><gml:Envelope><gml:lowerCorner>{BOUNDS[1]} {BOUNDS[0]}</gml:lowerCorner>
<gml:upperCorner>{BOUNDS[3]} {BOUNDS[2]}</gml:upperCorner></gml:Envelope></gml:boundedBy>
<gml:domainSet><gml:Grid><gml:limits><gml:GridEnvelope><gml:low>0 0</gml:low>
<gml:high>{cols-1} {rows-1}</gml:high></gml:GridEnvelope></gml:limits></gml:Grid></gml:domainSet>
<gml:coverageFunction><gml:GridFunction><gml:sequenceRule order="+x-y">Linear</gml:sequenceRule>
<gml:startPoint>{start[0]} {start[1]}</gml:startPoint></gml:GridFunction></gml:coverageFunction>
<gml:rangeSet><gml:DataBlock><gml:tupleList>{values}</gml:tupleList></gml:DataBlock></gml:rangeSet>
</coverage></DEM></Dataset>'''.encode('utf-8')


def route():
    return {'name':'GSI ZIP 測試路線', 'lat': 35.004, 'lon':135.879,'heading':90,
            'segments':[{'length':150,'radius':0,'mode':'ground','offset':0}],
            'terrain':[[0,0],[150,0]],'stations':[]}


class GsiDemTests(unittest.TestCase):
    def test_bounds_and_partial_start_point(self):
        west,south,east,north=BOUNDS
        self.assertAlmostEqual(south,35.0)
        self.assertAlmostEqual(west,135.875)
        self.assertAlmostEqual(north-south,1/120)
        self.assertAlmostEqual(east-west,1/80)
        bounds, cols, rows, values = parse_grid(xml_grid(rows=3,cols=4,start=(1,1)),NAME)
        self.assertEqual((cols,rows),(4,3))
        self.assertEqual(values[:5],[None]*5)
        self.assertEqual(values[5],130)

    def test_single_inner_zip_and_multi_zip_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            with zipfile.ZipFile(folder/ZIP,'w',compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr(NAME,xml_grid())
            result=sample_gsi(folder,route(),25)
            self.assertEqual(result['route']['terrain_source']['type'],'GSI_DEM_ZIP')
            self.assertTrue(all(abs(z-130)<1e-5 for s,z in result['route']['terrain']))
            self.assertGreater(result['count'],1)
            # An unrelated zip with mesh bounds far away is skipped without reading it.
            (folder/'FG-GML-603547-DEM5A-20250620.zip').write_bytes(b'not actually zip')
            result=sample_gsi(folder,route(),25)
            self.assertEqual(result['metadata']['candidate_files'],1)

    def test_outer_zip_with_nested_zip(self):
        with tempfile.TemporaryDirectory() as temp:
            inner=io.BytesIO()
            with zipfile.ZipFile(inner,'w',compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr(NAME,xml_grid())
            outer=Path(temp)/'FG-GML-kinki-DEM5-20260603-Z002.zip'
            with zipfile.ZipFile(outer,'w',compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr(ZIP,inner.getvalue())
            result=sample_gsi(outer,route(),25,method='nearest')
            self.assertEqual(result['metadata']['used_tiles'],1)

    def test_missing_coverage_does_not_create_route(self):
        with tempfile.TemporaryDirectory() as temp:
            with zipfile.ZipFile(Path(temp)/ZIP,'w') as z:
                z.writestr(NAME,xml_grid(broken=True))
            with self.assertRaisesRegex(ValueError,'缺值'):
                sample_gsi(temp,route(),25)

    def test_invalid_file_and_cross_origin_route(self):
        with tempfile.TemporaryDirectory() as temp:
            with zipfile.ZipFile(Path(temp)/ZIP,'w') as z:
                z.writestr(NAME,xml_grid())
            d=route();d['lat']=25
            with self.assertRaisesRegex(ValueError,'找不到'):
                sample_gsi(temp,d,25)

if __name__=='__main__': unittest.main()
