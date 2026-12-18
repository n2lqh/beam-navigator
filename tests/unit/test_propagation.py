"""Path loss, noise and the contact rating (owner, 2026-12-17; decision 52)."""

import math

import pytest

from beam_navigator.core.propagation import (
    AE_KM,
    MODES,
    diffraction,
    free_space_db,
    gas_db,
    knife_edge_db,
    margin_db,
    noise_dbm,
    path_loss,
    rating,
    troposcatter_db,
)


def flat(d_km: float, height_m: float, n: int = 400) -> tuple[list[float], list[float]]:
    return [d_km * i / (n - 1) for i in range(n)], [height_m] * n


def test_free_space_loss() -> None:
    assert free_space_db(144.0, 59.0) == pytest.approx(111.03, abs=0.1)


def test_knife_edge_values() -> None:
    assert knife_edge_db(0.0) == pytest.approx(6.0, abs=0.1)
    assert knife_edge_db(-1.0) == 0.0


def test_clear_short_path_has_no_diffraction_loss() -> None:
    d, ground = flat(2.0, 10.0)
    found = diffraction(d, ground, 20.0, 20.0, 1296.0)
    assert found.loss_db == 0.0
    loss = path_loss(d, ground, 20.0, 20.0, 1296.0, 40.0)
    assert loss.mechanism == "line of sight"
    assert loss.total_db == pytest.approx(free_space_db(1296.0, 2.0))


def test_single_ridge_follows_bullington() -> None:
    """P.526 Bullington: J(nu) at the ridge plus the empirical correction
    (1 - exp(-J/6))(10 + 0.02 d)."""
    n = 1001
    d = [10.0 * i / (n - 1) for i in range(n)]
    ground = [0.0] * n
    ground[500] = 100.0
    found = diffraction(d, ground, 10.0, 10.0, 1296.0)
    bulge = 5.0 * 5.0 / (2 * AE_KM) * 1000
    wavelength = 299.792458 / 1296.0
    nu = (100.0 + bulge - 10.0) * math.sqrt(2 * 10000 / (wavelength * 5000 * 5000))
    j = knife_edge_db(nu)
    expected = j + (1 - math.exp(-j / 6)) * (10 + 0.02 * 10.0)
    assert found.loss_db == pytest.approx(expected, abs=1.0)
    assert found.edge_index == 500
    assert found.terrain_db > 3


def test_long_flat_two_metre_path_is_workable_on_ssb() -> None:
    """The N2NT case: 59 km of flat ground, 18 m and 9 m masts, 100 W and 13 dBi each end."""
    d, ground = flat(59.0, 30.0, 2000)
    loss = path_loss(d, ground, 18.0, 9.0, 144.2, 26.0)
    assert 30 < loss.total_db - loss.free_space_db < 60
    margin = margin_db(loss.total_db, 100.0, 13.0, 0.0, 13.0, 0.0, 144.2, "SSB")
    assert rating(margin) in ("Easy", "Good", "Workable")


def test_troposcatter_beats_diffraction_far_beyond_the_horizon() -> None:
    d, ground = flat(400.0, 0.0, 2000)
    smooth = diffraction(d, ground, 20.0, 20.0, 432.0)
    scatter = troposcatter_db(d, ground, 20.0, 20.0, 432.0, 30.0)
    assert scatter < free_space_db(432.0, 400.0) + smooth.loss_db
    assert path_loss(d, ground, 20.0, 20.0, 432.0, 30.0).mechanism == "troposcatter"


def test_gas_only_above_ten_gigahertz() -> None:
    assert gas_db(1296.0, 59.0) == 0.0
    assert gas_db(24048.0, 59.0) == pytest.approx(0.2 * 59.0, rel=0.05)


def test_noise_floor() -> None:
    assert noise_dbm(1296.0, 2400.0) == pytest.approx(-174 + 10 * math.log10(2400) + 2, abs=0.2)
    assert noise_dbm(50.0, 2400.0) - noise_dbm(432.0, 2400.0) > 15


def test_modes_are_fixed() -> None:
    assert MODES == {"SSB": (2400.0, 10.0), "CW": (500.0, 3.0), "FT8": (2500.0, -20.0)}


def test_margin_adds_up() -> None:
    noise = noise_dbm(432.0, 2400.0)
    margin = margin_db(150.0, 100.0, 10.0, 1.0, 12.0, 2.0, 432.0, "SSB")
    assert margin == pytest.approx(50.0 + 10 - 1 - 150 + 12 - 2 - noise - 10.0)


@pytest.mark.parametrize(
    ("margin", "word"),
    [(20.0, "Easy"), (19.9, "Good"), (10.0, "Good"), (0.0, "Workable"), (-0.1, "Tough"),
     (-10.0, "Tough"), (-10.1, "Unlikely")],
)  # fmt: skip
def test_rating_boundaries(margin: float, word: str) -> None:
    assert rating(margin) == word
