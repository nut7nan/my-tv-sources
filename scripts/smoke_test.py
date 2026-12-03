"""Small public test fixture; no video files are retained."""
import asyncio, json
from validate import parse, probe
from safe_proxy import SafeProxy

async def main():
    samples=[('Mux public HLS test','https://test-streams.mux.dev/x36xhzz/url_2/193039199_mp4_h264_aac_ld_7.m3u8',True),('Invalid public URL','https://example.com/not-a-live-stream.m3u8',False)]
    results=[]
    with SafeProxy() as proxy:
        for name,url,expected in samples:
            e=next(parse('#EXTM3U\n#EXTINF:-1,'+name+'\n'+url+'\n','smoke'))
            r=await probe(e,proxy)
            results.append({'sample':name,'expected':expected,**r})
    print(json.dumps(results,indent=2))
    assert results[0]['success'], 'Known public test stream did not decode; do not run full detection'
    assert not results[1]['success'], 'Invalid stream incorrectly passed'

if __name__=='__main__':asyncio.run(main())
