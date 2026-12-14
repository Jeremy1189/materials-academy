"""Map a finite-rate periodic planar sink to a spatial hop or averaged loss."""
import math


def crossing_probability(normal_step_a, extrapolation_length_a):
    """Return per-crossing capture for the resistance length D_normal / kappa.

    A nearest-neighbor transmitted-or-captured hop with spacing h adds the
    resistance length h(1/p - 1/2) at a periodic plane. The maximum capture
    probability resolves an extrapolation length of h/2.
    """
    if (not math.isfinite(normal_step_a) or normal_step_a <= 0.
            or not math.isfinite(extrapolation_length_a) or extrapolation_length_a < normal_step_a / 2.):
        raise ValueError('Interface extrapolation length must be finite and at least half the normal hop length')
    return normal_step_a / (extrapolation_length_a + normal_step_a / 2.)


def homogeneous_sink_strength(period_a, extrapolation_length_a):
    """Return inverse diffusion-normalized uniform-birth lifetime in A^-2.

    The interval between identical interfaces has length L. Diffusion with
    a Robin condition on each end has mean trapping time
    (L^2/12 + L D/(2 kappa)) / D for uniform birth and no other loss.
    """
    if (not math.isfinite(period_a) or period_a <= 0.
            or not math.isfinite(extrapolation_length_a) or extrapolation_length_a < 0.):
        raise ValueError('Expected a positive period and finite nonnegative resistance length')
    return 1. / (period_a**2 / 12. + period_a * extrapolation_length_a / 2.)
