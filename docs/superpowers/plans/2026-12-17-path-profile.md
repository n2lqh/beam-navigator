# Path Profiles and the Stations Report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A terrain path profile, computed in the app from downloaded SRTM tiles, from the operator's station to any station, for each band with an antenna height, shown on the dashboard and in a new sortable Stations report.

**Architecture:** Pure math (great-circle sampling, earth bulge, Fresnel zone, verdict, tile naming) lives in `core/terrain.py` and takes the elevation lookup as a function. Tiles are read and downloaded by `terrain_tiles.py` (file and network only, no database). `desk.py` joins the store, the tiles and the math; the UI renders a shared profile dialog (`ui/path_profile.py`) from the dashboard and the new `/stations` page.

**Tech Stack:** Python stdlib (`gzip`, `mmap`, `struct`, `urllib`), sqlite3 migrations, NiceGUI (`ui.echart`, `ui.table`, `ui.dialog`).

**Spec:** `docs/superpowers/specs/2026-12-17-path-profile-design.md`

## Global Constraints

- No rotator command from anything in this feature (invariant 1). No test may construct a rotator move.
- No network without a press: only **Download terrain** fetches, and only when **Allow terrain downloads** is on (off by default).
- Unknown stays unknown (invariant 4): missing tile, void sample, no location, a grid shorter than 6 characters, outside SRTM coverage, beyond Profile range, or at home → mark `?` with a reason, never ✓/✗.
- No new runtime dependency. `core/` imports nothing from `store`, `ui`, network or files.
- Tile host: `https://s3.amazonaws.com/elevation-tiles-prod/skadi/{N|S}yy/{N|S}yy{E|W}xxx.hgt.gz`; big-endian signed 16-bit metres; −32768 = void; tile edge 3601 or 1201 samples, detected from the file length.
- k = 4/3; clear = clearance ≥ 0.6 × F1 everywhere; marginal = line of sight clear but inside 0.6 × F1; blocked = terrain above the line of sight.
- Defaults: far-end antenna height 30 ft (9.144 m) for a miles profile, 10 m for a km profile; Profile range 300 mi (482.8 km) for miles, 480 km for km. Heights stored in metres; shown in ft for miles profiles, m for km.
- Antenna height and note are per (operator profile, band). Far-end height is per operator profile.
- Attribution text everywhere it appears: `Terrain: SRTM via AWS Terrain Tiles (registry.opendata.aws/terrain-tiles)`.
- `uv run pytest`, `uv run ruff check .`, `uv run mypy src/beam_navigator/core` pass after every task.
- Commits: no `Co-Authored-By` trailer (owner's rule).

## Review Focus

1. A path crossing a tile edge or the antimeridian-free but multi-tile case (e.g. FM29 → FN20 crosses N39/N40 and W075/W074): samples must come from the right tile. Test in Task 3.
2. Station at home (distance < 0.5 km) or at exactly the same grid centre: no divide-by-zero, mark `?` "at home". Test in Task 2.
3. A band with a height but deleted later, or the active profile switched: report columns follow the active profile only. Test in Task 1 and Task 4.
4. Downloads off, or offline: pressing download reports plainly and leaves marks as `?` "terrain not downloaded". Test in Task 3 and Task 4.
5. A 4-character grid station and a QRZ "approximate" position: never profiled. Test in Task 4.

---

### Task 1: Store — antenna heights and far-end height

**Files:**
- Create: `src/beam_navigator/store/migrations/0010_antenna.sql`
- Modify: `src/beam_navigator/core/models.py` (OperatorProfile, new Antenna), `src/beam_navigator/store/repositories.py` (ProfileRepository save/_from_row, new AntennaRepository, StationRepository.list_all)
- Test: `tests/unit/test_store_antenna.py`

**Interfaces:**
- Produces: `OperatorProfile.far_end_height_m: float | None = None` (last field, default None = use unit default); `Antenna(band: str, height_m: float, note: str)` frozen dataclass in models; `AntennaRepository(conn).list(profile_id: int) -> list[Antenna]` (ordered by band mhz, name), `.set(profile_id: int, band: str, height_m: float | None, note: str) -> None` (None height deletes the row; height must be finite and 0 ≤ h ≤ 1000 m else ValueError); `StationRepository.list_all() -> list[Station]` ordered by callsign.

- [ ] **Step 1: Write failing tests**: `test_antenna_round_trip` (set 2 m 12.19 "11-el yagi", list returns `[Antenna("2 m", 12.19, "11-el yagi")]`), `test_antenna_per_profile` (two profiles, heights differ, each list only its own), `test_blank_height_removes`, `test_bad_height_rejected` (−1, nan, 2000 → ValueError), `test_band_delete_cascades` (BandRepository.delete removes antenna rows), `test_far_end_height_saved` (save profile with 15.0, get_active().far_end_height_m == 15.0; existing profile defaults None), `test_list_all_stations`.
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_store_antenna.py -v` → FAIL.
- [ ] **Step 3: Migration** `0010_antenna.sql`: `ALTER TABLE operator_profile ADD COLUMN far_end_height_m REAL;` and `CREATE TABLE antenna (profile_id INTEGER NOT NULL REFERENCES operator_profile (id) ON DELETE CASCADE, band TEXT NOT NULL REFERENCES band (name) ON DELETE CASCADE ON UPDATE CASCADE, height_m REAL NOT NULL CHECK (height_m >= 0), note TEXT NOT NULL DEFAULT '', PRIMARY KEY (profile_id, band));`. Implement the repository methods; ProfileRepository.save writes `far_end_height_m`.
- [ ] **Step 4: Run** the new tests plus `tests/unit/test_store_profiles_aliases.py tests/unit/test_store_bands.py` → PASS.
- [ ] **Step 5: Commit** `feat: antenna heights per band and profile; far-end height`.

### Task 2: Core — terrain math

**Files:**
- Create: `src/beam_navigator/core/terrain.py`
- Test: `tests/unit/test_terrain.py`

**Interfaces:**
- Produces:
  - `Elevation = Callable[[LatLon], float | None]` (metres; None = no data)
  - `tile_name(lat: float, lon: float) -> str` → `"N39W075"` (floor of lat/lon; `S`/`E` for negatives/positives; lat 2 digits, lon 3 digits)
  - `tiles_along(origin: LatLon, target: LatLon) -> list[str]` (sorted, unique; tiles under every sample point)
  - `in_coverage(point: LatLon) -> bool` (−56 ≤ lat < 60)
  - `sample_count(distance_m: float) -> int` = `min(4000, max(2, ceil(distance_m / 30) + 1))`
  - `along(origin: LatLon, target: LatLon, n: int) -> list[LatLon]` (great-circle interpolation, endpoints included)
  - `@dataclass(frozen=True) Terrain(distance_m: float, ground_m: tuple[float | None, ...])` (equal spacing)
  - `sample(origin, target, elevation: Elevation) -> Terrain`
  - `@dataclass(frozen=True) ProfilePoint(d_m: float, ground_m: float, los_m: float, fresnel_m: float)` — ground_m already includes the earth bulge
  - `@dataclass(frozen=True) Assessment(verdict: Literal["clear", "marginal", "blocked"], worst_index: int, worst_d_m: float, above_los_m: float, points: tuple[ProfilePoint, ...])` — `above_los_m` = ground above the line of sight at the worst point (negative when below)
  - `assess(terrain: Terrain, near_height_m: float, far_height_m: float, freq_mhz: float, k: float = 4/3) -> Assessment | None` (None when any ground sample is None)
  - Constants `K_FACTOR = 4/3`, `FRESNEL_CLEAR = 0.6`, `EARTH_RADIUS_M = 6_371_000.0`, `MAX_SAMPLES = 4000`, `SAMPLE_STEP_M = 30.0`.

Algorithm for `assess` (the part the tests don't fully determine):
```
n = len(ground); D = terrain.distance_m; step = D/(n-1)
near_top = ground[0] + near_height_m; far_top = ground[-1] + far_height_m
for i: d1 = i*step; d2 = D - d1
  bulge = d1*d2 / (2*k*EARTH_RADIUS_M)
  g = ground[i] + bulge (endpoints: bulge 0)
  los = near_top + (far_top - near_top) * d1 / D
  f1 = sqrt(λ*d1*d2/D), λ = 299.792458 / freq_mhz
interior samples only (1..n-2) decide:
  blocked if any g > los; worst = argmax(g - los)
  else marginal if any (los - g) < 0.6*f1; worst = argmin((los - g) / f1)
  else clear; worst = argmin((los - g) / f1)
```

- [ ] **Step 1: Write failing tests:**
  - `test_tile_name`: (39.6, −74.6) → "N39W075"; (40.0, −74.0) → "N40W074"; (−33.9, 151.2) → "S34E151".
  - `test_tiles_along_crosses_edges`: FM29pt centre → FN20ab centre includes "N39W075" and "N40W075".
  - `test_flat_short_path_clear`: flat 0 m terrain, 10 km, 30 m masts, 10368 MHz → "clear".
  - `test_ridge_blocks`: 50 km, ground 0 except a 200 m ridge at mid-path, 10 m masts → "blocked", `worst_d_m` ≈ 25 000 ± 50, `above_los_m` > 0.
  - `test_ridge_in_fresnel_only_marginal`: 20 km, masts 30 m, mid-path ground set to `los − 0.3*f1` at 1296 MHz → "marginal".
  - `test_curvature_blocks_long_flat_path`: 100 km flat sea-level, 10 m masts each end → "blocked" (radio horizon of 10 m + 10 m ≈ 26 km).
  - `test_frequency_changes_verdict`: same terrain, clear at 10368 MHz and marginal at 144 MHz.
  - `test_void_gives_none`: one None ground sample → `assess` returns None.
  - `test_sample_count_caps`: 480 km → 4000; 10 m → 2.
  - `test_along_endpoints`: first and last points equal origin and target within 1e-9.
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_terrain.py -v` → FAIL.
- [ ] **Step 3: Implement** `core/terrain.py` with the signatures above.
- [ ] **Step 4: Run** tests, `uv run mypy src/beam_navigator/core` → PASS.
- [ ] **Step 5: Commit** `feat: core terrain math for path profiles`.

### Task 3: Tile store and downloader

**Files:**
- Create: `src/beam_navigator/terrain_tiles.py`
- Test: `tests/unit/test_terrain_tiles.py`

**Interfaces:**
- Consumes: `tile_name` from Task 2.
- Produces:
  - `TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/skadi/{folder}/{name}.hgt.gz"` where folder = name[:3]
  - `Fetch = Callable[[str], bytes]`; `https_get(url: str) -> bytes` (timeout 30 s); raises `urllib.error.HTTPError` for 404
  - `class TerrainError(Exception)` (plain message)
  - `OFFLINE = "The terrain server can't be reached. Everything else works offline."`
  - `class TileStore(folder: Path)`: `.status(name) -> Literal["present", "sea", "missing"]`; `.elevation(point: LatLon) -> float | None` (bilinear between the four neighbours; any void → None; tile "sea" → 0.0 only if `SEA_TILES_ARE_ZERO` else None; "missing" → None); `.download(name: str, fetch: Fetch = https_get) -> Literal["present", "sea"]` (404 → write `{name}.sea` marker; other errors → TerrainError(OFFLINE or plain text); writes `{name}.hgt` via temp file + rename); `.on_disk() -> tuple[int, int]` (tile count, bytes); `.delete_all() -> None`; `.close() -> None`.
  - `SEA_TILES_ARE_ZERO: bool` — set from Step 0's finding.
  - `ESTIMATED_TILE_BYTES = 25_934_402` (3601² × 2) used for size estimates.

- [ ] **Step 0: Confirm the dataset facts.** Read `https://github.com/tilezen/joerd/blob/master/docs/use-service.md`, `https://github.com/tilezen/joerd/blob/master/docs/data-sources.md` and `https://registry.opendata.aws/terrain-tiles/` (web-fetch). Record in `docs/decisions.md` (Task 7): Skadi samples per side, whether a missing tile means open water, and the required attribution. Set `SEA_TILES_ARE_ZERO = True` only if the docs say missing Skadi tiles are ocean; else False. Adjust `ESTIMATED_TILE_BYTES` if the side is 1201.
- [ ] **Step 1: Write failing tests** (all tiles are synthetic, written by the test with `struct.pack(">h", …)`; 1201-sample tiles to keep them small): `test_reads_corner_and_centre` (value at NW corner is row 0 col 0; SE corner last sample), `test_bilinear_midpoint`, `test_void_is_none`, `test_missing_is_none`, `test_download_writes_tile` (fake fetch returns gzip of a synthetic tile; status becomes "present"; URL asked is `.../skadi/N39/N39W075.hgt.gz`), `test_404_marks_sea`, `test_offline_raises_plain` (fake raises URLError → TerrainError(OFFLINE)), `test_on_disk_and_delete_all`, `test_tile_edge_lookup` (points either side of lat 40.0 read from N39 and N40 tiles).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Row 0 is the north edge: `row = (lat_top - lat) * (side-1)`, `col = (lon - lon_left) * (side-1)` with `lat_top = floor(lat)+1`. Read with `mmap` per open tile, cached in a dict; `close()` releases them.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: SRTM tile store and downloader`.

### Task 4: Desk — far ends, profiles, report, settings

**Files:**
- Create: `src/beam_navigator/path_profile.py`
- Modify: `src/beam_navigator/desk.py` (new methods only)
- Test: `tests/unit/test_path_profile.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces (in `path_profile.py`):
  - `@dataclass(frozen=True) FarEnd(label: str, location: LatLon, note: str | None)`
  - `@dataclass(frozen=True) Unprofiled(reason: str)` — reasons exactly: `"no location"`, `"grid too coarse"`, `"beyond profile range"`, `"at home"`, `"outside terrain coverage"`, `"terrain not downloaded"`, `"gap in the terrain data"`, `"no antenna height for this band"`.
  - `@dataclass(frozen=True) BandResult(band: str, mhz: float, near_height_m: float, note: str, assessment: Assessment | None, problem: Unprofiled | None)`
  - `@dataclass(frozen=True) ProfileView(near_label: str, far: FarEnd, distance_km: float, bearing_deg: float, far_height_m: float, results: tuple[BandResult, ...], missing_tiles: tuple[str, ...])`
  - `Mark = Literal["✓", "◐", "✗", "?"]`; `mark(result: BandResult) -> Mark`; `MARK_ORDER = {"✓": 0, "◐": 1, "✗": 2, "?": 3}`
  - `@dataclass(frozen=True) ReportRow(callsign: str, name: str | None, grid: str | None, distance_km: float | None, bearing_deg: float | None, marks: dict[str, tuple[Mark, str]])` (mark, reason or verdict text)
  - `build_profile(near: LatLon, near_label: str, far: FarEnd | Unprofiled, antennas: list[tuple[Band, Antenna]], far_height_m: float, range_km: float, tiles: TileStore) -> ProfileView | Unprofiled` — pure of the database; safe in a worker thread.
- Produces (on `Desk`):
  - `TERRAIN_DOWNLOADS = "terrain_downloads"` ("on" or absent), `PROFILE_RANGE_KM = "profile_range_km"` settings keys.
  - `antennas() -> list[tuple[Band, Antenna]]` for the active profile; `set_antenna(band: str, height_m: float | None, note: str)`.
  - `far_end_height_m() -> float`; `profile_range_km() -> float`; `set_profile_range_km(km: float)` (> 0); `terrain_downloads() -> bool`; `set_terrain_downloads(on: bool)`.
  - `terrain() -> TileStore | None` — `data_dir() / "terrain"`; None when `data_dir()` is None, unless set by tests via `desk.tiles = TileStore(tmp)`.
  - `far_end_for(text: str) -> FarEnd | Unprofiled | None` — None when the text isn't a station, grid or coordinates (headings, compass, regions). Callsign order: station lat/lon (note None) → station grid ≥ 6 chars (note `"far end: grid centre, ±1.5 mi"` / `±2.5 km` per units, computed from half the grid cell's larger side) → station grid of 4 chars → `Unprofiled("grid too coarse")` → usable QRZ position (`_qrz_usable`), note `"far end: QRZ address"` for precision address, `"far end: QRZ"` for station → `Unprofiled("no location")`. Typed grid: same grid rules, label is the grid. Coordinates: exact, label the text.
  - `profile(text: str, far_height_m: float | None = None) -> ProfileView | Unprofiled | None`.
  - `report() -> list[ReportRow]` (all stations; distance-sorted).
  - `tiles_needed(texts: list[str] | None = None) -> list[str]` — missing tiles for those targets (None = every station in the report), within range and coverage only.
  - `download_terrain(names: list[str], fetch: Fetch = https_get) -> str` — refuses with `"Turn on terrain downloads in Settings → Terrain."` when off; downloads one at a time, stops at the first failure and returns its message; else `"Downloaded N tiles."`. Holds no database work so the UI can run it in a thread.

- [ ] **Step 1: Write failing tests** (synthetic flat tiles in `tmp_path`, `desk.tiles` set by the test, rotator fake asserting no moves): `test_far_end_station_latlon`, `test_far_end_six_char_grid_note`, `test_four_char_grid_coarse`, `test_qrz_address_used_and_labelled`, `test_qrz_approximate_never_used`, `test_heading_has_no_far_end`, `test_profile_beyond_range`, `test_profile_at_home`, `test_missing_tiles_listed_not_fetched` (fetch fake records zero calls), `test_download_refused_when_off`, `test_download_stops_on_first_failure`, `test_report_marks_per_band` (two bands with heights, one without: only two mark columns), `test_report_follows_active_profile`, `test_report_no_location_row`, `test_no_rotator_command` (run report and profile; fake rotator saw no move).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `path_profile.py` and the Desk methods.
- [ ] **Step 4: Run** the new tests and `tests/unit/test_desk*.py` → PASS.
- [ ] **Step 5: Commit** `feat: path profiles and the Stations report in the desk`.

### Task 5: Settings — Bands heights, Station far-end height, Terrain tab

**Files:**
- Modify: `src/beam_navigator/ui/settings.py` (`_bands_panel`, station form, new `_terrain_panel`, tab list), `src/beam_navigator/about.py` (attribution line)
- Test: `tests/ui/test_settings_terrain.py`

**Interfaces:**
- Consumes: Task 4 Desk methods.
- Markers: `antenna-height-<band>`, `antenna-note-<band>`, `profile-far-end`, `terrain-downloads`, `profile-range`, `terrain-delete`, `terrain-on-disk`.

- [ ] **Step 1: Write failing UI tests:** `test_set_band_height_feet` (miles profile: type 40 into `antenna-height-2 m`, blur → `desk.antennas()` height ≈ 12.19 m), `test_blank_height_removes`, `test_far_end_height_saved_with_station`, `test_terrain_tab_toggle_and_range`, `test_terrain_delete_asks_first` (dialog shown; Cancel keeps tiles; Delete removes), `test_attribution_on_terrain_tab`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Terrain tab sits after QRZ. Heights accept numbers only; a bad value shows an inline error and saves nothing.
- [ ] **Step 4: Run** the new tests and `tests/ui/test_settings.py` → PASS.
- [ ] **Step 5: Commit** `feat: settings for antenna heights and terrain`.

### Task 6: Profile dialog, dashboard button, Stations page

**Files:**
- Create: `src/beam_navigator/ui/path_profile.py` (`open_profile(desk, text: str, band: str | None) -> None` builds and opens a `ui.dialog`), `src/beam_navigator/ui/stations.py` (`stations_page(desk)`)
- Modify: `src/beam_navigator/ui/lookup.py` (Path profile / Download terrain button after a lookup with a far end), `src/beam_navigator/ui/app.py` (`/stations` page; header link "Stations" between Nets and Settings)
- Test: `tests/ui/test_path_profile_ui.py`

**Interfaces:**
- Consumes: `Desk.profile`, `Desk.report`, `Desk.tiles_needed`, `Desk.download_terrain`, `mark`, `MARK_ORDER`.
- Markers: `path-profile` (dashboard button), `download-terrain`, `profile-dialog`, `profile-verdict`, `profile-far-height`, `profile-band-<band>`, `stations-table`, `stations-filter`.

Dialog content (spec "Profile pop-up"): title `"{near} → {far.label} · {distance} · {bearing:.1f}°"`; band buttons; `ui.echart` with x = distance in display units, series: ground (area, brown), line of sight (green line), Fresnel lower edge `los − f1` and upper `los + f1` (light blue area band), worst point (red ring markPoint); mast labels as markPoints at each end: `"{near_label} (you) · {h}"` and `"{far.label} · {h}"`; tooltip axis trigger showing distance, ground and clearance. Verdict line: `✓ Clear (worst clearance N% of the Fresnel zone)`, `◐ Marginal at X: terrain inside the Fresnel zone`, `✗ Blocked at X: ground Y above the line of sight`. Below: `Your antenna {h} ({note})`, far-end height number input (recomputes; not saved), far-end note, attribution line.

Stations page: `ui.table` columns Call, Name, Grid, Distance, Bearing, one per antenna band, all `sortable: True`; band column values are `MARK_ORDER` ranks rendered as the symbol by a body-cell slot with the reason as a tooltip; clicking a band cell opens `open_profile(desk, call, band)`. Default sort distance ascending. Filter select "Only clear on" (bands, plus "All") with a "include ◐" checkbox. Download button text `Download terrain for {n} stations · {m} tiles · about {MB} MB`, shown when tiles are missing; disabled with a hint when downloads are off. The report and downloads run via `run.io_bound` with a spinner.

- [ ] **Step 1: Write failing UI tests:** `test_dashboard_profile_button_opens_dialog` (flat tiles present; lookup FN20ab; click → `profile-verdict` shows "✓ Clear"), `test_dashboard_download_button_when_missing`, `test_dashboard_no_button_for_heading`, `test_stations_page_columns_and_sort` (header "Stations" link; columns contain only bands with heights; click Distance header reverses order), `test_stations_cell_opens_profile`, `test_stations_filter_clear_only`, `test_no_rotator_command_anywhere`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the new tests and the whole `tests/ui` folder → PASS.
- [ ] **Step 5: Commit** `feat: path profile dialog, dashboard button and Stations page`.

### Task 7: Docs

**Files:**
- Modify: `docs/requirements.md` (new 4.10 "Path profiles and the Stations report"; acceptance tests 37–44 in section 7 under "### Path profiles"), `docs/decisions.md` (entry 51: this feature, owner quotes from 2026-12-17, Step 0 findings, sample cap 4000), `docs/user-guide.md` (Settings → Bands heights, Settings → Station far-end height, Settings → Terrain, Path profile, Stations page), `docs/backlog.md` untouched.
- Test: `tests/unit/test_user_guide.py` (existing; must pass with the new labels).

Acceptance tests to add (numbered from 37):
37. With terrain downloads off, no screen fetches terrain; Download terrain says how to turn it on.
38. A station with only a 4-character grid shows ? "grid too coarse" in every band column.
39. A path over a synthetic ridge above the line of sight shows ✗ with the distance of the ridge.
40. A band without an antenna height has no column in the Stations report.
41. Each operator profile keeps its own antenna heights and far-end height.
42. Every Stations column sorts both ways.
43. The profile labels both ends with call and antenna height, the operator's end marked "(you)".
44. Nothing in path profiles or the report sends a rotator command.

- [ ] **Step 1:** Write the docs.
- [ ] **Step 2: Run** `uv run pytest`, `uv run ruff check .`, `uv run mypy src/beam_navigator/core` → all PASS.
- [ ] **Step 3: Commit** `docs: path profiles and the Stations report (decision 51; acceptance 37-44)`.
