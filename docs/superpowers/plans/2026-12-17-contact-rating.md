# Contact Rating Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the line-of-sight marks with a station-aware rating (Easy / Good / Workable / Tough / Unlikely) per band and mode.

**Architecture:** A new pure module `core/propagation.py` computes path loss (free space + ITU-R P.526 delta-Bullington, or P.452 troposcatter when lower, + gas above 10 GHz), noise, and margin. `path_profile.py` feeds it the sampled terrain and station figures; the UI shows words and margins. Storage gains power, gain and feed-line loss per band, and optional far-end power and gain per profile.

**Tech Stack:** Python 3.14, sqlite3, NiceGUI 3.18, pytest.

**Spec:** `docs/superpowers/specs/2026-12-17-contact-rating-design.md`

## Global Constraints

- `core/` stays pure: no UI, network or database imports.
- No new runtime dependencies (NiceGUI, platformdirs, tzdata, keyring, optional pywebview only).
- Nothing may send a rotator command (invariant 1); UI tests keep the `NoMoves` fake.
- Unknown stays unknown: a band with no power or gain is "?" with the reason "set power and gain in Settings → Bands"; never a default power.
- Words and thresholds exactly: Easy ≥ 20 dB, Good ≥ 10, Workable ≥ 0, Tough ≥ −10, Unlikely below.
- Modes exactly: SSB 2400 Hz +10 dB, CW 500 Hz +3 dB, FT8 2500 Hz −20 dB. Default SSB.
- Noise: −174 dBm/Hz + 10 log B + F; Fa = max(0, 67.2 − 27.7 log f(MHz)); receiver NF 2 dB; F = 10 log(10^(Fa/10) + 10^(0.2) − 1).
- Effective earth radius 8495 km (k = 4/3 × 6371).

## Review Focus

1. A long flat path (N2NT-like: 59 km, ground 12–54 m, 18 m and 9 m masts) on 2 m must not rate Unlikely on SSB at 100 W / 13 dBi each end. Test with a synthetic flat profile in Task 1.
2. A clear short path must give 0 dB diffraction (no loss invented). Task 1.
3. Blank power or gain on a band: "?" and the reason, not a crash or a default. Task 3.
4. Changing the mode on the Stations page re-words cells without recomputing terrain. Task 5.
5. Bounds on stored values (power 0 < P ≤ 1500 W hint, gain −10…60, feed-line 0…30) reject garbage in Settings without losing the row's height. Task 2/4.

---

### Task 1: core/propagation.py

**Files:** Create `src/beam_navigator/core/propagation.py`; Test `tests/unit/test_propagation.py`.

**Interfaces — Produces:**
- `free_space_db(mhz: float, d_km: float) -> float` = 32.45 + 20 log f + 20 log d.
- `knife_edge_db(nu: float) -> float`: J(ν) = 6.9 + 20 log(√((ν−0.1)²+1) + ν − 0.1) for ν > −0.78 else 0.
- `@dataclass Diffraction(loss_db: float, edge_index: int | None, terrain_db: float)` — `terrain_db` = Lbulla − Lbulls (how much the real terrain adds over a smooth earth).
- `diffraction(d_km: Sequence[float], ground_m: Sequence[float], near_ant_m: float, far_ant_m: float, mhz: float, ae_km: float = AE_KM) -> Diffraction` — P.526 delta-Bullington: Ld = Lbulla + max(Ldsph − Lbulls, 0), with P.452 §4.2.2/§5.1.6.3 smooth-surface effective heights and first-term spherical-earth loss (land εr 22, σ 0.003, horizontal polarisation).
- `troposcatter_db(d_km, ground_m, near_ant_m, far_ant_m, mhz, gain_sum_dbi, ae_km=AE_KM, n0=325.0) -> float` — P.452 median: 190.1 + Lf + 20 log d + 0.573 θ − 0.15 N0 + Lc, Lf = 25 log fG − 2.5 (log(fG/2))², Lc = 0.051 e^(0.055 Gsum), θ = 1000 d/ae + θt + θr (mrad).
- `gas_db(mhz: float, d_km: float) -> float` — 0 below 10 GHz; above, log-log interpolation of dB/km at standard atmosphere: 10 GHz 0.015, 24 GHz 0.20, 47 GHz 0.35, 76 GHz 0.40 (held beyond 76 GHz). Approximate readings of P.676 Fig. 1; say so in a comment.
- `@dataclass PathLoss(total_db, free_space_db, beyond_db, gas_db, mechanism: Literal["line of sight", "diffraction", "troposcatter"], edge_index: int | None, terrain_db: float)`; `path_loss(d_km, ground_m, near_ant_m, far_ant_m, mhz, gain_sum_dbi) -> PathLoss` — total = min(free + diffraction, troposcatter) + gas.
- `Mode = Literal["SSB", "CW", "FT8"]`; `MODES: dict[Mode, tuple[float, float]]` (bandwidth Hz, SNR dB); `noise_dbm(mhz: float, bandwidth_hz: float) -> float`.
- `margin_db(loss_db, power_w, tx_gain_dbi, tx_feed_db, rx_gain_dbi, rx_feed_db, mhz, mode) -> float`.
- `Rating = Literal["Easy", "Good", "Workable", "Tough", "Unlikely"]`; `rating(margin: float) -> Rating`; `RATINGS: tuple[Rating, ...]` best first.

- [ ] Tests first (`tests/unit/test_propagation.py`): free space 144 MHz 59 km ≈ 111.0 dB (±0.1); J(0) = 6.0 ± 0.1 and J(−1) = 0; clear short path (2 km, flat 10 m ground, 20 m masts, 1296 MHz) diffraction 0 and mechanism "line of sight"; one sharp 100 m ridge mid-path on otherwise sea-level ground matches J(ν) from the textbook ν = h √(2(d1+d2)/(λ d1 d2)) within 1 dB (use short path so the earth adds nothing); flat 59 km profile at 30 m, masts 18 m/9 m, 144.2 MHz: loss beyond free space between 5 and 40 dB, and with 100 W, 13 dBi each end, 0 dB feed, SSB rating not "Unlikely"; troposcatter lower than diffraction for a 400 km flat path at 432 MHz; gas 0 at 1296 MHz and ≈ 0.2 × 59 at 24048 MHz; noise_dbm(1296, 2400) ≈ −174 + 33.8 + 2 within 0.2; noise at 50 MHz higher than at 432 MHz by > 15 dB; rating boundaries 20→Easy, 19.9→Good, 0→Workable, −0.1→Tough, −10.1→Unlikely.
- [ ] Run, watch fail (ImportError), implement, run green, `ruff`, `mypy src/beam_navigator/core`, commit `feat(core): path loss, noise and contact rating (ITU-R P.526/P.452/P.372)`.

### Task 2: Storage

**Files:** Create `src/beam_navigator/store/migrations/0011_station_power.sql`; Modify `core/models.py` (`Antenna` + `power_w: float | None = None`, `gain_dbi: float | None = None`, `feedline_db: float | None = None`; `OperatorProfile` + `far_end_power_w: float | None = None`, `far_end_gain_dbi: float | None = None`), `store/repositories.py` (`AntennaRepository.set(profile_id, band, height_m, note, power_w=None, gain_dbi=None, feedline_db=None)` — keyword args keep old callers working; bounds `MAX_POWER_W = 1500`, gain −10…60, feed 0…30 raise `ValueError` with a plain message; ProfileRepository saves/reads the two far-end fields); Tests `tests/unit/test_store_antenna.py`, `tests/unit/test_store_db.py` and `tests/unit/test_store_rotators.py` (schema version 11).

- [ ] Tests first: round-trip of the three antenna fields and the two profile fields; blanks stay None; out-of-range values raise; schema version 11.
- [ ] Implement, green, commit `feat(store): power, gain and feed-line loss per band; far-end power and gain (migration 0011)`.

### Task 3: Rating in path_profile.py and desk

**Files:** Modify `src/beam_navigator/path_profile.py`, `src/beam_navigator/desk.py`; Test `tests/unit/test_path_profile.py`.

**Interfaces — Produces:**
- `@dataclass FarStation(height_m: float, power_w: float | None, gain_dbi: float | None)` — None = same as mine on each band.
- `BandResult` gains `loss: PathLoss | None` and `margins: dict[Mode, float] | None` (None when no power/gain or no terrain), keeps `assessment` (the chart still uses its points), and `problem`.
- `NO_POWER = "set power and gain in Settings → Bands"`.
- `build_profile(..., far: FarEnd | Unprofiled, antennas, far_station: FarStation, range_km, tiles)` — replaces `far_height_m`.
- `rating_text(result: BandResult, mode: Mode, units: Units) -> str`: "Good: 14 dB to spare on SSB — path loss 142 dB: 125 free space, 17 beyond the horizon" / "? Set power and gain in Settings → Bands"; `edge_text(result, units) -> str | None`: "hill at 19.3 mi" when `terrain_db` > 3 dB else "horizon at 19.3 mi"; None on line of sight.
- `@dataclass Cell(margins: dict[Mode, float] | None, why: str)`; `ReportRow.cells: dict[str, Cell]` replaces `marks`. `why` for rated cells is the loss breakdown and "normal conditions".
- Remove `mark`, `MARK_ORDER`, `verdict_text`, `Mark` once callers are moved (Task 5 finishes callers; keep until then if needed and delete in Task 5).
- Desk: `far_station(height_m: float | None = None) -> FarStation`; `profile(text, far_height_m=None)` builds a FarStation; `report()` passes it; `set_antenna(band, height_m, note, power_w=None, gain_dbi=None, feedline_db=None)`; `set_far_end(power_w, gain_dbi)`.

Margin uses: tx = mine (power, gain, feed), rx = far end (far gain or mine, far feed = mine). Gain sum for troposcatter = my gain + far gain.

- [ ] Tests first: band with no power → margins None, problem NO_POWER, `rating_text` starts "?"; with power and a flat synthetic tile at 30 m for a ~59 km path, 2 m at 100 W 13 dBi gives margins for all three modes with FT8 − SSB ≈ 30 dB (±1); far-end override changes the margin by the gain difference; report cell margins match profile margins; edge_text "horizon" on flat ground.
- [ ] Implement, green, commit `feat: rate each band by margin per mode from the terrain profile`.

### Task 4: Settings

**Files:** Modify `src/beam_navigator/ui/settings.py`; Test `tests/ui/test_settings_terrain.py` (or the bands test file that covers height/note).

- [ ] Tests first: each band row has Power (W), Gain (dBi) and Feed-line loss (dB) inputs that save on blur through `desk.set_antenna`; a bad number shows a warning and leaves the stored row unchanged; Station form has Far-end power (W) and Far-end gain (dBi), blank = "same as mine".
- [ ] Implement, green, commit `feat(settings): power, gain and feed-line loss per band; far-end power and gain`.

### Task 5: Dialog, Stations page, Dashboard

**Files:** Modify `src/beam_navigator/ui/path_profile.py`, `src/beam_navigator/ui/stations.py`, `src/beam_navigator/ui/lookup.py` (only via `profile_controls`); Test `tests/ui/test_path_profile_ui.py`.

- Dialog: Mode picker (`ui.toggle(["SSB", "CW", "FT8"], value="SSB")`, mark `profile-mode`); rating line (mark `profile-verdict`) uses `rating_text`; chart ring label from `edge_text`; footer "normal conditions · k = 4/3 · ITU-R P.526/P.452".
- Stations: Mode toggle (mark `stations-mode`, default SSB); each band cell value = margin for the mode (sortable numerically; "?" cells sort last as −999), shown as the word with a colour (Easy green-8, Good green-6, Workable amber-8, Tough orange-9, Unlikely red-8, ? grey); tooltip = "Good: 14 dB to spare on SSB · CW 21 dB · FT8 44 dB · normal conditions" or the reason; filter "Only workable on" (Workable or better) with "include Tough"; mode change recomputes rows from stored margins only.
- Dashboard `profile_controls`: when tiles are present and the selected band is rated, a label "2 m: Good (SSB)" (mark `profile-rating`) beside the Path profile button.
- Remove the ✓/◐/✗ legend text and dead mark code.

- [ ] Tests first: dialog default SSB and switching to FT8 changes the verdict text; Stations cell shows a word, tooltip carries all three modes, mode toggle changes the word, sort flag still set, filter keeps Workable-or-better; dashboard shows the rating label; no rotator call (existing fake).
- [ ] Implement, green, full suite, ruff, mypy core, commit `feat(ui): contact ratings with a mode picker on the profile, Stations page and dashboard`.

### Task 6: Docs

**Files:** `docs/requirements.md` (4.10 text, acceptance tests 37–44 updated to ratings, add 45–46: mode picker; blank power gives "?"), `docs/decisions.md` (entry 52: line-of-sight marks replaced by station-aware rating; method and assumptions), `docs/user-guide.md` (the section on path profiles), `tests/unit/test_user_guide.py` if it pins text.

- [ ] Update, run the full suite, commit `docs: contact rating (decision 52; acceptance 45-46)`.
