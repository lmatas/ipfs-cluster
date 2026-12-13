import json, statistics, re
from pathlib import Path
from datetime import datetime
def rows(name):
    lines=[json.loads(line) for line in Path(name+'.jsonl').read_text().splitlines() if line.startswith('{')]
    assert lines[-1]['tag']=='verified', lines[-1]
    result=[row for row in lines if row['tag']=='sample']
    assert len(result)==30 and lines[-1]['full']==30
    assert lines[-1]['added']==result[-1]['count'] and not lines[-1]['missing'] and not lines[-1]['extras']
    final=next(row for row in lines if row['tag']=='after_gc')
    starts=[]
    for line in (Path(name)/'events.log').read_text().splitlines():
        if 'Restarting pin operation for ' in line:
            now=datetime.fromisoformat(line.split()[0].replace('Z','+00:00')).timestamp()
            if not starts or now-starts[-1]>4: starts.append(now)
    assert len(starts)==30
    assert all(row['last']<row['t'] and row['count']>(result[i-1]['count'] if i else 0) for i,row in enumerate(result))
    for i, row in enumerate(result,1):
        trace=(Path(name)/f'stacks-{i}.txt').read_text()
        expected=i if name.startswith('base') else 0
        assert row['blocked']==row['listings']==expected and len(re.findall(r'^goroutine \d+ \[',trace,re.M))==expected*2
    assert final['blocked']==final['listings']==(30 if name.startswith('base') else 0)
    active=sum(row['last']-start for row,start in zip(result,starts))
    effective=60*result[-2]['count']/(starts[-1]-starts[0])
    return dict(pins=result[-1]['count'],effective=effective,active=60*result[-1]['count']/active,cpu=result[-1]['cpu'],gc=result[-1]['ngc'],peak=lines[-1]['peak'],heap_after_gc=final['heap'],rss_after_gc=final['VmRSS'],blocked=final['blocked']+final['listings'],
        rss_by_block=[round(statistics.median(r['VmRSS'] for r in result[i:i+5]),2) for i in range(0,30,5)],
        rss_samples=[round(r['VmRSS'],2) for r in result])
base,fix=map(rows,('base30','fix30'))
print(json.dumps(dict(baseline=base,patched=fix,delta_pct={k:100*(fix[k]/base[k]-1) for k in ('effective','active','peak','cpu','heap_after_gc')}),indent=2))
