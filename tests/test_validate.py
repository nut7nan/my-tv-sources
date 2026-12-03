import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from validate import parse, public_entry

class Parsing(unittest.TestCase):
    def test_metadata_and_headers(self):
        text='#EXTM3U\n#EXTINF:-1 tvg-id="id" tvg-logo="logo" group-title="News",A\n#EXTVLCOPT:http-user-agent=Player\nhttps://example.org/a\n'
        entry=list(parse(text,'all'))[0]
        self.assertEqual(entry['category'],'News')
        self.assertEqual(entry['headers'],{'User-Agent':'Player'})
        self.assertIn('tvg-id="id"',entry['records'][0])
    def test_configuration_is_part_of_identity(self):
        a=list(parse('#EXTINF:-1,A\nhttps://example.org/a\n','x'))[0]
        b=list(parse('#EXTINF:-1,A\n#EXTVLCOPT:http-user-agent=P\nhttps://example.org/a\n','x'))[0]
        self.assertNotEqual(a['id'],b['id'])
    def test_secret_urls_and_headers_rejected(self):
        for url,headers in [('https://example.org/a?token=secret',{}),('https://example.org/a',{'Authorization':'Bearer secret'})]:
            self.assertFalse(public_entry({'url':url,'headers':headers}))
    def test_public_request_preserved(self):
        self.assertTrue(public_entry({'url':'https://example.org/live?channel=1','headers':{'Referer':'https://example.org/'}}))

if __name__=='__main__':unittest.main()
