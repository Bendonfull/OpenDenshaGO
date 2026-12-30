import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sound_packs as banks


class BankTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.base = self.root / "soundpacks"
        m = patch.object(banks, 'BASE', self.base)
        m.start()
        self.addCleanup(m.stop)

    def write(self, name, data):
        folder = self.base / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'pack.json').write_text(json.dumps(data), encoding='utf8')
        return folder

    def test_absent(self):
        self.assertEqual(banks.catalog(), {'packs': [], 'invalid': []})

    def test_broken_neighbors(self):
        self.write('bad', {'format': 3})
        self.write('invalid', {'format': 1, 'rules': [{'when': {'typo': 'A'}}]})
        (self.write('syntax', {}) / 'pack.json').write_bytes(b'{')
        good = self.write('good', {'format': 1, 'common': {'music_open': 'open.wav',
                'music_close': 'missing.ogg', 'horn': 'https://example.org/x.wav'},
                'trains': {'metro': {'notch': 'open.wav'}},
                'rules': [{'when': {'route': '甲', 'station': '乙'}, 'clips': {'music_terminal': 'open.wav'}}]})
        (good/'open.wav').write_bytes(b'clip')
        result = banks.catalog()
        self.assertEqual(result['invalid'], ['bad','invalid','syntax'])
        pack, = result['packs']
        self.assertEqual((pack['count'], pack['missing']), (1,2))
        self.assertEqual(pack['common'], {'music_open':'/api/soundpacks/good/open.wav'})
        self.assertEqual(pack['rules'][0]['when']['station'], '乙')

    def test_paths(self):
        self.write('test', {})
        (self.root/'private.wav').write_bytes(b'outside')
        for p in ['../../private.wav', '..\\private.wav', 'a/../test.wav',
                  '/etc/test.wav', 'pack.json', 'run.js', 'file:///a.ogg']:
            with self.assertRaises(ValueError):
                banks.resolve_clip('test', p)
        with self.assertRaises(ValueError):
            banks.resolve_clip('..', 'private.wav')
        try:
            (self.base/'test'/'link.wav').symlink_to(self.root/'private.wav')
        except OSError:
            return
        with self.assertRaises(ValueError):
            banks.resolve_clip('test', 'link.wav')
