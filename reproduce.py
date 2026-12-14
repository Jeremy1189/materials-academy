"""Replay archived pure-W endpoints. Run from any directory with Python 3.11+."""
import csv,json,sys,math
from pathlib import Path
from statistics import mean
import numpy as np
from solver.cascade_annealing import simulate_clusters
from solver.cluster_dynamics import simulate_cd
from solver.dislocation_glide import bcc_slip_patch,sample_homogeneous_objects
from solver.dislocation_network import NetworkParameters,load_segment_kernel,sphere_obstacles,simulate_network
root=Path(__file__).resolve().parent
read=lambda name:json.loads((root/'data'/name).read_text(encoding='utf-8-sig'))
def check(a,b,label):
    np.testing.assert_allclose(a,b,rtol=1e-7,atol=1e-8,err_msg=label)
def main(mode):
    d=read('inputs.json'); ref=read('expected.json'); case=d['case']; box=case['box_a']
    out=root/'output'/mode;out.mkdir(exist_ok=True,parents=True)
    def save(key,data):
        (out/(key+'.json')).write_text(json.dumps(data,ensure_ascii=False,default=float,allow_nan=False),encoding='utf8')
    summary={}
    def verify(key,frames,expected):
        for k in ['time_s','V','I']:
            check([f[k] for f in frames],[f[k] for f in expected],key+k)
        f=frames[-1];summary[key]=[f['V'],f['I']]
        save(key,frames);print(key,len(frames),'frames V,I =',summary[key],flush=True)
    handoffs={}
    for name in ['okmc','srscd','cd']:
        history=[]
        if name=='cd':
            frames=simulate_cd(case,d['kinetics'],size_limit=160)
            objects=sample_homogeneous_objects(frames[-1]['spectrum'],box,5600)
        else:
            frames=simulate_clusters(case,d['kinetics'],name,5600,event_sink=history.append)
            objects=frames[-1]['objects']
            save(name+'_events',history)
            if frames[-1]['ledger']!=ref['runs'][name]['closed'][-1]['ledger']:raise ValueError(name+' ledger')
        verify(name,frames,ref['runs'][name]['closed'])
        handoffs[name]=sphere_obstacles(objects,case['patch'],NetworkParameters())
        if mode!='quick' and name!='cd':
            expected=ref['runs'][name]['sinks']
            times=[x['time_s'] for x in expected]
            config=dict(d['kinetics'],end_s=times[-1],frames=len(times),output_times_s=times,sink_strength_a_inv2=.001)
            verify(name+'_sinks',simulate_clusters(case,config,name,5600),expected)
    if mode!='quick':
        def pulse(model,seed):
            config=dict(d['pulse_config'],end_s=.002,frames=len(d['times']),output_times_s=d['times'],source_schedule=d['pulses'],grid=12,vacancy_voxel_walk='axial' if model=='srscd' else 'diagonal')
            return simulate_clusters(dict(box_a=box,objects=[]),config,model,seed)
        frames=pulse('srscd',8400);verify('pulse',frames,ref['pulse'])
        frame=next(x for x in frames if x['time_s']==ref['v7']['anneal_s'])
        patch=bcc_slip_patch(box,[x/2 for x in box])
        obs=sphere_obstacles(frame['objects'],patch,NetworkParameters())
        check(obs[0]['center_nm'],ref['v7']['obstacles'][0]['ddd']['center_nm'],'V7 position')
        save('obstacles',dict(**handoffs,v7=obs))
        kernel=load_segment_kernel(root/'solver/opendis.py')
        def ddd(label,obstacles,truth):
            r=simulate_network(kernel,obstacles,NetworkParameters())
            check(r['max_forward_nm'],truth,label)
            save('ddd_'+label,r);summary['ddd_'+label]=r['max_forward_nm']
            print('DDD',label,r['max_forward_nm'],flush=True)
        ddd('clean',[],ref['clean']['max_forward_nm'])
        ddd('v7',obs,ref['v7']['trajectory']['max_forward_nm'])
        rows=list(csv.DictReader((root/'data/handoff-summary.csv').open(encoding='utf-8-sig')))
        for key in ('okmc','srscd'):
            row=next(x for x in rows if x['sample']=='c1' and x['solver']==key and x['branch']=='closed' and x['stage']=='final')
            ddd(key,handoffs[key],[float(row[k]) for k in ['arm_a_max_nm','arm_b_max_nm']])
        if handoffs['cd']:raise ValueError('CD draw no longer empty')
        summary['ddd_cd']=summary['ddd_clean']
        if mode=='ensemble':
            for model,target in [('okmc',8.9375),('srscd',6.90625)]:
                terminal=[]
                for seed in range(8400,8432):
                    f=pulse(model,seed)[-1]
                    terminal.append([seed,f['V'],f['I'],f['ledger']['recombined_pairs']])
                    print(model,seed,f['V'],flush=True)
                save(model+'_32',terminal);check(mean(x[1] for x in terminal),target,model)
    save('summary',summary);print('PASS',mode,out)
if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)>1 else 'full'
    if mode not in ('quick','full','ensemble'):raise SystemExit('Use quick, full or ensemble')
    main(mode)
