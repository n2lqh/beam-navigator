"""The path profile dialog, the dashboard's Path profile button and the Stations page.
Terrain is synthetic; the rotator is a fake that fails the test if it is ever moved."""

import gzip
import sqlite3
import struct
from collections.abc import Iterator
from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing import User

from beam_navigator.core.models import OperatorProfile, Station
from beam_navigator.core.terrain import tiles_along
from beam_navigator.desk import Desk
from beam_navigator.path_profile import FarEnd
from beam_navigator.rotators.service import RotateService
from beam_navigator.store.db import open_db
from beam_navigator.store.repositories import ProfileRepository
from beam_navigator.terrain_tiles import TileStore
from beam_navigator.ui.app import register_pages
from beam_navigator.ui.path_profile import chart_options

SIDE = 1201


class NoMoves:
    def __getattr__(self, name: str) -> object:
        def fail(*args: object, **kwargs: object) -> None:
            raise AssertionError(f"rotator {name} called")

        return fail


def flat_tile(value: int = 10) -> bytes:
    return struct.pack(f">{SIDE * SIDE}h", *([value] * (SIDE * SIDE)))


@pytest.fixture
def desk(tmp_path: Path) -> Iterator[Desk]:
    conn: sqlite3.Connection = open_db(":memory:")
    profiles = ProfileRepository(conn)
    saved = profiles.save(OperatorProfile(None, "Home", "N2LQH", "FM29pt", None, "mi", "UTC",
                                          None, False))  # fmt: skip
    assert saved.id is not None
    profiles.activate(saved.id)
    rotator = NoMoves()
    made = Desk(conn, RotateService(conn, adapter_for=lambda p: rotator,
                                    tester_for=lambda p: rotator))  # fmt: skip
    made.tiles = TileStore(tmp_path / "terrain")
    made.set_antenna("23 cm", 15.0, "dish", power_w=10.0, gain_dbi=25.0)
    made.stations.save(Station("W3XYZ", "Bob", "FM29qu", None, None, "saved", ""))
    made.stations.save(Station("N1DSB", None, "FM29", None, None, "saved", ""))
    yield made
    made.tiles.close()
    conn.close()


def fill_tiles(desk: Desk, target: str) -> None:
    home, far = desk.home(), desk.far_end_for(target)
    assert home is not None and isinstance(far, FarEnd) and desk.tiles is not None
    desk.tiles.folder.mkdir(parents=True, exist_ok=True)
    for name in tiles_along(home, far.location):
        (desk.tiles.folder / f"{name}.hgt").write_bytes(flat_tile())


def element(user: User, marker: str) -> ui.element:
    [found] = user.find(marker=marker).elements
    return found


async def look_up(user: User, desk: Desk, text: str) -> None:
    register_pages(lambda: desk)
    await user.open("/")
    user.find(marker="band").elements.pop().set_value("23 cm")  # type: ignore[attr-defined]
    user.find(marker="target").type(text).trigger("keydown.enter")


async def test_dashboard_profile_button_opens_dialog(user: User, desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    await look_up(user, desk, "W3XYZ")
    await user.should_see(marker="path-profile")
    user.find(marker="path-profile").click()
    await user.should_see(marker="profile-dialog")
    await user.should_see("N2LQH → W3XYZ")
    await user.should_see("Your antenna 49 ft (dish)")


async def test_dialog_rates_on_ssb_and_the_mode_picker_changes_it(
    user: User, desk: Desk
) -> None:
    fill_tiles(desk, "W3XYZ")
    await look_up(user, desk, "W3XYZ")
    await user.should_see(marker="path-profile")
    user.find(marker="path-profile").click()
    await user.should_see("dB to spare on SSB")
    assert element(user, "profile-mode").value == "SSB"  # type: ignore[attr-defined]
    element(user, "profile-mode").set_value("FT8")  # type: ignore[attr-defined]
    await user.should_see("dB to spare on FT8")


async def test_dialog_shows_the_link_budget_for_the_mode(user: User, desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    await look_up(user, desk, "W3XYZ")
    await user.should_see(marker="path-profile")
    user.find(marker="path-profile").click()
    await user.should_see(marker="profile-budget")
    await user.should_see("Free-space loss")
    await user.should_see("Mode SSB needs")
    element(user, "profile-mode").set_value("CW")  # type: ignore[attr-defined]
    await user.should_see("Mode CW needs")


async def test_dialog_far_height_changes_the_rating_text(user: User, desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    await look_up(user, desk, "W3XYZ")
    await user.should_see(marker="path-profile")
    user.find(marker="path-profile").click()
    await user.should_see("dB to spare on SSB")
    before = element(user, "profile-verdict").text  # type: ignore[attr-defined]
    user.find(marker="profile-far-height").clear().type("1").trigger("blur")
    await user.should_not_see(before)  # a 1 ft far mast adds diffraction loss
    await user.should_see("dB to spare on SSB")


async def test_dashboard_shows_the_rating_for_the_band(user: User, desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    await look_up(user, desk, "W3XYZ")
    await user.should_see(marker="profile-rating")
    text = element(user, "profile-rating").text  # type: ignore[attr-defined]
    assert text.startswith("23 cm: ") and text.endswith("(SSB)")


async def test_dashboard_download_button_when_missing(user: User, desk: Desk) -> None:
    await look_up(user, desk, "W3XYZ")
    await user.should_see("Download terrain (1 tile")
    user.find(marker="download-terrain").click()
    await user.should_see("Turn on terrain downloads in Settings → Terrain.")


async def test_dashboard_download_fetches_when_on(
    user: User, desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    import beam_navigator.terrain_tiles as tiles_module

    asked: list[str] = []

    def fake_get(url: str) -> bytes:
        asked.append(url)
        return gzip.compress(flat_tile())

    monkeypatch.setattr(tiles_module, "https_get", fake_get)
    desk.set_terrain_downloads(True)
    await look_up(user, desk, "W3XYZ")
    await user.should_see(marker="download-terrain")
    user.find(marker="download-terrain").click()
    await user.should_see(marker="path-profile")
    assert asked == ["https://s3.amazonaws.com/elevation-tiles-prod/skadi/N39/N39W075.hgt.gz"]


async def test_dashboard_no_button_for_heading(user: User, desk: Desk) -> None:
    await look_up(user, desk, "270")
    await user.should_see("270.0°")
    await user.should_not_see(marker="path-profile")
    await user.should_not_see(marker="download-terrain")


async def test_dashboard_coarse_grid_says_why(user: User, desk: Desk) -> None:
    await look_up(user, desk, "N1DSB")
    await user.should_see("No path profile: grid too coarse")


async def test_dashboard_beyond_range_says_why_instead_of_a_button(
    user: User, desk: Desk
) -> None:
    desk.stations.save(Station("N1FAR", None, "FN44ar", None, None, "saved", ""))  # ~366 mi
    await look_up(user, desk, "N1FAR")
    await user.should_see("No path profile: beyond profile range")
    await user.should_not_see(marker="path-profile")
    await user.should_not_see(marker="download-terrain")


async def test_stations_page_columns(user: User, desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    register_pages(lambda: desk)
    await user.open("/")
    user.find("Stations").click()
    await user.should_see("2 stations")
    table = element(user, "stations-table")
    columns = table.props["columns"]
    assert [c["label"] for c in columns] == ["Call", "Name", "Grid", "Distance (mi)",
                                             "Bearing", "23 cm"]  # fmt: skip
    assert all(c["sortable"] for c in columns)
    rows = table.props["rows"]
    assert {r["callsign"] for r in rows} == {"N1DSB", "W3XYZ"}
    by_call = {r["callsign"]: r for r in rows}
    assert by_call["N1DSB"]["band_0_word"] == "?"
    assert by_call["N1DSB"]["band_0_tip"] == "grid too coarse"
    assert by_call["W3XYZ"]["band_0_word"] in ("Easy", "Good", "Workable", "Tough", "Unlikely")
    tip = by_call["W3XYZ"]["band_0_tip"]
    assert "on SSB" in tip and "CW" in tip and "FT8" in tip and "normal conditions" in tip
    assert by_call["N1DSB"]["band_0"] < by_call["W3XYZ"]["band_0"]  # unrated sorts lowest
    assert table.props["no-data-label"] == "No stations to show."  # not while working


async def test_stations_mode_changes_the_margin(user: User, desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    register_pages(lambda: desk)
    await user.open("/stations")
    await user.should_see("2 stations")
    assert element(user, "stations-mode").value == "SSB"  # type: ignore[attr-defined]

    def margin() -> float:
        rows = element(user, "stations-table").props["rows"]
        return float(next(r["band_0"] for r in rows if r["callsign"] == "W3XYZ"))

    ssb = margin()
    element(user, "stations-mode").set_value("FT8")  # type: ignore[attr-defined]
    assert margin() - ssb == pytest.approx(29.8, abs=0.2)


async def test_stations_cell_opens_profile(user: User, desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    register_pages(lambda: desk)
    await user.open("/stations")
    await user.should_see(marker="stations-table")
    user.find(marker="stations-table").trigger("mark", {"call": "W3XYZ", "band": "23 cm"})
    await user.should_see(marker="profile-dialog")
    await user.should_see("N2LQH → W3XYZ")


async def test_stations_filter_workable_only(user: User, desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    register_pages(lambda: desk)
    await user.open("/stations")
    await user.should_see("2 stations")
    element(user, "stations-filter").set_value("23 cm")  # type: ignore[attr-defined]
    assert [r["callsign"] for r in element(user, "stations-table").props["rows"]] == ["W3XYZ"]
    desk.set_antenna("23 cm", 15.0, "dish", power_w=0.001, gain_dbi=-10.0)  # hopeless
    await user.open("/stations")
    await user.should_see("2 stations")
    element(user, "stations-filter").set_value("23 cm")  # type: ignore[attr-defined]
    assert element(user, "stations-table").props["rows"] == []
    element(user, "stations-tough").set_value(True)  # type: ignore[attr-defined]
    rows = element(user, "stations-table").props["rows"]
    assert all(r["band_0"] >= -10 for r in rows)


def test_chart_labels_both_ends(desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    view = desk.profile("W3XYZ")
    assert view is not None and not hasattr(view, "reason")
    options = chart_options(view, view.results[0], "mi")  # type: ignore[union-attr]
    text = str(options)
    assert "N2LQH (you) · 49 ft" in text
    assert "W3XYZ · 30 ft" in text


def test_chart_labels_sit_above_the_masts(desk: Desk) -> None:
    fill_tiles(desk, "W3XYZ")
    view = desk.profile("W3XYZ")
    options = chart_options(view, view.results[0], "mi")  # type: ignore[union-attr]
    labels = [s for s in options["series"] if s.get("name") == "Antennas"]
    assert len(labels) == 1
    assert labels[0]["label"]["position"] == "top"
    assert len(labels[0]["data"]) == 2


async def test_stations_page_finds_missing_tiles_off_the_main_thread(
    user: User, desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    def main_thread_scan(*args: object) -> list[str]:
        raise AssertionError("tiles_needed blocks the page; use path_profile.missing_tiles")

    monkeypatch.setattr(desk, "tiles_needed", main_thread_scan)
    register_pages(lambda: desk)
    await user.open("/stations")
    await user.should_see("2 stations")
    await user.should_see("Terrain is missing for 1 stations.")
