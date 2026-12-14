"""Serial V–I annealing baselines for object and population solvers."""
from dataclasses import dataclass
from itertools import product
import math

import numpy as np
from scipy.integrate import solve_ivp


@dataclass(frozen=True)
class AnnealingCase:
    box: np.ndarray
    shape: tuple
    species: np.ndarray
    positions: np.ndarray
    diffusivity: np.ndarray
    jump: np.ndarray
    radius: float
    pair_rate: float
    reaction_coefficient: float

    @classmethod
    def from_dict(cls, data):
        if data['schema'] != 'mlkmc.annealing-case.v1':
            raise ValueError('Unsupported annealing case schema')
        box = np.asarray(data['box_a'], dtype=float)
        shape = tuple(data['grid'])
        if (box.shape != (3,) or not np.all(np.isfinite(box)) or np.any(box <= 0)
                or len(shape) != 3 or any(type(n) is not int or n < 1 for n in shape)):
            raise ValueError('Expected a positive orthogonal periodic box and integer grid')
        labels = {'V': 0, 'I': 1}
        objects = data['objects']
        species = np.array([labels[obj['species']] for obj in objects], dtype=int)
        positions = np.asarray([obj['position_a'] for obj in objects], dtype=float)
        if not objects:
            positions = np.empty((0, 3))
        if positions.shape != (len(objects), 3) or not np.all(np.isfinite(positions)):
            raise ValueError('Expected finite 3D object positions')
        diffusivity = np.asarray([data['diffusivity_a2_s'][s] for s in labels], dtype=float)
        jump = np.asarray([data['okmc_jump_a'][s] for s in labels], dtype=float)
        radius = float(data['okmc_capture_radius_a'])
        pair_rate = float(data['okmc_pair_rate_s_inv'])
        coefficient = float(data['cd_recombination_a3_s'])
        values = np.r_[diffusivity, jump, radius, pair_rate, coefficient]
        if (not np.all(np.isfinite(values)) or np.any(values < 0)
                or np.any(jump <= 0) or radius > box.min()/2 or np.any(jump > box.min()/2)):
            raise ValueError('Invalid diffusion, jump, or recombination parameters')
        return cls(box, shape, species, np.mod(np.mod(positions, box), box),
                   diffusivity, jump, radius, pair_rate, coefficient)

    @property
    def voxel_volume(self):
        return float(np.prod(self.box / self.shape))

    def bin_objects(self, species, positions):
        index = np.minimum((positions/self.box*self.shape).astype(int), np.asarray(self.shape)-1)
        counts = np.zeros((*self.shape, 2), dtype=np.int64)
        np.add.at(counts, (*index.T, species), 1)
        return counts

    def spatial_channels(self):
        spacing = self.box / self.shape
        for cell in product(*(range(n) for n in self.shape)):
            for axis, size in enumerate(self.shape):
                if size == 1:
                    continue
                for sign in (-1, 1):
                    target = list(cell)
                    target[axis] = (target[axis] + sign) % size
                    for species, diffusion in enumerate(self.diffusivity):
                        if diffusion:
                            yield cell+(species,), tuple(target)+(species,), diffusion/spacing[axis]**2


def _sample(rng, rates, time_s, end_s):
    cumulative = np.cumsum(rates, dtype=float)
    if not cumulative.size or cumulative[-1] == 0:
        return None
    total = cumulative[-1]
    if not math.isfinite(total):
        raise ValueError('Nonfinite total event rate')
    mean_interval = 1/total
    next_time = time_s + rng.exponential(mean_interval)
    if next_time <= time_s:
        if time_s + mean_interval <= time_s:
            raise ValueError('Mean event interval below clock precision')
        # A rare short draw may round to the current instant even when the
        # underlying rate is resolved. Preserve ordering without a new draw.
        next_time = np.nextafter(time_s, np.inf)
    if next_time > end_s:
        return None
    index = np.searchsorted(cumulative, min(rng.random()*total, np.nextafter(total, 0)), side='right')
    return next_time, int(index)


def run_okmc(case, end_s, rng, limit):
    species, positions = case.species.copy(), case.positions.copy()
    time_s = 0.
    events = 0
    while events < limit:
        vacancy = np.flatnonzero(species == 0)
        interstitial = np.flatnonzero(species == 1)
        delta = positions[vacancy, None, :] - positions[None, interstitial, :]
        delta -= case.box * np.rint(delta / case.box)
        close = np.argwhere(np.linalg.norm(delta, axis=2) <= case.radius)
        hop_rates = 6*case.diffusivity[species]/case.jump[species]**2
        sample = _sample(rng, np.r_[hop_rates, np.full(len(close), case.pair_rate)], time_s, end_s)
        if sample is None:
            return case.bin_objects(species, positions), end_s, events, species, positions
        time_s, event = sample
        if event < len(species):
            direction = rng.normal(size=3)
            position = positions[event] + case.jump[species[event]]*direction/np.linalg.norm(direction)
            positions[event] = np.mod(np.mod(position, case.box), case.box)
        else:
            v, i = close[event-len(species)]
            keep = np.ones(len(species), dtype=bool)
            keep[[vacancy[v], interstitial[i]]] = False
            species, positions = species[keep], positions[keep]
        events += 1
    return case.bin_objects(species, positions), time_s, events, species, positions


def run_srscd(case, end_s, rng, limit):
    counts = case.bin_objects(case.species, case.positions)
    channels = list(case.spatial_channels())
    reaction = case.reaction_coefficient / case.voxel_volume
    time_s = 0.
    for events in range(limit):
        recombination = reaction*counts[..., 0].astype(float)*counts[..., 1]
        rates = [rate*counts[source] for source, _, rate in channels]
        sample = _sample(rng, np.r_[rates, recombination.ravel()], time_s, end_s)
        if sample is None:
            return counts, end_s, events
        time_s, event = sample
        if event < len(channels):
            source, target, _ = channels[event]
            counts[source] -= 1
            counts[target] += 1
        else:
            cell = np.unravel_index(event-len(channels), case.shape)
            counts[cell] -= 1
    return counts, time_s, limit


def run_srcd(case, end_s):
    initial = case.bin_objects(case.species, case.positions).astype(float)
    channels = list(case.spatial_channels())
    reaction = case.reaction_coefficient / case.voxel_volume

    def derivative(_time, state):
        counts = np.maximum(state.reshape(initial.shape), 0.)
        loss = reaction*counts[..., 0]*counts[..., 1]
        change = -np.repeat(loss[..., None], 2, axis=-1)
        for source, target, rate in channels:
            flux = rate*counts[source]
            change[source] -= flux
            change[target] += flux
        return change.ravel()

    solution = solve_ivp(derivative, (0., end_s), initial.ravel(), method='BDF', rtol=1e-8, atol=1e-10)
    if not solution.success or np.min(solution.y[:, -1]) < -1e-8:
        raise RuntimeError('SR-CD integration failed or produced negative populations')
    return np.maximum(solution.y[:, -1].reshape(initial.shape), 0.), end_s, None


def simulate(case, solver, end_s, seed=0, max_events=100_000):
    if not math.isfinite(end_s) or end_s <= 0 or type(max_events) is not int or max_events < 1:
        raise ValueError('Expected a positive finite end time and a positive event limit')
    rng = np.random.default_rng(seed)
    objects = None
    if solver == 'okmc':
        counts, time_s, events, species, positions = run_okmc(case, end_s, rng, max_events)
        objects = [{'species': ('V', 'I')[s], 'position_a': p.tolist()} for s, p in zip(species, positions)]
    elif solver == 'srscd':
        counts, time_s, events = run_srscd(case, end_s, rng, max_events)
    elif solver == 'sr-cd':
        counts, time_s, events = run_srcd(case, end_s)
    else:
        raise ValueError('Unrecognized annealing solver')
    initial = np.bincount(case.species, minlength=2)
    final = counts.sum(axis=(0,1,2))
    if (not np.all(np.isfinite(final)) or np.any(counts < 0) or np.any(final > initial + 1e-8)
            or not np.isclose(final[1]-final[0], int(initial[1])-int(initial[0]), atol=1e-8, rtol=0)):
        raise RuntimeError('Annealing particle balance failed')
    return {
        'schema': 'mlkmc.annealing-result.v1', 'solver': solver, 'seed': seed,
        'status': 'horizon_reached' if time_s == end_s else 'event_limit_reached',
        'time_s': time_s, 'requested_time_s': end_s, 'events': events,
        'initial_totals': initial.tolist(), 'final_totals': final.tolist(),
        'box_a': case.box.tolist(), 'grid': list(case.shape), 'periodic': [True]*3,
        'species_order': ['V','I'], 'cell_counts': counts.tolist(),
        'cell_number_density_a_inv3': (counts/case.voxel_volume).tolist(),
        'final_objects': objects,
    }
