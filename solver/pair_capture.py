"""Exact first-reaction benchmark for one gliding SIA and one fixed vacancy."""
from itertools import product
import math

import numpy as np
from scipy.sparse import diags
from scipy.sparse.linalg import expm_multiply

from .cascade_annealing import _voxel_contact


def line_capture_fraction(delta, box, axis, radius, width):
    """Fraction of a periodic axial segment lying inside the capture sphere."""
    delta = np.asarray(delta)
    box = np.asarray(box)
    delta = delta-np.rint(delta/box)*box
    if width < 0 or radius <= 0 or radius+width/2 >= box.min():
        raise ValueError('Use nonoverlapping capture images and a bounded segment')
    if width == 0:
        return float(np.linalg.norm(delta)<=radius)
    images = delta+np.asarray(list(product((-1,0,1),repeat=3)))*box
    projected = images@axis
    transverse_sq = np.sum(images**2,axis=1)-projected**2
    hit = transverse_sq<=radius**2
    half = np.sqrt(np.maximum(radius**2-transverse_sq[hit],0.))
    lo = np.maximum(-width/2,-projected[hit]-half)
    hi = np.minimum(width/2,-projected[hit]+half)
    # Spheres are disjoint for radius < min(box)/2, so intersections
    # along a line can be summed without double-counting.
    if 2*radius >= box.min():
        raise ValueError('Capture spheres must not overlap')
    return float(np.clip(np.maximum(hi-lo,0.).sum()/width,0.,1.))


def pair_orbit(vacancy, interstitial, *, box_a, cells, jump_a, hop_rate, capture_a, contact_rate, model):
    """Return rates on a commensurate periodic [111] orbit, plus capture weights."""
    coordinates = np.asarray(interstitial)+np.arange(cells)[:,None]*box_a/cells
    box = np.full(3,box_a)
    spacing = box/cells
    axis = np.ones(3)/math.sqrt(3)
    hop = math.sqrt(3)*box_a/cells
    rate = hop_rate*(jump_a/hop)**2
    delta = coordinates-np.asarray(vacancy)
    if model=='point':
        if not math.isclose(hop,jump_a,rel_tol=1e-12):
            raise ValueError('Point benchmark requires the atomic jump spacing')
        contact = [line_capture_fraction(d,box,axis,capture_a,0.) for d in delta]
    elif model=='line':
        contact = [line_capture_fraction(d,box,axis,capture_a,hop) for d in delta]
    elif model in ('voxel_overlap','local_voxel'):
        vcell = np.floor(np.mod(vacancy,box)/spacing).astype(int)
        icells = np.floor(np.mod(coordinates,box)/spacing).astype(int)
        # Exact commensurate hops retain the same subcell phase. Avoid
        # roundoff near a boundary by integer translations from state 0.
        icells = (icells[0]+np.arange(cells)[:,None])%cells
        offsets = (icells-vcell+cells//2)%cells-cells//2
        if model=='voxel_overlap':
            contact = [_voxel_contact(tuple(d),tuple(spacing),cells,capture_a) for d in offsets]
        else:
            contact = np.all(offsets==0,axis=1)*min(1.,(4*math.pi*capture_a**3/3)/np.prod(spacing))
    else:
        raise ValueError('Unknown pair-capture model')
    return rate, np.asarray(contact,dtype=float)*contact_rate


def survival_curve(rate, absorption, end_time, frames):
    """Solve the transient CTMC exactly up to matrix exponential tolerance."""
    absorption = np.asarray(absorption,dtype=float)
    n = len(absorption)
    if n<3 or rate<0 or np.any(absorption<0) or end_time<=0 or frames<2:
        raise ValueError('Invalid CTMC specification')
    generator = diags([np.full(n-1,rate/2),-rate-absorption,np.full(n-1,rate/2)],
                     [-1,0,1],format='lil')
    generator[0,n-1] = generator[n-1,0] = rate/2
    start = np.zeros(n); start[0] = 1.
    probabilities = expm_multiply(generator.tocsr(),start,start=0.,stop=end_time,num=frames)
    return probabilities.sum(axis=1)


def sample_first_passage(rate, absorption, end_time, seeds):
    """Independent Gillespie trajectories, using exact event time and censoring."""
    results = []
    for seed in seeds:
        rng = np.random.default_rng(seed)
        state,time = 0,0.
        reaction_time = None
        while time < end_time:
            total = rate+absorption[state]
            if total==0:
                break
            time += rng.exponential(1/total)
            if time > end_time:
                break
            event = rng.random()*total
            if event<absorption[state]:
                reaction_time = time
                break
            state = (state+(1 if event-absorption[state]<rate/2 else -1))%len(absorption)
        results.append(reaction_time)
    return results
