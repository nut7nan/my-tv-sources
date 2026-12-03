"""Small public test fixture; no video files are retained."""
import asyncio, json
from urllib.parse import urljoin
from validate import parse, probe
from safe_proxy import SafeProxy

async def main():
    samples=[('Mux public HLS test','https://test-streams.mux.dev/x36xhzz/url_2/193039199_mp4_h264_aac_ld_7.m3u8',True),('Invalid public URL','https://example.com/not-a-live-stream.m3u8',False)]
    results=[]
    with SafeProxy() as proxy:
        conn,response,base=proxy.fetch(samples[0][1],{})
        try:
            playlist=response.read(20000)
            if not playlist.startswith(b'#EXTM3U'):raise ValueError('Expected text test playlist')
            segment=next(line for line in playlist.decode().splitlines() if line and not line.startswith('#'))
            samples.append(('Mux direct TS test',urljoin(base,segment),True))
        finally:
            conn.close();conn.gate.release()
            with proxy.lock:proxy.connections.discard(conn)
        for name,url,expected in samples:
            e=next(parse('#EXTM3U\n#EXTINF:-1,'+name+'\n'+url+'\n','smoke'))
            r=await probe(e,proxy)
            results.append({'sample':name,'expected':expected,**r})
    print(json.dumps(results,indent=2))
    assert results[0]['success'], 'Known public test stream did not decode; do not run full detection'
    assert not results[1]['success'], 'Invalid stream incorrectly passed'
    assert results[2]['success'], 'Direct TS incorrectly failed'

if __name__=='__main__':asyncio.run(main())
