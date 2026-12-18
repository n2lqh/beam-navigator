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
from beam_navigator.core.propagation import (
    MODES,
    Mode,
    PathLoss,
    margin_db,
    noise_dbm,
    path_loss,
    rating,
)
from beam_navigator.core.terrain import (
    Assessment,
    Terrain,
    assess,
    in_coverage,
    sample,
    tiles_along,
)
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
NO_POWER = "set power and gain in Settings → Bands"
NORMAL = "normal conditions"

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
class FarStation:
    """The assumed far end: power and gain None mean like mine on each band."""

    height_m: float
    power_w: float | None = None
    gain_dbi: float | None = None


@dataclass(frozen=True)
class Budget:
    """The weaker direction's link: the end with less power sends. Gains and feed-line
    losses are the same both ways, so power alone decides which way is weaker."""

    sender: Literal["your", "their"]
    power_w: float
    send_gain_dbi: float
    receive_gain_dbi: float
    feed_db: float  # at each end


@dataclass(frozen=True)
class BandResult:
    band: str
    mhz: float
    near_height_m: float
    note: str
    assessment: Assessment | None  # the chart's points
    problem: Unprofiled | None
    loss: PathLoss | None = None
    margins: dict[Mode, float] | None = None  # the weaker direction, per mode
    budget: Budget | None = None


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
class Cell:
    margins: dict[Mode, float] | None  # None: not rated, and why says so
    why: str


@dataclass(frozen=True)
class ReportRow:
    callsign: str
    name: str | None
    grid: str | None
    distance_km: float | None
    bearing_deg: float | None
    cells: dict[str, Cell]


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


def loss_text(loss: PathLoss) -> str:
    parts = [f"{loss.free_space_db:.0f} free space"]
    if loss.mechanism == "diffraction":
        parts.append(f"{loss.beyond_db:.0f} beyond the horizon (diffraction)")
    elif loss.mechanism == "troposcatter":
        parts.append(f"{loss.beyond_db:.0f} beyond the horizon (troposcatter)")
    if loss.gas_db >= 0.5:
        parts.append(f"{loss.gas_db:.0f} water vapour and oxygen")
    if len(parts) == 1:
        return f"path loss {loss.total_db:.0f} dB, line of sight"
    return f"path loss {loss.total_db:.0f} dB: " + ", ".join(parts)


def spare_text(margin: float, mode: Mode) -> str:
    if margin >= 0:
        return f"{margin:.0f} dB to spare on {mode}"
    return f"{-margin:.0f} dB short on {mode}"


def rating_text(result: BandResult, mode: Mode, units: Units) -> str:
    """'Good: 14 dB to spare on SSB — path loss 142 dB: 125 free space, 17 beyond the
    horizon (diffraction)', or '? Reason'."""
    if result.problem is not None or result.margins is None or result.loss is None:
        reason = result.problem.reason if result.problem else NO_POWER
        return f"? {reason[0].upper()}{reason[1:]}"
    margin = result.margins[mode]
    return f"{rating(margin)}: {spare_text(margin, mode)} — {loss_text(result.loss)}"


def edge_text(result: BandResult, units: Units) -> str | None:
    """Where the signal bends: 'hill at 19.3 mi' or 'horizon at 19.3 mi'."""
    loss, found = result.loss, result.assessment
    if loss is None or found is None or loss.edge_index is None:
        return None
    if loss.mechanism == "line of sight":
        return None
    where = distance_text(found.points[loss.edge_index].d_m / 1000, units)
    return f"{'hill' if loss.terrain_db > 3 else 'horizon'} at {where}"


def _margins(
    loss: PathLoss, mhz: float, mine: Antenna, far: FarStation
) -> dict[Mode, float] | None:
    """Both directions, the weaker one counts: my power out to the far receiver, and the far
    end's power back to mine. The far end's feed-line loss is assumed equal to mine."""
    if mine.power_w is None or mine.gain_dbi is None:
        return None
    feed = mine.feedline_db or 0.0
    far_power = far.power_w if far.power_w is not None else mine.power_w
    far_gain = far.gain_dbi if far.gain_dbi is not None else mine.gain_dbi
    result: dict[Mode, float] = {}
    for mode in MODES:
        out = margin_db(loss.total_db, mine.power_w, mine.gain_dbi, feed, far_gain, feed,
                        mhz, mode)  # fmt: skip
        back = margin_db(loss.total_db, far_power, far_gain, feed, mine.gain_dbi, feed,
                         mhz, mode)  # fmt: skip
        result[mode] = min(out, back)
    return result


def _budget(mine: Antenna, far: FarStation) -> Budget | None:
    if mine.power_w is None or mine.gain_dbi is None:
        return None
    feed = mine.feedline_db or 0.0
    far_power = far.power_w if far.power_w is not None else mine.power_w
    far_gain = far.gain_dbi if far.gain_dbi is not None else mine.gain_dbi
    if far_power < mine.power_w:
        return Budget("their", far_power, far_gain, mine.gain_dbi, feed)
    return Budget("your", mine.power_w, mine.gain_dbi, far_gain, feed)


def _loss_db(db: float) -> str:
    return f"{-db:+.1f} dB" if db else "0.0 dB"


def budget_lines(result: BandResult, mode: Mode) -> list[tuple[str, str]] | None:
    """Every step from transmit power to dB to spare, for the weaker direction."""
    budget, loss = result.budget, result.loss
    if budget is None or loss is None:
        return None
    sender = budget.sender
    receiver = "their" if sender == "your" else "your"
    power_dbm = 10 * math.log10(budget.power_w * 1000)
    received = (power_dbm - budget.feed_db + budget.send_gain_dbi - loss.total_db
                + budget.receive_gain_dbi - budget.feed_db)  # fmt: skip
    bandwidth, needed = MODES[mode]
    noise = noise_dbm(result.mhz, bandwidth)
    lines = [
        (f"Sending: {sender} power", f"{budget.power_w:g} W, {power_dbm:+.1f} dBm"),
        (f"Sending: {sender} feed-line loss", _loss_db(budget.feed_db)),
        (f"Sending: {sender} antenna gain", f"{budget.send_gain_dbi:+.1f} dBi"),
        ("Free-space loss", _loss_db(loss.free_space_db)),
    ]
    if loss.beyond_db:
        lines.append((f"Beyond the horizon ({loss.mechanism})", _loss_db(loss.beyond_db)))
    if loss.gas_db >= 0.05:
        lines.append(("Water vapour and oxygen", _loss_db(loss.gas_db)))
    lines += [
        (f"Receiving: {receiver} antenna gain", f"{budget.receive_gain_dbi:+.1f} dBi"),
        (f"Receiving: {receiver} feed-line loss", _loss_db(budget.feed_db)),
        ("Received signal", f"{received:.1f} dBm"),
        (f"Noise in {bandwidth:g} Hz", f"{noise:.1f} dBm"),
        (f"Mode {mode} needs", f"{needed:+.1f} dB over the noise"),
        ("To spare", f"{received - noise - needed:+.1f} dB"),
    ]
    return lines


def _rate(terrain: Terrain, band: Band, mine: Antenna, far: FarStation) -> BandResult:
    found = assess(terrain, mine.height_m, far.height_m, band.mhz)
    if found is None:
        return BandResult(band.name, band.mhz, mine.height_m, mine.note, None, Unprofiled(GAP))
    n = len(terrain.ground_m)
    d_km = [terrain.distance_m / 1000 * i / (n - 1) for i in range(n)]
    ground = [float(g) for g in terrain.ground_m if g is not None]
    far_gain = far.gain_dbi if far.gain_dbi is not None else (mine.gain_dbi or 0.0)
    loss = path_loss(d_km, ground, mine.height_m, far.height_m, band.mhz,
                     (mine.gain_dbi or 0.0) + far_gain)  # fmt: skip
    margins = _margins(loss, band.mhz, mine, far)
    problem = None if margins is not None else Unprofiled(NO_POWER)
    return BandResult(band.name, band.mhz, mine.height_m, mine.note, found, problem, loss,
                      margins, _budget(mine, far))  # fmt: skip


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
    far_station: FarStation,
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
        results = [_rate(terrain, band, antenna, far_station) for band, antenna in antennas]
    return ProfileView(near_label, far, path.distance_km, path.bearing_deg,
                       far_station.height_m, tuple(results), missing)  # fmt: skip


def compute_report(
    near: LatLon,
    near_label: str,
    inputs: list[ReportInput],
    antennas: list[tuple[Band, Antenna]],
    far_station: FarStation,
    range_km: float,
    tiles: TileStore,
) -> list[ReportRow]:
    """Every station, distance ascending (unknown last). Safe in a worker thread."""
    rows = []
    for item in inputs:
        distance = bearing = None
        if item.location is not None:
            distance = distance_km(near, item.location)
            bearing = short_path(near, item.location).bearing_deg
        built = build_profile(near, near_label, item.far, antennas, far_station, range_km, tiles)
        cells: dict[str, Cell] = {}
        for band, _ in antennas:
            if isinstance(built, Unprofiled):
                cells[band.name] = Cell(None, built.reason)
                continue
            [found] = [r for r in built.results if r.band == band.name]
            if found.margins is None or found.loss is None:
                cells[band.name] = Cell(None, found.problem.reason if found.problem else NO_POWER)
            else:
                cells[band.name] = Cell(found.margins, f"{loss_text(found.loss)} · {NORMAL}")
        rows.append(ReportRow(item.callsign, item.name, item.grid, distance, bearing, cells))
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

