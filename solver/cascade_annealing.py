"""Cluster-resolved periodic annealing for W cascade comparison cases."""
import io
from itertools import product
from functools import lru_cache
import re
import tarfile

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .annealing import _sample
from .interface_sink import crossing_probability


def extract_bcc_xyz(archive, member, lattice_a=3.1652, cutoff_a=3.2):
    """Read one CascadesDB XYZ frame and reconstruct the periodic BCC reference."""
    positions, box, time_fs = read_cascade_xyz(archive,member)
    rms, sites = register_bcc(positions,box,lattice_a)
    defects = occupancy_on_bcc(positions,box,sites,cutoff_a)
    return {'member':member,'cascade_end_ps':time_fs/1000,'atom_count':len(sites),
            'reference_rms_a':rms,'box_a':box.tolist(),'cutoff_a':cutoff_a,
            'frenkel_pairs':defects['frenkel_pairs'],'objects':defects['objects']}


def read_cascade_xyz(archive, member):
    with tarfile.open(archive) as tar:
        entry = tar.getmember(member)
        if not entry.isfile() or entry.size > 32_000_000:
            raise ValueError('Expected a bounded XYZ file')
        with io.TextIOWrapper(tar.extractfile(entry), encoding='ascii') as stream:
            count = int(stream.readline())
            header = stream.readline()
            match = re.search(r'([0-9.]+)\s+fs boxsize\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)', header)
            if not match:
                raise ValueError('Missing frame time/cell metadata')
            time_fs, *lengths = map(float, match.groups())
            positions = np.loadtxt(stream, usecols=(1,2,3))
    if positions.shape != (count,3) or not np.all(np.isfinite(positions)):
        raise ValueError('Malformed XYZ coordinates')
    return positions,np.array(lengths),time_fs


def register_bcc(positions,box,lattice_a=3.1652):
    count = len(positions)
    repeats = np.rint(box/lattice_a).astype(int)
    if positions.shape != (count,3) or 2*repeats.prod() != count or not np.allclose(repeats*lattice_a, box):
        raise ValueError('Frame does not match a commensurate perfect BCC reference')
    positions = _wrap(positions, box)
    mesh = np.array(list(product(*(range(n) for n in repeats))))*lattice_a
    reference = np.concatenate((mesh, mesh+lattice_a/2))
    # Phase is measured at the half-cell period. The two BCC sublattices
    # leave four distinct parity choices for the common translation.
    phase = np.angle(np.exp(4j*np.pi*positions/lattice_a).mean(axis=0))*lattice_a/(4*np.pi)
    best = None
    for offsets in product(range(2), repeat=2):
        sites = _wrap(reference + phase + lattice_a/2*np.array((0,*offsets)), box)
        distances, _ = cKDTree(sites,boxsize=box).query(positions)
        score = float(np.sqrt(np.mean(distances**2)))
        if best is None or score < best[0]:
            best = score, sites
    rms, sites = best
    if rms > .2*lattice_a:
        raise ValueError('BCC registration failed')
    return rms,sites


def occupancy_on_bcc(positions,box,sites,cutoff_a=3.2,*,include_site_ids=False):
    if positions.shape != sites.shape or positions.shape[1:] != (3,) or not np.all(np.isfinite(positions)):
        raise ValueError('Expected finite positions with the reference atom count')
    distances,indices = cKDTree(sites,boxsize=box).query(_wrap(positions,box))
    occupancy = np.bincount(indices, minlength=len(sites))
    vacancy = sites[occupancy == 0]
    interstitial = sites[occupancy > 1]
    excess = occupancy[occupancy > 1]-1
    if len(vacancy) != excess.sum():
        raise RuntimeError('WS vacancy/interstitial balance mismatch')
    vacancy_ids = np.flatnonzero(occupancy == 0) if include_site_ids else None
    interstitial_ids = np.flatnonzero(occupancy > 1) if include_site_ids else None
    objects = _clusters(vacancy, np.ones(len(vacancy), int), box, cutoff_a, -1, vacancy_ids)
    objects += _clusters(interstitial, excess, box, cutoff_a, 1, interstitial_ids)
    return {'reference_rms_a':float(np.sqrt(np.mean(distances**2))),
            'frenkel_pairs':len(vacancy),'objects':objects,'occupancy':occupancy}


def _wrap(positions, box):
    return np.mod(np.mod(positions, box), box)


def _clusters(points, weights, box, cutoff, sign, site_ids=None):
    if not len(points):
        return []
    edges = cKDTree(points,boxsize=box).query_pairs(cutoff,output_type='ndarray')
    graph = coo_matrix((np.ones(len(edges)), (edges[:,0],edges[:,1])), shape=(len(points),len(points)))
    count, labels = connected_components(graph,directed=False)
    objects = []
    for label in range(count):
        selection = labels == label
        subset, mass = points[selection], weights[selection]
        delta = subset-subset[0]
        delta -= np.rint(delta/box)*box
        center = _wrap(subset[0]+np.average(delta,axis=0,weights=mass),box)
        record = {'signed_size': sign*int(mass.sum()), 'position_a': center.tolist()}
        if site_ids is not None:
            record['reference_site_ids'] = site_ids[selection].tolist()
        objects.append(record)
    return objects


DIRECTIONS = np.array([[1,a,b] for a,b in product((-1,1),repeat=2)])
AXES = np.eye(3, dtype=int)


def _source_pulses(config, box):
    pulses = {}
    identifiers = set()
    for pulse in config.get('source_schedule', ()):
        time = float(pulse['time_s'])
        identity = pulse['source_id']
        objects = pulse['objects']
        sizes = [obj['signed_size'] for obj in objects]
        positions = np.asarray([obj['position_a'] for obj in objects], float).reshape(-1, 3)
        if (not np.isfinite(time) or not 0 <= time <= config['end_s']
                or not isinstance(identity, str) or not identity or identity in identifiers
                or not sizes or any(type(n) is not int or not n for n in sizes)
                or positions.shape != (len(sizes), 3) or not np.isfinite(positions).all()):
            raise ValueError('Invalid scheduled cascade source')
        pulses.setdefault(time, []).append((identity, np.array(sizes, int), _wrap(positions, box)))
        identifiers.add(identity)
    return pulses


@lru_cache(maxsize=4096)
def _voxel_contact(offset, spacing_tuple, grid, radius, quadrature=8):
    """Probability of capture for two independently uniform voxel positions."""
    spacing = np.asarray(spacing_tuple)
    box = spacing*grid
    # Integrate the triangular difference distribution with Gauss quadrature
    # separately over its two smooth intervals.
    x,w = np.polynomial.legendre.leggauss(quadrature)
    positive = (x+1)/2
    coordinate = np.r_[-positive,positive]
    weights = np.tile(w/2*(1-positive),2)
    ix,iy,iz = np.meshgrid(*((np.arange(len(coordinate)),)*3),indexing='ij')
    indices = np.stack((ix.ravel(),iy.ravel(),iz.ravel()),axis=1)
    displacement = (coordinate[indices]+np.asarray(offset))*spacing
    displacement -= np.rint(displacement/box)*box
    inside = np.sum(displacement**2,axis=1)<=radius**2
    return float(np.clip(np.prod(weights[indices[inside]],axis=1).sum(),0,1))


def _planar_sink(config, box, normal_steps):
    sink = config.get("planar_sink")
    if sink is None:
        return None
    axis, plane = sink["axis"], float(sink["position_a"])
    if type(axis) is not int or not 0 <= axis < 3 or not 0 <= plane < box[axis]:
        raise ValueError("Expected an in-box plane")
    if ("probability" in sink) == ("extrapolation_length_a" in sink):
        raise ValueError("Specify exactly one of plane probability or extrapolation length")
    if "probability" in sink:
        probability = float(sink["probability"])
        if not 0 <= probability <= 1:
            raise ValueError("Capture probability must be in [0, 1]")
        return (axis, plane, probability, probability) if probability else None
    length = float(sink["extrapolation_length_a"])
    vacancy_step, sia_step = normal_steps
    return (axis, plane, crossing_probability(vacancy_step[axis], length),
            crossing_probability(sia_step[axis], length))


def simulate_clusters(initial, config, solver, seed, *, event_sink=None):
    """Sample cluster reactions, optionally emitting a chronological object journal.

    An object keeps its ID through a hop. A reaction consumes both parent
    IDs and assigns a new ID to its product. Journaling never draws randomness.
    """
    if solver not in ('okmc','srscd'):
        raise ValueError('Expected okmc or srscd')
    rng = np.random.default_rng(seed)
    box = np.asarray(initial['box_a'])
    grid = config['grid']
    spacing = box/grid
    positions = np.asarray([d['position_a'] for d in initial['objects']], float).reshape(-1,3)
    sizes = np.asarray([d['signed_size'] for d in initial['objects']], int)
    directions = rng.integers(0,4,size=len(sizes))
    geometry = config.get('reaction_geometry','local_voxel')
    locked_axis = config.get('locked_pair_axis')
    track_line = solver == 'srscd' and geometry == 'line_locked_pair'
    keep_offsets = solver == 'srscd' and geometry in ('subvoxel_point', 'subvoxel_glide')
    use_glide_segment = keep_offsets and geometry == 'subvoxel_glide'
    if locked_axis is not None or track_line:
        if (type(locked_axis) is not int or not 0 <= locked_axis < 4 or sorted(sizes.tolist()) != [-1,1]
                or config['vacancy_total_hz'] != 0.):
            raise ValueError('Locked glide requires a known axis, one I1 and one immobile V1')
        directions[sizes == 1] = locked_axis
    if track_line:
        from .pair_capture import line_capture_fraction
        glide_step = spacing*DIRECTIONS[locked_axis]
        glide_width = np.linalg.norm(glide_step)
        glide_direction = glide_step/glide_width
    if use_glide_segment:
        from .pair_capture import line_capture_fraction
        glide_width = np.linalg.norm(spacing)
        glide_axes = DIRECTIONS * spacing / glide_width
    cells = np.minimum((positions/spacing).astype(int),grid-1)
    vacancy_jump = config['vacancy_jump_a']
    sia_jump = config['sia_jump_a']
    fixed_inventory = int(sizes.sum())
    times = np.asarray(config.get('output_times_s', np.linspace(0,config['end_s'],config['frames'])), float)
    if (times.ndim != 1 or len(times) < 2 or times[0] != 0 or times[-1] != config['end_s']
            or not np.isfinite(times).all() or np.any(np.diff(times) <= 0)):
        raise ValueError('Output times must strictly increase from zero to the requested horizon')
    sink_strength = float(config.get('sink_strength_a_inv2', 0.))
    if not np.isfinite(sink_strength) or sink_strength < 0:
        raise ValueError('Sink strength must be finite and nonnegative')
    if solver == 'okmc':
        normal_steps = (np.repeat(vacancy_jump / np.sqrt(3), 3), np.repeat(sia_jump / np.sqrt(3), 3))
    else:
        normal_steps = (spacing, spacing)
    plane_sink = _planar_sink(config, box, normal_steps)
    if track_line and (sink_strength or plane_sink is not None):
        raise ValueError('The isolated locked-line benchmark has no sink')
    if plane_sink is not None and solver == 'srscd' and not keep_offsets:
        raise ValueError('Plane crossing in SRSCD requires explicit positions')
    pulses = _source_pulses(config, box)
    if pulses and locked_axis is not None:
        raise ValueError('The isolated locked-line benchmark has no scheduled source')
    preserve_clock = bool(pulses or config.get('observation_independent', False))
    vacancy_walk = config.get('vacancy_voxel_walk', 'diagonal')
    if vacancy_walk not in ('diagonal', 'axial'):
        raise ValueError('Unknown vacancy voxel walk')
    axial_vacancy = solver == 'srscd' and vacancy_walk == 'axial'
    if axial_vacancy and not np.allclose(spacing, spacing[0]):
        raise ValueError('The axial vacancy walk requires cubic voxels')
    detailed = bool(pulses or sink_strength or plane_sink is not None)
    origins = [frozenset(('initial',))] * len(sizes)
    object_ids = list(range(1, len(sizes)+1)) if event_sink is not None else None
    next_id = len(sizes)+1
    records = []
    time = 0.
    events = 0
    ledger = {'hops':0,'aggregation':0,'recombination':0,'recombined_pairs':0}
    if detailed:
        ledger.update({'sink_events':0, 'sink_V':0, 'sink_I':0, 'I_hops':0, 'V_hops':0,
                       'last_event_s':None, 'last_I_hop_s':None, 'last_V_hop_s':None})
    if plane_sink is not None:
        ledger.update({'plane_crossings': 0, 'plane_events': 0, 'plane_V': 0, 'plane_I': 0})
    if pulses:
        ledger.update({'source_pulses':0, 'injected_V':0, 'injected_I':0, 'mixed_origin_reactions':0})
    if config.get('record_first_recombination',False):
        ledger['first_recombination_s'] = None

    def journal_object(index):
        position = positions[index] if solver == 'okmc' or keep_offsets else (cells[index]+.5)*spacing
        return {'object_id': object_ids[index], 'signed_size': int(sizes[index]), 'position_a': position.tolist()}

    def remove_sink(target, time, plane=False):
        nonlocal sizes, positions, cells, directions
        size = sizes[target]
        species = 'I' if size > 0 else 'V'
        ledger['sink_events'] += 1
        ledger['sink_' + species] += int(abs(size))
        if plane:
            ledger['plane_events'] += 1
            ledger['plane_' + species] += int(abs(size))
        keep = np.arange(len(sizes)) != target
        sizes,positions,cells,directions = sizes[keep],positions[keep],cells[keep],directions[keep]
        if pulses:
            origins.pop(target)
        if object_ids is not None:
            entry = {'kind': 'sink', 'time_s': float(time), 'parents': [object_ids.pop(target)]}
            if plane:
                entry['sink_type'] = 'plane'
            event_sink(entry)

    if object_ids:
        event_sink({'kind':'initial', 'time_s':0., 'products':[journal_object(i) for i in range(len(sizes))]})

    def record(t):
        spectrum = {}
        for size in sizes:
            kind = ('I' if size > 0 else 'V') + str(abs(size))
            spectrum[kind] = spectrum.get(kind,0)+1
        signed_sink = ledger.get('sink_I',0) - ledger.get('sink_V',0)
        if int(sizes.sum()) + signed_sink != fixed_inventory:
            raise RuntimeError('Signed defect inventory changed')
        objects = [{'signed_size': int(s), 'position_a': p.tolist()}
                   for s,p in zip(sizes, positions if solver == 'okmc' or keep_offsets else (cells+.5)*spacing)]
        if pulses:
            for obj, parents in zip(objects, origins, strict=True):
                obj['reaction_source_ids'] = sorted(parents)
        if object_ids is not None:
            for obj, identity in zip(objects, object_ids, strict=True):
                obj['object_id'] = identity
        return {'time_s': float(t), 'spectrum': spectrum, 'V': int(-sizes[sizes<0].sum()),
                'I': int(sizes[sizes>0].sum()), 'events': events, 'ledger': dict(ledger),
                'objects': objects}

    # A pending event survives observations, but an external injection changes
    # the state and invalidates its rates. Legacy traces retain their old draws.
    observations = set(times)
    pending = None
    for horizon in sorted(observations | pulses.keys()):
        if pending is not None and pending[0] > horizon:
            time = float(horizon)
        while time < horizon:
            if events >= config['max_events']:
                raise RuntimeError('Event budget exhausted before requested output')
            v_rate = config['vacancy_total_hz']*config['vacancy_cluster_prefactor_ratio']**np.maximum(-sizes-1,0)
            i_rate = config['sia_total_hz']/np.sqrt(np.maximum(sizes,1))
            rates = np.where(sizes>0,i_rate,v_rate)
            if sink_strength:
                sink_rates = rates * np.where(sizes>0,sia_jump**2,vacancy_jump**2)*sink_strength/6
            if solver == 'srscd':
                vacancy_step = spacing[0] if axial_vacancy else np.linalg.norm(spacing)
                rates *= np.where(sizes>0,(sia_jump/np.linalg.norm(spacing))**2, (vacancy_jump/vacancy_step)**2)
            a,b = np.triu_indices(len(sizes),1)
            diameter = config['capture_a']*(np.cbrt(abs(sizes[a]))+np.cbrt(abs(sizes[b])))/2
            if solver == 'okmc' or keep_offsets:
                distance = positions[a]-positions[b]
                distance -= np.rint(distance/box)*box
                separation = np.linalg.norm(distance,axis=1)
                reaction = separation <= diameter
                if use_glide_segment and config['sia_total_hz'] > 0:
                    # Change only opposite-sign capture. Same-sign aggregation
                    # retains the point contact used in the position control.
                    reaction = reaction.astype(float)
                    candidates = np.flatnonzero(
                        (sizes[a]*sizes[b] < 0) & (separation <= diameter + glide_width/2)
                    )
                    for pair_index in candidates:
                        i = a[pair_index] if sizes[a[pair_index]] > 0 else b[pair_index]
                        reaction[pair_index] = line_capture_fraction(
                            distance[pair_index], box, glide_axes[directions[i]],
                            diameter[pair_index], glide_width
                        )
            elif track_line:
                reaction = np.asarray([line_capture_fraction(positions[j]-positions[k],box,glide_direction,r,glide_width)
                                       for j,k,r in zip(a,b,diameter)])
            elif geometry == 'voxel_overlap':
                offsets = (cells[a]-cells[b]+grid//2)%grid-grid//2
                weights = []
                for offset, radius in zip(offsets,diameter):
                    gap = np.maximum(np.abs(offset)-1,0)*spacing
                    if np.linalg.norm(gap)>radius:
                        weights.append(0.)
                    else:
                        weights.append(_voxel_contact(tuple(offset),tuple(spacing),grid,float(radius)))
                reaction = np.asarray(weights)
            else:
                reaction = np.all(cells[a]==cells[b],axis=1)*np.minimum(
                    1.,4*np.pi*diameter**3/(3*np.prod(spacing)))
            pair_rates = config['contact_rate_hz']*reaction
            channels = np.r_[rates,pair_rates,sink_rates] if sink_strength else np.r_[rates,pair_rates]
            sampled = pending if pending is not None else _sample(rng,channels,time,np.inf if preserve_clock else horizon)
            if sampled is None:
                break
            if sampled[0] > horizon:
                pending = sampled
                break
            pending = None
            time,index = sampled
            events += 1
            if detailed:
                ledger['last_event_s'] = float(time)
            if index < len(sizes):
                basis = (AXES[rng.integers(3)] if axial_vacancy and sizes[index] < 0
                         else DIRECTIONS[directions[index] if sizes[index]>0 else rng.integers(4)])
                step = basis*rng.choice((-1,1))
                jump = sia_jump if sizes[index]>0 else vacancy_jump
                if solver == 'okmc' or keep_offsets or track_line:
                    shift = step * jump / np.sqrt(3) if solver == 'okmc' else step * spacing
                    after = positions[index] + shift
                    if plane_sink is not None:
                        axis, plane, vacancy_chance, sia_chance = plane_sink
                        chance = sia_chance if sizes[index] > 0 else vacancy_chance
                        before_cell = np.floor((positions[index, axis] - plane) / box[axis])
                        after_cell = np.floor((after[axis] - plane) / box[axis])
                        if before_cell != after_cell:
                            ledger['plane_crossings'] += 1
                            if chance == 1 or rng.random() < chance:
                                remove_sink(index, time, plane=True)
                                continue
                    positions[index] = _wrap(after, box)
                if solver == 'srscd':
                    cells[index] = (cells[index]+step)%grid
                ledger['hops'] += 1
                if detailed:
                    species = 'I' if sizes[index] > 0 else 'V'
                    ledger[species+'_hops'] += 1
                    ledger['last_'+species+'_hop_s'] = float(time)
                if object_ids is not None:
                    event_sink({'kind':'hop', 'time_s':float(time), 'product':journal_object(index)})
            elif index >= len(sizes) + len(pair_rates):
                remove_sink(index - len(sizes) - len(pair_rates), time)
            else:
                j,k = int(a[index-len(sizes)]),int(b[index-len(sizes)])
                opposite = sizes[j]*sizes[k] < 0
                if opposite:
                    ledger['recombination'] += 1
                    ledger['recombined_pairs'] += int(min(abs(sizes[j]),abs(sizes[k])))
                    if 'first_recombination_s' in ledger and ledger['first_recombination_s'] is None:
                        ledger['first_recombination_s'] = float(time)
                else:
                    ledger['aggregation'] += 1
                # Place the product at the larger parent's location and keep
                # its axis when the remaining object is interstitial-type.
                if abs(sizes[k])>abs(sizes[j]):
                    j,k = k,j
                sizes[j] += sizes[k]
                keep = (np.arange(len(sizes)) != k) & (sizes != 0)
                if object_ids is not None:
                    parents = [object_ids[j],object_ids[k]]
                    products = []
                    if keep[j]:
                        object_ids[j] = next_id
                        next_id += 1
                        products.append(journal_object(j))
                    event_sink({'kind':'recombination' if opposite else 'aggregation', 'time_s':float(time),
                                'parents':parents, 'products':products})
                    object_ids = [identity for identity, alive in zip(object_ids, keep, strict=True) if alive]
                sizes,positions,cells,directions = sizes[keep],positions[keep],cells[keep],directions[keep]
                if pulses:
                    origins[j] |= origins[k]
                    ledger['mixed_origin_reactions'] += int(len(origins[j]) > 1)
                    origins = [parents for parents, alive in zip(origins, keep, strict=True) if alive]
        time = float(horizon)
        for identity, added_sizes, added_positions in pulses.get(time, ()):
            count = len(added_sizes)
            sizes = np.r_[sizes,added_sizes]
            positions = np.concatenate((positions,added_positions))
            cells = np.concatenate((cells,np.minimum((added_positions/spacing).astype(int),grid-1)))
            directions = np.r_[directions,rng.integers(0,4,size=count)]
            fixed_inventory += int(added_sizes.sum())
            ledger['source_pulses'] += 1
            ledger['injected_V'] -= int(added_sizes[added_sizes<0].sum())
            ledger['injected_I'] += int(added_sizes[added_sizes>0].sum())
            origins.extend([frozenset((identity,))]*count)
            if object_ids is not None:
                object_ids.extend(range(next_id,next_id+count))
                next_id += count
                event_sink({'kind':'injection', 'time_s':time, 'source_id':identity,
                            'products':[journal_object(i) for i in range(len(sizes)-count,len(sizes))]})
            pending = None
        if horizon in observations:
            records.append(record(time))
    return records
