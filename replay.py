"""Replay the archived transition, reassign WS occupancy, audit GPU timing."""
import csv,json,math
from pathlib import Path
import numpy as np
from evidence.atomic_catalog import AtomicCatalogKMC
root=Path(__file__).resolve().parent/'evidence'
def read(name):return json.loads((root/name).read_text(encoding='utf8'))
def require(ok,what):
    if not ok:raise ValueError(what)
ref=read('advance.json')
states=dict(np.load(root/'states.npz',allow_pickle=False))
events=read('catalog.json')['events']
m=AtomicCatalogKMC(states,events,ref['temperature_k'],ref['seed'])
result=m.step()
for k in ['event_id','source','target']:require(result[k]==ref[k],k)
for k in ['waiting_time_s','total_rate_hz']:require(math.isclose(result[k],ref[k],rel_tol=2e-12),k)
print(result['event_id'],result['waiting_time_s']*1e12,'ps')
bcc=read('bcc.json');box=np.diag(bcc['cell'])
for state in ('A','B0'):
    delta=states[state][:,None,:]-np.array(bcc['positions'])[None,:,:]
    delta-=box*np.rint(delta/box)
    counts=np.bincount(np.linalg.norm(delta,axis=2).argmin(axis=1),minlength=54)
    site=np.flatnonzero(counts>1)
    require(len(site)==1 and min(counts)==1 and counts[site[0]]==2,'occupancy')
    xyz=np.array(bcc['positions'][site[0]])
    print(state,site,xyz,np.floor(xyz/box*6).astype(int))
    require(site[0]==(40 if state=='A' else 26),'site')
for name in ['ni','alloy']:
    total=0.
    with (root/(name+'.csv')).open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            total+=float(row['waiting_time_s'])
            require(math.isclose(total,float(row['time_s']),rel_tol=2e-12),'clock')
    print(name,total,'s')
print('PASS replay and clock checks only')
