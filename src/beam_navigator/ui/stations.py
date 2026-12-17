"""The Stations report: every saved station with distance, bearing and a path mark per band
with an antenna height (owner, 2026-12-17; decision 51). Every column sorts; a click on a
mark opens that profile. Nothing here sends a rotator command (invariant 1)."""

from typing import Any

from nicegui import run, ui

from beam_navigator.desk import Desk
from beam_navigator.path_profile import (
    KM_PER_MI,
    MARK_ORDER,
    ReportRow,
    compute_report,
    missing_tiles,
)
from beam_navigator.ui.path_profile import open_profile, terrain_button

ALL = "All stations"

SLOT = r"""
<q-td :props="props">
  <span v-if="props.col.name.startsWith('band_')" class="cursor-pointer text-lg"
        @click="() => $parent.$emit('mark', {call: props.row.callsign, band: props.col.label})">
    {{ ['✓', '◐', '✗', '?'][props.value] }}
    <q-tooltip>{{ props.row[props.col.name + '_why'] }}</q-tooltip>
  </span>
  <span v-else>{{ props.value === null || props.value === undefined ? '—' : props.value }}</span>
</q-td>
"""


def _rows(report: list[ReportRow], bands: list[str], units: str) -> list[dict[str, Any]]:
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
            symbol, why = row.marks[band]
            item[f"band_{index}"] = MARK_ORDER[symbol]
            item[f"band_{index}_why"] = why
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
    needed: list[str] = []
    loaded = {"done": False}

    def show() -> None:
        chosen = band_filter.value
        if chosen == ALL or chosen not in bands:
            table.rows = everything
        else:
            field = f"band_{bands.index(chosen)}"
            worst = MARK_ORDER["◐"] if marginal.value else MARK_ORDER["✓"]
            table.rows = [row for row in everything if row[field] <= worst]
        table.update()

    async def load() -> None:
        near, tiles = desk.near_end(), desk.terrain()
        if near is None or tiles is None:
            status.set_text("Set up your station first: Settings → Station.")
            return
        inputs = desk.report_inputs()
        status.set_text("Working out the paths…")
        report = await run.io_bound(compute_report, near[0], near[1], inputs, antennas,
                                    desk.far_end_height_m(), desk.profile_range_km(), tiles,
                                    units)  # fmt: skip
        fars = [item.far for item in inputs]
        tiles_missing = await run.io_bound(missing_tiles, near[0], fars,
                                           desk.profile_range_km(), tiles)  # fmt: skip
        if report is None or tiles_missing is None:  # the page closed while working
            return
        everything[:] = _rows(report, bands, units)
        needed[:] = tiles_missing
        loaded["done"] = True
        status.set_text(f"{len(everything)} stations")
        show()
        downloads.refresh()

    @ui.refreshable
    def downloads() -> None:
        if not bands or not loaded["done"]:
            return
        if needed:
            count = sum(1 for row in everything
                        if any(row[f"band_{i}_why"] == "terrain not downloaded"
                               for i in range(len(bands))))  # fmt: skip
            ui.label(f"Terrain is missing for {count} stations.").classes("text-grey")
            terrain_button(desk, needed, lambda: ui.timer(0, load, once=True))

    with ui.column().classes("w-full max-w-5xl mx-auto p-4 gap-2"):
        ui.label("Stations").classes("text-h5")
        if not bands:
            ui.label(
                "Give your bands an antenna height in Settings → Bands to see path marks: "
                "✓ clear, ◐ marginal, ✗ blocked, ? unknown."
            ).classes("text-grey")
        with ui.row().classes("items-center gap-4"):
            band_filter = ui.select(
                [ALL, *bands], value=ALL, label="Only clear on", on_change=lambda _: show()
            ).classes("w-48").mark("stations-filter")
            marginal = ui.checkbox("include ◐ marginal", on_change=lambda _: show()).mark(
                "stations-marginal"
            )
            status = ui.label("").classes("text-grey")
        downloads()
        table = ui.table(
            columns=columns, rows=[], row_key="callsign",
            pagination={"rowsPerPage": 0, "sortBy": "distance"},
        ).classes("w-full").mark("stations-table")  # fmt: skip
        table.add_slot("body-cell", SLOT)
        table.on("mark", lambda e: open_profile(desk, e.args["call"], e.args["band"]))
    ui.timer(0, load, once=True)
