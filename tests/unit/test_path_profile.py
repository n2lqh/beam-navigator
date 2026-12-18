"""Path profiles and the Stations report through the desk. Terrain is synthetic tiles
written by the test; the rotator is a fake that records any move (there must be none)."""

import gzip
import sqlite3
import struct
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from beam_navigator.core.models import OperatorProfile, Station
from beam_navigator.core.qrz import QrzRecord
from beam_navigator.core.terrain import tiles_along
from beam_navigator.desk import Desk
from beam_navigator.path_profile import (
    NO_POWER,
    FarEnd,
    ProfileView,
    Unprofiled,
    budget_lines,
    edge_text,
    rating_text,
)
from beam_navigator.rotators.service import RotateService
from beam_navigator.store.db import open_db
from beam_navigator.store.repositories import ProfileRepository
from beam_navigator.terrain_tiles import TileStore

SIDE = 1201
WHEN = "2026-12-17T20:00:00+00:00"
HOME = "FM29pt"


class NoMoves:
    def __init__(self) -> None:
        self.moves: list[float] = []

    def __getattr__(self, name: str) -> object:
        def record(*args: object, **kwargs: object) -> None:
            self.moves.append(float("nan"))
            raise AssertionError(f"rotator {name} called")

        return record


def flat_tile(value: int = 10) -> bytes:
    return struct.pack(f">{SIDE * SIDE}h", *([value] * (SIDE * SIDE)))


@pytest.fixture
def rotator() -> NoMoves:
    return NoMoves()


@pytest.fixture
def desk(tmp_path: Path, rotator: NoMoves) -> Iterator[Desk]:
    conn: sqlite3.Connection = open_db(":memory:")
    profiles = ProfileRepository(conn)
    saved = profiles.save(OperatorProfile(None, "Home", "N2LQH", HOME, None, "mi", "UTC", None,
                                          False))  # fmt: skip
    assert saved.id is not None
    profiles.activate(saved.id)
    service = RotateService(conn, adapter_for=lambda p: rotator, tester_for=lambda p: rotator)
    made = Desk(conn, service)
    made.tiles = TileStore(tmp_path / "terrain")
    made.set_antenna("2 m", 12.0, "11-el yagi")
    made.set_antenna("23 cm", 15.0, "dish")
    yield made
    made.tiles.close()
    conn.close()


def fill_tiles(desk: Desk, target: str) -> None:
    home, far = desk.home(), desk.far_end_for(target)
    assert home is not None and isinstance(far, FarEnd)
    assert desk.tiles is not None
    desk.tiles.folder.mkdir(parents=True, exist_ok=True)
    for name in tiles_along(home, far.location):
        (desk.tiles.folder / f"{name}.hgt").write_bytes(flat_tile())


def save(desk: Desk, call: str, grid: str | None, latlon: object = None) -> None:
    desk.stations.save(Station(call, None, grid, None, latlon, "saved", ""))  # type: ignore[arg-type]


def test_far_end_station_latlon(desk: Desk) -> None:
    from beam_navigator.core.models import LatLon

    save(desk, "W3XYZ", "FN20ab", LatLon(40.01, -75.99))
    far = desk.far_end_for("W3XYZ")
    assert far == FarEnd("W3XYZ", LatLon(40.01, -75.99), None)


def test_far_end_six_char_grid_note(desk: Desk) -> None:
    save(desk, "W3XYZ", "FN20ab", None)
    far = desk.far_end_for("W3XYZ")
    assert isinstance(far, FarEnd)
    assert far.note == "far end: grid centre, ±2.2 mi"


def test_four_char_grid_coarse(desk: Desk) -> None:
    save(desk, "N1DSB", "FM29", None)
    assert desk.far_end_for("N1DSB") == Unprofiled("grid too coarse")


def test_unknown_call_no_location(desk: Desk) -> None:
    assert desk.far_end_for("K9ZZZ") == Unprofiled("no location")


def test_qrz_address_used_and_labelled(desk: Desk) -> None:
    desk.qrz.save(QrzRecord("K2ABC", "Al", "FN20pk", "Town, NJ", 40.42, -74.71, "geocode"), WHEN)
    far = desk.far_end_for("K2ABC")
    assert isinstance(far, FarEnd)
    assert far.note == "far end: QRZ address"
    assert far.location.lat == 40.42


def test_qrz_refines_four_char_grid(desk: Desk) -> None:
    save(desk, "K2ABC", "FN20", None)
    desk.qrz.save(QrzRecord("K2ABC", "Al", "FN20pk", None, 40.42, -74.71, "user"), WHEN)
    far = desk.far_end_for("K2ABC")
    assert isinstance(far, FarEnd) and far.note == "far end: QRZ"


def test_qrz_approximate_never_used(desk: Desk) -> None:
    desk.qrz.save(QrzRecord("K2ABC", "Al", "FN20", None, 40.4, -74.7, "zip"), WHEN)
    assert desk.far_end_for("K2ABC") == Unprofiled("no location")


def test_typed_grid_far_end(desk: Desk) -> None:
    far = desk.far_end_for("FN20ab")
    assert isinstance(far, FarEnd)
    assert far.label.upper() == "FN20AB" and far.note == "far end: grid centre, ±2.2 mi"


def test_heading_has_no_far_end(desk: Desk) -> None:
    assert desk.far_end_for("270") is None
    assert desk.far_end_for("NNW") is None


def test_profile_clear_over_flat_terrain(desk: Desk) -> None:
    save(desk, "W3XYZ", "FM29qu", None)  # next grid square east: a few miles
    fill_tiles(desk, "W3XYZ")
    view = desk.profile("W3XYZ", far_height_m=40.0)
    assert isinstance(view, ProfileView)
    assert [r.band for r in view.results] == ["2 m", "23 cm"]
    assert all(r.assessment is not None for r in view.results)  # the chart still draws
    assert view.near_label == "N2LQH"
    default = desk.profile("W3XYZ")
    assert isinstance(default, ProfileView)
    assert default.far_height_m == pytest.approx(9.144)


def test_far_end_height_from_profile(desk: Desk) -> None:
    profile = desk.profiles.get_active()
    assert profile is not None
    desk.profiles.save(replace(profile, far_end_height_m=20.0))
    save(desk, "W3XYZ", "FM29qu", None)
    fill_tiles(desk, "W3XYZ")
    view = desk.profile("W3XYZ")
    assert isinstance(view, ProfileView) and view.far_height_m == 20.0
    typed = desk.profile("W3XYZ", far_height_m=3.0)
    assert isinstance(typed, ProfileView) and typed.far_height_m == 3.0


def test_profile_beyond_range(desk: Desk) -> None:
    desk.set_profile_range_km(50)
    save(desk, "W3XYZ", "FN20ab", None)
    assert desk.profile("W3XYZ") == Unprofiled("beyond profile range")


def test_profile_at_home(desk: Desk) -> None:
    assert desk.profile(HOME) == Unprofiled("at home")


def test_missing_tiles_listed_not_fetched(desk: Desk) -> None:
    save(desk, "W3XYZ", "FN20ab", None)
    view = desk.profile("W3XYZ")
    assert isinstance(view, ProfileView)
    assert view.missing_tiles == ("N39W075", "N39W076", "N40W076")
    assert all(r.problem == Unprofiled("terrain not downloaded") for r in view.results)
    assert all(rating_text(r, "SSB", "mi").startswith("?") for r in view.results)
    assert desk.tiles_needed(["W3XYZ"]) == ["N39W075", "N39W076", "N40W076"]


def test_download_refused_when_off(desk: Desk) -> None:
    asked: list[str] = []
    message = desk.download_terrain(["N39W075"], lambda url: asked.append(url) or b"")  # type: ignore[func-returns-value]
    assert message == "Turn on terrain downloads in Settings → Terrain."
    assert asked == []


def test_download_when_on(desk: Desk) -> None:
    desk.set_terrain_downloads(True)
    message = desk.download_terrain(["N39W075", "N40W075"], lambda url: gzip.compress(flat_tile()))
    assert message == "Downloaded 2 tiles."
    assert desk.tiles is not None and desk.tiles.status("N40W075") == "present"


def test_download_stops_on_first_failure(desk: Desk) -> None:
    desk.set_terrain_downloads(True)
    asked: list[str] = []

    def fetch(url: str) -> bytes:
        asked.append(url)
        return b"broken"

    message = desk.download_terrain(["N39W075", "N40W075"], fetch)
    assert "arrived damaged" in message
    assert len(asked) == 1


def test_settings_defaults(desk: Desk) -> None:
    assert desk.terrain_downloads() is False
    assert desk.profile_range_km() == pytest.approx(482.8, abs=0.1)
    assert desk.far_end_height_m() == pytest.approx(9.144)


def test_report_marks_per_band(desk: Desk) -> None:
    save(desk, "W3XYZ", "FM29qu", None)
    save(desk, "N1DSB", "FM29", None)
    fill_tiles(desk, "W3XYZ")
    rows = {row.callsign: row for row in desk.report()}
    assert set(rows["W3XYZ"].cells) == {"2 m", "23 cm"}
    assert rows["W3XYZ"].cells["2 m"].margins is None
    assert rows["W3XYZ"].cells["2 m"].why == NO_POWER
    assert rows["N1DSB"].cells["2 m"].margins is None
    assert rows["N1DSB"].cells["2 m"].why == "grid too coarse"
    assert rows["W3XYZ"].distance_km is not None and rows["N1DSB"].distance_km is not None


def test_report_follows_active_profile(desk: Desk) -> None:
    rover = desk.profiles.save(OperatorProfile(None, "Rover", "N2LQH", "FN20ab", None, "km",
                                               "UTC", None, False))  # fmt: skip
    assert rover.id is not None
    desk.profiles.activate(rover.id)
    desk.set_antenna("70 cm", 3.0, "")
    save(desk, "W3XYZ", "FM29qu", None)
    [row] = desk.report()
    assert set(row.cells) == {"70 cm"}


def test_report_no_location_row(desk: Desk) -> None:
    save(desk, "K9ZZZ", None, None)
    [row] = desk.report()
    assert row.distance_km is None and row.bearing_deg is None
    assert row.cells["2 m"].margins is None and row.cells["2 m"].why == "no location"


def test_no_rotator_command(desk: Desk, rotator: NoMoves) -> None:
    save(desk, "W3XYZ", "FM29qu", None)
    fill_tiles(desk, "W3XYZ")
    desk.profile("W3XYZ")
    desk.report()
    assert rotator.moves == []
    assert desk.conn.execute("SELECT COUNT(*) FROM rotator_command").fetchone()[0] == 0


def test_report_reason_for_missing_terrain(desk: Desk) -> None:
    save(desk, "W3XYZ", "FN20ab", None)
    [row] = desk.report()
    assert row.cells["2 m"].why == "terrain not downloaded"


def test_missing_tiles_pure_matches_desk(desk: Desk) -> None:
    from beam_navigator.path_profile import missing_tiles

    save(desk, "W3XYZ", "FN20ab", None)
    save(desk, "N1DSB", "FM29", None)
    near = desk.near_end()
    assert near is not None and desk.tiles is not None
    fars = [item.far for item in desk.report_inputs()]
    found = missing_tiles(near[0], fars, desk.profile_range_km(), desk.tiles)
    assert found == desk.tiles_needed() == ["N39W075", "N39W076", "N40W076"]


def powered(desk: Desk) -> None:
    desk.set_antenna("2 m", 12.0, "yagi", power_w=100.0, gain_dbi=13.0)
    desk.set_antenna("23 cm", 15.0, "dish", power_w=10.0, gain_dbi=25.0, feedline_db=2.0)


def two_metre(view: object) -> object:
    assert isinstance(view, ProfileView)
    [found] = [r for r in view.results if r.band == "2 m"]
    return found


def test_band_without_power_is_not_rated(desk: Desk) -> None:
    save(desk, "W3XYZ", "FM29qu", None)
    fill_tiles(desk, "W3XYZ")
    found = two_metre(desk.profile("W3XYZ"))
    assert found.margins is None and found.problem == Unprofiled(NO_POWER)  # type: ignore[attr-defined]
    assert rating_text(found, "SSB", "mi") == "? Set power and gain in Settings → Bands"  # type: ignore[arg-type]


def test_rated_band_has_a_margin_per_mode(desk: Desk) -> None:
    powered(desk)
    save(desk, "W3XYZ", "FM29qu", None)
    fill_tiles(desk, "W3XYZ")
    found = two_metre(desk.profile("W3XYZ"))
    margins = found.margins  # type: ignore[attr-defined]
    assert set(margins) == {"SSB", "CW", "FT8"}
    assert margins["FT8"] - margins["SSB"] == pytest.approx(29.8, abs=0.1)
    text = rating_text(found, "SSB", "mi")  # type: ignore[arg-type]
    assert "dB to spare on SSB" in text and "path loss" in text


def test_far_end_gain_and_power_override(desk: Desk) -> None:
    powered(desk)
    save(desk, "W3XYZ", "FM29qu", None)
    fill_tiles(desk, "W3XYZ")
    base = two_metre(desk.profile("W3XYZ")).margins["SSB"]  # type: ignore[attr-defined]
    profile = desk.profiles.get_active()
    assert profile is not None
    desk.profiles.save(replace(profile, far_end_gain_dbi=20.0))
    better = two_metre(desk.profile("W3XYZ")).margins["SSB"]  # type: ignore[attr-defined]
    assert better - base == pytest.approx(7.0, abs=0.01)
    profile = desk.profiles.get_active()
    assert profile is not None
    desk.profiles.save(replace(profile, far_end_gain_dbi=None, far_end_power_w=10.0))
    weaker = two_metre(desk.profile("W3XYZ")).margins["SSB"]  # type: ignore[attr-defined]
    assert weaker - base == pytest.approx(-10.0, abs=0.01)  # the weaker direction decides


def test_report_cells_match_the_profile(desk: Desk) -> None:
    powered(desk)
    save(desk, "W3XYZ", "FM29qu", None)
    fill_tiles(desk, "W3XYZ")
    [row] = desk.report()
    found = two_metre(desk.profile("W3XYZ"))
    assert row.cells["2 m"].margins == found.margins  # type: ignore[attr-defined]
    assert "path loss" in row.cells["2 m"].why


def test_edge_text_names_the_horizon_on_flat_ground(desk: Desk) -> None:
    powered(desk)
    save(desk, "W3XYZ", "FN20ab", None)  # about 110 km over flat synthetic ground
    fill_tiles(desk, "W3XYZ")
    found = two_metre(desk.profile("W3XYZ"))
    edge = edge_text(found, "mi")  # type: ignore[arg-type]
    assert edge is not None and edge.startswith("horizon at ")


def test_budget_lines_add_up_to_the_margin(desk: Desk) -> None:
    powered(desk)
    save(desk, "W3XYZ", "FM29qu", None)
    fill_tiles(desk, "W3XYZ")
    found = two_metre(desk.profile("W3XYZ"))
    lines = budget_lines(found, "SSB")  # type: ignore[arg-type]
    assert lines is not None
    table = dict(lines)
    assert table["Sending: your power"] == "100 W, +50.0 dBm"
    assert table["Sending: your antenna gain"] == "+13.0 dBi"
    assert table["Receiving: their antenna gain"] == "+13.0 dBi"
    assert table["Mode SSB needs"] == "+10.0 dB over the noise"
    margin = found.margins["SSB"]  # type: ignore[attr-defined]
    assert lines[-1] == ("To spare", f"{margin:+.1f} dB")
    assert "Free-space loss" in table and "Received signal" in table


def test_budget_follows_the_weaker_direction(desk: Desk) -> None:
    powered(desk)
    save(desk, "W3XYZ", "FM29qu", None)
    fill_tiles(desk, "W3XYZ")
    profile = desk.profiles.get_active()
    assert profile is not None
    desk.profiles.save(replace(profile, far_end_power_w=10.0))
    found = two_metre(desk.profile("W3XYZ"))
    table = dict(budget_lines(found, "CW") or [])  # type: ignore[arg-type]
    assert table["Sending: their power"] == "10 W, +40.0 dBm"
    assert table["Mode CW needs"] == "+3.0 dB over the noise"


def test_no_budget_without_power(desk: Desk) -> None:
    save(desk, "W3XYZ", "FM29qu", None)
    fill_tiles(desk, "W3XYZ")
    assert budget_lines(two_metre(desk.profile("W3XYZ")), "SSB") is None  # type: ignore[arg-type]


def test_report_leaves_out_my_own_call(desk: Desk) -> None:
    profile = desk.profiles.get_active()
    assert profile is not None and profile.callsign
    save(desk, profile.callsign.lower(), "FM29pt", None)
    save(desk, "W3XYZ", "FM29qu", None)
    assert [item.callsign for item in desk.report_inputs()] == ["W3XYZ"]
