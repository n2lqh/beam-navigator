"""Roster import and review (requirements 4.3). Saving sends no rotator command."""

from collections.abc import Callable
from datetime import date

from nicegui import run, ui

from beam_navigator.core.models import Net
from beam_navigator.qrz_client import NO_LOGIN, NOT_FOUND, QrzClient, QrzError
from beam_navigator.qrz_login import NO_STORE
from beam_navigator.roster_compare import Comparison, RosterCompare
from beam_navigator.roster_review import Review, ReviewRow, RosterReview
from beam_navigator.store.repositories import NetRepository

NET_SAVED = -1  # the net's saved net control, not a roster row


def _error(exc: Exception) -> None:
    ui.notify(str(exc), type="negative", multi_line=True)


def new_net_dialog(
    review: RosterReview, band_names: list[str], on_created: Callable[[Net], object]
) -> ui.dialog:
    with ui.dialog() as dialog, ui.card():
        ui.label("New net").classes("text-lg")
        name = ui.input("Net name").mark("net-name")
        band = ui.select([*band_names], label="Band (optional)", clearable=True).mark("net-band")
        frequency = ui.input("Frequency, MHz (optional)").mark("net-frequency")
        channel = ui.input("Channel or talkgroup (optional)").mark("net-channel")

        def create() -> None:
            try:
                net = review.create_net(
                    name.value or "", band.value, frequency.value or "", channel.value or ""
                )
            except ValueError as exc:
                _error(exc)
                return
            ui.notify(f"Created {net.name}")
            dialog.close()
            on_created(net)

        with ui.row():
            ui.button("Create net", on_click=create)
            ui.button("Cancel", on_click=dialog.close).props("flat")
    return dialog


def import_page(
    review: RosterReview, nets: NetRepository, band_names: list[str],
    qrz: QrzClient | None = None, compare: RosterCompare | None = None,
) -> None:  # fmt: skip
    state: dict[str, Review | None] = {"review": None}
    compared: dict[str, Comparison | None] = {"result": None}

    def net_options() -> dict[int, str]:
        # Archived nets are left out of the picker (spec 4.6); their history stays.
        return {
            net.id: net.name
            for net in nets.list_nets()
            if net.id is not None and not net.archived
        }

    def net_created(net: Net) -> None:
        net_select.set_options(net_options(), value=net.id)

    async def paste_clipboard() -> None:
        text = await ui.clipboard.read()
        if text:
            roster_text.set_value(text)

    async def parse() -> None:
        current = review.parse(roster_text.value or "")
        state["review"] = current
        compared["result"] = None
        saved_link.clear()
        table.refresh()
        actions.refresh()
        comparison.refresh()
        if qrz is not None:
            await grids_from_qrz(qrz, current)

    async def grids_from_qrz(client: QrzClient, current: Review) -> None:
        """Grids the roster left out, one QRZ lookup at a time (owner, 2026-11-18). The
        first failure ends the pass; QRZ not set up says nothing."""
        calls = review.qrz_wanted(current)
        filled = 0
        for call in calls:
            qrz_status.set_text(f"Looking up grids on QRZ: {call}…")
            try:
                record, notice = await run.io_bound(client.lookup, call)
            except QrzError as exc:
                if str(exc).startswith(NOT_FOUND):
                    continue
                if str(exc) not in (NO_LOGIN, NO_STORE):
                    ui.notify(str(exc), type="warning", multi_line=True)
                break
            if state["review"] is not current:
                break  # parsed again meanwhile: this answer is for an old list
            filled += review.apply_qrz(current, record, notice)
        qrz_status.set_text(f"QRZ filled {filled} grids." if filled else "")
        if filled and state["review"] is current:
            table.refresh()

    def save(replace_session_id: int | None = None) -> None:
        current = state["review"]
        if current is None:
            ui.notify("Parse the roster first.", type="warning")
            return
        if net_select.value is None:
            ui.notify("Pick the net this roster belongs to.", type="warning")
            return
        when = (date_input.value or "").strip()
        try:
            if replace_session_id is None:
                existing = review.session_for_night(net_select.value, when)
                if existing is not None and existing.status == "imported":
                    ask_replace(existing.id)
                    return
            session = review.save(net_select.value, when, current, replace_session_id)
        except ValueError as exc:
            _error(exc)
            return
        count = len(nets.checkins(session.id))
        ui.notify(f"Saved {count} check-ins")
        saved_link.clear()
        with saved_link:
            ui.label(f"Saved {count} check-ins")
            ui.link("Open live net", f"/net/{session.id}")

    def ask_replace(existing: int) -> None:
        def replace() -> None:
            dialog.close()
            save(replace_session_id=existing)

        # One session per net per night (owner, 2026-11-24): Replace or Cancel, no Keep both.
        with ui.dialog() as dialog, ui.card():
            ui.label("Net control's list for this night is already imported.")
            with ui.row():
                ui.button("Replace", on_click=replace).mark("replace-confirm")
                ui.button("Cancel", on_click=dialog.close).props("flat")
        dialog.open()

    dialog = new_net_dialog(review, band_names, net_created)
    with ui.column().classes("w-full max-w-5xl mx-auto gap-4 p-4"):
        roster_text = (
            ui.textarea("Roster text", placeholder="Paste the net's check-in list here")
            .props("outlined autogrow")
            .classes("w-full")
            .mark("roster-text")
        )
        with ui.row().classes("items-end gap-4"):
            ui.button("Paste from clipboard", on_click=paste_clipboard).props("flat")
            net_select = ui.select(net_options(), label="Net").classes("w-56").mark("net")
            ui.button("New net", on_click=dialog.open).props("flat")
            date_input = ui.input("Date (YYYY-MM-DD)", value=date.today().isoformat()).mark(
                "date"
            )
            ui.button("Parse", on_click=parse).mark("parse")
        qrz_status = ui.label("").classes("text-grey").mark("qrz-status")

        @ui.refreshable
        def table() -> None:
            current = state["review"]
            if current is None:
                return
            for warning in current.warnings:
                ui.label(warning).classes("text-warning")
            callers: dict[int, str] = {
                row.index: row.callsign for row in current.rows if row.callsign
            }
            chosen = next((row.index for row in current.rows if row.is_controller), None)
            # The net's saved net control, used when the roster names none (owner, 2026-11-21).
            saved = None
            if net_select.value is not None:
                saved = nets.get_net(net_select.value).default_controller_call
            if saved and chosen is None:
                chosen = next((i for i, call in callers.items() if call == saved), NET_SAVED)
                if chosen != NET_SAVED:
                    review.set_controller(current, chosen)
            if saved and saved not in callers.values():
                callers = {NET_SAVED: f"{saved} (saved for this net)", **callers}
            suggestion = " (suggested by the roster)" if current.controller_suggested else ""
            ui.select(
                callers, value=chosen, label=f"Net controller{suggestion}", clearable=True,
                on_change=lambda e: review.set_controller(
                    current, None if e.value == NET_SAVED else e.value
                ),
            ).classes("w-64").mark("controller")  # fmt: skip
            for row in current.rows:
                _review_row(review, row)

        table()

        def night_changed() -> None:
            compared["result"] = None
            actions.refresh()
            comparison.refresh()

        @ui.refreshable
        def actions() -> None:
            night = None
            if state["review"] is not None and net_select.value is not None:
                night = review.session_for_night(net_select.value, (date_input.value or "").strip())
            if compare is not None and night is not None and night.status in ("active", "closed"):
                # One session per net per night (owner, 2026-11-24): compare, never a second one.
                ui.label("You have your own session for this night.")
                ui.button(
                    "Compare with my session", on_click=lambda: show_comparison(night.id)
                ).props("size=lg").mark("compare")
            else:
                ui.button("Save", on_click=lambda: save()).props("size=lg").mark("save")

        def show_comparison(session_id: int) -> None:
            current = state["review"]
            if current is None or compare is None:
                return
            compared["result"] = compare.compare(session_id, current)
            saved_link.clear()
            comparison.refresh()

        async def add_ticked() -> None:
            result = compared["result"]
            if result is None or compare is None:
                return
            if not any(row.add for row in result.missing):
                ui.notify("Tick the stations to add.", type="warning")
                return
            if qrz is not None:
                await details_from_qrz(qrz, result)
            if compared["result"] is not result:
                return  # parsed again or another night picked meanwhile
            try:
                added = compare.add(result)
            except ValueError as exc:
                _error(exc)
                return
            # The groups go once the stations are in; only the result stays (owner,
            # 2026-12-05). Compare again shows what is left.
            compared["result"] = None
            comparison.refresh()
            saved_link.clear()
            with saved_link:
                ui.label(f"Added {len(added)} stations").mark("compare-status")
                ui.link("Open live net", f"/net/{result.session_id}")

        async def details_from_qrz(client: QrzClient, result: Comparison) -> None:
            """QRZ's details for the stations being added, one call at a time, only on the
            Add press (offline-first). The first failure ends the pass; adding goes on."""
            assert compare is not None
            for call in compare.qrz_wanted(result):
                qrz_status.set_text(f"Looking up on QRZ: {call}…")
                try:
                    record, notice = await run.io_bound(client.lookup, call)
                except QrzError as exc:
                    if str(exc).startswith(NOT_FOUND):
                        continue
                    if str(exc) not in (NO_LOGIN, NO_STORE):
                        ui.notify(str(exc), type="warning", multi_line=True)
                    break
                review.store_qrz(record, notice)
            qrz_status.set_text("")

        @ui.refreshable
        def comparison() -> None:
            result = compared["result"]
            if result is None:
                return
            with ui.row().classes("w-full gap-8 items-start"):
                with ui.column().classes("gap-1").mark("compare-missing"):
                    ui.label(f"Net control had, you didn't ({len(result.missing)})").classes(
                        "text-lg"
                    )
                    for row in result.missing:
                        detail = " · ".join(x for x in (row.name, row.grid, row.qth) if x)
                        ui.checkbox(
                            f"{row.callsign}  {detail}".strip(), value=row.add,
                            on_change=lambda e, r=row: setattr(r, "add", bool(e.value)),
                        ).mark(f"add-{row.callsign}")  # fmt: skip
                    if result.missing:
                        ui.button("Add ticked stations", on_click=add_ticked).mark("add-ticked")
                with ui.column().classes("gap-1").mark("compare-only-mine"):
                    ui.label(f"You had, net control didn't ({len(result.only_mine)})").classes(
                        "text-lg"
                    )
                    for checkin in result.only_mine:
                        detail = " · ".join(x for x in (checkin.name, checkin.grid) if x)
                        ui.label(f"{checkin.callsign}  {detail}".strip())
                with ui.column().classes("gap-1").mark("compare-both"):
                    ui.label(f"On both lists ({len(result.both)})").classes("text-lg")
                    for both in result.both:
                        ui.label(both.callsign)
                        for difference in both.differences:
                            ui.label(difference).classes("text-warning")

        actions()
        comparison()
        net_select.on_value_change(lambda: (table.refresh(), night_changed()))
        date_input.on_value_change(night_changed)
        saved_link = ui.column()


def _review_row(review: RosterReview, row: ReviewRow) -> None:
    with ui.row().classes("items-center gap-2 w-full no-wrap"):
        if row.callsign is None:
            ui.label(f"Unparsed text: {row.line_text}").classes("text-grey italic")
            return
        ui.checkbox(value=row.include, on_change=lambda e: setattr(row, "include", e.value)).mark(
            f"row-include-{row.index}"
        )
        ui.label(str(row.sequence or "")).classes("w-6")
        ui.label(row.callsign).classes("w-24 font-bold")
        ui.input("Name", value=row.name or "",
                 on_change=lambda e: setattr(row, "name", e.value)).classes("w-28")  # fmt: skip
        ui.input("QTH", value=row.qth or "",
                 on_change=lambda e: setattr(row, "qth", e.value)).classes("w-40")  # fmt: skip
        from_you = ui.label("")
        distance = ui.label("")

        def show() -> None:
            from_you.set_text(f"From you: {row.from_you or '—'}")
            distance.set_text(row.distance or "")

        def grid_changed(value: str) -> None:
            row.grid = value
            review.recompute(row)
            show()

        ui.input("Grid", value=row.grid or "",
                 on_change=lambda e: grid_changed(e.value)).classes("w-24").mark(
            f"row-grid-{row.index}"
        )  # fmt: skip
        if row.grid_from and (row.grid or "").strip() == row.filled_grid:
            ui.label(f"from {row.grid_from}").classes("text-caption text-grey").mark(
                f"row-grid-from-{row.index}"
            )
        ui.label(f"Published: {row.published}" if row.published else "").classes("text-grey")
        show()
        for warning in row.warnings:
            ui.badge(warning, color="warning")
        if row.earlier_grid:  # asked, never assumed (decision 40)
            ui.checkbox(
                f"Replace earlier roster grid {row.earlier_grid}", value=row.replace_grid,
                on_change=lambda e: setattr(row, "replace_grid", bool(e.value)),
            ).mark(f"row-replace-grid-{row.index}")  # fmt: skip
