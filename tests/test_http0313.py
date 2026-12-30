import copy
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from pathlib import Path
import app
import gsi_jobs
from engine import create_game
from test_gsi_dem import route as sample_route, ZIP
from test_v0313 import write_zip


def route():
    data=sample_route()
    data['segments'][0]['length']=500
    data['terrain']=[[0,0],[500,0]]
    data['stations']=[dict(name='終點',center=350,arrival=100,dwell=20)]
    return data


class GsiHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.GAME=create_game(route())
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=3)

    def request(self,path,data=None,binary=False,origin=None):
        body=data if binary else json.dumps(data).encode() if data is not None else None
        request=urllib.request.Request(self.base+'/api/'+path,body,
            {'Origin':origin or self.base,'Content-Type':'application/zip' if binary else 'application/json'})
        with urllib.request.urlopen(request,timeout=10) as response:return json.load(response)

    def wait(self,token):
        for _ in range(100):
            state=self.request('gsi-status/'+token)
            if state['state'] in ('done','error','cancelled'):return state
            time.sleep(.01)
        self.fail('GSI background job did not finish')

    def test_path_preview_progress_and_json_load_are_separate(self):
        with tempfile.TemporaryDirectory() as td:
            write_zip(Path(td)/ZIP)
            initial=self.request('init')['route']
            token=self.request('gsi-preview',dict(route=route(),path=td))['token']
            status=self.wait(token);self.assertEqual(status['state'],'done',status)
            self.assertEqual(status['progress']['covered'],status['progress']['total'])
            self.assertEqual(self.request('init')['route'],initial)
            result=status['result']['route']
            loaded=self.request('load',dict(route=json.loads(json.dumps(result))))['route']
            self.assertEqual(loaded['terrain'],result['terrain'])
            self.assertEqual(loaded['terrain_source']['type'],'GSI_DEM_ZIP')
            self.assertEqual(loaded['version'],'0.4.2.1')

    def test_binary_upload_rejects_reuse_and_sanitizes_temporary_filename(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/ZIP;write_zip(path)
            token=self.request('gsi-start',dict(route=route(),filename=ZIP))['token']
            self.request('gsi-upload/'+token,path.read_bytes(),True)
            status=self.wait(token);self.assertEqual(status['state'],'done',status)
            self.assertEqual(status['result']['route']['terrain_source']['filename'],ZIP)
            with self.assertRaises(urllib.error.HTTPError):self.request('gsi-upload/'+token,path.read_bytes(),True)

    def test_bad_upload_failure_and_cancelled_pending_upload(self):
        token=self.request('gsi-start',dict(route=route()))['token']
        with self.assertRaises(urllib.error.HTTPError):self.request('gsi-upload/'+token,b'<xml>bad zip</xml>',True)
        self.assertEqual(self.request('gsi-status/'+token)['state'],'error')
        token=self.request('gsi-start',dict(route=route()))['token']
        self.assertEqual(self.request('gsi-cancel',dict(token=token))['state'],'cancelled')
        with self.assertRaises(urllib.error.HTTPError):self.request('gsi-upload/'+token,b'PK\x05\x06',True)

    def test_invalid_route_method_missing_path_and_cross_origin(self):
        for data in (dict(route=route()),dict(route=route(),path='x',method='bad'),dict(route={})):
            with self.assertRaises(urllib.error.HTTPError):self.request('gsi-preview',data)
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('gsi-preview',dict(route=route(),path='x'),origin='https://example.com')
        self.assertEqual(error.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError):self.request('gsi-status/unknown')

    def test_job_limit_and_cancellation_release_upload_slots(self):
        a=self.request('gsi-start',dict(route=route()))['token']
        b=self.request('gsi-start',dict(route=route()))['token']
        try:
            with self.assertRaises(urllib.error.HTTPError):self.request('gsi-start',dict(route=route()))
        finally:
            self.request('gsi-cancel',dict(token=a));self.request('gsi-cancel',dict(token=b))

    def test_background_job_leaves_game_responsive_and_discards_cancelled_result(self):
        started,release=threading.Event(),threading.Event()
        initial=self.request('init')['route']
        def slow(*args,**kwargs):
            started.set();release.wait(3)
            return dict(route=route())
        with patch.object(gsi_jobs,'sample_gsi',slow):
            token=self.request('gsi-preview',dict(route=route(),path='unused-by-fixture'))['token']
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.request('gsi-status/'+token)['state'],'running')
                self.assertEqual(self.request('init')['route'],initial)
                self.request('state')
                self.request('gsi-cancel',dict(token=token))
            finally:release.set()
            self.assertEqual(self.wait(token)['state'],'cancelled')
            self.assertEqual(self.request('init')['route'],initial)


if __name__=='__main__':unittest.main()
