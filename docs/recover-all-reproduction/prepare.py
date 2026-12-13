from pathlib import Path
import base64, hashlib, json
def varint(x):
    return bytes([x]) if x < 128 else bytes([128 | (x & 127)]) + varint(x >> 7)

def car(file, roots, records):
    header = b'\xa2\x65roots\x99' + len(roots).to_bytes(2,'big') + b''.join(b'\xd8\x2a\x58\x25\x00' + r for r in roots) + b'\x67version\x01'
    with file.open('wb') as f:
        f.write(varint(len(header))+header)
        for cid,data in records:
            f.write(varint(len(cid)+len(data))+cid+data)
def encode(cid):
    return 'b'+base64.b32encode(cid).decode().lower().strip('=')
def record(i):
    payload=('dark-recover-lab-v1/%07d'%i).encode()
    return b'\x01\x55\x12\x20'+hashlib.sha256(payload).digest(),payload
P=Path('data');P.mkdir(exist_ok=True)
with (P/'base.txt').open('w') as f:
    for start in range(0,40000,2000):
        batch=[record(i) for i in range(start,start+2000)]
        car(P/('fixed%05d.car'%start),[r[0] for r in batch],batch)
        for c,b in batch:print(encode(c),file=f)
missing=[record(i) for i in range(40000,52000)]
car(P/'missing.car',[],missing)
with (P/'state.ndjson').open('w') as f:
    for cid,_ in missing:
        print(json.dumps(dict(cid=encode(cid),name='recovery-lab',type='pin',max_depth=-1,mode='recursive',replication_factor_max=-1,replication_factor_min=-1,timestamp='2025-01-01T00:00:00Z',metadata={'test':'gc'})),file=f)
path=Path('seed/service.json')
cfg=json.loads(path.read_text())
cfg['cluster'].update(pin_recover_interval='9s',state_sync_interval='2h')
cfg['pin_tracker']['stateless'].update(max_pin_queue_size=300,concurrent_pins=8)
cfg['observations']['metrics'].update(enable_stats=True,prometheus_endpoint='/ip4/0.0.0.0/tcp/8888',reporting_interval='1s')
path.write_text(json.dumps(cfg))
