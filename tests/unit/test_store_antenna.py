"""Antenna heights per operator profile and band, and the far-end height (path profiles)."""

import math
import sqlite3
from collections.abc import Iterator
from dataclasses import replace

import pytest

from beam_navigator.core.models import Antenna, OperatorProfile, Station
from beam_navigator.store.db import open_db
from beam_navigator.store.repositories import (
    AntennaRepository,
    BandRepository,
    ProfileRepository,
    StationRepository,
)


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = open_db(":memory:")
    yield connection
    connection.close()


def profile(conn: sqlite3.Connection, name: str = "Home") -> int:
    saved = ProfileRepository(conn).save(
        OperatorProfile(None, name, None, "FM29pt", None, "mi", "UTC", None, False)
    )
    assert saved.id is not None
    return saved.id


def test_antenna_round_trip(conn: sqlite3.Connection) -> None:
    home = profile(conn)
    antennas = AntennaRepository(conn)
    antennas.set(home, "2 m", 12.19, "11-el yagi")
    assert antennas.list(home) == [Antenna("2 m", 12.19, "11-el yagi")]


def test_antenna_list_in_band_order(conn: sqlite3.Connection) -> None:
    home = profile(conn)
    antennas = AntennaRepository(conn)
    antennas.set(home, "23 cm", 10.0, "")
    antennas.set(home, "6 m", 8.0, "")
    assert [a.band for a in antennas.list(home)] == ["6 m", "23 cm"]


def test_antenna_per_profile(conn: sqlite3.Connection) -> None:
    home, rover = profile(conn, "Home"), profile(conn, "Rover")
    antennas = AntennaRepository(conn)
    antennas.set(home, "2 m", 12.0, "tower")
    antennas.set(rover, "2 m", 3.0, "mast")
    assert antennas.list(home) == [Antenna("2 m", 12.0, "tower")]
    assert antennas.list(rover) == [Antenna("2 m", 3.0, "mast")]


def test_blank_height_removes(conn: sqlite3.Connection) -> None:
    home = profile(conn)
    antennas = AntennaRepository(conn)
    antennas.set(home, "2 m", 12.0, "")
    antennas.set(home, "2 m", None, "")
    assert antennas.list(home) == []


@pytest.mark.parametrize("height", [-1.0, math.nan, math.inf, 2000.0])
def test_bad_height_rejected(conn: sqlite3.Connection, height: float) -> None:
    home = profile(conn)
    with pytest.raises(ValueError):
        AntennaRepository(conn).set(home, "2 m", height, "")


def test_unknown_band_rejected(conn: sqlite3.Connection) -> None:
    home = profile(conn)
    with pytest.raises(ValueError):
        AntennaRepository(conn).set(home, "3 cm", 10.0, "")


def test_band_delete_cascades(conn: sqlite3.Connection) -> None:
    home = profile(conn)
    BandRepository(conn).add("3 cm", 10368)
    antennas = AntennaRepository(conn)
    antennas.set(home, "3 cm", 10.0, "dish")
    BandRepository(conn).delete("3 cm")
    assert antennas.list(home) == []


def test_far_end_height_saved(conn: sqlite3.Connection) -> None:
    repo = ProfileRepository(conn)
    home = profile(conn)
    repo.activate(home)
    active = repo.get_active()
    assert active is not None and active.far_end_height_m is None
    repo.save(replace(active, far_end_height_m=15.0))
    again = repo.get_active()
    assert again is not None and again.far_end_height_m == 15.0


def test_list_all_stations(conn: sqlite3.Connection) -> None:
    stations = StationRepository(conn)
    stations.save(Station("W3XYZ", None, "FN20ab", None, None, "saved", ""))
    stations.save(Station("K2ABC", "Al", "FN20pk", None, None, "saved", ""))
    assert [s.callsign for s in stations.list_all()] == ["K2ABC", "W3XYZ"]


def test_power_gain_and_feedline_round_trip(conn: sqlite3.Connection) -> None:
    home = profile(conn)
    antennas = AntennaRepository(conn)
    antennas.set(home, "2 m", 18.0, "yagi", power_w=100.0, gain_dbi=13.0, feedline_db=1.5)
    assert antennas.list(home) == [Antenna("2 m", 18.0, "yagi", 100.0, 13.0, 1.5)]


def test_power_gain_and_feedline_blank_stay_unknown(conn: sqlite3.Connection) -> None:
    home = profile(conn)
    antennas = AntennaRepository(conn)
    antennas.set(home, "2 m", 18.0, "")
    [found] = antennas.list(home)
    assert (found.power_w, found.gain_dbi, found.feedline_db) == (None, None, None)


@pytest.mark.parametrize(
    "values",
    [{"power_w": 0.0}, {"power_w": 1600.0}, {"power_w": math.nan}, {"gain_dbi": -11.0},
     {"gain_dbi": 61.0}, {"feedline_db": -0.1}, {"feedline_db": 31.0}],
)  # fmt: skip
def test_bad_power_gain_or_feedline_rejected(
    conn: sqlite3.Connection, values: dict[str, float]
) -> None:
    home = profile(conn)
    antennas = AntennaRepository(conn)
    antennas.set(home, "2 m", 18.0, "")
    with pytest.raises(ValueError):
        antennas.set(home, "2 m", 18.0, "", **values)
    assert antennas.list(home) == [Antenna("2 m", 18.0, "")]


def test_far_end_power_and_gain_round_trip(conn: sqlite3.Connection) -> None:
    repo = ProfileRepository(conn)
    home = OperatorProfile(None, "Home", None, "FM29pt", None, "mi", "UTC", None, False)
    found = repo.save(replace(home, far_end_power_w=500.0, far_end_gain_dbi=17.0))
    assert (found.far_end_power_w, found.far_end_gain_dbi) == (500.0, 17.0)
    blank = repo.save(replace(found, far_end_power_w=None, far_end_gain_dbi=None))
    assert (blank.far_end_power_w, blank.far_end_gain_dbi) == (None, None)


def test_bad_far_end_power_rejected(conn: sqlite3.Connection) -> None:
    with pytest.raises(ValueError):
        home = OperatorProfile(None, "Home", None, "FM29pt", None, "mi", "UTC", None, False)
        ProfileRepository(conn).save(replace(home, far_end_power_w=-5.0))
