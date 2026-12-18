"""Path profiles and the Stations report (owner, 2026-12-17; decision 51).

Everything here works on values handed in by the desk and on the tile store, never on the
database, so the slow part can run in a worker thread. Nothing here reaches a rotator
(invariant 1), and unknown stays unknown (invariant 4).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from beam_navigator.core.geometry import compass_name, distance_km, is_home, short_path
from beam_navigator.core.maidenhead import grid_center
from beam_navigator.core.models import Antenna, Band, LatLon
from beam_navigator.core.terrain import Assessment, assess, in_coverage, sample, tiles_along
from beam_navigator.terrain_tiles import Fetch, TerrainError, TileStore, https_get

FEET_PER_M = 3.28084
KM_PER_MI = 1.609344
NO_LOCATION = "no location"
TOO_COARSE = "grid too coarse"
BEYOND_RANGE = "beyond profile range"
AT_HOME = "at home"
OUTSIDE = "outside terrain coverage"
NOT_DOWNLOADED = "terrain not downloaded"
GAP = "gap in the terrain data"

Mark = Literal["✓", "◐", "✗", "?"]
MARK_ORDER: dict[str, int] = {"✓": 0, "◐": 1, "✗": 2, "?": 3}
Units = Literal["km", "mi"]


@dataclass(frozen=True)
class FarEnd:
    label: str
    location: LatLon
    note: str | None  # how sure the position is, when it is not exact


@dataclass(frozen=True)
class Unprofiled:
    reason: str


@dataclass(frozen=True)
class BandResult:
    band: str
    mhz: float
    near_height_m: float
    note: str
    assessment: Assessment | None
    problem: Unprofiled | None


@dataclass(frozen=True)
class ProfileView:
    near_label: str
    far: FarEnd
    distance_km: float
    bearing_deg: float
    far_height_m: float
    results: tuple[BandResult, ...]
    missing_tiles: tuple[str, ...]


@dataclass(frozen=True)
class ReportInput:
    callsign: str
    name: str | None
    grid: str | None
    far: FarEnd | Unprofiled
    location: LatLon | None  # for distance and bearing; may be a coarse grid's centre


@dataclass(frozen=True)
class ReportRow:
    callsign: str
    name: str | None
    grid: str | None
    distance_km: float | None
    bearing_deg: float | None
    marks: dict[str, tuple[Mark, str]]


def mark(result: BandResult) -> Mark:
    if result.assessment is None:
        return "?"
    return {"clear": "✓", "marginal": "◐", "blocked": "✗"}[result.assessment.verdict]  # type: ignore[return-value]


def height_text(metres: float, units: Units) -> str:
    if units == "mi":
        return f"{metres * FEET_PER_M:,.0f} ft"
    return f"{metres:,.0f} m"


def distance_text(km: float, units: Units) -> str:
    return f"{km / KM_PER_MI:.1f} mi" if units == "mi" else f"{km:.1f} km"


def grid_note(grid: str, units: Units) -> str:
    """How far the grid centre may be from the station: half the cell's larger side."""
    text = grid.strip()
    centre = grid_center(text)
    lon_deg, lat_deg = 20.0, 10.0
    for divisions in (10, 24, 10, 24)[: len(text) // 2 - 1]:
        lon_deg, lat_deg = lon_deg / divisions, lat_deg / divisions
    half_km = max(
        lon_deg / 2 * 111.32 * math.cos(math.radians(centre.lat)), lat_deg / 2 * 111.32
    )
    shown = half_km / KM_PER_MI if units == "mi" else half_km
    return f"far end: grid centre, ±{shown:.1f} {units}"


def grid_far_end(label: str, grid: str, units: Units) -> FarEnd | Unprofiled:
    if len(grid.strip()) < 6:
        return Unprofiled(TOO_COARSE)
    return FarEnd(label, grid_center(grid), grid_note(grid, units))


def verdict_text(result: BandResult, units: Units) -> str:
    if result.problem is not None:
        return f"? {result.problem.reason.capitalize()}"
    found = result.assessment
    assert found is not None
    where = distance_text(found.worst_d_m / 1000, units)
    if found.verdict == "blocked":
        return (
            f"✗ Blocked at {where}: ground {height_text(found.above_los_m, units)} "
            "above the line of sight"
        )
    if found.verdict == "marginal":
        return f"◐ Marginal at {where}: terrain inside the Fresnel zone"
    point = found.points[found.worst_index]
    share = -found.above_los_m / point.fresnel_m * 100 if point.fresnel_m else 100.0
    return f"✓ Clear (worst clearance {share:.0f}% of the Fresnel zone)"


def no_profile(near: LatLon, far: LatLon, range_km: float) -> Unprofiled | None:
    """Why no terrain can give this path a profile, before any tile is looked at."""
    if is_home(near, far):
        return Unprofiled(AT_HOME)
    if short_path(near, far).distance_km > range_km:
        return Unprofiled(BEYOND_RANGE)
    if not (in_coverage(near) and in_coverage(far)):
        return Unprofiled(OUTSIDE)
    return None


def build_profile(
    near: LatLon,
    near_label: str,
    far: FarEnd | Unprofiled,
    antennas: list[tuple[Band, Antenna]],
    far_height_m: float,
    range_km: float,
    tiles: TileStore,
) -> ProfileView | Unprofiled:
    if isinstance(far, Unprofiled):
        return far
    why = no_profile(near, far.location, range_km)
    if why is not None:
        return why
    path = short_path(near, far.location)
    missing = tuple(t for t in tiles_along(near, far.location) if tiles.status(t) == "missing")

    def result(band: Band, antenna: Antenna, assessment: Assessment | None,
               problem: str | None) -> BandResult:  # fmt: skip
        return BandResult(band.name, band.mhz, antenna.height_m, antenna.note, assessment,
                          Unprofiled(problem) if problem else None)  # fmt: skip

    results = []
    if missing:
        results = [result(b, a, None, NOT_DOWNLOADED) for b, a in antennas]
    else:
        terrain = sample(near, far.location, tiles.elevation)
        for band, antenna in antennas:
            found = assess(terrain, antenna.height_m, far_height_m, band.mhz)
            results.append(result(band, antenna, found, None if found else GAP))
    return ProfileView(near_label, far, path.distance_km, path.bearing_deg, far_height_m,
                       tuple(results), missing)  # fmt: skip


def compute_report(
    near: LatLon,
    near_label: str,
    inputs: list[ReportInput],
    antennas: list[tuple[Band, Antenna]],
    far_height_m: float,
    range_km: float,
    tiles: TileStore,
    units: Units,
) -> list[ReportRow]:
    """Every station, distance ascending (unknown last). Safe in a worker thread."""
    rows = []
    for item in inputs:
        distance = bearing = None
        if item.location is not None:
            distance = distance_km(near, item.location)
            bearing = short_path(near, item.location).bearing_deg
        built = build_profile(near, near_label, item.far, antennas, far_height_m, range_km, tiles)
        marks: dict[str, tuple[Mark, str]] = {}
        for band, _ in antennas:
            if isinstance(built, Unprofiled):
                marks[band.name] = ("?", built.reason)
                continue
            [found] = [r for r in built.results if r.band == band.name]
            why = found.problem.reason if found.problem else verdict_text(found, units)
            marks[band.name] = (mark(found), why)
        rows.append(ReportRow(item.callsign, item.name, item.grid, distance, bearing, marks))
    return sorted(rows, key=lambda r: (r.distance_km is None, r.distance_km or 0.0, r.callsign))


def missing_tiles(
    near: LatLon, fars: Sequence[FarEnd | Unprofiled | None], range_km: float, tiles: TileStore
) -> list[str]:
    """Tiles still to download for these far ends, within range and coverage only. Pure of
    the database, so the Stations page runs it in a worker thread."""
    needed: set[str] = set()
    for far in fars:
        if not isinstance(far, FarEnd) or is_home(near, far.location):
            continue
        if short_path(near, far.location).distance_km > range_km:
            continue
        if not (in_coverage(near) and in_coverage(far.location)):
            continue
        needed.update(t for t in tiles_along(near, far.location) if tiles.status(t) == "missing")
    return sorted(needed)


def bearing_text(deg: float) -> str:
    return f"{deg:.1f}° {compass_name(deg)}"


def download_tiles(tiles: TileStore, names: list[str], fetch: Fetch = https_get) -> str:
    """One tile at a time; the first failure ends the pass and is reported plainly."""
    for name in names:
        try:
            tiles.download(name, fetch)
        except TerrainError as exc:
            return str(exc)
    return f"Downloaded {len(names)} tiles."

