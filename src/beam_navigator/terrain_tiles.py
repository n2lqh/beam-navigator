"""SRTM elevation tiles for path profiles: read from disk, fetched only on a press.

Tiles come from the AWS Terrain Tiles open dataset (Skadi format): one 1x1 degree square
per gzip file of big-endian signed 16-bit metres, row 0 at the north edge, -32768 for a
void. Checked against real tiles on 2026-12-17: 3601 samples a side (1 arc-second), and
squares of open sea exist with sea-floor depths. Heights below sea level are read as 0 m,
the water surface a signal crosses; it can only make a path look less clear (decision 51).

The store touches files only and holds no database connection, so it is safe in a worker
thread. A request names only the square wanted: no callsign, no login.
"""

import gzip
import math
import mmap
import os
import struct
import threading
import zlib
from collections.abc import Callable
from http.client import HTTPException
from pathlib import Path
from typing import BinaryIO, Literal
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from beam_navigator.core.models import LatLon
from beam_navigator.core.terrain import tile_name

TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/skadi/{folder}/{name}.hgt.gz"
ATTRIBUTION = "Terrain: SRTM via AWS Terrain Tiles (registry.opendata.aws/terrain-tiles)"
TIMEOUT_S = 30.0
VOID = -32768
SIDES = (3601, 1201)
ESTIMATED_TILE_BYTES = 3601 * 3601 * 2
MAX_DOWNLOAD = 64 * 1024 * 1024  # a real tile is about 2 to 6 MB compressed
OFFLINE = "The terrain server can't be reached. Everything else works offline."

Fetch = Callable[[str], bytes]


class TerrainError(Exception):
    """A plain message for the operator."""


def tile_url(name: str) -> str:
    return TILE_URL.format(folder=name[:3], name=name)


def https_get(url: str) -> bytes:
    with urlopen(url, timeout=TIMEOUT_S) as response:  # noqa: S310 (fixed https URL)
        data: bytes = response.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise TerrainError("The terrain tile was larger than expected; nothing was kept.")
    return data


def _side(size: int) -> int | None:
    for side in SIDES:
        if size == side * side * 2:
            return side
    return None


class TileStore:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._open: dict[str, tuple[BinaryIO, mmap.mmap, int] | None] = {}
        # The report reads in a worker thread while the page may open a profile or delete
        # terrain: one lock keeps one handle per tile and never reads a closed map.
        self._lock = threading.RLock()

    def _path(self, name: str) -> Path:
        return self.folder / f"{name}.hgt"

    def status(self, name: str) -> Literal["present", "missing"]:
        path = self._path(name)
        if path.is_file() and _side(path.stat().st_size) is not None:
            return "present"
        return "missing"

    def _tile(self, name: str) -> tuple[BinaryIO, mmap.mmap, int] | None:
        if name not in self._open:
            opened = None
            if self.status(name) == "present":
                handle = self._path(name).open("rb")
                view = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
                side = _side(len(view))
                assert side is not None
                opened = (handle, view, side)
            self._open[name] = opened
        return self._open[name]

    def elevation(self, point: LatLon) -> float | None:
        """Metres, bilinear between the four nearest samples; None for a missing tile or
        a void (invariant 4)."""
        with self._lock:
            return self._elevation(point)

    def _elevation(self, point: LatLon) -> float | None:
        tile = self._tile(tile_name(point.lat, point.lon))
        if tile is None:
            return None
        _, view, side = tile
        last = side - 1
        row = (math.floor(point.lat) + 1 - point.lat) * last
        col = (point.lon - math.floor(point.lon)) * last
        r0, c0 = min(int(row), last), min(int(col), last)
        r1, c1 = min(r0 + 1, last), min(c0 + 1, last)
        fr, fc = row - r0, col - c0
        values = []
        for r, c in ((r0, c0), (r0, c1), (r1, c0), (r1, c1)):
            (value,) = struct.unpack_from(">h", view, (r * side + c) * 2)
            if value == VOID:
                return None
            values.append(max(0, value))  # below sea level: the water surface
        top = values[0] * (1 - fc) + values[1] * fc
        bottom = values[2] * (1 - fc) + values[3] * fc
        return float(top * (1 - fr) + bottom * fr)

    def download(self, name: str, fetch: Fetch = https_get) -> None:
        try:
            packed = fetch(tile_url(name))
        except HTTPError as exc:
            if exc.code == 404:
                raise TerrainError(f"The terrain server has no terrain tile for {name}.") from exc
            raise TerrainError(f"The terrain server refused {name} (HTTP {exc.code}).") from exc
        except (URLError, HTTPException, TimeoutError, OSError) as exc:
            raise TerrainError(OFFLINE) from exc
        try:
            data = gzip.decompress(packed)
        except (OSError, EOFError, zlib.error) as exc:
            message = f"The terrain tile {name} arrived damaged; nothing was kept."
            raise TerrainError(message) from exc
        if _side(len(data)) is None:
            raise TerrainError(f"The terrain tile {name} has an unexpected size; nothing was kept.")
        temporary = self.folder / f"{name}.part"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            temporary.write_bytes(data)
            with self._lock:
                self._release(name)
                os.replace(temporary, self._path(name))
        except OSError as exc:
            if temporary.parent.is_dir():
                temporary.unlink(missing_ok=True)
            reason = exc.strerror or str(exc)
            raise TerrainError(f"Couldn't save {name} in {self.folder}: {reason}.") from exc

    def on_disk(self) -> tuple[int, int]:
        if not self.folder.is_dir():
            return 0, 0
        sizes = [p.stat().st_size for p in self.folder.glob("*.hgt")]
        return len(sizes), sum(sizes)

    def _release(self, name: str) -> None:
        tile = self._open.pop(name, None)
        if tile is not None:
            handle, view, _ = tile
            view.close()
            handle.close()

    def close(self) -> None:
        with self._lock:
            for name in list(self._open):
                self._release(name)

    def delete_all(self) -> None:
        with self._lock:
            self.close()
            if self.folder.is_dir():
                for path in [*self.folder.glob("*.hgt"), *self.folder.glob("*.part")]:
                    path.unlink()
