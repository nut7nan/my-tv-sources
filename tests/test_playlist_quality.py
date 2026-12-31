import unittest
from scripts.playlist_quality import metadata, public_address, enrich


class QualityTest(unittest.TestCase):
    def test_invalid(self):
        for host in ('127.0.0.1','[::1]','10.0.0.1','169.254.169.254','a','x:y@example.org','example.org:99999'):
            self.assertFalse(public_address('https://'+host+'/stream'))
        self.assertTrue(public_address('https://example.org/live?id=1'))

    def test_headers(self):
        m = metadata('#EXTINF:-1', 'ABC [Not 24/7;Geo-blocked]',
                     {'http-user-agent':'TV','http-referrer':'https://example.org/?token=secret','cookie':'secret'})
        self.assertNotIn('secret',m)
        self.assertIn('http-user-agent="TV"',m)
        self.assertIn('Geo-blocked;Not 24/7',m)

    def test_backup(self):
        m = '#EXTINF:-1 tvg-id="Example.us@HD"'
        p = '#EXTM3U\n'+m+' group-title="Test-EN",Example\nhttps://example.org/live\n'
        rendered = {'all':p,'Test-EN':p}
        def parse(text):
            for ident in ('Example.uk@HD','Example.us@SD'):
                yield 'Example','https://example.org/'+ident,m.replace('Example.us@HD',ident),''
        stats = enrich(rendered,['input'],parse,[('Test-EN','Test-EN')])
        self.assertEqual(stats['extra'],1)
        self.assertNotIn('Example.uk',rendered['all'])
        self.assertEqual(rendered['all'],rendered['Test-EN'])
