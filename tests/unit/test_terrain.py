"""Path-profile geometry (core/terrain.py). Terrain here is synthetic: functions written by
the test, never real elevation data."""

import math

import pytest

from beam_navigator.core.maidenhead import grid_center
from beam_navigator.core.models import LatLon
from beam_navigator.core.terrain import (
    EARTH_RADIUS_M,
    K_FACTOR,
    Terrain,
    along,
    assess,
    in_coverage,
    sample,
    sample_count,
    tile_name,
    tiles_along,
)


def flat(n: int, distance_m: float, height: float = 0.0) -> Terrain:
    return Terrain(distance_m, tuple(height for _ in range(n)))


def test_tile_name() -> None:
    assert tile_name(39.6, -74.6) == "N39W075"
    assert tile_name(40.0, -74.0) == "N40W074"
    assert tile_name(-33.9, 151.2) == "S34E151"
    assert tile_name(0.5, 0.5) == "N00E000"


def test_tiles_along_crosses_edges() -> None:
    # FM29pt is near 39.8 N 74.7 W; FN20ab near 40.0 N 76.0 W: the path crosses 75 W and 40 N.
    tiles = tiles_along(grid_center("FM29pt"), grid_center("FN20ab"))
    assert tiles == ["N39W075", "N39W076", "N40W076"]


def test_in_coverage() -> None:
    assert in_coverage(LatLon(39.8, -74.7))
    assert not in_coverage(LatLon(61.0, 10.0))
    assert not in_coverage(LatLon(-60.0, 10.0))


def test_sample_count_caps() -> None:
    assert sample_count(480_000) == 4000
    assert sample_count(10) == 2
    assert sample_count(300) == 11


def test_along_endpoints() -> None:
    a, b = LatLon(39.8, -74.7), LatLon(40.6, -75.4)
    points = along(a, b, 5)
    assert len(points) == 5
    assert math.isclose(points[0].lat, a.lat, abs_tol=1e-9)
    assert math.isclose(points[-1].lon, b.lon, abs_tol=1e-9)


def test_sample_uses_elevation_function() -> None:
    a, b = LatLon(39.8, -74.7), LatLon(39.8, -74.6)
    terrain = sample(a, b, lambda p: 5.0)
    assert len(terrain.ground_m) >= 2
    assert set(terrain.ground_m) == {5.0}
    assert terrain.distance_m == pytest.approx(8_550, rel=0.01)


def test_flat_short_path_clear() -> None:
    result = assess(flat(400, 10_000), 30.0, 30.0, 10368)
    assert result is not None and result.verdict == "clear"


def test_ridge_blocks() -> None:
    ground = [0.0] * 1001
    ground[500] = 200.0
    result = assess(Terrain(50_000, tuple(ground)), 10.0, 10.0, 1296)
    assert result is not None and result.verdict == "blocked"
    assert result.worst_d_m == pytest.approx(25_000, abs=50)
    assert result.above_los_m > 0


def test_ridge_in_fresnel_only_marginal() -> None:
    n, distance, freq = 401, 20_000.0, 1296.0
    mid = n // 2
    d1 = d2 = distance / 2
    bulge = d1 * d2 / (2 * K_FACTOR * EARTH_RADIUS_M)
    f1 = math.sqrt((299.792458 / freq) * d1 * d2 / distance)
    ground = [0.0] * n
    ground[mid] = 30.0 - 0.3 * f1 - bulge  # line of sight is 30 m all the way
    result = assess(Terrain(distance, tuple(ground)), 30.0, 30.0, freq)
    assert result is not None and result.verdict == "marginal"
    assert result.worst_index == mid


def test_curvature_blocks_long_flat_path() -> None:
    result = assess(flat(2000, 100_000), 10.0, 10.0, 10368)
    assert result is not None and result.verdict == "blocked"


def test_frequency_changes_verdict() -> None:
    n, distance = 401, 20_000.0
    bulge = (distance / 2) ** 2 / (2 * K_FACTOR * EARTH_RADIUS_M)
    ground = [0.0] * n
    # 8 m below the line once the bulge is added: 0.6 F1 is about 7.2 m at 10368 MHz
    # and about 61 m at 144 MHz at mid-path.
    ground[n // 2] = 30.0 - 8.0 - bulge
    terrain = Terrain(distance, tuple(ground))
    high = assess(terrain, 30.0, 30.0, 10368)
    low = assess(terrain, 30.0, 30.0, 144)
    assert high is not None and high.verdict == "clear"
    assert low is not None and low.verdict == "marginal"


def test_void_gives_none() -> None:
    ground: list[float | None] = [0.0] * 10
    ground[4] = None
    assert assess(Terrain(5_000, tuple(ground)), 10.0, 10.0, 1296) is None


def test_points_include_bulge_and_masts() -> None:
    result = assess(flat(3, 20_000), 10.0, 20.0, 1296)
    assert result is not None
    first, middle, last = result.points
    assert first.los_m == 10.0 and last.los_m == 20.0
    assert middle.ground_m == pytest.approx(10_000**2 / (2 * K_FACTOR * EARTH_RADIUS_M))
    assert first.fresnel_m == 0.0
