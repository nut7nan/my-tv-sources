import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import validate

class Publishing(unittest.IsolatedAsyncioTestCase):
    async def test_retention_incremental_sample_and_original_isolation(self):
        original=Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                Path('playlists').mkdir()
                text='#EXTM3U\n#EXTINF:-1 tvg-id="A" group-title="News",A\nhttps://example.org/a\n'
                Path('playlists/news.m3u').write_text(text)
                calls=[]
                async def good(entry,proxy):
                    calls.append(entry['id'])
                    return {'success':True,'reason':'ok','frames':216,'decoded_seconds':7.2,'checked_at':'test'}
                with patch.object(validate,'probe',good):
                    await validate.run(SimpleNamespace(mode='full',sample_size=4))
                    self.assertEqual(len(calls),1)
                    self.assertEqual(Path('playlists/news.m3u').read_text(),text)
                    good_output=Path('validated/all.m3u').read_bytes()
                    await validate.run(SimpleNamespace(mode='incremental',sample_size=4))
                    self.assertEqual(len(calls),1)
                    state=Path('validation-reports/state.json').read_bytes()
                    await validate.run(SimpleNamespace(mode='sample',sample_size=4))
                    self.assertEqual(Path('validation-reports/state.json').read_bytes(),state)
                async def bad(entry,proxy):
                    return {'success':False,'reason':'private_or_unsupported_request','frames':0}
                with patch.object(validate,'probe',bad):
                    await validate.run(SimpleNamespace(mode='full',sample_size=4))
                self.assertEqual(Path('validated/all.m3u').read_bytes(),good_output)
                self.assertFalse(json.loads(Path('validation-reports/latest.json').read_text())['published'])
            finally:os.chdir(original)

    async def test_all_only_entries_and_flagged_duplicate(self):
        original=Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                Path('playlists').mkdir()
                base='#EXTM3U\n#EXTINF:-1,A\nhttps://example.org/a\n'
                Path('playlists/news.m3u').write_text(base+'#EXTINF:-1,A [Geo-blocked]\nhttps://example.org/a\n')
                Path('playlists/all.m3u').write_text(base+'#EXTINF:-1 group-title="Extra",B\nhttps://example.org/b\n')
                async def good(entry,proxy):return {'success':True,'reason':'ok','frames':216,'decoded_seconds':7.2}
                with patch.object(validate,'probe',good):await validate.run(SimpleNamespace(mode='full',sample_size=4))
                output=Path('validated/all.m3u').read_text()
                self.assertIn(',B',output)
                self.assertNotIn('Geo-blocked',output)
            finally:os.chdir(original)
