import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
import unittest
import http.server, threading, time, urllib.request
from urllib.parse import urlsplit
from unittest.mock import patch
from safe_proxy import vetted, headers_safe, SafeProxy

class SecurityTests(unittest.TestCase):
    def test_private_dns(self):
        for ip in ['127.0.0.1','10.0.0.1','169.254.169.254','::1','192.168.0.1','100.64.0.1','224.0.0.1','ff02::1','2002:0a00:0001::1']:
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
    def test_http10_detached_response_cancelled(self):
        release=threading.Event(); connected=threading.Event()
        class Endless(http.server.BaseHTTPRequestHandler):
            protocol_version='HTTP/1.0'
            def log_message(self,*args):pass
            def do_GET(self):
                self.send_response(200);self.end_headers()
                self.wfile.write(b'x'*4096);self.wfile.flush()
                connected.set();release.wait(4)
        upstream=http.server.ThreadingHTTPServer(('127.0.0.1',0),Endless)
        upstream.daemon_threads=True
        thread=threading.Thread(target=upstream.serve_forever,daemon=True);thread.start()
        proxy=SafeProxy();proxy.__enter__()
        try:
            target='http://fixture.example:%d/live'%upstream.server_port
            with patch('safe_proxy.vetted',return_value=(urlsplit(target),upstream.server_port,'127.0.0.1')):
                result=[]
                def consume():
                    try:
                        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                        with opener.open(proxy.url(target),timeout=3) as response:response.read()
                    except Exception as error:result.append(type(error).__name__)
                    result.append(True)
                reader=threading.Thread(target=consume);reader.start()
                self.assertTrue(connected.wait(2))
                time.sleep(.05)
                started=time.monotonic();proxy.__exit__()
                reader.join(1)
                self.assertFalse(reader.is_alive())
                self.assertLess(time.monotonic()-started,5.5)
                self.assertTrue(result)
        finally:
            release.set();upstream.shutdown();upstream.server_close();thread.join()

if __name__=='__main__': unittest.main()
