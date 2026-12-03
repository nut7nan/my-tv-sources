"""Loopback HLS/media relay. Every outbound connection is pinned to vetted public DNS."""
import http.client
import http.server
import ipaddress
import re
import secrets
import socket
import ssl
import threading
import json
import subprocess
import sys
import time
from collections import defaultdict
from urllib.parse import urlsplit, urljoin

_dns_lock = threading.Lock()
_dns_cache = {}

def resolve_ips(host, port):
    """Bound DNS to a killable child rather than leaking blocked resolver threads."""
    cache_key = (host, port)
    with _dns_lock:
        cached = _dns_cache.get(cache_key)
        if cached and time.monotonic() - cached[0] < 30: return cached[1]
    script = 'import socket,json,sys;print(json.dumps(list(dict.fromkeys(x[4][0] for x in socket.getaddrinfo(sys.argv[1],int(sys.argv[2]),type=socket.SOCK_STREAM)))))'
    result = subprocess.run([sys.executable, '-c', script, host, str(port)], capture_output=True, timeout=5, check=True)
    ips = json.loads(result.stdout)
    with _dns_lock: _dns_cache[cache_key] = (time.monotonic(), ips)
    return ips


def vetted(url):
    p = urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
        raise ValueError('unsupported or credential-bearing URL')
    port = p.port or (443 if p.scheme == 'https' else 80)
    ips = resolve_ips(p.hostname, port)
    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
        raise ValueError('non-public destination')
    return p, port, ips[0]


class PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, port, ip, secure):
        super().__init__(host, port, timeout=5)
        self.ip, self.secure = ip, secure

    def connect(self):
        sock = socket.create_connection((self.ip, self.port), timeout=5)
        try:
            self.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.host) if self.secure else sock
        except BaseException:
            sock.close()
            raise


def headers_safe(headers):
    allowed = {'user-agent': 'User-Agent', 'referer': 'Referer', 'origin': 'Origin', 'accept': 'Accept'}
    result = {}
    for k, v in headers.items():
        if k.lower() not in allowed or '\r' in v or '\n' in v:
            raise ValueError('private or unsupported request header')
        result[allowed[k.lower()]] = v
    return result


class SafeProxy:
    _domain_lock = threading.Lock()
    _domain_gates = defaultdict(lambda: threading.BoundedSemaphore(2))

    def __init__(self):
        self.targets = {}
        self.lock = threading.Lock()
        self.connections = set()
        self.clients = set()
        self.domains = self._domain_gates
        self.closed = False

    def session(self):
        """Isolated probe relay; leaving context aborts all its upstream sockets."""
        return SafeProxy()

    @staticmethod
    def abort(conn):
        response = getattr(conn, 'active_response', None)
        response_socket = getattr(getattr(getattr(response, 'fp', None), 'raw', None), '_sock', None)
        sockets = {s for s in (conn.sock, getattr(conn, 'active_socket', None), response_socket) if s is not None}
        for sock in sockets:
            try: sock.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        conn.close()

    def url(self, original_url, headers=None):
        p = urlsplit(original_url)
        if p.scheme not in ('http', 'https') or p.username or p.password:
            raise ValueError('unsupported URL')
        clean = headers_safe(headers or {})
        token = secrets.token_hex(24)
        with self.lock:
            self.targets[token] = (original_url, clean)
        suffix=re.search(r'\.(ts|m4s|mp4|aac|mp3|m3u8)$',p.path,re.I)
        return 'http://127.0.0.1:%d/%s.%s' % (self.server.server_port,token,suffix[1] if suffix else 'ts')

    def rewrite(self, text, base, headers):
        if not text.lstrip('\ufeff').startswith('#EXTM3U'):
            raise ValueError('invalid playlist')
        out = []
        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith('#'):
                line = self.url(urljoin(base, line.strip()), headers)
            elif line.startswith('#'):
                line = re.sub(r'\bURI\s*=\s*"([^"]+)"', lambda m: 'URI="'+self.url(urljoin(base,m[1]),headers)+'"', line, flags=re.I)
                if re.search(r'\bURI\s*=\s*[^"\s]', line, re.I):
                    raise ValueError('unsupported playlist URI')
            out.append(line)
        return ('\n'.join(out)+'\n').encode()

    def fetch(self, url, headers):
        for _ in range(6):
            p, port, ip = vetted(url)
            if self.closed: raise ValueError('relay closed')
            with self._domain_lock: gate = self.domains[p.hostname.lower()]
            if not gate.acquire(timeout=5): raise TimeoutError('domain concurrency limit')
            conn = PinnedHTTP(p.hostname, port, ip, p.scheme == 'https')
            conn.gate = gate
            with self.lock: self.connections.add(conn)
            try:
                conn.request('GET', (p.path or '/')+('?' + p.query if p.query else ''), headers=headers)
                # HTTP/1.0 getresponse() can detach conn.sock while response owns it.
                conn.active_socket = conn.sock
                response = conn.getresponse()
                conn.active_response = response
                if response.status in (301,302,303,307,308):
                    location = response.getheader('Location')
                    if not location: raise ValueError('redirect missing location')
                    url = urljoin(url, location)
                    conn.close()
                    gate.release()
                    with self.lock: self.connections.discard(conn)
                    continue
                if response.status != 200: raise ValueError('upstream HTTP failure')
                return conn, response, url
            except BaseException:
                conn.close()
                gate.release()
                with self.lock: self.connections.discard(conn)
                raise
        raise ValueError('too many redirects')

    def __enter__(self):
        owner = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                conn = None
                with owner.lock: owner.clients.add(self.connection)
                try:
                    with owner.lock: target = owner.targets.get(self.path.lstrip('/').split('.',1)[0])
                    if not target: self.send_error(404); return
                    url, headers = target
                    conn, response, final = owner.fetch(url, headers)
                    first = response.read(4096)
                    content_type = response.getheader('Content-Type', '')
                    if first.lstrip(b'\xef\xbb\xbf\r\n ').startswith(b'#EXTM3U'):
                        data = first + response.read(2_000_001)
                        if len(data) > 2_000_000: raise ValueError('playlist too large')
                        data = owner.rewrite(data.decode('utf-8-sig'), final, headers)
                        self.send_response(200); self.send_header('Content-Type','application/vnd.apple.mpegurl')
                        self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
                    else:
                        if b'<MPD' in first or 'dash+xml' in content_type or first.lstrip().startswith(b'<'):
                            raise ValueError('unsupported manifest')
                        self.send_response(200); self.send_header('Content-Type','application/octet-stream'); self.end_headers()
                        self.wfile.write(first)
                        while True:
                            chunk = response.read(65536)
                            if not chunk: break
                            self.wfile.write(chunk)
                except Exception:
                    self.close_connection = True
                finally:
                    with owner.lock: owner.clients.discard(self.connection)
                    if conn:
                        if getattr(conn, 'active_response', None): conn.active_response.close()
                        conn.close()
                        conn.gate.release()
                        with owner.lock: owner.connections.discard(conn)
        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
        self.server = Server(('127.0.0.1',0), Handler)
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.05), daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.closed = True
        with self.lock: connections = list(self.connections)
        for conn in connections: self.abort(conn)
        with self.lock: clients = list(self.clients)
        for client in clients:
            try: client.shutdown(socket.SHUT_RDWR)
            except OSError: pass
            client.close()
        self.server.shutdown(); self.server.server_close()
        self.thread.join(timeout=6)
