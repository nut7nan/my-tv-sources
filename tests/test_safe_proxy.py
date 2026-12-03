import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import unittest
from unittest.mock import patch
from safe_proxy import vetted, headers_safe, SafeProxy

class SecurityTests(unittest.TestCase):
    def test_private_dns(self):
        for ip in ['127.0.0.1','10.0.0.1','169.254.169.254','::1','192.168.0.1','100.64.0.1']:
            with patch('safe_proxy.resolve_ips',return_value=[ip]):
                with self.assertRaises(ValueError): vetted('http://example.com/live')
    def test_mixed_dns(self):
        with patch('safe_proxy.resolve_ips',return_value=['8.8.8.8','10.0.0.1']):
            with self.assertRaises(ValueError): vetted('http://example.com/live')
    def test_private_headers(self):
        for k in ['Authorization','Cookie','X-Api-Key']:
            with self.assertRaises(ValueError): headers_safe({k:'secret'})
    def test_rewrite(self):
        with SafeProxy() as proxy:
            text=proxy.rewrite('#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\nsegment.ts\n','https://example.com/live/index',{})
            self.assertEqual(text.count(b'http://127.0.0.1:'),2)
            self.assertNotIn(b'URI="key"',text)
    def test_bad_protocol(self):
        with self.assertRaises(ValueError): vetted('file:///etc/passwd')

if __name__=='__main__': unittest.main()
