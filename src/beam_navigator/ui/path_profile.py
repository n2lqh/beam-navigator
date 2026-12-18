"""The path profile dialog and the Path profile / Download terrain buttons (owner,
2026-12-17; decision 51). Rendering only: the desk and path_profile do the work. Nothing
here sends a rotator command (invariant 1); terrain is fetched only on a press."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from nicegui import run, ui

from beam_navigator import terrain_tiles
from beam_navigator.core.propagation import MODES, Mode, rating
from beam_navigator.desk import DOWNLOADS_OFF, Desk
from beam_navigator.path_profile import (
    FEET_PER_M,
    KM_PER_MI,
    BandResult,
    FarEnd,
    ProfileView,
    Units,
    Unprofiled,
    budget_lines,
    build_profile,
    download_tiles,
    edge_text,
    height_text,
    no_profile,
    rating_text,
)
from beam_navigator.terrain_tiles import ATTRIBUTION, ESTIMATED_TILE_BYTES

MAX_CHART_POINTS = 600
GROUND = "#8d6e63"
SIGHT = "#2e7d32"
FRESNEL = "#64b5f6"
WORST = "#c62828"


def _x(d_m: float, units: Units) -> float:
    return round(d_m / 1000 / (KM_PER_MI if units == "mi" else 1), 3)


def _y(m: float, units: Units) -> float:
    return round(m * FEET_PER_M if units == "mi" else m, 1)


def chart_options(view: ProfileView, result: BandResult, units: Units) -> dict[str, Any]:
    """ECharts options: straight baseline (earth bulge in the ground), both ends labelled
    with call and antenna height, the operator's end marked "(you)" (owner, 2026-12-17)."""
    found = result.assessment
    assert found is not None
    points = found.points
    edge = edge_text(result, units)
    edge_index = result.loss.edge_index if edge is not None and result.loss else None
    step = max(1, len(points) // MAX_CHART_POINTS)
    marks = {*range(0, len(points), step), len(points) - 1}
    keep = sorted(marks | ({edge_index} if edge_index is not None else set()))
    ground = [[_x(points[i].d_m, units), _y(points[i].ground_m, units)] for i in keep]
    upper = [[_x(points[i].d_m, units), _y(points[i].los_m + points[i].fresnel_m, units)]
             for i in keep]  # fmt: skip
    lower = [[_x(points[i].d_m, units), _y(points[i].los_m - points[i].fresnel_m, units)]
             for i in keep]  # fmt: skip
    first, last = points[0], points[-1]
    ring: list[dict[str, Any]] = []
    if edge_index is not None:
        at = points[edge_index]
        ring = [{"type": "scatter", "name": edge, "symbol": "emptyCircle", "symbolSize": 16,
                 "itemStyle": {"color": WORST},
                 "label": {"show": True, "position": "bottom", "formatter": edge},
                 "data": [[_x(at.d_m, units), _y(at.ground_m, units)]]}]  # fmt: skip
    near_tag = f"{view.near_label} (you) · {height_text(result.near_height_m, units)}"
    far_tag = f"{view.far.label} · {height_text(view.far_height_m, units)}"
    x_unit, y_unit = ("mi", "ft") if units == "mi" else ("km", "m")

    def mast(point_x: float, foot: float, top: float) -> dict[str, Any]:
        return {
            "type": "line", "data": [[point_x, foot], [point_x, top]], "symbol": "none",
            "lineStyle": {"color": "#333", "width": 3}, "tooltip": {"show": False},
        }  # fmt: skip

    return {
        "animation": False,
        "grid": {"left": 60, "right": 40, "top": 50, "bottom": 40},
        "tooltip": {"trigger": "axis"},
        "xAxis": {"type": "value", "name": x_unit, "min": 0, "max": _x(last.d_m, units),
                  "axisLabel": {"showMaxLabel": False}},
        "yAxis": {"type": "value", "name": y_unit, "scale": True},
        "series": [
            {"type": "line", "name": "Ground", "data": ground, "symbol": "none",
             "lineStyle": {"color": GROUND}, "areaStyle": {"color": GROUND, "opacity": 0.6}},
            {"type": "line", "name": "Fresnel zone", "data": upper, "symbol": "none",
             "lineStyle": {"color": FRESNEL, "type": "dashed"}},
            {"type": "line", "name": "Fresnel zone ", "data": lower, "symbol": "none",
             "lineStyle": {"color": FRESNEL, "type": "dashed"}},
            {"type": "line", "name": "Line of sight", "symbol": "none",
             "data": [[0, _y(first.los_m, units)], [_x(last.d_m, units), _y(last.los_m, units)]],
             "lineStyle": {"color": SIGHT, "width": 2}},
            *ring,
            mast(0, _y(first.ground_m, units), _y(first.los_m, units)),
            mast(_x(last.d_m, units), _y(last.ground_m, units), _y(last.los_m, units)),
            {"type": "scatter", "name": "Antennas", "symbolSize": 8,
             "itemStyle": {"color": "#333"}, "tooltip": {"show": False},
             "label": {"show": True, "position": "top", "fontWeight": "bold",
                       "formatter": "{b}", "backgroundColor": "rgba(255,255,255,0.85)",
                       "padding": [2, 4]},
             "labelLayout": {"moveOverlap": "shiftY", "hideOverlap": False},
             "data": [
                 {"name": near_tag, "value": [0, _y(first.los_m, units)],
                  "label": {"align": "left"}},
                 {"name": far_tag, "value": [_x(last.d_m, units), _y(last.los_m, units)],
                  "label": {"align": "right"}},
             ]},
        ],
    }  # fmt: skip


@dataclass
class _DialogState:
    band: str | None
    far_height_m: float | None = None
    mode: Mode = "SSB"


def open_profile(desk: Desk, text: str, band: str | None) -> None:
    """The profile pop-up for one target, opened on the given band when it has one."""
    profile = desk.profiles.get_active()
    units: Units = profile.units if profile else "km"
    state = _DialogState(band)

    def set_far_height(value: str | None) -> None:
        try:
            typed = float((value or "").strip())
        except ValueError:
            ui.notify("Far-end height must be a number.", type="negative")
            return
        if not 0 <= typed <= 3000:
            ui.notify("Far-end height is out of range.", type="negative")
            return
        state.far_height_m = typed / FEET_PER_M if units == "mi" else typed
        body.refresh()

    def choose(name: str) -> None:
        state.band = name
        body.refresh()

    def choose_mode(mode: Mode) -> None:
        state.mode = mode
        body.refresh()

    @ui.refreshable
    def body() -> None:
        view = desk.profile(text, state.far_height_m)
        if view is None or isinstance(view, Unprofiled):
            reason = view.reason if isinstance(view, Unprofiled) else "no location"
            ui.label(f"No path profile: {reason}").mark("profile-verdict")
            return
        ui.label(
            f"{view.near_label} → {view.far.label} · "
            f"{view.distance_km / (KM_PER_MI if units == 'mi' else 1):.1f} {units} · "
            f"{view.bearing_deg:.1f}°"
        ).classes("text-h6")
        if not view.results:
            ui.label("Give a band an antenna height in Settings → Bands to see its profile.")
            return
        names = [r.band for r in view.results]
        selected = state.band if state.band in names else names[0]
        with ui.row().classes("items-center gap-1"):
            for name in names:
                ui.button(name, on_click=lambda n=name: choose(n)).props(
                    "unelevated" if name == selected else "outline"
                ).mark(f"profile-band-{''.join(name.split())}")
            ui.space()
            ui.toggle(list(MODES), value=state.mode,
                      on_change=lambda e: choose_mode(e.value)).mark("profile-mode")  # fmt: skip
        [result] = [r for r in view.results if r.band == selected]
        if result.assessment is not None:
            ui.echart(chart_options(view, result, units)).classes("w-full h-80").mark(
                "profile-chart"
            )
        ui.label(rating_text(result, state.mode, units)).classes("text-lg font-bold").mark(
            "profile-verdict"
        )
        lines = budget_lines(result, state.mode)
        if lines is not None:
            with ui.expansion("Link budget", icon="calculate").classes("w-full").mark(
                "profile-budget"
            ):
                with ui.grid(columns="auto auto").classes("gap-x-6 gap-y-0"):
                    for name, value in lines:
                        ui.label(name)
                        ui.label(value).classes("text-right font-mono")
                ui.label(
                    "The weaker direction: the end with less power sends. The far end's "
                    "feed-line loss is taken as equal to yours."
                ).classes("text-grey text-xs")
        note = f" ({result.note})" if result.note else ""
        ui.label(f"Your antenna {height_text(result.near_height_m, units)}{note}")
        with ui.row().classes("items-center gap-2"):
            unit = "ft" if units == "mi" else "m"
            shown = view.far_height_m * FEET_PER_M if units == "mi" else view.far_height_m
            box = ui.input(f"Far-end antenna height ({unit})", value=f"{shown:.0f}").classes(
                "w-48"
            ).mark("profile-far-height")
            box.on("blur", lambda _e, b=box: set_far_height(b.value))
            if view.far.note:
                ui.label(view.far.note).classes("text-grey")
        if view.missing_tiles:
            terrain_button(desk, list(view.missing_tiles), body.refresh)
        ui.label(f"{ATTRIBUTION} · normal conditions · k = 4/3 · ITU-R P.526/P.452 · "
                 "first Fresnel zone dashed").classes(
            "text-grey text-xs"
        )

    with ui.dialog() as dialog, ui.card().classes("w-full max-w-4xl").mark("profile-dialog"):
        body()
        ui.button("Close", on_click=dialog.close).props("flat")
    dialog.open()


def terrain_button(desk: Desk, names: list[str], done: Callable[[], object]) -> None:
    """Download terrain (n tiles, about X MB): the only way terrain is fetched."""
    count = len(names)
    size = count * ESTIMATED_TILE_BYTES / 1e6
    plural = "tile" if count == 1 else "tiles"

    async def download() -> None:
        if not desk.terrain_downloads():
            ui.notify(DOWNLOADS_OFF, type="warning")
            return
        tiles = desk.terrain()
        if tiles is None:
            ui.notify("This database has no data folder for terrain.", type="warning")
            return
        button.disable()
        message = await run.io_bound(download_tiles, tiles, names, terrain_tiles.https_get)
        ui.notify(message)
        done()

    button = ui.button(
        f"Download terrain ({count} {plural}, about {size:,.0f} MB)", on_click=download
    ).props("outline").mark("download-terrain")


def profile_controls(desk: Desk, text: str, band: str | None, done: Callable[[], object]) -> None:
    """Under a dashboard lookup: Path profile, Download terrain, or why there is none."""
    far = desk.far_end_for(text)
    if far is None:
        return
    if isinstance(far, Unprofiled):
        ui.label(f"No path profile: {far.reason}").classes("text-grey").mark("profile-why")
        return
    assert isinstance(far, FarEnd)
    if not desk.antennas():
        return
    near = desk.near_end()
    why = None if near is None else no_profile(near[0], far.location, desk.profile_range_km())
    if why is not None:
        ui.label(f"No path profile: {why.reason}").classes("text-grey").mark("profile-why")
        return
    missing = desk.tiles_needed([text])
    with ui.row().classes("items-center gap-2"):
        if missing:
            terrain_button(desk, missing, done)
            return
        ui.button("Path profile", on_click=lambda: open_profile(desk, text, band)).props(
            "outline"
        ).mark("path-profile")
        verdict = ui.label("").classes("text-grey").mark("profile-rating")
        verdict.set_visibility(False)
    tiles = desk.terrain()
    picked = [(b, a) for b, a in desk.antennas() if b.name == band]
    if near is None or tiles is None or not picked:
        return

    async def rate() -> None:
        """Database reads above on the event loop; the terrain work in a worker thread."""
        assert near is not None and tiles is not None
        view = await run.io_bound(build_profile, near[0], near[1], far, picked,
                                  desk.far_station(), desk.profile_range_km(), tiles)  # fmt: skip
        if view is None or isinstance(view, Unprofiled) or not view.results:
            return
        [result] = view.results
        if result.margins is None:
            return
        verdict.set_text(f"{result.band}: {rating(result.margins['SSB'])} (SSB)")
        verdict.set_visibility(True)

    ui.timer(0, rate, once=True)
