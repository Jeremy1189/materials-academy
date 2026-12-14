"""Homogeneous, deterministic cluster dynamics for the cascade reaction family."""

from collections import Counter

import numpy as np
from scipy.integrate import solve_ivp

from .cascade_annealing import _source_pulses


def simulate_cd(initial, config, *, size_limit=48, rtol=1e-9):
    """Advance expected cluster counts in one periodic source volume.

    A well-mixed rate combines a 3D isotropic diffusive encounter and the
    reaction-limited contact rate in series. The identical-particle propensity
    uses the mass-action half factor. The size cutoff has no flux.
    """
    box = np.asarray(initial["box_a"], dtype=float)
    start = Counter(obj["signed_size"] for obj in initial["objects"])
    if (box.shape != (3,) or np.any(box <= 0) or not np.all(np.isfinite(box))
            or type(size_limit) is not int or size_limit < 2
            or any(type(k) is not int or k == 0 or abs(k) >= size_limit for k in start)):
        raise ValueError("Invalid CD cell or size cutoff")
    horizon = float(config["end_s"])
    capture = float(config["capture_a"])
    frequency = float(config["contact_rate_hz"])
    mobility = np.array([config[key] for key in
                         ("vacancy_total_hz", "sia_total_hz", "vacancy_jump_a",
                          "sia_jump_a", "vacancy_cluster_prefactor_ratio")], dtype=float)
    frames = config["frames"]
    if (not np.isfinite([horizon, capture, frequency, rtol]).all()
            or not np.isfinite(mobility).all() or np.any(mobility < 0)
            or horizon <= 0 or capture <= 0 or frequency < 0 or rtol <= 0
            or type(frames) is not int or frames < 2
            or capture * np.cbrt(size_limit) >= box.min() / 2):
        raise ValueError("CD contact spheres must be smaller than half the periodic cell")

    pulses = _source_pulses(config, box)
    sink_strength = float(config.get("sink_strength_a_inv2", 0.0))
    if not np.isfinite(sink_strength) or sink_strength < 0 or config.get("planar_sink") is not None:
        raise ValueError("Homogeneous CD requires a nonnegative volume sink, with no explicit plane")
    sizes = np.r_[np.arange(-size_limit, 0), np.arange(1, size_limit + 1)]
    left, right = np.triu_indices(len(sizes))
    product = sizes[left] + sizes[right]
    keep = np.abs(product) <= size_limit
    left, right, product = left[keep], right[keep], product[keep]
    radius = capture * (np.cbrt(abs(sizes[left])) + np.cbrt(abs(sizes[right]))) / 2
    volume = float(np.prod(box))
    v_hz, i_hz, v_jump, i_jump, v_ratio = mobility
    diffusivity = np.where(sizes > 0, i_hz * i_jump**2 / (6 * np.sqrt(abs(sizes))),
                           v_hz * v_jump**2 / 6 * v_ratio**(np.maximum(-sizes - 1, 0)))
    encounter = 4 * np.pi * radius * (diffusivity[left] + diffusivity[right])
    contact = frequency * (4 * np.pi * radius**3 / 3)
    rate = np.divide(encounter * contact, encounter + contact, out=np.zeros_like(encounter),
                     where=encounter + contact > 0) * (horizon / volume)
    rate[left == right] *= .5
    survives = product != 0
    product_row = np.searchsorted(sizes, product[survives])
    y0 = np.array([start[n] for n in sizes], dtype=float)
    nclasses = len(sizes)

    def derivative(_, state):
        abundance = np.maximum(state, 0)
        flow = rate * abundance[left] * abundance[right]
        return (np.bincount(product_row, flow[survives], minlength=nclasses)
                - np.bincount(left, flow, minlength=nclasses)
                - np.bincount(right, flow, minlength=nclasses))

    if pulses or sink_strength:
        return _advance_open_cd(config, sizes, y0, pulses, sink_strength * diffusivity * horizon,
                                derivative, (left, right, rate), (survives, product_row), rtol)

    times = np.linspace(0, 1, frames)
    result = solve_ivp(derivative, (0, 1), y0, t_eval=times, method="DOP853",
                       rtol=rtol, atol=rtol * .01)
    if not result.success or np.min(result.y) < -1e-8:
        raise RuntimeError(f"CD integration failed: {result.message}")
    abundance = np.maximum(result.y.T, 0)
    total = abundance @ abs(sizes)
    signed_error = np.max(abs(abundance @ sizes - y0 @ sizes))
    mass_increase = np.max(np.diff(total))
    boundary_mass = np.max(abundance[:, [0, -1]]) * size_limit
    if signed_error > 1e-7 or mass_increase > 1e-7 or boundary_mass > 1e-4:
        raise RuntimeError(
            f"CD checks failed: signed error {signed_error:.3g}, mass increase {mass_increase:.3g}, "
            f"boundary mass {boundary_mass:.3g} at size {size_limit}"
        )

    records = []
    for time, row in zip(times, abundance):
        records.append({
            "time_s": float(time * horizon),
            "V": float(row @ np.maximum(-sizes, 0)),
            "I": float(row @ np.maximum(sizes, 0)),
            "spectrum": {("I" if n > 0 else "V") + str(abs(n)): float(count)
                         for n, count in zip(sizes, row) if count > 1e-13},
        })
    return records


def _advance_open_cd(config, sizes, y0, pulses, sinks, reactions, pairs, products, rtol):
    """Integrate to the next source event, record the right limit, and continue."""
    end = float(config["end_s"])
    times = np.asarray(config.get("output_times_s", np.linspace(0, end, config["frames"])), dtype=float)
    if (times.ndim != 1 or len(times) < 2 or times[0] != 0 or times[-1] != end
            or not np.isfinite(times).all() or np.any(np.diff(times) <= 0)):
        raise ValueError("Output times must strictly increase through the requested horizon")
    left, right, rate = pairs
    survives, product_row = products
    v, i = np.maximum(-sizes, 0), np.maximum(sizes, 0)
    opposed = (sizes[left] < 0) & (sizes[right] > 0)
    recombination = np.where(opposed, np.minimum(v[left], i[right]), 0)
    state = np.r_[y0, 0., 0., 0.]
    injected = np.array([y0 @ v, y0 @ i])
    samples = []

    def derivative(time, current):
        a = np.maximum(current[:-3], 0)
        lost = a * sinks
        recombined = (rate * a[left] * a[right]) @ recombination
        return np.r_[reactions(time, a) - lost, lost @ v, lost @ i, recombined]

    def jacobian(_, current):
        a = np.maximum(current[:-3], 0)
        active = current[:-3] >= 0
        j = np.zeros((len(current), len(current)))
        for column, partner in ((left, right), (right, left)):
            sensitivity = rate * a[partner] * active[column]
            np.add.at(j, (left, column), -sensitivity)
            np.add.at(j, (right, column), -sensitivity)
            np.add.at(j, (product_row, column[survives]), sensitivity[survives])
            np.add.at(j[-1], column, sensitivity * recombination)
        indices = np.arange(len(sizes))
        loss = sinks * active
        j[indices, indices] -= loss
        j[-3, :-3] = loss * v
        j[-2, :-3] = loss * i
        return j

    def observe(time, current):
        minimum = float(np.min(current))
        if minimum < -1e-7:
            location = int(np.argmin(current))
            quantity = str(sizes[location]) if location < len(sizes) else "ledger"
            raise RuntimeError(f"Open CD produced a negative population {minimum:.3g} for {quantity} at {time:.9g} s")
        a = np.maximum(current[:-3], 0)
        vacancy, interstitial = a @ v, a @ i
        sv, si, rec = current[-3:]
        if max(abs(vacancy + sv + rec - injected[0]), abs(interstitial + si + rec - injected[1])) > 2e-6:
            raise RuntimeError("Open CD does not balance injected and initial defects")
        if max(a[0], a[-1]) * abs(sizes[0]) > 1e-4:
            raise RuntimeError("Open CD reached its cluster size cutoff")
        return {"time_s": float(time), "V": float(vacancy), "I": float(interstitial),
                "spectrum": {("I" if n > 0 else "V") + str(abs(n)): float(count)
                             for n, count in zip(sizes, a) if count > 1e-13},
                "ledger": {"injected_V": float(injected[0]), "injected_I": float(injected[1]),
                           "sink_V": float(sv), "sink_I": float(si), "recombined_pairs": float(rec)}}

    previous = 0.0
    requested = set(times)
    for t in sorted({0., end, *pulses}):
        if t > previous:
            inner = times[(times > previous) & (times < t)]
            # Reset elapsed time for each packet so a fast transient does not
            # have to advance from the floating-point spacing of absolute time.
            ticks = (np.r_[inner, t] - previous) / end
            solution = solve_ivp(derivative, (0., ticks[-1]), state, t_eval=ticks,
                                 method="Radau", jac=jacobian, rtol=rtol, atol=rtol * .001)
            if not solution.success:
                raise RuntimeError(f"Open CD integration failed over [{previous:.9g}, {t:.9g}] s: {solution.message}")
            samples.extend(observe(at, value) for at, value in zip(inner, solution.y.T[:-1], strict=True))
            state = solution.y[:, -1].copy()
        for _, added, _ in pulses.get(t, ()):
            if np.any(abs(added) >= sizes[-1]):
                raise ValueError("Source packet exceeds the CD cluster-size range")
            np.add.at(state, np.searchsorted(sizes, added), 1.)
            injected += [-added[added < 0].sum(), added[added > 0].sum()]
        if t in requested:
            samples.append(observe(t, state))
        previous = t
    return samples
