"""The SRTM tile store. Every tile here is synthetic, written by the test; no network."""

import gzip
import struct
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from beam_navigator.core.models import LatLon
from beam_navigator.terrain_tiles import OFFLINE, TerrainError, TileStore, tile_url

SIDE = 1201  # small synthetic tiles; real Skadi tiles are 3601


def tile_bytes(value_at: object = None, fill: int = 0, side: int = SIDE) -> bytes:
    """Row 0 is the north edge. value_at(row, col) -> int overrides fill."""
    values = [
        fill if value_at is None else value_at(r, c)  # type: ignore[operator]
        for r in range(side)
        for c in range(side)
    ]
    return struct.pack(f">{side * side}h", *values)


def write(folder: Path, name: str, data: bytes) -> None:
    (folder / f"{name}.hgt").write_bytes(data)


def test_tile_url() -> None:
    assert tile_url("N39W075") == (
        "https://s3.amazonaws.com/elevation-tiles-prod/skadi/N39/N39W075.hgt.gz"
    )


def test_reads_corners(tmp_path: Path) -> None:
    def corners(r: int, c: int) -> int:
        if (r, c) == (0, 0):
            return 100  # north-west
        if (r, c) == (SIDE - 1, SIDE - 1):
            return 200  # south-east
        return 0

    write(tmp_path, "N39W075", tile_bytes(corners))
    store = TileStore(tmp_path)
    assert store.elevation(LatLon(40.0 - 1e-9, -75.0)) == pytest.approx(100, abs=0.01)
    assert store.elevation(LatLon(39.0, -74.0 - 1e-9)) == pytest.approx(200, abs=0.01)
    store.close()


def test_bilinear_midpoint(tmp_path: Path) -> None:
    write(tmp_path, "N39W075", tile_bytes(lambda r, c: c * 2))
    store = TileStore(tmp_path)
    half = 0.5 / (SIDE - 1)  # halfway between columns 10 and 11
    assert store.elevation(LatLon(39.5, -75.0 + 10 / (SIDE - 1) + half)) == pytest.approx(21)
    store.close()


def test_below_sea_level_is_water_surface(tmp_path: Path) -> None:
    write(tmp_path, "N39W075", tile_bytes(fill=-4000))
    store = TileStore(tmp_path)
    assert store.elevation(LatLon(39.5, -74.5)) == 0.0
    store.close()


def test_void_is_none(tmp_path: Path) -> None:
    write(tmp_path, "N39W075", tile_bytes(fill=-32768))
    store = TileStore(tmp_path)
    assert store.elevation(LatLon(39.5, -74.5)) is None
    store.close()


def test_missing_is_none(tmp_path: Path) -> None:
    store = TileStore(tmp_path)
    assert store.status("N39W075") == "missing"
    assert store.elevation(LatLon(39.5, -74.5)) is None


def test_full_size_tile_detected(tmp_path: Path) -> None:
    write(tmp_path, "N39W075", tile_bytes(fill=7, side=3601))
    store = TileStore(tmp_path)
    assert store.elevation(LatLon(39.5, -74.5)) == 7
    store.close()


def test_wrong_size_file_is_missing(tmp_path: Path) -> None:
    (tmp_path / "N39W075.hgt").write_bytes(b"\x00" * 100)
    store = TileStore(tmp_path)
    assert store.status("N39W075") == "missing"
    assert store.elevation(LatLon(39.5, -74.5)) is None


def test_download_writes_tile(tmp_path: Path) -> None:
    asked: list[str] = []

    def fetch(url: str) -> bytes:
        asked.append(url)
        return gzip.compress(tile_bytes(fill=12))

    store = TileStore(tmp_path / "terrain")
    store.download("N39W075", fetch)
    assert asked == [tile_url("N39W075")]
    assert store.status("N39W075") == "present"
    assert store.elevation(LatLon(39.5, -74.5)) == 12
    store.close()


def test_404_is_reported_not_guessed(tmp_path: Path) -> None:
    def fetch(url: str) -> bytes:
        raise HTTPError(url, 404, "Not Found", None, None)  # type: ignore[arg-type]

    store = TileStore(tmp_path)
    with pytest.raises(TerrainError, match="no terrain tile"):
        store.download("N39W075", fetch)
    assert store.status("N39W075") == "missing"


def test_offline_raises_plain(tmp_path: Path) -> None:
    def fetch(url: str) -> bytes:
        raise URLError("no route")

    store = TileStore(tmp_path)
    with pytest.raises(TerrainError) as caught:
        store.download("N39W075", fetch)
    assert str(caught.value) == OFFLINE


def test_damaged_download_not_kept(tmp_path: Path) -> None:
    store = TileStore(tmp_path)
    with pytest.raises(TerrainError):
        store.download("N39W075", lambda url: b"not gzip")
    assert store.status("N39W075") == "missing"
    assert list(tmp_path.iterdir()) == []


def test_on_disk_and_delete_all(tmp_path: Path) -> None:
    write(tmp_path, "N39W075", tile_bytes())
    write(tmp_path, "N40W075", tile_bytes())
    store = TileStore(tmp_path)
    store.elevation(LatLon(39.5, -74.5))  # holds the file open; delete must still work
    assert store.on_disk() == (2, 2 * SIDE * SIDE * 2)
    store.delete_all()
    assert store.on_disk() == (0, 0)


def test_tile_edge_lookup(tmp_path: Path) -> None:
    write(tmp_path, "N39W075", tile_bytes(fill=1))
    write(tmp_path, "N40W075", tile_bytes(fill=2))
    store = TileStore(tmp_path)
    assert store.elevation(LatLon(39.999, -74.5)) == 1
    assert store.elevation(LatLon(40.001, -74.5)) == 2
    store.close()


def test_save_failure_reported_plainly(tmp_path: Path) -> None:
    blocker = tmp_path / "terrain"
    blocker.write_text("a file where the folder should be")
    store = TileStore(blocker)
    with pytest.raises(TerrainError, match="Couldn't save N39W075"):
        store.download("N39W075", lambda url: gzip.compress(tile_bytes(fill=1)))


def test_threads_share_one_handle_per_tile(tmp_path: Path) -> None:
    import threading

    write(tmp_path, "N39W075", tile_bytes(fill=3))
    store = TileStore(tmp_path)
    opened: list[object] = []
    real_open = Path.open

    def counting_open(self: Path, *args: object, **kwargs: object) -> object:
        handle = real_open(self, *args, **kwargs)  # type: ignore[call-overload]
        opened.append(handle)
        return handle

    gate = threading.Barrier(8)

    def read() -> None:
        gate.wait()
        store.elevation(LatLon(39.5, -74.5))

    import unittest.mock

    with unittest.mock.patch.object(Path, "open", counting_open):
        workers = [threading.Thread(target=read) for _ in range(8)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
    assert len(opened) == 1
    store.delete_all()
    assert store.on_disk() == (0, 0)


def test_read_after_delete_is_none_not_error(tmp_path: Path) -> None:
    write(tmp_path, "N39W075", tile_bytes(fill=3))
    store = TileStore(tmp_path)
    assert store.elevation(LatLon(39.5, -74.5)) == 3
    store.delete_all()
    assert store.elevation(LatLon(39.5, -74.5)) is None
