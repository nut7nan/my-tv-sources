"""Decode public playlist entries without modifying source playlists."""
import argparse, asyncio, hashlib, json, os, re, socket, time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl
from safe_proxy import SafeProxy, headers_safe

def public_entry(entry):
    try:
        p=urlsplit(entry['url'])
        if p.scheme not in ('http','https') or p.username or p.password:return False
        if any(re.search(r'token|secret|auth|password|signature|api.?key|credential',k,re.I) for k,v in parse_qsl(p.query)):return False
        for line in entry.get('records',[]):
            if line.startswith('#KODIPROP:'):return False
            if line.startswith('#EXTVLCOPT:') and not re.match(r'#EXTVLCOPT:http-(?:user-agent|referrer)=',line):return False
            for value in re.findall(r'[\"=](https?://[^\"\s]+)',line):
                if any(re.search(r'token|secret|auth|password|signature|api.?key|credential',k,re.I) for k,v in parse_qsl(urlsplit(value).query)):return False
        headers_safe(entry['headers'])
        return True
    except (ValueError,TypeError):return False

def parse(text, category):
    pending=[]; headers={}
    for line in text.lstrip('\ufeff').splitlines():
        line=line.strip()
        if line.startswith('#EXTINF:'): pending=[line]; headers={}
        elif pending and line.startswith('#'):
            pending.append(line)
            if line.startswith('#EXTVLCOPT:') and '=' in line:
                k,v=line.split(':',1)[1].split('=',1)
                if k in ('http-user-agent','http-referrer'): headers[{'http-user-agent':'User-Agent','http-referrer':'Referer'}[k]]=v
            if line.startswith('#EXTHTTP:'):
                headers.update(json.loads(line.split(':',1)[1]))
        elif pending and line:
            url=line
            if '|' in url:
                from urllib.parse import parse_qsl
                url, opts=url.split('|',1); headers.update(dict(parse_qsl(opts)))
            quoted=False; name=''
            for index,char in enumerate(pending[0]):
                if char=='\"':quoted=not quoted
                elif char==',' and not quoted:
                    name=pending[0][index+1:].strip();break
            actual_category=category
            if category=='all':
                m=re.search(r'group-title="([^"]+)"',pending[0]);actual_category=m[1] if m else 'other'
            actual_category=re.sub(r'[^\w\-]','_',actual_category)[:100] or 'other'
            ident=hashlib.sha256(json.dumps([url,sorted((k.lower(),v) for k,v in headers.items())],ensure_ascii=False).encode()).hexdigest()
            yield dict(id=ident,name=name,url=url,headers=headers.copy(),category=actual_category,records=pending+[line],excluded=bool(re.search(r'Geo-blocked|Not 24/7',' '.join(pending),re.I)))
            pending=[];headers={}

async def probe(entry,proxy):
    started=time.monotonic(); frames=0; media=0.; first=None; stderr=[]
    result={'checked_at':datetime.now(timezone.utc).isoformat(),'success':False,'frames':0,'first_frame_seconds':None,'resolution':None,'codec':None,'decoded_seconds':0}
    if entry['excluded']: return dict(result,reason='excluded_geo_or_schedule')
    if not public_entry(entry):return dict(result,reason='private_or_unsupported_request')
    if urlsplit(entry['url']).scheme not in ('http','https'):return dict(result,reason='unsupported_protocol')
    process=None
    try:
        url=proxy.url(entry['url'],entry['headers'])
        process=await asyncio.create_subprocess_exec('ffmpeg','-nostdin','-hide_banner','-loglevel','info','-xerror','-rw_timeout','5000000','-format_whitelist','hls,mpegts,mov,aac,mp3','-protocol_whitelist','http,tcp,crypto','-i',url,'-map','0:v:0','-an','-t','7.2','-progress','pipe:1','-stats_period','0.1','-f','null','-',stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
        async def errors():
            while True:
                b=await process.stderr.readline()
                if not b:break
                line=b.decode(errors='replace')
                if len(stderr)<100 or 'Video:' in line:stderr.append(line)
        errtask=asyncio.create_task(errors())
        while True:
            elapsed=time.monotonic()-started
            deadline=15-elapsed if first is not None else min(8-elapsed,15-elapsed)
            if deadline<=0:raise asyncio.TimeoutError()
            b=await asyncio.wait_for(process.stdout.readline(),deadline)
            if not b:break
            k,_,v=b.decode(errors='replace').strip().partition('=')
            if k=='frame':
                frames=int(v)
                if frames>0 and first is None:first=time.monotonic()-started
            if k=='out_time_us':
                try:media=int(v)/1000000
                except ValueError:pass
        code=await asyncio.wait_for(process.wait(),max(.01,15-(time.monotonic()-started)))
        await errtask
        info=''.join(stderr); codec=re.search(r'Video:\s*([^ ,]+)',info); resolution=re.search(r'\b(\d{2,5}x\d{2,5})\b',info)
        ok=code==0 and frames>0 and media>=7 and first is not None and first<=8
        result.update(success=ok,reason='ok' if ok else ('http_denied' if re.search(r'401|403|Forbidden|Unauthorized',info,re.I) else 'no_video' if 'does not contain any stream' in info else 'decode_incomplete_or_error'),codec=codec[1] if codec else None,resolution=resolution[1] if resolution else None,first_frame_seconds=round(first,3) if first is not None else None,frames=frames,decoded_seconds=media)
    except asyncio.TimeoutError:result['reason']='first_frame_timeout' if first is None else 'total_timeout'
    except Exception:result['reason']='network_or_decoder_error'
    finally:
        if process and process.returncode is None:process.kill();await process.wait()
        if 'errtask' in locals() and not errtask.done():errtask.cancel();await asyncio.gather(errtask,return_exceptions=True)
    return result

async def run(args):
    reportdir=Path('validation-reports'); reportdir.mkdir(exist_ok=True)
    statepath=reportdir/'state.json'
    previous=json.loads(statepath.read_text()) if statepath.exists() else {}
    entries=[]
    paths=sorted(Path('playlists').glob('*.m3u'))
    categorized=[p for p in paths if p.stem!='all']
    for path in categorized or paths:entries.extend(parse(path.read_text(encoding='utf-8-sig'),path.stem))
    represented={(e['id'],e['name']) for e in entries}
    if categorized:
        for path in paths:
            if path.stem=='all':
                for e in parse(path.read_text(encoding='utf-8-sig'),'all'):
                    if (e['id'],e['name']) not in represented:entries.append(e)
    external=Path('config/validation.json')
    if external.exists():
        with SafeProxy() as relay:
            for source in json.loads(external.read_text(encoding='utf-8')).get('external_sources',[]):
                conn,response,_=relay.fetch(source['url'],headers_safe(source.get('headers',{})))
                try:
                    data=response.read(2000001)
                    if len(data)>2000000:raise ValueError('external subscription exceeds 2MB')
                    entries.extend(parse(data.decode('utf-8-sig'),source.get('category','external')))
                finally:
                    conn.close();conn.gate.release()
                    with relay.lock:relay.connections.discard(conn)
    unique={e['id']:dict(e) for e in entries}; selected=list(unique.values())
    for ident in unique:
        unique[ident]['excluded']=all(e['excluded'] for e in entries if e['id']==ident)
    if args.mode=='valid':selected=[e for e in selected if previous.get(e['id'],{}).get('success')]
    if args.mode=='incremental':selected=[e for e in selected if e['id'] not in previous or (previous[e['id']].get('success') and (not previous[e['id']].get('codec') or not previous[e['id']].get('resolution')))]
    if args.mode=='sample':selected=selected[:args.sample_size]
    state={k:v for k,v in previous.items() if k in unique}; sem=asyncio.Semaphore(8); domains={}
    with SafeProxy() as proxy:
        async def check(e):
            domain=urlsplit(e['url']).hostname or ''; lock=domains.setdefault(domain,asyncio.Semaphore(2))
            for attempt in range(3):
                if attempt:await asyncio.sleep(60)
                async with lock,sem:
                    with proxy.session() as attempt_proxy:r=await probe(e,attempt_proxy)
                if r['success'] or e['excluded'] or r['reason'] in ('unsupported_protocol','private_or_unsupported_request'):break
            r['attempts']=attempt+1;state[e['id']]=r
        # Queue bounded-network probes; delayed retries never occupy worker slots.
        tasks=[asyncio.create_task(check(e)) for e in selected]
        try:
            for completed,task in enumerate(asyncio.as_completed(tasks),1):
                await task
                if completed%128==0 or completed==len(tasks):
                    progress={'mode':args.mode,'completed':completed,'total':len(selected),'published':False}
                    (reportdir/'progress.json').write_text(json.dumps(progress),encoding='utf-8')
                    print(json.dumps(progress),flush=True)
        finally:
            for task in tasks:
                if not task.done():task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
    tested_ids={e['id'] for e in selected}
    for ident,r in state.items():r['reused_previous_result']=ident not in tested_ids
    success={k for k,v in state.items() if v.get('success') and public_entry(unique[k])}; categories=Counter(e['category'] for e in entries if e['id'] in success and not e['excluded'])
    now=datetime.now(timezone.utc).isoformat()
    for category in {e['category'] for e in entries}:categories.setdefault(category,0)
    report={'time':now,'node':socket.gethostname(),'network_scope':'GitHub Actions node only; not mainland China playback','mode':args.mode,'original_channels':len({e['name'] for e in entries}),'original_lines':len(entries),'unique_lines':len(unique),'tested':len(selected),'success':len(success),'failed':sum(not v.get('success') for v in state.values()),'success_rate':len(success)/len(unique) if unique else 0,'categories':dict(categories),'new':sum(k not in previous for k in state),'recovered':sum(k in previous and not previous[k].get('success') for k in success),'lost':sum(bool(previous.get(k,{}).get('success')) and not v.get('success') for k,v in state.items()),'failure_reasons':dict(Counter(v.get('reason') for v in state.values() if not v.get('success'))),'details':{k:{**v,'channels':sorted({e['name'] for e in entries if e['id']==k}),'categories':sorted({e['category'] for e in entries if e['id']==k})} for k,v in state.items()},'published':False}
    if success and args.mode!='sample':
        output=Path('validated');output.mkdir(exist_ok=True);combined=[]
        for category in sorted({e['category'] for e in entries}):
            lines=[]
            for e in entries:
                if e['category']==category and e['id'] in success and not e['excluded']:lines.extend(e['records'])
            (output/(category+'.m3u.tmp')).write_text('\n'.join(['#EXTM3U']+lines)+'\n',encoding='utf-8');combined.extend(lines)
        (output/'all.m3u.tmp').write_text('\n'.join(['#EXTM3U']+combined)+'\n',encoding='utf-8')
        for p in output.glob('*.m3u.tmp'):os.replace(p,p.with_suffix(''))
        if 'Music-EN' not in categories:
            (output/'Music-EN.m3u').unlink(missing_ok=True)
        report['published']=True
    if args.mode=='sample':
        (reportdir/'sample.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({k:v for k,v in report.items() if k!='details'},ensure_ascii=False))
        return
    for path,data in [(statepath,state),(reportdir/'latest.json',report)]:
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');os.replace(tmp,path)
    summary=['# 直播源播放检测报告','','**仅代表 GitHub Actions 节点网络，不代表中国大陆网络播放结果。**','',f"- 检测时间（UTC）：{now}",f"- 检测节点：{report['node']}",f"- 模式：{args.mode}",f"- 原始频道：{report['original_channels']}；原始线路：{len(entries)}；去重请求：{len(unique)}",f"- 本轮检测：{len(selected)}；有效：{len(success)}；失败：{report['failed']}；有效率：{report['success_rate']:.2%}",f"- 新增：{report['new']}；恢复：{report['recovered']}；失效：{report['lost']}",f"- 是否发布有效列表：{report['published']}（未发布时保留原有效版本）",'', '| 分类 | 有效线路 |','|---|---:|']
    summary.extend(f'| {category} | {count} |' for category,count in sorted(categories.items()))
    summary+=['','## 失败原因','','| 原因 | 数量 |','|---|---:|']
    summary.extend(f'| {reason} | {count} |' for reason,count in report['failure_reasons'].items())
    summary+=['','详情见 latest.json；每条记录注明实际检查时间及是否复用了上次结果。','有效总表：[all.m3u](https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/validated/all.m3u)']
    (reportdir/'latest.md').write_text('\n'.join(summary)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='details'},ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--mode',choices=['full','valid','incremental','sample'],default='full');parser.add_argument('--sample-size',type=int,default=4)
    asyncio.run(run(parser.parse_args()))
