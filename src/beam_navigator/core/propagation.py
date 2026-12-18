"""Path loss, noise and the contact rating (owner, 2026-12-17; decision 52).

Line of sight alone called routine VHF contacts impossible. Here the loss beyond free space
comes from ITU-R P.526 delta-Bullington diffraction over the real profile, or from ITU-R
P.452 median troposcatter when that is lower, plus gas absorption from 10 GHz up. Noise is
ITU-R P.372 rural man-made noise with a 2 dB receiver. Normal conditions only: no ducting,
rain or openings. Pure: no UI, network or database.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

AE_KM = 6371.0 * 4 / 3  # effective earth radius, k = 4/3
SPEED_OF_LIGHT_M_MHZ = 299.792458
RECEIVER_NF_DB = 2.0
SURFACE_REFRACTIVITY = 325.0  # N0, mid-latitude sea level
GROUND_PERMITTIVITY = 22.0  # average land
GROUND_CONDUCTIVITY = 0.003  # S/m
MIN_EFFECTIVE_HEIGHT_M = 0.5  # keeps the smooth-earth terms finite for an antenna on the ground

# Specific attenuation of a standard atmosphere (7.5 g/m3, sea level), dB/km: approximate
# readings of ITU-R P.676 Fig. 1 at amateur microwave bands, interpolated log-log.
GAS_DB_PER_KM: tuple[tuple[float, float], ...] = (
    (10_000.0, 0.015), (24_000.0, 0.20), (47_000.0, 0.35), (76_000.0, 0.40),
)  # fmt: skip

Mode = Literal["SSB", "CW", "FT8"]
MODES: dict[Mode, tuple[float, float]] = {  # bandwidth Hz, SNR needed dB
    "SSB": (2400.0, 10.0),
    "CW": (500.0, 3.0),
    "FT8": (2500.0, -20.0),
}
Rating = Literal["Easy", "Good", "Workable", "Tough", "Unlikely"]
RATINGS: tuple[Rating, ...] = ("Easy", "Good", "Workable", "Tough", "Unlikely")
Mechanism = Literal["line of sight", "diffraction", "troposcatter"]


@dataclass(frozen=True)
class Diffraction:
    loss_db: float
    edge_index: int | None  # the profile point nearest the main diffracting edge
    terrain_db: float  # what the real terrain adds over a smooth earth


@dataclass(frozen=True)
class PathLoss:
    total_db: float
    free_space_db: float
    beyond_db: float  # diffraction or troposcatter excess over free space
    gas_db: float
    mechanism: Mechanism
    edge_index: int | None
    terrain_db: float


def free_space_db(mhz: float, d_km: float) -> float:
    return 32.45 + 20 * math.log10(mhz) + 20 * math.log10(max(d_km, 1e-6))


def knife_edge_db(nu: float) -> float:
    if nu <= -0.78:
        return 0.0
    return 6.9 + 20 * math.log10(math.sqrt((nu - 0.1) ** 2 + 1) + nu - 0.1)


def _bullington(
    d: Sequence[float], h: Sequence[float], hts: float, hrs: float, wavelength: float,
    ae_km: float,
) -> tuple[float, int | None]:  # fmt: skip
    """P.526 Bullington: heights above sea level in m, distances in km."""
    n, total = len(d), d[-1]
    if n < 3 or total <= 0:
        return 0.0, None
    ce = 1 / ae_km
    interior = range(1, n - 1)

    def bulged(i: int) -> float:
        return h[i] + 500 * ce * d[i] * (total - d[i])

    stim_i = max(interior, key=lambda i: (bulged(i) - hts) / d[i])
    stim = (bulged(stim_i) - hts) / d[stim_i]
    str_ = (hrs - hts) / total
    if stim < str_:  # line of sight: the edge closest to the ray
        def nu(i: int) -> float:
            clearance = bulged(i) - (hts * (total - d[i]) + hrs * d[i]) / total
            return clearance * math.sqrt(0.002 * total / (wavelength * d[i] * (total - d[i])))

        edge = max(interior, key=nu)
        luc = knife_edge_db(nu(edge))
    else:
        srim = max((bulged(i) - hrs) / (total - d[i]) for i in interior)
        dbp = (hrs - hts + srim * total) / (stim + srim)
        nub = (hts + stim * dbp - (hts * (total - dbp) + hrs * dbp) / total) * math.sqrt(
            0.002 * total / (wavelength * dbp * (total - dbp))
        )
        luc = knife_edge_db(nub)
        edge = min(interior, key=lambda i: abs(d[i] - dbp))
    loss = luc + (1 - math.exp(-luc / 6)) * (10 + 0.02 * total)
    return loss, (edge if luc > 0 else None)


def _first_term(d_km: float, hte: float, hre: float, ghz: float, adft: float) -> float:
    """P.452 first-term spherical-earth diffraction over land, horizontal polarisation."""
    ground = (GROUND_PERMITTIVITY - 1) ** 2 + (18 * GROUND_CONDUCTIVITY / ghz) ** 2
    k = 0.036 * math.pow(adft * ghz, -1 / 3) * math.pow(ground, -0.25)
    beta = (1 + 1.6 * k**2 + 0.67 * k**4) / (1 + 4.5 * k**2 + 1.53 * k**4)
    x = 21.88 * beta * math.pow(ghz / adft**2, 1 / 3) * d_km

    def g(height: float) -> float:
        b = beta * 0.9575 * math.pow(ghz**2 / adft, 1 / 3) * height
        value = (
            17.6 * math.sqrt(b - 1.1) - 5 * math.log10(b - 1.1) - 8
            if b > 2
            else 20 * math.log10(b + 0.1 * b**3)
        )
        return max(value, 2 + 20 * math.log10(k))

    if x >= 1.6:
        fx = 11 + 10 * math.log10(x) - 17.6 * x
    else:
        fx = -20 * math.log10(x) - 5.6488 * math.pow(x, 1.425)
    return -fx - g(hte) - g(hre)


def _spherical(d_km: float, hte: float, hre: float, mhz: float, ae_km: float) -> float:
    """P.526/P.452 spherical-earth diffraction for effective heights above a smooth earth."""
    ghz, wavelength = mhz / 1000, SPEED_OF_LIGHT_M_MHZ / mhz
    d_los = math.sqrt(2 * ae_km) * (math.sqrt(0.001 * hte) + math.sqrt(0.001 * hre))
    if d_km >= d_los:
        return _first_term(d_km, hte, hre, ghz, ae_km)
    c = (hte - hre) / (hte + hre)
    m = 250 * d_km**2 / (ae_km * (hte + hre))
    argument = max(-1.0, min(1.0, 3 * c / 2 * math.sqrt(3 * m / (m + 1) ** 3)))
    b = 2 * math.sqrt((m + 1) / (3 * m)) * math.cos(math.pi / 3 + math.acos(argument) / 3)
    dse1 = d_km * (1 + b) / 2
    dse2 = d_km - dse1
    hse = ((hte - 500 * dse1**2 / ae_km) * dse2 + (hre - 500 * dse2**2 / ae_km) * dse1) / d_km
    hreq = 17.456 * math.sqrt(dse1 * dse2 * wavelength / d_km)
    if hse > hreq:
        return 0.0
    aem = 500 * (d_km / (math.sqrt(hte) + math.sqrt(hre))) ** 2
    ldft = _first_term(d_km, hte, hre, ghz, aem)
    return 0.0 if ldft < 0 else (1 - hse / hreq) * ldft


def _effective_heights(
    d: Sequence[float], h: Sequence[float], hts: float, hrs: float
) -> tuple[float, float]:
    """P.452 smooth-surface fit, limited by obstructions: antenna heights above it."""
    total, n = d[-1], len(d)
    v1 = sum((d[i] - d[i - 1]) * (h[i] + h[i - 1]) for i in range(1, n))
    v2 = sum(
        (d[i] - d[i - 1]) * (h[i] * (2 * d[i] + d[i - 1]) + h[i - 1] * (d[i] + 2 * d[i - 1]))
        for i in range(1, n)
    )
    hstip = (2 * v1 * total - v2) / total**2
    hsrip = (v2 - v1 * total) / total**2
    interior = range(1, n - 1)
    big_h = {i: h[i] - (hts * (total - d[i]) + hrs * d[i]) / total for i in interior}
    hobs = max(big_h.values(), default=0.0)
    if hobs <= 0:
        hstp, hsrp = hstip, hsrip
    else:
        aobt = max(big_h[i] / d[i] for i in interior)
        aobr = max(big_h[i] / (total - d[i]) for i in interior)
        gt = aobt / (aobt + aobr)
        hstp, hsrp = hstip - hobs * gt, hsrip - hobs * (1 - gt)
    hst, hsr = min(h[0], hstp), min(h[-1], hsrp)
    return max(hts - hst, MIN_EFFECTIVE_HEIGHT_M), max(hrs - hsr, MIN_EFFECTIVE_HEIGHT_M)


def diffraction(
    d_km: Sequence[float], ground_m: Sequence[float], near_ant_m: float, far_ant_m: float,
    mhz: float, ae_km: float = AE_KM,
) -> Diffraction:  # fmt: skip
    """P.526 delta-Bullington: Ld = Lbulla + max(Ldsph - Lbulls, 0)."""
    wavelength = SPEED_OF_LIGHT_M_MHZ / mhz
    hts, hrs = ground_m[0] + near_ant_m, ground_m[-1] + far_ant_m
    actual, edge = _bullington(d_km, ground_m, hts, hrs, wavelength, ae_km)
    hte, hre = _effective_heights(d_km, ground_m, hts, hrs)
    smooth, smooth_edge = _bullington(d_km, [0.0] * len(d_km), hte, hre, wavelength, ae_km)
    sphere = _spherical(d_km[-1], hte, hre, mhz, ae_km)
    loss = actual + max(sphere - smooth, 0.0)
    return Diffraction(loss, edge if edge is not None else smooth_edge, actual - smooth)


def troposcatter_db(
    d_km: Sequence[float], ground_m: Sequence[float], near_ant_m: float, far_ant_m: float,
    mhz: float, gain_sum_dbi: float, ae_km: float = AE_KM, n0: float = SURFACE_REFRACTIVITY,
) -> float:  # fmt: skip
    """P.452 median (p = 50 %) troposcatter basic loss, gas excluded."""
    total, n = d_km[-1], len(d_km)
    hts, hrs = ground_m[0] + near_ant_m, ground_m[-1] + far_ant_m
    direct_t = (hrs - hts) / total - 1000 * total / (2 * ae_km)
    direct_r = (hts - hrs) / total - 1000 * total / (2 * ae_km)
    interior = range(1, n - 1)
    def horizon(height: float, gap: float, own: float) -> float:  # mrad
        return (height - own) / gap - 1000 * gap / (2 * ae_km)

    theta_t = max([direct_t] + [horizon(ground_m[i], d_km[i], hts) for i in interior])
    theta_r = max([direct_r] + [horizon(ground_m[i], total - d_km[i], hrs) for i in interior])
    theta = 1000 * total / ae_km + theta_t + theta_r
    ghz = mhz / 1000
    lf = 25 * math.log10(ghz) - 2.5 * math.log10(ghz / 2) ** 2
    lc = 0.051 * math.exp(0.055 * gain_sum_dbi)
    return 190.1 + lf + 20 * math.log10(total) + 0.573 * theta - 0.15 * n0 + lc


def gas_db(mhz: float, d_km: float) -> float:
    table = GAS_DB_PER_KM
    if mhz < table[0][0]:
        return 0.0
    if mhz >= table[-1][0]:
        return table[-1][1] * d_km
    for (f1, a1), (f2, a2) in zip(table, table[1:], strict=False):
        if f1 <= mhz <= f2:
            share = math.log(mhz / f1) / math.log(f2 / f1)
            return math.exp(math.log(a1) + share * (math.log(a2) - math.log(a1))) * d_km
    return 0.0


def path_loss(
    d_km: Sequence[float], ground_m: Sequence[float], near_ant_m: float, far_ant_m: float,
    mhz: float, gain_sum_dbi: float,
) -> PathLoss:  # fmt: skip
    """The lower of free space + diffraction and troposcatter, plus gas."""
    total = d_km[-1]
    free = free_space_db(mhz, total)
    bent = diffraction(d_km, ground_m, near_ant_m, far_ant_m, mhz)
    scatter = troposcatter_db(d_km, ground_m, near_ant_m, far_ant_m, mhz, gain_sum_dbi)
    gas = gas_db(mhz, total)
    if free + bent.loss_db <= scatter:
        mechanism: Mechanism = "line of sight" if bent.loss_db == 0 else "diffraction"
        beyond = bent.loss_db
    else:
        mechanism, beyond = "troposcatter", scatter - free
    return PathLoss(free + beyond + gas, free, beyond, gas, mechanism,
                    bent.edge_index, bent.terrain_db)  # fmt: skip


def noise_dbm(mhz: float, bandwidth_hz: float) -> float:
    """Thermal noise in the bandwidth plus P.372 rural man-made noise and a 2 dB receiver."""
    fa = max(0.0, 67.2 - 27.7 * math.log10(mhz))
    figure = 10 * math.log10(10 ** (fa / 10) + 10 ** (RECEIVER_NF_DB / 10) - 1)
    return -174 + 10 * math.log10(bandwidth_hz) + figure


def margin_db(
    loss_db: float, power_w: float, tx_gain_dbi: float, tx_feed_db: float,
    rx_gain_dbi: float, rx_feed_db: float, mhz: float, mode: Mode,
) -> float:  # fmt: skip
    """dB to spare over what the mode needs at the far receiver."""
    bandwidth, needed = MODES[mode]
    received = (10 * math.log10(power_w * 1000) - tx_feed_db + tx_gain_dbi - loss_db
                + rx_gain_dbi - rx_feed_db)  # fmt: skip
    return received - noise_dbm(mhz, bandwidth) - needed


def rating(margin: float) -> Rating:
    if margin >= 20:
        return "Easy"
    if margin >= 10:
        return "Good"
    if margin >= 0:
        return "Workable"
    if margin >= -10:
        return "Tough"
    return "Unlikely"
