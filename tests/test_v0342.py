import io,json,glob,hashlib,math,random,struct,threading,time,tempfile,unittest,zipfile,zlib
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen,Request
from http.server import ThreadingHTTPServer

import app
from environment_packs import Packs,Source,LimitReached,plan_route,validate,filename
from engine import Route

ROOT=Path(__file__).resolve().parents[1]
ROUTE=dict(name='快速線',heading=0,lat=25,lon=121,segments=[dict(length=12000,radius=0)])


def png():
    def chunk(name,raw):
        return struct.pack('>I',len(raw))+name+raw+struct.pack('>I',zlib.crc32(name+raw))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',256,256,8,2,0,0,0))+
            chunk(b'IDAT',zlib.compress((b'\x00'+b'\x80\x2a\x00'*256)*256))+chunk(b'IEND',b''))


PNG=png()
PBF=b'\x1a\x0c\x0a\x08building\x78\x02'


class Fake:
    def __init__(self):
        self.calls=[]

    def fetch(self,key):
        self.calls.append(key)
        return PNG if key.startswith('13/') else PBF


def wait(p,token):
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        r=p.status(token)
        if r['state'] not in ('running','pausing'):return r
        time.sleep(.01)
    raise AssertionError('job stuck')


class PackTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.source=Fake()
        self.p=Packs(self.root/'host',lambda:self.source)
        self.start=self.p.plan(ROUTE)
        self.token=self.start['token']

    def test_terrain_select_restart_resume_export_import(self):
        p=self.p
        p.start(self.token,'terrain')
        r=wait(p,self.token)
        self.assertEqual(r['done'],r['dem'])
        self.assertEqual(r['vectors'],0)
        other=Packs(self.root/'host',lambda:self.source)
        token=other.plan(dict(ROUTE,name='改名'))['token']
        other.start(token)
        r=wait(other,token)
        self.assertEqual(r['total'],r['done'])
        self.assertEqual(len(self.source.calls),r['total'])
        self.assertEqual(len(set(self.source.calls)),r['total'])
        buff=io.BytesIO()
        other.export(other.export_info(token),buff)
        data=buff.getvalue()
        restored=Packs(self.root/'next')
        restored.plan(ROUTE)
        wrong=restored.plan(dict(ROUTE,lat=35))['token']
        with self.assertRaisesRegex(ValueError,'路線範圍'):
            restored.receive(wrong,io.BytesIO(data),len(data))
        self.assertEqual(restored.status(self.token)['done'],0)
        restored.receive(self.token,io.BytesIO(data),len(data))
        self.assertEqual(restored.status(self.token)['done'],r['total'])
        for key in self.source.calls:self.assertEqual(restored.tile(key),other.tile(key))
        self.assertIsNone(restored.tile('../../app.py'))

    def test_corrupt_zip_atomic(self):
        self.p.start(self.token)
        wait(self.p,self.token)
        meta=self.p.export_info(self.token)
        meta['tiles'][-1]['sha256']='0'*64
        buff=io.BytesIO()
        self.p.export(self.p.export_info(self.token),buff)
        other=Packs(self.root/'offline')
        other.plan(ROUTE)
        edited=io.BytesIO()
        with zipfile.ZipFile(buff) as src,zipfile.ZipFile(edited,'w') as dst:
            for n in src.namelist():
                dst.writestr(n,src.read(n) if n!='manifest.json' else json.dumps(meta))
        with self.assertRaisesRegex(ValueError,'校驗失敗'):
            other.receive(self.token,io.BytesIO(edited.getvalue()),len(edited.getvalue()))
        self.assertEqual(other.status(self.token)['done'],0)

    def test_pause_and_resume(self):
        p=self.p
        release=threading.Event()
        entered=threading.Event()
        original=self.source.fetch
        def slow(k):
            entered.set()
            release.wait(4)
            return original(k)
        self.source.fetch=slow
        p.start(self.token)
        self.assertTrue(entered.wait(2))
        with self.assertRaises(ValueError):p.start(self.token)
        self.assertEqual(p.pause(self.token)['state'],'pausing')
        release.set()
        self.assertEqual(wait(p,self.token)['state'],'paused')
        p.start(self.token)
        final=wait(p,self.token)
        self.assertEqual(final['done'],final['total'])
        self.assertEqual(len(self.source.calls),final['total'])

    def test_failed_tiles_and_batch(self):
        p=self.p
        def partial(k):
            if k.startswith('14/'):raise LimitReached
            return PNG
        self.source.fetch=partial
        p.start(self.token)
        r=wait(p,self.token)
        self.assertEqual(r['state'],'batch')
        self.assertEqual(r['done'],r['dem'])
        self.source.fetch=lambda k:b'not a tile'
        p.start(self.token)
        r=wait(p,self.token)
        self.assertEqual(r['state'],'incomplete')
        self.assertEqual(r['errors'],3)
        self.assertEqual(r['vectors'],0)
        self.source=Fake()
        p.start(self.token)
        r=wait(p,self.token)
        self.assertEqual(r['done'],r['total'])
        self.assertEqual(len(self.source.calls),r['maps'])

    def test_source_url_limits(self):
        log=[]
        import gzip
        def fake(req,timeout):
            log.append((req.full_url,req.get_header('User-agent')))
            if req.full_url.endswith('/planet'):
                data=json.dumps({'tiles':['https://tiles.openfreemap.org/v1/{z}/{x}/{y}.pbf']}).encode()
            else:data=gzip.compress(PBF)
            res=io.BytesIO(data)
            res.headers={'Content-Length':str(len(data))}
            return res
        src=Source()
        src.opener.open=fake
        raw=src.fetch('14/40/50')
        validate('14/40/50',raw)
        self.assertEqual(log[-1][0],'https://tiles.openfreemap.org/v1/14/40/50.pbf')
        self.assertIn('OpenDenshaGO',log[-1][1])
        src.left=2
        with self.assertRaises(LimitReached):src.fetch('14/2/4')
        src.count=3000
        with self.assertRaises(LimitReached):src.fetch('14/2/4')
        with self.assertRaises(ValueError):validate('13/2/4',PNG[:-4])
        with self.assertRaises(ValueError):validate('14/2/4',PBF[:-2])

    def test_real_routes_cover_cab(self):
        files=sorted((ROOT/'routes').glob('*.json'))
        self.assertEqual(len(files),17)
        for file in files:
            data=json.loads(file.read_text('utf8'))
            _,length,keys=plan_route(data)
            r=Route(data,editing=True)
            self.assertAlmostEqual(length,r.length,2)
            avail=set(keys)
            self.assertEqual(len(avail),len(keys))
            for s in list(range(0,int(r.length),375))+[r.length]:
                p=r.point(s)
                for z in [13,14]:
                    n=2**z
                    for d in (-450,450):
                        x=math.floor((p['lon']+d/(111320*math.cos(math.radians(r.projection_lat)))+180)/360*n)
                        for e in (-450,450):
                            y=math.floor((1-math.asinh(math.tan(math.radians(p['lat']+e/111320)))/math.pi)*n/2)
                            self.assertIn(f'{z}/{x}/{y}',avail,file.name)

    def test_live_http_stream_and_import(self):
        with patch.object(app,'PACKS',self.p),ThreadingHTTPServer(('127.0.0.1',0),app.Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            base=f'http://127.0.0.1:{server.server_port}/api/packs/'
            def req(key,body=None):
                if isinstance(body,dict):body=json.dumps(body).encode()
                with urlopen(base+key,body,timeout=5) as resp:return resp.read()
            try:
                plan=json.loads(req('plan',dict(route=ROUTE)))
                token=plan['token']
                self.assertEqual(req('tile/13/2/3'),b'')
                req('start',dict(token=token))
                wait(self.p,token)
                status=json.loads(req('status/'+token))
                self.assertEqual(status['done'],status['total'])
                data=req('export/'+token)
                with zipfile.ZipFile(io.BytesIO(data)) as z:self.assertIsNone(z.testzip())
                app.PACKS=Packs(self.root/'target')
                req('plan',dict(route=ROUTE))
                imported=json.loads(req('import/'+token,data))
                self.assertEqual(imported['done'],plan['total'])
                for key in self.source.calls:
                    self.assertEqual(req('tile/'+key),self.p.tile(key))
            finally:
                server.shutdown()
                thread.join()
