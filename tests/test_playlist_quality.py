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

class EnglishThresholdTest(unittest.TestCase):
    def test_recovery_and_ids(self):
        from scripts.playlist_quality import select_english
        from scripts.source_ids import assign_ids
        categories = [('Sports-EN','Sports-EN'),('local','地方台')]
        registry = {}
        base = '#EXTM3U\n#EXTINF:-1 group-title="地方台",Local\nhttps://example.org/local\n'
        first = None
        for count in [2,3,2,3]:
            rendered = {'Sports-EN':'#EXTM3U\n','local':base,'all':base}
            def parse(text):
                for i in [0]+list(range(count)):
                    yield 'ABC','https://example.org/'+str(i),'#EXTINF:-1 tvg-id="ABC.us"',''
            select_english(rendered,[('test','Sports-EN','data')],parse,categories)
            self.assertEqual(rendered['local'],base)
            self.assertEqual(rendered['all'].count(',ABC'),3 if count==3 else 0)
            assign_ids(rendered,categories,registry)
            if count==3:
                first = first or rendered['Sports-EN']
                self.assertEqual(first,rendered['Sports-EN'])
