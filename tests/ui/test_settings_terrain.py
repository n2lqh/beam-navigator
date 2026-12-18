"""Settings for path profiles: antenna heights per band, the far-end height per profile,
and the Terrain tab. Nothing here reaches a rotator or the network."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing import User

from beam_navigator.core.models import OperatorProfile
from beam_navigator.desk import Desk
from beam_navigator.rotators.service import RotateService
from beam_navigator.store.db import open_db
from beam_navigator.store.repositories import ProfileRepository
from beam_navigator.terrain_tiles import ATTRIBUTION, TileStore
from beam_navigator.ui.app import register_pages


@pytest.fixture
def desk(tmp_path: Path) -> Iterator[Desk]:
    conn: sqlite3.Connection = open_db(":memory:")
    profiles = ProfileRepository(conn)
    saved = profiles.save(OperatorProfile(None, "Home", "N2LQH", "FM29pt", None, "mi", "UTC",
                                          None, False))  # fmt: skip
    assert saved.id is not None
    profiles.activate(saved.id)
    made = Desk(conn, RotateService(conn))
    made.tiles = TileStore(tmp_path / "terrain")
    yield made
    conn.close()


def element(user: User, marker: str) -> ui.element:
    [found] = user.find(marker=marker).elements
    return found


async def open_tab(user: User, desk: Desk, tab: str) -> None:
    register_pages(lambda: desk)
    await user.open("/settings")
    user.find(kind=ui.tab, content=tab).click()


async def test_set_band_height_feet(user: User, desk: Desk) -> None:
    await open_tab(user, desk, "Bands")
    user.find(marker="antenna-height-2m").type("40").trigger("blur")
    user.find(marker="antenna-note-2m").type("11-el yagi").trigger("blur")
    [(band, antenna)] = desk.antennas()
    assert band.name == "2 m"
    assert antenna.height_m == pytest.approx(12.192)
    assert antenna.note == "11-el yagi"


async def test_band_height_shown_in_feet(user: User, desk: Desk) -> None:
    desk.set_antenna("23 cm", 12.192, "dish")
    await open_tab(user, desk, "Bands")
    assert element(user, "antenna-height-23cm").value == "40"  # type: ignore[attr-defined]
    assert element(user, "antenna-note-23cm").value == "dish"  # type: ignore[attr-defined]


async def test_blank_height_removes(user: User, desk: Desk) -> None:
    desk.set_antenna("2 m", 12.0, "")
    await open_tab(user, desk, "Bands")
    user.find(marker="antenna-height-2m").clear().trigger("blur")
    assert desk.antennas() == []


async def test_bad_height_saves_nothing(user: User, desk: Desk) -> None:
    await open_tab(user, desk, "Bands")
    user.find(marker="antenna-height-2m").type("tall").trigger("blur")
    await user.should_see("must be a number")
    assert desk.antennas() == []


async def test_far_end_height_saved_with_station(user: User, desk: Desk) -> None:
    await open_tab(user, desk, "Station")
    user.find(marker="profile-far-end").clear().type("50")
    user.find("Save station").click()
    await user.should_see("Saved Home")
    assert desk.far_end_height_m() == pytest.approx(15.24)


async def test_terrain_tab_toggle_and_range(user: User, desk: Desk) -> None:
    await open_tab(user, desk, "Terrain")
    await user.should_see(ATTRIBUTION)
    assert desk.terrain_downloads() is False
    user.find(marker="terrain-downloads").click()
    assert desk.terrain_downloads() is True
    user.find(marker="profile-range").clear().type("100").trigger("blur")
    assert desk.profile_range_km() == pytest.approx(160.934, abs=0.01)


async def test_terrain_delete_asks_first(user: User, desk: Desk) -> None:
    assert desk.tiles is not None
    desk.tiles.folder.mkdir(parents=True)
    (desk.tiles.folder / "N39W075.hgt").write_bytes(b"\0" * (1201 * 1201 * 2))
    await open_tab(user, desk, "Terrain")
    await user.should_see("1 tile")
    user.find(marker="terrain-delete").click()
    await user.should_see("Delete downloaded terrain?")
    user.find("Cancel").click()
    assert desk.tiles.on_disk()[0] == 1
    user.find(marker="terrain-delete").click()
    user.find(marker="terrain-delete-confirm").click()
    assert desk.tiles.on_disk()[0] == 0


async def test_about_credits_terrain(user: User, desk: Desk) -> None:
    await open_tab(user, desk, "About")
    await user.should_see("SRTM terrain data courtesy of the U.S. Geological Survey")


async def test_terrain_delete_failure_reported(
    user: User, desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert desk.tiles is not None

    def in_use() -> None:
        raise PermissionError(13, "The file is in use by another process")

    monkeypatch.setattr(desk.tiles, "delete_all", in_use)
    await open_tab(user, desk, "Terrain")
    user.find(marker="terrain-delete").click()
    user.find(marker="terrain-delete-confirm").click()
    await user.should_see("Couldn't delete the terrain")


async def test_set_power_gain_and_feedline(user: User, desk: Desk) -> None:
    await open_tab(user, desk, "Bands")
    user.find(marker="antenna-height-2m").type("60").trigger("blur")
    user.find(marker="antenna-power-2m").type("100").trigger("blur")
    user.find(marker="antenna-gain-2m").type("13").trigger("blur")
    user.find(marker="antenna-feedline-2m").type("1.5").trigger("blur")
    [(_, antenna)] = desk.antennas()
    assert (antenna.power_w, antenna.gain_dbi, antenna.feedline_db) == (100.0, 13.0, 1.5)


async def test_power_gain_and_feedline_shown(user: User, desk: Desk) -> None:
    desk.set_antenna("23 cm", 12.192, "dish", power_w=10.0, gain_dbi=25.0, feedline_db=2.0)
    await open_tab(user, desk, "Bands")
    assert element(user, "antenna-power-23cm").value == "10"  # type: ignore[attr-defined]
    assert element(user, "antenna-gain-23cm").value == "25"  # type: ignore[attr-defined]
    assert element(user, "antenna-feedline-23cm").value == "2"  # type: ignore[attr-defined]


async def test_bad_power_keeps_the_row(user: User, desk: Desk) -> None:
    desk.set_antenna("2 m", 18.0, "yagi", power_w=100.0, gain_dbi=13.0)
    await open_tab(user, desk, "Bands")
    user.find(marker="antenna-power-2m").clear().type("5000").trigger("blur")
    await user.should_see("Power must be")
    [(_, antenna)] = desk.antennas()
    assert (antenna.height_m, antenna.power_w) == (18.0, 100.0)


async def test_far_end_power_and_gain_saved_with_station(user: User, desk: Desk) -> None:
    await open_tab(user, desk, "Station")
    user.find(marker="profile-far-power").type("500")
    user.find(marker="profile-far-gain").type("17")
    user.find("Save station").click()
    active = desk.profiles.get_active()
    assert active is not None
    assert (active.far_end_power_w, active.far_end_gain_dbi) == (500.0, 17.0)


async def test_saving_the_station_keeps_far_end_power(user: User, desk: Desk) -> None:
    active = desk.profiles.get_active()
    assert active is not None
    from dataclasses import replace

    desk.profiles.save(replace(active, far_end_power_w=500.0, far_end_gain_dbi=17.0))
    await open_tab(user, desk, "Station")
    user.find(marker="profile-name").clear().type("Home QTH")
    user.find("Save station").click()
    again = desk.profiles.get_active()
    assert again is not None
    assert (again.far_end_power_w, again.far_end_gain_dbi) == (500.0, 17.0)
