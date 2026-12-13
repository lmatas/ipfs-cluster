import datetime as dt, json, os, re, sys, time, subprocess as sp, threading, urllib.request as ur, statistics as stats
from pathlib import Path
from collections import Counter
os.umask(0o077)
P=Path.cwd()
label,limit=sys.argv[1:3]
assert label.isalnum()
network='recover30-'+label
k=network+'k'
c=network+'c'
out=P/label
out.mkdir()
def cmd(*args,timeout=45):
    return sp.check_output(args,timeout=timeout,text=True).strip()
def docker(*args,**kw):
    return cmd('docker',*args,**kw)
def emit(tag,**kw):
    print(json.dumps(dict(time=dt.datetime.now(dt.timezone.utc).isoformat(),tag=tag,**kw)),flush=True)
def get(path):
    with ur.urlopen(url+path,timeout=3) as resp:
        return resp.read().decode()
def mem():
    a=dict(l.split()[:2] for l in Path('/proc/meminfo').read_text().splitlines())
    return int(a['MemAvailable:'])//1024
def stats_of(pid):
    return {l.split(':')[0]:int(l.split()[1])/1024 for l in Path('/proc',pid,'status').read_text().splitlines() if l.startswith(('VmRSS:', 'VmSwap:', 'VmHWM:'))}
def getpid(name):
    return docker('inspect','--format','{{.State.Pid}}',name)
def cpu(pid):
    vals=Path('/proc',pid,'stat').read_text().split()
    return (int(vals[13])+int(vals[14]))/os.sysconf('SC_CLK_TCK')
def pinset():
    return set(docker('exec',k,'ipfs','pin','ls','--type=recursive','-q','--stream',timeout=50).splitlines())
def stacks(idx):
    x=get('/debug/pprof/goroutine?debug=2')
    blocks=[a for a in x.split('\n\n') if 'stateless.(*Tracker).StatusAll' in a or 'dsstate.(*State).List' in a]
    (out/f'stacks-{idx}.txt').write_text('\n\n'.join(blocks))
    return dict(blocked=sum('stateless.(*Tracker).StatusAll(' in b and 'stateless.(*Tracker).RecoverAll.func1' in b for b in blocks),listings=sum('dsstate.(*State).List(' in b for b in blocks),goroutines=x.count('goroutine ')-x.count(' in goroutine '))
def profile(idx,force=False):
    x=get('/debug/pprof/heap?debug=1'+('&gc=1' if force else ''))
    (out/f'heap-{idx}.txt').write_text(x)
    return sum(int(a.split(': ')[1].split()[0]) for a in x.split('\n\n') if re.match(r'^\d+: \d+',a) and 'stateless.(*Tracker).StatusAll' in a)
def readmem():
    a=json.loads(get('/debug/vars'))['memstats']
    return dict(managed=(a['Sys']-a['HeapReleased'])/2**20,heap=a['HeapAlloc']/2**20,ngc=a['NumGC'],gcCPU=a['GCCPUFraction'],nextgc=a['NextGC']/2**20)
assert mem()>1900
assert not (P/'kubobase/repo.lock').exists()
for path in ('kubobase','seed'):
    cmd('cp','-a','--reflink=auto',str(P/path),str(out/path))
base=set((P/'data/base.txt').read_text().splitlines())
pending={json.loads(l)['cid'] for l in (P/'data/state.ndjson').read_text().splitlines()}
assert len(base)==40000 and len(pending)==12000
docker('network','create','--internal',network)
containers=[]
def launch(name,net,cap,*args):
    containers.append(docker('run','-d','--name',name,'--user',str(os.getuid()),'--network',net,'--restart=no','--memory',cap,'--memory-swap',cap,'--cpus','2','--no-healthcheck',*args))
try:
    launch(k,network,'768m','-v',str(out/'kubobase')+':/lab','-e','IPFS_PATH=/lab','--entrypoint','ipfs','c11759f51eca','daemon')
    for _ in range(60):
        if 'Daemon is ready' in sp.run(['docker','logs','--tail','60',k],stdout=sp.PIPE,stderr=sp.STDOUT,text=True).stdout: break
        time.sleep(.5)
    initial=pinset()
    emit('baseline',count=len(initial),missing=len(base-initial),extra=len(initial-base))
    assert base<=initial and not initial&pending and len(initial)<=40002
    base=initial
    ip=docker('inspect','--format','{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}',k)
    url='http://'+ip+':8888'
    opts=[] if limit=='off' else ['-e','GOMEMLIMIT='+limit]
    if label.startswith('fix'):
        opts.extend(['-v',str(P/'build-bin/ipfs-cluster-service')+':/usr/local/bin/ipfs-cluster-service:ro'])
    emit('start',pre=len(base),pending=len(pending),limit=limit)
    start=time.time()
    launch(c,'container:'+k,'896m','-v',str(out/'seed')+':/lab',*opts,'--entrypoint','ipfs-cluster-service','a83266c524f1','-c','/lab','daemon')
    cp=getpid(c);kp=getpid(k)
    full=[];success={};attempt=[];failed=[];samples=[];snap=[]
    def follow():
        with sp.Popen(['docker','logs','-f','--timestamps',c],stdout=sp.PIPE,stderr=sp.STDOUT,text=True) as f, (out/'events.log').open('w') as dst:
            for l in f.stdout:
                if not any(w in l for w in ('RecoverAll error','IPFS Pin request','Restarting pin operation','ERROR','FATAL')):continue
                dst.write(l)
                stamp=dt.datetime.fromisoformat(l.split()[0].replace('Z','+00:00')).timestamp()
                if 'RecoverAll error' in l and 'pintracker' in l:full.append(stamp)
                if 'Restarting pin operation for ' in l:attempt.append(stamp)
                if 'IPFS Pin request succeeded: ' in l:success[l.split('succeeded: ')[1].strip()]=stamp
                if 'IPFS Pin request failed' in l:failed.append(stamp)
    threading.Thread(target=follow,daemon=True).start()
    while time.time()-start<390:
        a=mem()
        if a<850:raise RuntimeError('low host memory')
        try: d=readmem()
        except (OSError,ValueError,KeyError):
            if time.time()-start>18:raise
            time.sleep(.1);continue
        row=dict(t=time.time(),cpu=cpu(cp),kcpu=cpu(kp),count=len(success),available=a,**stats_of(cp),**d)
        samples.append(row)
        if len(samples)==1:
            (out/'metrics.txt').write_text(get('/metrics'))
            emit('online',**row)
        idx=len(full)
        if idx>len(snap) and time.time()-full[-1]>4.4:
            assert idx==len(snap)+1
            r=dict(i=idx,attempts=len(attempt),full=full[-1],last=max(success.values(),default=0),errors=len(failed),**row,**stacks(idx))
            snap.append(r)
            emit('sample',**r)
            if idx in (1,5,10,15,20,25,30):profile(idx)
            if idx==30:
                for n in range(2):profile('gc'+str(n),True)
                emit('after_gc',**readmem(),**stacks('final'),**stats_of(cp))
                break
        time.sleep(.18)
    (out/'series.json').write_text(json.dumps(samples))
    (out/'rounds.json').write_text(json.dumps(snap))
    (out/'pins.json').write_text(json.dumps(success))
    assert len(snap)==30 and not failed and set(success)<=pending
    docker('stop','-t','10',c)
    actual=pinset()
    emit('verified',added=len(actual-base),missing=len((base|set(success))-actual),extras=len(actual-(base|set(success))),peak=max(a['VmHWM'] for a in samples),full=len(full))
    assert actual==base|set(success)
    if label.startswith('fix'):
        assert all(not r['blocked'] and not r['listings'] for r in snap)

finally:
    for cid in reversed(containers):
        for act in (['logs','--tail','30'],['rm','-fv']):
            r=sp.run(['docker',*act,cid],capture_output=True,text=True)
            if act[0]=='logs':(out/(cid[:10]+'.log')).write_text(r.stdout+r.stderr)
    sp.run(['docker','network','rm',network],capture_output=True)
