"""The Stations report: every saved station with distance, bearing and a contact rating per
band with an antenna height (owner, 2026-12-17; decisions 51 and 52). Every column sorts (a
band by its margin); a click on a rating opens that profile. Nothing here sends a rotator
command (invariant 1)."""

from typing import Any

from nicegui import run, ui

from beam_navigator.core.propagation import MODES, Mode, rating
from beam_navigator.desk import Desk
from beam_navigator.path_profile import (
    KM_PER_MI,
    ReportRow,
    compute_report,
    missing_tiles,
    spare_text,
)
from beam_navigator.ui.path_profile import open_profile, terrain_button

ALL = "All stations"
UNRATED = -999.0  # sorts below every real margin
WORKING = "Working out the paths…"
NO_ROWS = "No stations to show."
WORKABLE_DB, TOUGH_DB = 0.0, -10.0

SLOT = r"""
<q-td :props="props">
  <span v-if="props.col.name.startsWith('band_')" class="cursor-pointer text-weight-bold"
        :class="{Easy: 'text-green-8', Good: 'text-green-6', Workable: 'text-amber-9',
                 Tough: 'text-orange-9', Unlikely: 'text-red-8'}
                [props.row[props.col.name + '_word']] || 'text-grey'"
        @click="() => $parent.$emit('mark', {call: props.row.callsign, band: props.col.label})">
    {{ props.row[props.col.name + '_word'] }}
    <q-tooltip>{{ props.row[props.col.name + '_tip'] }}</q-tooltip>
  </span>
  <span v-else>{{ props.value === null || props.value === undefined ? '—' : props.value }}</span>
</q-td>
"""


def _tip(margins: dict[Mode, float], mode: Mode, why: str) -> str:
    """'Good: 14 dB to spare on SSB · CW 21 dB · FT8 44 dB · path loss … · normal
    conditions'."""
    others = " · ".join(f"{m} {margins[m]:.0f} dB" for m in MODES if m != mode)
    return f"{rating(margins[mode])}: {spare_text(margins[mode], mode)} · {others} · {why}"


def _rows(
    report: list[ReportRow], bands: list[str], units: str, mode: Mode
) -> list[dict[str, Any]]:
    rows = []
    for row in report:
        item: dict[str, Any] = {
            "callsign": row.callsign,
            "name": row.name,
            "grid": row.grid,
            "distance": None if row.distance_km is None else round(
                row.distance_km / (KM_PER_MI if units == "mi" else 1), 1
            ),
            "bearing": None if row.bearing_deg is None else round(row.bearing_deg, 1),
        }
        for index, band in enumerate(bands):
            cell = row.cells[band]
            if cell.margins is None:
                item[f"band_{index}"] = UNRATED
                item[f"band_{index}_word"] = "?"
                item[f"band_{index}_tip"] = cell.why
            else:
                item[f"band_{index}"] = round(cell.margins[mode], 1)
                item[f"band_{index}_word"] = rating(cell.margins[mode])
                item[f"band_{index}_tip"] = _tip(cell.margins, mode, cell.why)
        rows.append(item)
    return rows


def stations_page(desk: Desk) -> None:
    profile = desk.profiles.get_active()
    units = profile.units if profile else "km"
    antennas = desk.antennas()
    bands = [band.name for band, _ in antennas]
    columns: list[dict[str, Any]] = [
        {"name": "callsign", "label": "Call", "field": "callsign", "align": "left"},
        {"name": "name", "label": "Name", "field": "name", "align": "left"},
        {"name": "grid", "label": "Grid", "field": "grid", "align": "left"},
        {"name": "distance", "label": f"Distance ({units})", "field": "distance"},
        {"name": "bearing", "label": "Bearing", "field": "bearing"},
    ] + [
        {"name": f"band_{i}", "label": band, "field": f"band_{i}", "align": "center"}
        for i, band in enumerate(bands)
    ]
    for column in columns:
        column["sortable"] = True
    everything: list[dict[str, Any]] = []
    report_rows: list[ReportRow] = []
    needed: list[str] = []
    loaded = {"done": False}

    def show() -> None:
        everything[:] = _rows(report_rows, bands, units, mode.value)
        chosen = band_filter.value
        if chosen == ALL or chosen not in bands:
            table.rows = everything
        else:
            field = f"band_{bands.index(chosen)}"
            floor = TOUGH_DB if tough.value else WORKABLE_DB
            table.rows = [row for row in everything if row[field] >= floor]
        table.update()

    async def load() -> None:
        near, tiles = desk.near_end(), desk.terrain()
        if near is None or tiles is None:
            status.set_text("Set up your station first: Settings → Station.")
            return
        inputs = desk.report_inputs()
        status.set_text(WORKING)
        report = await run.io_bound(compute_report, near[0], near[1], inputs, antennas,
                                    desk.far_station(), desk.profile_range_km(),
                                    tiles)  # fmt: skip
        fars = [item.far for item in inputs]
        tiles_missing = await run.io_bound(missing_tiles, near[0], fars,
                                           desk.profile_range_km(), tiles)  # fmt: skip
        if report is None or tiles_missing is None:  # the page closed while working
            return
        report_rows[:] = report
        needed[:] = tiles_missing
        loaded["done"] = True
        table.props(f'no-data-label="{NO_ROWS}"')
        status.set_text(f"{len(report_rows)} stations")
        show()
        downloads.refresh()

    @ui.refreshable
    def downloads() -> None:
        if not bands or not loaded["done"]:
            return
        if needed:
            count = sum(1 for row in report_rows
                        if any(cell.why == "terrain not downloaded"
                               for cell in row.cells.values()))  # fmt: skip
            ui.label(f"Terrain is missing for {count} stations.").classes("text-grey")
            terrain_button(desk, needed, lambda: ui.timer(0, load, once=True))

    with ui.column().classes("w-full max-w-screen-xl mx-auto p-4 gap-2"):
        ui.label("Stations").classes("text-h5")
        if not bands:
            ui.label(
                "Give your bands an antenna height, power and gain in Settings → Bands to see "
                "contact ratings: Easy, Good, Workable, Tough or Unlikely, for normal "
                "conditions."
            ).classes("text-grey")
        with ui.row().classes("items-center gap-4"):
            mode = ui.toggle(list(MODES), value="SSB", on_change=lambda _: show()).mark(
                "stations-mode"
            )
            band_filter = ui.select(
                [ALL, *bands], value=ALL, label="Only workable on", on_change=lambda _: show()
            ).classes("w-48").mark("stations-filter")
            tough = ui.checkbox("include Tough", on_change=lambda _: show()).mark(
                "stations-tough"
            )
            status = ui.label("").classes("text-grey")
        downloads()
        table = ui.table(
            columns=columns, rows=[], row_key="callsign",
            pagination={"rowsPerPage": 0, "sortBy": "distance"},
        ).classes("w-full").props(f'no-data-label="{WORKING}"').mark(
            "stations-table"
        )  # fmt: skip
        table.add_slot("body-cell", SLOT)
        table.on("mark", lambda e: open_profile(desk, e.args["call"], e.args["band"]))
    ui.timer(0, load, once=True)
