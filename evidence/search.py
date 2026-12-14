"""Material-independent saddle discovery and conservative event admission."""
from pathlib import Path
import time,json
import numpy as np
from .contracts import AtomicFrame,digest,atomic_json
from .providers import ase_calculator

def displacement(a,b,frame):
    from ase.geometry import find_mic
    d=np.asarray(a)-np.asarray(b)
    return find_mic(d,frame.cell,frame.pbc)[0] if frame.pbc.any() else d

def distances(a,b,frame,active):
    n=np.linalg.norm(displacement(a,b,frame)[active],axis=1)
    return float(np.sqrt(np.mean(n*n))),float(n.max())


def neb_seed_positions(source, frames, fixed, translation_gauge, image_count):
    """Validate explicitly seeded NEB interior images and align their gauges."""
    if not isinstance(frames,list) or len(frames)!=image_count-2:
        raise ValueError('NEB seed must supply one frame for every interior image')
    positions=[]
    for spec in frames:
        frame=AtomicFrame.from_dict(spec)
        if (not np.array_equal(frame.numbers,source.numbers) or not np.array_equal(frame.pbc,source.pbc)
                or not np.allclose(frame.cell,source.cell)):
            raise ValueError('NEB seed frame atom identity or cell differs from the source')
        delta=displacement(frame.positions,source.positions,source)
        if len(fixed) and np.max(abs(delta[fixed]))>1e-8:
            raise ValueError('NEB seed moves frozen atoms')
        if translation_gauge:
            delta-=np.average(delta,axis=0,weights=source.atoms().get_masses())
        positions.append(source.positions+delta)
    return positions

def search_event(provider,source,task,settings,directory):
    from ase.constraints import FixAtoms,FixCom
    from ase.optimize import FIRE
    from mlkmc.workflows.curvature import lowest_curvatures,CurvatureNotConverged
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True);start=time.perf_counter()
    active=np.asarray(task.get('active_indices',list(range(len(source.numbers)))),int)
    if not len(active) or len(set(active.tolist()))!=len(active) or np.any(active<0) or np.any(active>=len(source.numbers)):raise ValueError('Invalid active region')
    fixed=np.setdiff1d(np.arange(len(source.numbers)),active);endtol=float(settings.get('endpoint_fmax_ev_a',.03));saddletol=float(settings.get('saddle_fmax_ev_a',.04))
    translation_gauge=not len(fixed) and not provider.spec.get('harmonic_boundary')
    threshold=float(settings.get('negative_curvature_threshold_ev_a2',.002));maximum_seconds=float(settings.get('wall_seconds',1800))
    provider.deadline=start+maximum_seconds
    result={'schema':'mlkmc.event-proof.v1','status':'rejected','accepted_for_kmc':False,'source_fingerprint':source.fingerprint,'provider_fingerprint':provider.fingerprint,'task_id':task['id'],'search_method':task.get('method','dimer'),'active_indices':active.tolist(),'kinetic_time_assigned':False}
    result['validation_scope']='active_subspace_with_fixed_environment' if len(fixed) else 'full_atomic_space'
    result['center_of_mass_gauge_fixed']=bool(translation_gauge)
    endpoint_scope=settings.get('endpoint_relaxation_scope','active')
    if endpoint_scope not in ['active','full']:raise ValueError('Invalid endpoint relaxation scope')
    if endpoint_scope=='full':result['validation_scope']='active_saddle_curvature_with_full_endpoint_force_relaxation'
    result['endpoint_relaxation_scope']=endpoint_scope
    def evaluate(p):
        if time.perf_counter()-start>maximum_seconds:raise TimeoutError('Event search time budget exhausted')
        r=provider.evaluate(source.moved(p))
        if r.metadata.get('test_fixture'):raise RuntimeError('Protocol fixture is not a physical force engine; event admission refused')
        return r.energy_ev,r.forces_ev_a
    def atoms(p):
        a=source.moved(p).atoms();a.set_constraint(FixCom() if translation_gauge else FixAtoms(indices=fixed));a.calc=ase_calculator(provider,source);return a
    def save(name,p):atomic_json(directory/(name+'.json'),source.moved(p).to_dict())
    def relax(a,name):
        opt=FIRE(a,logfile=str(directory/(name+'.log')),maxstep=.04,downhill_check=True)
        ok=bool(opt.run(fmax=endtol,steps=int(settings.get('relax_steps',400))));save(name,a.positions);return ok
    def spectrum(p,name,count,seed=None):
        project=not len(fixed) and not provider.spec.get('harmonic_boundary')
        key=digest({'positions':source.moved(p).fingerprint,'provider':provider.fingerprint,'active':active.tolist(),'settings':settings,'project':project,'count':count})
        from .minimum_cache import minimum_cache
        cache=minimum_cache(provider,settings);cached=cache.get(key) if name!='saddle' else None;reused=cached is not None
        if reused:vals,vecs,info=cached
        else:
            vals,vecs,info=lowest_curvatures(evaluate,p,active,epsilon_a=float(settings.get('hessian_displacement_a',1e-4)),count=count,
                max_matvecs=int(settings.get('curvature_max_matvecs',450)),tolerance=float(settings.get('curvature_relative_tolerance',1e-5)),
                residual_tolerance_ev_a2=float(settings.get('curvature_residual_tolerance_ev_a2',1e-3)),project_translations=project,initial_vector=seed,
                progress_callback=lambda n:atomic_json(directory/'progress.json',{'stage':name+' curvature','matvecs':n,'elapsed_s':time.perf_counter()-start}))
            if name!='saddle':cache.put(key,(vals,vecs,info))
        np.savez_compressed(directory/(name+'_curvature.npz'),eigenvalues=vals,eigenvectors=vecs)
        atomic_json(directory/(name+'_curvature.json'),{**info,'reused_identical_node':reused,'node_cache_key':key})
        return vals,vecs
    def reject(reason):result['reason']=reason;return result
    try:
        save('source',source.positions);ea,fa=evaluate(source.positions)
        result['source_energy_ev']=ea;result['source_fmax_ev_a']=float(np.linalg.norm(fa[active],axis=1).max())
        result['source_global_fmax_ev_a']=float(np.linalg.norm(fa,axis=1).max())
        if endpoint_scope=='full' and result['source_global_fmax_ev_a']>endtol:return reject('source_not_globally_relaxed')
        if result['source_fmax_ev_a']>endtol:return reject('source_not_relaxed; run the shared relax command first')
        va,ma=spectrum(source.positions,'source',1)
        if va[0]<-threshold:return reject('source_has_negative_mode')
        method=task.get('method','dimer');mode=np.zeros_like(source.positions)
        if method=='dimer':
            from ase.mep.dimer import DimerControl,MinModeAtoms,MinModeTranslate
            if 'direction' in task:mode=np.asarray(task['direction'],float)
            else:mode[active]=np.random.default_rng(int(task['seed'])).normal(size=(len(active),3))
            if mode.shape!=source.positions.shape or not np.isfinite(mode).all():raise ValueError('Invalid search direction')
            mode[fixed]=0.
            if translation_gauge:
                # Use the same mass-weighted COM gauge as ASE FixCom.
                mode-=np.average(mode,axis=0,weights=source.atoms().get_masses())
            if np.linalg.norm(mode)<1e-12:raise ValueError('Empty search direction')
            mode/=np.linalg.norm(mode);a=atoms(source.positions)
            with DimerControl(logfile=str(directory/'dimer_rotation.log'),eigenmode_logfile=str(directory/'dimer_modes.log'),mask=np.isin(np.arange(len(mode)),active).tolist(),
                    initial_eigenmode_method='displacement',maximum_translation=float(settings.get('maximum_translation_a',.08)),max_num_rot=int(settings.get('dimer_rotations',2))) as control:
                dimer=MinModeAtoms(a,control=control,eigenmodes=[mode.copy()],random_seed=int(task['seed']))
                a.positions+=float(settings.get('initial_displacement_a',.12))*mode/max(np.linalg.norm(mode,axis=1).max(),1e-12)
                with MinModeTranslate(dimer,logfile=str(directory/'dimer_translation.log')) as opt:
                    converged=bool(opt.run(fmax=saddletol,steps=int(settings.get('search_steps',250))))
                saddle=a.positions.copy();result['search_curvature_ev_a2']=float(dimer.get_curvature())
        elif method=='neb':
            from ase.mep import NEB
            final=AtomicFrame.from_dict(task['final_frame'])
            if not np.array_equal(final.numbers,source.numbers) or not np.array_equal(final.pbc,source.pbc) or not np.allclose(final.cell,source.cell):raise ValueError('NEB endpoint atom identity/cell mismatch')
            if len(fixed) and np.max(np.abs(displacement(final.positions,source.positions,source)[fixed]))>1e-8:raise ValueError('Frozen environment differs between NEB endpoints')
            proposal_positions=final.positions.copy()
            if translation_gauge:
                d=displacement(proposal_positions,source.positions,source)
                proposal_positions=source.positions+d-np.average(d,axis=0,weights=source.atoms().get_masses())
            b=atoms(proposal_positions)
            if not relax(b,'proposed_target'):return reject('target_relaxation_failed')
            d=displacement(b.positions,source.positions,source)
            if np.linalg.norm(d[active],axis=1).max()<float(settings.get('minimum_separation_a',.5)):return reject('same_endpoint_basin')
            image_count=int(settings.get('images',5))
            if 'intermediate_frames' in task:
                interior=neb_seed_positions(source,task['intermediate_frames'],fixed,translation_gauge,image_count)
                images=[atoms(source.positions),*[atoms(p) for p in interior],atoms(source.positions+d)]
                result['explicit_interior_seed']=True
            else:
                images=[atoms(source.positions+f*d) for f in np.linspace(0.,1.,image_count)]
            if settings.get('neb_native_batch',False):
                from .batched_neb import ProviderBatchNEB
                neb=ProviderBatchNEB(images,provider=provider,batch_size=int(settings.get('neb_batch_size',len(images))),
                    climb=False,method='improvedtangent',allow_shared_calculator=True)
                result['neb_native_batch_used']=True
            else:neb=NEB(images,climb=False,method='improvedtangent',allow_shared_calculator=True)
            if 'intermediate_frames' not in task and settings.get('idpp',True):neb.interpolate(method='idpp')
            FIRE(neb,logfile=str(directory/'neb_prepare.log'),maxstep=.04).run(fmax=.15,steps=int(settings.get('prepare_steps',100)))
            neb.climb=True;converged=bool(FIRE(neb,logfile=str(directory/'neb_climb.log'),maxstep=.03).run(fmax=saddletol*.75,steps=int(settings.get('search_steps',250))))
            energies=[evaluate(i.positions)[0] for i in images];maximum=int(np.argmax(energies));result['path_energies_ev']=energies
            for i,image in enumerate(images):save(f'image_{i:03d}',image.positions)
            if maximum in (0,len(images)-1):return reject('no_interior_saddle')
            saddle=images[maximum].positions.copy();mode=displacement(images[maximum+1].positions,images[maximum-1].positions,source)
        elif method=='verify_saddle':
            saddle,=neb_seed_positions(source,[task['saddle_frame']],fixed,translation_gauge,3)
            mode=displacement(saddle,source.positions,source)
            if np.linalg.norm(mode[active])<1e-12:return reject('stationary_frame_matches_source')
            _,candidate_forces=evaluate(saddle)
            converged=bool(np.linalg.norm(candidate_forces[active],axis=1).max()<=saddletol)
            result['stationary_input_verified_as_proposed']=True
        else:raise ValueError('Unsupported search method: '+method)
        save('saddle',saddle);es,fs=evaluate(saddle);fmax=float(np.linalg.norm(fs[active],axis=1).max());result.update(saddle_energy_ev=es,saddle_fmax_ev_a=fmax,optimizer_converged=converged)
        result['saddle_global_fmax_ev_a']=float(np.linalg.norm(fs,axis=1).max())
        if result['saddle_global_fmax_ev_a']>float(settings.get('saddle_global_fmax_limit_ev_a',float('inf'))):return reject('saddle_global_force_gate_failed')
        if not converged or fmax>saddletol:return reject('stationary_saddle_force_gate_failed')
        seed=mode[active].ravel();seed=seed/max(np.linalg.norm(seed),1e-12)+ma[:,0]
        vals,vecs=spectrum(saddle,'saddle',2,seed)
        result['saddle_lowest_eigenvalues_ev_a2']=vals.tolist()
        if np.count_nonzero(vals<-threshold)!=1:return reject('saddle_index_not_one')
        v=np.zeros_like(saddle);v[active]=vecs[:,0].reshape(-1,3);v*=float(settings.get('downhill_displacement_a',.15))/np.linalg.norm(v,axis=1).max()
        endpoints=[];matches=[]
        for sign,name in [(-1,'descent_minus'),(1,'descent_plus')]:
            a=atoms(saddle+sign*v)
            if endpoint_scope=='full':a.set_constraint([])
            if not relax(a,name):return reject('downhill_relaxation_failed')
            p=a.positions.copy();matching=np.arange(len(source.numbers)) if endpoint_scope=='full' else active
            rms,mx=distances(p,source.positions,source,matching);matches.append(rms<.08 and mx<.30);endpoints.append(p)
        result['downhill_source_matches']=matches
        if sum(matches)!=1:return reject('downhill_did_not_connect_canonical_source; saved endpoints retained as disconnected fragment')
        target=endpoints[1 if matches[0] else 0]
        if distances(target,source.positions,source,active)[1]<float(settings.get('minimum_separation_a',.5)):return reject('same_downhill_basin')
        vb,_=spectrum(target,'target',1)
        if vb[0]<-threshold:return reject('target_has_negative_mode')
        eb,fb=evaluate(target);barriers=[es-ea,es-eb]
        result['target_global_fmax_ev_a']=float(np.linalg.norm(fb,axis=1).max())
        if min(barriers)<=0:return reject('nonpositive_barrier')
        save('target',target);np.savez_compressed(directory/'catalog_states.npz',A=source.positions,B=target)
        result.update(status='accepted',accepted_for_kmc=True,forward_barrier_ev=barriers[0],reverse_barrier_ev=barriers[1],target_energy_ev=eb,
                      target_fingerprint=source.moved(target).fingerprint,target_fmax_ev_a=float(np.linalg.norm(fb[active],axis=1).max()),prefactor_hz=float(settings.get('prefactor_hz',1e13)),prefactor_source='declared constant, not HTST',event_search_complete=False)
        return result
    except CurvatureNotConverged as exc:
        if settings.get('candidate_failure_policy','error')!='reject_numerical':raise
        result['numerical_failure_type']='curvature_not_converged'
        return reject('numerical_admission_failed: '+str(exc))
    finally:
        provider.deadline=None
        result.update(elapsed_seconds=time.perf_counter()-start,provider=provider.metadata(),kinetic_time_assigned=False)
        atomic_json(directory/'proof.json',result)
        import hashlib
        atomic_json(directory/'manifest.json',{'artifacts':[{'path':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(directory.iterdir()) if p.is_file() and p.name!='manifest.json']})
