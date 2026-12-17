"""Terrain path profiles: sampling the great circle, earth bulge, Fresnel zone and a
clear / marginal / blocked verdict (owner, 2026-12-17; design 2026-12-17-path-profile).

Elevation comes in as a function, so this module never reads files or the network. The
verdict is geometry only: no propagation, path loss or diffraction.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from beam_navigator.core.geometry import distance_km
from beam_navigator.core.models import LatLon

K_FACTOR = 4 / 3  # standard atmosphere: radio waves bend as if the earth were larger
FRESNEL_CLEAR = 0.6  # clearance of the first Fresnel zone counted as a clear path
EARTH_RADIUS_M = 6_371_000.0
SAMPLE_STEP_M = 30.0  # about one SRTM 1 arc-second sample
MAX_SAMPLES = 4000  # caps the work on long paths (a Pi must stay responsive)
COVERAGE_NORTH = 60.0  # SRTM covers 56 S to 60 N
COVERAGE_SOUTH = -56.0
SPEED_OF_LIGHT_M_MHZ = 299.792458  # wavelength in m = this / MHz

Elevation = Callable[[LatLon], float | None]  # metres; None = no data at that point
Verdict = Literal["clear", "marginal", "blocked"]


@dataclass(frozen=True)
class Terrain:
    """Ground heights at equal spacing from the near end (index 0) to the far end."""

    distance_m: float
    ground_m: tuple[float | None, ...]


@dataclass(frozen=True)
class ProfilePoint:
    d_m: float
    ground_m: float  # includes the earth bulge, so the line of sight is straight
    los_m: float
    fresnel_m: float  # first Fresnel zone radius


@dataclass(frozen=True)
class Assessment:
    verdict: Verdict
    worst_index: int
    worst_d_m: float
    above_los_m: float  # ground above the line of sight at the worst point; negative below
    points: tuple[ProfilePoint, ...]


def tile_name(lat: float, lon: float) -> str:
    """The 1x1 degree tile holding a point, named by its south-west corner: N39W075."""
    south, west = math.floor(lat), math.floor(lon)
    ns = "N" if south >= 0 else "S"
    ew = "E" if west >= 0 else "W"
    return f"{ns}{abs(south):02d}{ew}{abs(west):03d}"


def in_coverage(point: LatLon) -> bool:
    return COVERAGE_SOUTH <= point.lat < COVERAGE_NORTH


def sample_count(distance_m: float) -> int:
    return min(MAX_SAMPLES, max(2, math.ceil(distance_m / SAMPLE_STEP_M) + 1))


def along(origin: LatLon, target: LatLon, n: int) -> list[LatLon]:
    """n points on the great circle, both ends included."""
    lat1, lon1 = math.radians(origin.lat), math.radians(origin.lon)
    lat2, lon2 = math.radians(target.lat), math.radians(target.lon)
    angle = distance_km(origin, target) * 1000 / EARTH_RADIUS_M
    if angle == 0:
        return [origin] * n
    points = []
    for i in range(n):
        f = i / (n - 1)
        a = math.sin((1 - f) * angle) / math.sin(angle)
        b = math.sin(f * angle) / math.sin(angle)
        x = a * math.cos(lat1) * math.cos(lon1) + b * math.cos(lat2) * math.cos(lon2)
        y = a * math.cos(lat1) * math.sin(lon1) + b * math.cos(lat2) * math.sin(lon2)
        z = a * math.sin(lat1) + b * math.sin(lat2)
        points.append(
            LatLon(math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x)))
        )
    return points


def _points(origin: LatLon, target: LatLon) -> list[LatLon]:
    return along(origin, target, sample_count(distance_km(origin, target) * 1000))


def tiles_along(origin: LatLon, target: LatLon) -> list[str]:
    return sorted({tile_name(p.lat, p.lon) for p in _points(origin, target)})


def sample(origin: LatLon, target: LatLon, elevation: Elevation) -> Terrain:
    points = _points(origin, target)
    return Terrain(distance_km(origin, target) * 1000, tuple(elevation(p) for p in points))


def assess(
    terrain: Terrain,
    near_height_m: float,
    far_height_m: float,
    freq_mhz: float,
    k: float = K_FACTOR,
) -> Assessment | None:
    """None when any ground height is unknown (invariant 4: never a verdict on a gap)."""
    ground = terrain.ground_m
    if any(g is None for g in ground):
        return None
    heights = [float(g) for g in ground if g is not None]
    n, total = len(heights), terrain.distance_m
    step = total / (n - 1)
    wavelength = SPEED_OF_LIGHT_M_MHZ / freq_mhz
    near_top, far_top = heights[0] + near_height_m, heights[-1] + far_height_m
    points = []
    for i, height in enumerate(heights):
        d1 = i * step
        d2 = max(0.0, total - d1)
        bulge = d1 * d2 / (2 * k * EARTH_RADIUS_M)
        los = near_top + (far_top - near_top) * (d1 / total if total else 0.0)
        fresnel = math.sqrt(wavelength * d1 * d2 / total) if total else 0.0
        points.append(ProfilePoint(d1, height + bulge, los, fresnel))
    interior = range(1, n - 1)
    if not interior:
        return Assessment("clear", 0, 0.0, points[0].ground_m - points[0].los_m, tuple(points))
    above = {i: points[i].ground_m - points[i].los_m for i in interior}
    worst_block = max(interior, key=lambda i: above[i])
    if above[worst_block] > 0:
        verdict: Verdict = "blocked"
        worst = worst_block
    else:
        worst = min(interior, key=lambda i: -above[i] / max(points[i].fresnel_m, 1e-9))
        ratio = -above[worst] / max(points[worst].fresnel_m, 1e-9)
        verdict = "marginal" if ratio < FRESNEL_CLEAR else "clear"
    return Assessment(verdict, worst, points[worst].d_m, above[worst], tuple(points))
