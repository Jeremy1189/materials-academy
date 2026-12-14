"""Single-slip-plane, overdamped discrete line-tension dislocation dynamics."""

from dataclasses import asdict, dataclass

import numpy as np
from scipy.integrate import solve_ivp
from scipy.stats import poisson


@dataclass(frozen=True)
class GlideParameters:
    burgers_nm: float = .274114
    line_tension_nn: float = 6.
    drag_pa_s: float = .038
    ramp_ns: float = 1.45
    duration_ns: float = 2.65
    end_gpa: float = 3.8
    radius_nm: float = .55
    v_strength_gpa: float = 4.
    i_strength_gpa: float = 5.
    nodes: int = 96
    frames: int = 107


def bcc_slip_patch(box_a, center_a):
    """Define a [111](1 -1 0) slip patch around a fixed periodic image."""
    box = np.asarray(box_a, dtype=float)
    center = np.asarray(center_a, dtype=float)
    if (box.shape != (3,) or center.shape != (3,) or np.any(box <= 0)
            or not np.isfinite(np.r_[box, center]).all()):
        raise ValueError("Expected finite orthogonal source geometry")
    glide = np.ones(3) / np.sqrt(3)
    normal = np.array([1, -1, 0]) / np.sqrt(2)
    line = np.cross(glide, normal)
    axes = np.stack((line, glide, normal))
    extents = np.abs(axes[:2]) @ (box * .05)
    return {"box_a": box.tolist(), "center_a": center.tolist(), "basis_xyz": axes.tolist(),
            "line_bounds_nm": [-float(extents[0]), float(extents[0])],
            "initial_glide_nm": -float(extents[1]) - .8,
            "readout_glide_nm": float(extents[1]) * .5}


def sample_homogeneous_objects(spectrum, box_a, seed):
    """Generate one marked homogeneous Poisson realization of a CD spectrum.

    One stream per species makes early and late draws paired by quantile.
    Drawn positions are model inputs to DDD, with no atomistic lineage.
    """
    box = np.asarray(box_a, dtype=float)
    if (box.shape != (3,) or np.any(box <= 0) or not np.isfinite(box).all()
            or type(seed) is not int or seed < 0):
        raise ValueError("Invalid CD reconstruction geometry or seed")
    objects = []
    for label, mean in sorted(spectrum.items()):
        if (label[0] not in "VI" or not label[1:].isdigit() or int(label[1:]) < 1
                or not np.isfinite(mean) or mean < 0):
            raise ValueError("Invalid CD spectrum")
        size = int(label[1:]) * (1 if label[0] == "I" else -1)
        rng = np.random.default_rng(np.random.SeedSequence([seed, 2 * abs(size) + int(size > 0)]))
        uniform = max(rng.random(), np.finfo(float).tiny)
        count = int(poisson.ppf(uniform, mean)) if mean else 0
        for position in rng.uniform(0., box, size=(count, 3)):
            objects.append({"signed_size": size, "position_a": position.tolist()})
    return objects


def project_obstacles(objects, patch, parameters):
    """Intersect spherical effective obstacles with the specified slip plane."""
    box = np.asarray(patch["box_a"])
    center = np.asarray(patch["center_a"])
    axes = np.asarray(patch["basis_xyz"])
    result = []
    for index, obj in enumerate(objects):
        size = obj["signed_size"]
        position = np.asarray(obj["position_a"], dtype=float)
        if type(size) is not int or size == 0 or position.shape != (3,) or not np.isfinite(position).all():
            raise ValueError("Invalid obstacle position or size")
        delta = position - center
        delta -= np.rint(delta / box) * box
        x, y, z = axes @ delta * .1
        radius = parameters.radius_nm * np.cbrt(abs(size))
        if abs(z) >= radius:
            continue
        chord = np.sqrt(radius**2 - z**2)
        strength = parameters.i_strength_gpa if size > 0 else parameters.v_strength_gpa
        # Retain a resolved Gaussian core near tangency, while depth vanishes.
        sigma = max(.16, chord / 1.25)
        depth_per_length = strength * parameters.burgers_nm * (chord / radius) * sigma * np.sqrt(np.e)
        result.append({"source_index": index, "signed_size": size, "x_nm": float(x), "y_nm": float(y),
                       "normal_nm": float(z), "sphere_radius_nm": float(radius), "chord_nm": float(chord),
                       "sigma_nm": float(sigma), "depth_nn": float(depth_per_length)})
    return result


def simulate_glide(patch, obstacles, parameters=GlideParameters(), *, rtol=2e-7):
    """Evolve a periodic nodal line with PK loading and localized pin forces.

    The line is a graph over equally spaced x nodes. Force balance uses the
    discrete derivative of the segment length and Gaussian obstacle energy.
    The mobility is a scalar drag per projected line length.
    """
    p = parameters
    values = tuple(asdict(p).values())
    if (not np.isfinite(values).all() or min(values) <= 0 or p.nodes < 12 or p.frames < 2
            or p.ramp_ns > p.duration_ns or rtol <= 0):
        raise ValueError("Invalid glide parameters")
    xmin, xmax = patch["line_bounds_nm"]
    length = xmax - xmin
    if length <= 0 or patch["readout_glide_nm"] <= patch["initial_glide_nm"]:
        raise ValueError("Invalid glide domain")
    x = np.linspace(xmin, xmax, p.nodes, endpoint=False)
    dx = length / p.nodes
    oy = np.asarray([o["y_nm"] for o in obstacles])[:, None]
    sigma2 = np.square([o["sigma_nm"] for o in obstacles])[:, None]
    ox = np.asarray([o["x_nm"] for o in obstacles])[:, None]
    gap_x = x - ox
    gap_x -= length * np.rint(gap_x / length)
    x_weights = np.asarray([o["depth_nn"] for o in obstacles])[:, None] * np.exp(-.5 * gap_x**2 / sigma2)

    def traction(t):
        return p.end_gpa * min(t / p.ramp_ns, 1.)

    def resisting_force(y):
        gap_y = y - oy
        return np.sum(x_weights * gap_y / sigma2 * np.exp(-.5 * gap_y**2 / sigma2), axis=0)

    def derivative(t, y):
        slope = np.roll(y, -1) - y
        tangent = slope / np.hypot(dx, slope)
        tension_per_length = p.line_tension_nn * (tangent - np.roll(tangent, 1)) / dx
        return (tension_per_length + traction(t) * p.burgers_nm - resisting_force(y)) / p.drag_pa_s

    time = np.linspace(0, p.duration_ns, p.frames)
    y0 = np.full(p.nodes, patch["initial_glide_nm"])
    run = solve_ivp(derivative, (0, p.duration_ns), y0, t_eval=time, method="LSODA",
                    rtol=rtol, atol=rtol * .1)
    if not run.success or run.y.shape != (p.nodes, p.frames) or not np.isfinite(run.y).all():
        raise RuntimeError(f"Glide integration failed: {run.message}")
    y = run.y.T
    mean = y.mean(axis=1)
    bow = np.ptp(y, axis=1)
    crossing = np.flatnonzero(mean >= patch["readout_glide_nm"])
    readout = None
    if crossing.size:
        j = crossing[0]
        readout = float(np.interp(patch["readout_glide_nm"], mean[j-1:j+1], time[j-1:j+1]))
    return {"x_nm": x.tolist(), "time_ns": time.tolist(), "stress_gpa": [traction(t) for t in time],
            "line_y_nm": y.tolist(), "mean_glide_nm": mean.tolist(), "bow_nm": bow.tolist(),
            "max_bow_nm": float(np.max(bow)), "readout_time_ns": readout,
            "swept_area_nm2": float(length * (mean[-1] - mean[0])),
            "max_resisting_force_nn_per_nm": float(max(np.max(resisting_force(row)) for row in y))}
