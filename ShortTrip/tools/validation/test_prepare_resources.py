"""Regression for lossless transport compression and safe startup restoration."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'launcher'))
from resources import prepare_data


class ResourcePreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='resources-', dir=os.environ.get('SHORTTRIP_TEST_TEMP'))
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'config').mkdir()
        self.data = b'fixed data payload\n'*100
        self.compressed = self.root/'catalog.db.gz'
        self.compressed.write_bytes(gzip.compress(self.data))
        self.entry = {'path':'catalog.db','compressed_path':'catalog.db.gz', 'size':len(self.data),
            'sha256':hashlib.sha256(self.data).hexdigest(),
            'compressed_sha256':hashlib.sha256(self.compressed.read_bytes()).hexdigest()}

    def manifest(self):
        (self.root/'config/data-resources.json').write_text(json.dumps({'resources':[self.entry]}),encoding='utf-8')

    def test_lossless_restore_and_repeat(self):
        self.manifest()
        self.assertEqual(prepare_data(self.root), ['catalog.db'])
        self.assertEqual((self.root/'catalog.db').read_bytes(), self.data)
        self.assertEqual(prepare_data(self.root), [])
        self.assertTrue(self.compressed.exists())

    def test_reject_corrupt_compressed_input(self):
        self.manifest();self.compressed.write_bytes(b'corrupted')
        with self.assertRaisesRegex(ValueError, 'Compressed data checksum'):prepare_data(self.root)
        self.assertFalse((self.root/'catalog.db').exists())

    def test_reject_wrong_output_and_clean_partial(self):
        self.entry['sha256'] = '0'*64;self.manifest()
        with self.assertRaisesRegex(ValueError, 'Restored data checksum'):prepare_data(self.root)
        self.assertFalse((self.root/'catalog.db').exists())
        self.assertEqual(list(self.root.glob('*.partial')), [])

    def test_reject_path_escape(self):
        self.entry['path']='../escape.db';self.manifest()
        with self.assertRaisesRegex(ValueError, 'inside this project'):prepare_data(self.root)

    def test_missing_archive_is_explicit(self):
        self.manifest();self.compressed.unlink()
        with self.assertRaisesRegex(FileNotFoundError, 'compressed data is missing'):prepare_data(self.root)


if __name__=='__main__':unittest.main()
