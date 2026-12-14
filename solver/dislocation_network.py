"""Fixed-topology 3D DDD with OpenDiS segment forces and defect obstacle fields."""

from dataclasses import dataclass
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location

import numpy as np


@dataclass(frozen=True)
class NetworkParameters:
    burgers_nm: float = .274114
    shear_gpa: float = 160.
    poisson: float = .28
    core_a_nm: float = .45
    core_tension_nn: float = 1.2
    drag_pa_s: float = .23
    stress_gpa: float = 9.
    duration_ns: float = 1.25
    radius_nm: float = .60
    vacancy_strength_gpa: float = 4.5
    interstitial_strength_gpa: float = 5.
    nodes_per_arm: int = 13
    steps: int = 400
    frames: int = 101


def load_segment_kernel(path):
    """Load the pinned, standalone OpenDiS v0.1.0 NumPy force implementation."""
    expected = "2bf386bd5eefd6e85f58a2fc115ae115f5bd1e7951c85c45b9b2d08532e667c6"
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Expected the OpenDiS v0.1.0 analytic segment-force source")
    spec = spec_from_file_location("opendis_segment_force", path)
    kernel = module_from_spec(spec)
    spec.loader.exec_module(kernel)
    upstream = kernel.RemoteNodeForce

    def remote(x1, x2, x3, x4, b1, b2, core, shear, poisson):
        # The upstream near-parallel correction calls back with Python lists.
        # The upstream general branch also assumes a homogeneous angle batch.
        vectors = [np.atleast_2d(np.asarray(value, dtype=float)) for value in (x1, x2, x3, x4, b1, b2)]
        u, v = vectors[1] - vectors[0], vectors[3] - vectors[2]
        u /= np.linalg.norm(u, axis=1)[:, None]
        v /= np.linalg.norm(v, axis=1)[:, None]
        cosine = np.sum(u * v, axis=1)
        parallel = 1 - cosine**2 < 1e-6
        forces = np.empty((4, len(cosine), 3))
        for mask in (parallel, ~parallel):
            if np.any(mask):
                forces[:, mask] = upstream(*(value[mask] for value in vectors), core, shear, poisson)
        return tuple(forces)

    kernel.RemoteNodeForce = remote
    kernel.print = lambda message: None  # Upstream emits a diagnostic for every near-parallel correction.
    return kernel.python_segseg_force_vec


def sphere_obstacles(objects, patch, parameters):
    """Lift a snapshot into an open slip patch with a common crystal basis."""
    axes = np.asarray(patch["basis_xyz"])
    box = np.asarray(patch["box_a"])
    center = np.asarray(patch["center_a"])
    obstacles = []
    for index, obj in enumerate(objects):
        size = obj["signed_size"]
        pos = np.asarray(obj["position_a"], dtype=float)
        if type(size) is not int or size == 0 or pos.shape != (3,) or not np.isfinite(pos).all():
            raise ValueError("Invalid defect object")
        delta = pos - center
        delta -= np.rint(delta / box) * box
        xyz = axes @ delta * .1
        sigma = parameters.radius_nm * np.cbrt(abs(size)) / 1.25
        strength = parameters.vacancy_strength_gpa if size < 0 else parameters.interstitial_strength_gpa
        obstacles.append({"source_index": index, "signed_size": size, "center_nm": xyz.tolist(),
                          "sigma_nm": float(sigma), "depth_nn": float(strength * parameters.burgers_nm * sigma * np.sqrt(np.e))})
    return obstacles


def pinned_sources(parameters):
    """Make two closed sources on BCC {110} planes 60 degrees apart.

    Each mobile arm is closed with a three-segment fixed return path.
    Coordinates are a local orthonormal frame with Burgers vectors along y.
    """
    p = parameters
    nodes, segments, planes, pinned, ids = [], [], [], [], []
    for side, phi in enumerate((0., np.pi / 3)):
        x = np.array([np.cos(phi), 0., np.sin(phi)])
        normal = np.array([-np.sin(phi), 0., np.cos(phi)])
        y = np.array([0., 1., 0.])
        start = -1.3 - side * .9
        half = 5.5
        origin = start * y + (side * .46) * normal
        arm = origin + np.linspace(-half, half, p.nodes_per_arm)[:, None] * x
        back = arm[[0, -1]] - (5.5 + side * .45) * y
        poly = np.r_[arm, back[::-1]]
        count = len(poly)
        offset = len(nodes)
        nodes.extend(poly)
        segments.extend((offset + i, offset + (i + 1) % count) for i in range(count))
        ids.extend([side] * count)
        planes.extend([normal] * count)
        pinned.extend(i in (0, p.nodes_per_arm - 1, p.nodes_per_arm, p.nodes_per_arm + 1) for i in range(count))
    return (np.asarray(nodes), np.asarray(segments), np.asarray(planes), np.asarray(pinned), np.asarray(ids))


def elastic_pair_forces(kernel, start, end, burgers, pair_a, pair_b, p):
    """Evaluate the endpoint forces of a batch of segment pairs."""
    force = np.asarray(kernel(start[pair_a], end[pair_a], start[pair_b], end[pair_b],
                              burgers[pair_a], burgers[pair_b], p.shear_gpa, p.poisson, p.core_a_nm))
    if not np.isfinite(force).all():
        raise RuntimeError("OpenDiS segment force returned a nonfinite result")
    return force


def simulate_network(kernel, obstacles, parameters=NetworkParameters(), *, coupled=True):
    """Integrate a pinned two-source network by the explicit midpoint rule."""
    p = parameters
    if p.steps % (p.frames - 1):
        raise ValueError("Output cadence must divide integration steps")
    initial, segments, plane, pinned, network = pinned_sources(p)
    a, b = segments.T
    before, after = np.empty_like(a), np.empty_like(b)
    before[b] = a
    after[a] = b
    left, right = np.triu_indices(len(segments))
    if not coupled:
        same = network[a[left]] == network[a[right]]
        left, right = left[same], right[same]
    self_pair = left == right
    centers = np.array([row["center_nm"] for row in obstacles], dtype=float).reshape(-1, 3)
    sigmas2 = np.square([row["sigma_nm"] for row in obstacles])
    depth = np.array([row["depth_nn"] for row in obstacles])
    burgers = np.tile([0., p.burgers_nm, 0.], (len(segments), 1))
    load_normal = np.array([-.5, 0., np.sqrt(.75)])
    dt = p.duration_ns / p.steps

    def velocity(time, nodes):
        x0, x1 = nodes[a], nodes[b]
        vector = x1 - x0
        length = np.linalg.norm(vector, axis=1)
        if np.min(length) < .035:
            raise RuntimeError("DDD needs remeshing: segment collapsed")
        arm = .5 * np.bincount(np.r_[a, b], np.tile(length, 2), minlength=len(nodes))
        ramp = min(time / (.65 * p.duration_ns), 1.)
        fpk = np.cross(p.stress_gpa * ramp * p.burgers_nm * load_normal, vector) * .5
        endforce = p.core_tension_nn * vector / length[:, None]
        force = np.zeros_like(nodes)
        np.add.at(force, a, fpk + endforce)
        np.add.at(force, b, fpk - endforce)
        f1, f2, f3, f4 = elastic_pair_forces(kernel, x0, x1, burgers, left, right, p)
        np.add.at(force, a[left], f1)
        np.add.at(force, b[left], f2)
        np.add.at(force, a[right[~self_pair]], f3[~self_pair])
        np.add.at(force, b[right[~self_pair]], f4[~self_pair])
        # Localized Gaussian force per unit line length, sampled along each arm.
        for q in (.2113248654, .7886751346):
            point = x0 + q * vector
            delta = point[:, None, :] - centers[None, :, :]
            g = -(.5 * length[:, None]) * (depth / sigmas2) * np.exp(
                -.5 * np.sum(delta**2, axis=2) / sigmas2)
            force_q = np.sum(g[..., None] * delta, axis=1)
            np.add.at(force, a, (1 - q) * force_q)
            np.add.at(force, b, q * force_q)
        tangent = nodes[after] - nodes[before]
        glide = np.cross(plane, tangent)
        glide /= np.linalg.norm(glide, axis=1)[:, None]
        tangent = np.cross(glide, plane)
        projected_speed = np.sum(force * glide, axis=1) / (arm * p.drag_pa_s)
        # Tangential redistribution balances the two adjacent segment lengths.
        # It does not represent slip and does not alter the fixed connectivity.
        left_length = np.linalg.norm(nodes - nodes[before], axis=1)
        right_length = np.linalg.norm(nodes[after] - nodes, axis=1)
        speed = projected_speed[:, None] * glide + (2 * (right_length - left_length))[:, None] * tangent
        speed[pinned] = 0.
        return speed, float(np.min(length))

    frames = [initial.tolist()]
    nodes = initial.copy()
    min_length = float("inf")
    cadence = p.steps // (p.frames - 1)
    for step in range(p.steps):
        time = step * dt
        vel, l1 = velocity(time, nodes)
        middle = nodes + .5 * dt * vel
        vel, l2 = velocity(time + .5 * dt, middle)
        nodes += dt * vel
        min_length = min(min_length, l1, l2)
        if not np.isfinite(nodes).all():
            raise RuntimeError("Nonfinite DDD nodes")
        if (step + 1) % cadence == 0:
            frames.append(nodes.tolist())
    series = np.asarray(frames)
    plane_error = float(np.max(abs(np.sum((series - initial) * plane, axis=2))))
    if plane_error > 1e-9 or not np.array_equal(nodes[pinned], initial[pinned]):
        raise RuntimeError("Pinned-node or slip-plane constraint changed")
    bow = [np.max((series[:, network == side, 1] - initial[network == side, 1]), axis=1).tolist()
           for side in range(2)]
    return {"time_ns": np.linspace(0, p.duration_ns, len(frames)).tolist(), "nodes_nm": frames,
            "segments": segments.tolist(), "source_ids": network.tolist(), "pinned": pinned.tolist(),
            "max_forward_nm": [max(values) for values in bow], "forward_nm": bow,
            "minimum_segment_nm": min_length, "slip_plane_error_nm": plane_error}
