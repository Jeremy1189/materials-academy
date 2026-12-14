"""Admit verified channels to the existing atomic KMC clock; no second clock."""
from pathlib import Path
import json,hashlib
import numpy as np
from .contracts import AtomicFrame,atomic_json
from .execution import collect,load_project
from .search import distances
from mlkmc.kmc.atomic_catalog import AtomicCatalogKMC

def export_catalog(project_path,search_output,output):
    summary=collect(project_path,search_output)
    if summary['missing']:raise ValueError('Cannot export an incomplete task batch')
    project,_=load_project(project_path);source=AtomicFrame.from_dict(project['frame']);search_output=Path(search_output);output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    accepted=json.loads((search_output/'events.json').read_text())['events'];states={'A':source.positions};events=[];known=[];pending=[];proofs=[]
    for record in accepted:
        proof=Path(record['proof_directory']);target=AtomicFrame.from_dict(json.loads((proof/'target.json').read_text()))
        if record['source_fingerprint']!=source.fingerprint:raise ValueError('Canonical source changed')
        p=target.positions;target_id=None
        for name,old in known:
            rms,mx=distances(p,old,source,np.arange(len(p)))
            if mx<1e-7:target_id=name;break
            if rms<.08 and mx<.30:
                pending.append({'task_id':record['task_id'],'reason':'Near known basin but different canonical coordinates; channel retained for canonicalization, not added as extra state'});target_id='pending';break
        if target_id=='pending':continue
        if target_id is None:
            target_id=f'B{len(known)}';states[target_id]=p;known.append((target_id,p));atomic_json(output/(target_id+'.json'),target.to_dict())
        prefix=f'E{len(events)//2:04d}'
        for src,dst,barrier,suffix in [('A',target_id,record['forward_barrier_ev'],'f'),(target_id,'A',record['reverse_barrier_ev'],'r')]:
            events.append({'id':prefix+suffix,'source':src,'target':dst,'barrier_ev':barrier,'prefactor_hz':record['prefactor_hz'],'accepted_for_kmc':True,'proof_directory':str(proof),'task_id':record['task_id']})
        proofs.append(str(proof))
    if not events:raise ValueError('No verified canonical channel available')
    atomic_json(output/'A.json',source.to_dict());np.savez_compressed(output/'states.npz',**states)
    atomic_json(output/'catalog.json',{'schema':'mlkmc.verified-atomic-catalog.v1','events':events,'source_frame':source.to_dict(),'project_fingerprint':summary['project_fingerprint'],
        'event_search_complete':False,'scope':'verified finite initial-state channels and their reverse events; not yet an autonomous distributed long-time controller','pending_canonicalization':pending})
    return {'states':len(states),'directed_events':len(events),'pending_canonicalization':pending,'output':str(output)}

def advance(catalog,output,temperature,seed,clock=None):
    catalog=Path(catalog).resolve();data=json.loads((catalog/'catalog.json').read_text());states=dict(np.load(catalog/'states.npz'))
    for event in data['events']:
        proof=Path(event['proof_directory']);record=json.loads((proof/'proof.json').read_text())
        if not record.get('accepted_for_kmc'):raise ValueError('Unvalidated proof')
        for item in json.loads((proof/'manifest.json').read_text())['artifacts']:
            if hashlib.sha256((proof/item['path']).read_bytes()).hexdigest()!=item['sha256']:raise ValueError('Proof changed')
        expected=record['forward_barrier_ev' if event['source']=='A' else 'reverse_barrier_ev']
        if abs(event['barrier_ev']-expected)>1e-12:raise ValueError('Rate barrier differs from proof')
        frame=AtomicFrame.from_dict(data['source_frame']);pair=dict(np.load(proof/'catalog_states.npz'))
        for state,label in [(event['source'],'A' if event['source']=='A' else 'B'),(event['target'],'B' if event['source']=='A' else 'A')]:
            if distances(states[state],pair[label],frame,np.arange(len(frame.numbers)))[1]>1e-7:raise ValueError('Catalog coordinates differ from proof')
    model=AtomicCatalogKMC(states,data['events'],temperature,seed)
    if clock is not None:
        model.time_s=float(clock['time_s']);model.steps=int(clock['steps'])
        model.rng.bit_generator.state=clock['rng_state']
    row=model.step()
    if row is None:raise ValueError('No outgoing event')
    positions=row.pop('coordinates');frame=AtomicFrame.from_dict(data['source_frame']).moved(positions);output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    atomic_json(output/'target.json',frame.to_dict());atomic_json(output/'checkpoint.json',model.checkpoint())
    if clock is not None:atomic_json(output/'input_clock.json',clock)
    row.update(temperature_k=temperature,seed=seed,catalog=str(catalog),catalog_sha256=hashlib.sha256((catalog/'catalog.json').read_bytes()).hexdigest(),target_fingerprint=frame.fingerprint,
        scope='one actual stochastic coordinate/time commit from the verified finite catalog',event_search_complete=False)
    atomic_json(output/'step.json',row);return row

def replay_step(output, *, save=True):
    output=Path(output);row=json.loads((output/'step.json').read_text());cat=Path(row['catalog'])
    if hashlib.sha256((cat/'catalog.json').read_bytes()).hexdigest()!=row['catalog_sha256']:raise ValueError('Catalog changed')
    data=json.loads((cat/'catalog.json').read_text());model=AtomicCatalogKMC(dict(np.load(cat/'states.npz')),data['events'],row['temperature_k'],row['seed'])
    if (output/'input_clock.json').exists():
        clock=json.loads((output/'input_clock.json').read_text());model.time_s=clock['time_s'];model.steps=clock['steps'];model.rng.bit_generator.state=clock['rng_state']
    actual=model.step();positions=actual.pop('coordinates')
    for key,value in actual.items():
        # Transcendental rounding can differ between CPU/libm builds. Keep
        # discrete selections exact while tolerating tiny floating differences.
        if isinstance(value,float):
            if not np.isfinite(value) or not np.isfinite(row[key]) or not np.isclose(value,row[key],rtol=2e-12,atol=0.):raise ValueError('Replay mismatch: '+key)
        elif value!=row[key]:raise ValueError('Replay mismatch: '+key)
    frame=AtomicFrame.from_dict(data['source_frame']).moved(positions)
    if frame.fingerprint!=row['target_fingerprint'] or frame.fingerprint!=AtomicFrame.from_dict(json.loads((output/'target.json').read_text())).fingerprint:raise ValueError('Coordinates changed')
    actual_checkpoint=model.checkpoint();saved_checkpoint=json.loads((output/'checkpoint.json').read_text())
    if (actual_checkpoint.keys()!=saved_checkpoint.keys() or
        any(actual_checkpoint[k]!=saved_checkpoint[k] for k in actual_checkpoint if k!='time_s') or
        not np.isfinite(actual_checkpoint['time_s']) or not np.isfinite(saved_checkpoint['time_s']) or
        not np.isclose(actual_checkpoint['time_s'],saved_checkpoint['time_s'],rtol=2e-12,atol=0.)):
        raise ValueError('Checkpoint/catalog changed')
    if save:
        atomic_json(output/'replay.json',{'passed':True,'time_s':model.time_s,'step':model.steps,'coordinates_match':True})
    return {'passed':True,'time_s':model.time_s}
