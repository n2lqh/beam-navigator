# Path profiles and the Stations report — design

Owner: Terry Rossi (N2LQH). Agreed in conversation on 2026-12-17.

## Why

On microwave bands, distance and bearing don't tell you whether a contact can happen. Terrain does: a ridge between you and the other station, or terrain cutting into the Fresnel zone, stops the path. The owner uses web tools for this today (W3SZ's map, ScadaCore RF line-of-sight, HeyWhatsThat profiler). They want it inside Beam Navigator for two jobs:

1. **One station:** look up a callsign and see the distance, the bearing and the terrain path profile from my station.
2. **All stations:** a report of every station in the database that shows, for each band I have, whether the path is clear. It answers questions like "who could I work on 10 GHz from home?" and "which paths are nearly clear and worth trying?"

## Goals

- A terrain path profile, computed inside the app, from the active operator profile's location to a station, for each band that has an antenna height.
- A per-band **antenna height** and **note** for the operator's own station (for example "40 ft", "4 ft dish").
- A **Stations** report: one row per station, sortable by any column, with a ✓/◐/✗/? mark per band. Clicking a mark opens that profile.
- Elevation data that is fetched online (like QRZ), kept on disk, and then used offline.

## Non-goals

- Storing bands or antenna heights for **other** stations. The far end uses one default height, which can be changed in the pop-up for that path. That change is not saved.
- Beamwidth. It doesn't affect whether a path is clear, and it already has a home in backlog B1.4.
- Propagation prediction (tropo, rain scatter, aircraft scatter), path loss, link budget, or diffraction loss. The verdict is geometric only.
- Elevation or tilt aiming, and AZ/EL rotators (backlog B4.10).
- Using the web profile sites (W3SZ, ScadaCore, HeyWhatsThat). They were prior art only.

## Anti-goals (a failure even if it works)

- **Any rotator command** sent from a profile, a report, a download, or a band switch (invariant 1).
- **Network use without a press.** Opening the report or a profile never downloads anything. Tiles are fetched only on a **Download terrain** press, after the size is shown. With downloads off in Settings, nothing is ever fetched.
- **A confident verdict built on a guess.** A missing location, a 4-character grid, a void in the elevation data, or a missing tile gives **?** with the reason, never ✓ or ✗ (invariant 4). A far end placed at a 6-character grid centre is labelled as such.
- A new runtime dependency. Tiles are read with `gzip`, `struct` and `pathlib`; the chart is NiceGUI's built-in ECharts (`ui.echart`); downloads use `urllib`, as QRZ does.

## Constraints

- `core/` stays pure. Elevation sampling along the path, earth curvature, the Fresnel radius and the verdict live in `core/` and take the elevation lookup as a parameter, so they can be tested with a synthetic terrain function. A synthetic function written for a test is not a fixture file, so invariant 4 doesn't apply to it.
- The tile reader and downloader live outside `core/`, next to `qrz_client.py`. Downloads go through an injectable transport so tests never touch the network.
- Runs on Windows, macOS, Linux and Raspberry Pi. `pathlib` only. Memory use on a Pi matters: tiles are read by seeking into the file, never loaded whole.
- Migrations are numbered `.sql` files (next: `0010`).

## Approaches considered

- **A. Download elevation tiles and keep them (chosen by the owner).** SRTM `.hgt` tiles, 1°×1°, from the AWS Terrain Tiles open dataset (`https://s3.amazonaws.com/elevation-tiles-prod/skadi/{N|S}yy/{N|S}yy{E|W}xxx.hgt.gz`, lower-left corner naming; big-endian signed 16-bit metres; −32768 = void). Fetched once, kept on disk, profiles computed locally. Pros: works offline after the first download; the all-stations report is fast; about 30 m detail. Cons: more code; disk space.
- **B. An elevation web service per path** (for example Open-Meteo, ~90 m). Least code, but it needs the network for every new path, its free tier is non-commercial only, and a report over many stations is many calls. Rejected.
- Hobby APIs capped at about 1,000 calls a day (OpenTopoData public): rejected for the report.

## Decided by the owner

- Approach A: in-app elevation data and an in-app chart, online like QRZ.
- Antenna data is for the **operator's own station only**, stored **per band per operator profile** (home, portable and rover profiles each keep their own heights; a new profile starts with none).
- Each band gets an **antenna height** and a free-text **note**. **No beamwidth.**
- A **Profile range** setting, default **300 mi** (about 480 km). Stations beyond it show "beyond profile range", and their tiles are never offered for download.
- Report: one row per station; a column per band the operator has; ✓ / ◐ / ✗ / ? marks; **every column sortable**; a click on a mark shows that path's profile.
- The owner accepted all of these proposals: ◐ marginal; a band column only for bands with a height; a pop-up on click rather than on mouseover; the report computed from tiles already on disk with an explicit **Download terrain** button; a filter "only clear on <band>".
- Chart style: **straight baseline** (earth bulge folded into the terrain, as HeyWhatsThat and ScadaCore draw it), with **each end clearly labelled**: "N2LQH (you) · 40 ft" over the left mast, "W3XYZ · 30 ft" over the right, and the title arrow in the same order.

## The design

### Settings

- **Settings → Bands:** for the **active operator profile**, each band gets **Antenna height** (blank = this band has no profile) and **Note**. They are stored in a new table keyed by (operator profile, band), not on the shared `band` table, because each profile has its own heights. Heights are shown and entered in feet when the profile's units are miles and in metres when they are km. They are stored in metres. Deleting a profile or a band deletes its rows.
- **Settings → Station:** each operator profile gets **Far-end antenna height** (default 30 ft / 10 m; owner, 2026-12-17: "default far end height should be a setting in the per station profile"). The pop-up's far-end box starts from it.
- **Settings → Terrain** (new, next to QRZ): **Allow terrain downloads** (off by default), **Profile range** (default 300 mi / 480 km), the folder in use, the tiles on disk with their total size, and **Delete downloaded terrain**, which asks first. Attribution text is shown here and in About.
- The default band list stops at 23 cm. Microwave bands (for example 3 cm, 10368 MHz) are added by the operator in Settings → Bands as today. Band frequency drives the Fresnel zone.

### Profile calculation (`core/`)

- Endpoints: the active operator profile's lat/lon (or its grid centre), and for the far end, in order: the station record's lat/lon; the station record's grid centre; an exact QRZ position (station- or address-entered, as the dashboard uses under 4.9), labelled "far end: QRZ address". The dashboard and the report use the same rule, so they always agree. A dashboard lookup of a bare grid or coordinates also gets a profile; its far end is labelled with the text typed ("FN20ab · 30 ft").
- A far end beyond **Profile range** gives "?" with "beyond profile range" and adds no tiles to a download. A grid shorter than 6 characters is too coarse: the result is "?" with the reason "grid too coarse". A 6-character grid centre is used and labelled "far end: grid centre, ±1.5 mi" (or the km equivalent).
- Path: the great circle between the ends, sampled at about the tile spacing (about 30 m). Antenna heights are added to ground height at each end.
- Earth curvature with an effective radius factor **k = 4/3**, folded into the terrain heights (straight baseline).
- First Fresnel zone radius at each sample, from the band's frequency.
- Verdict per band:
  - **✓ Clear:** the terrain stays below the line of sight by at least 0.6 × the first Fresnel radius along the whole path.
  - **◐ Marginal:** the line of sight clears, but terrain enters that 0.6 F1 clearance.
  - **✗ Blocked:** the terrain rises above the line of sight. The worst point is reported (distance along the path, and height above the line).
  - **?** with a reason: no location, grid too coarse, terrain not downloaded, void in the data, outside SRTM coverage (beyond about 60° N / 56° S), or the station is at home.
- Terrain along a path is sampled once; only the Fresnel check changes per band.

### Terrain tiles (outside `core/`)

- Kept in a `terrain/` folder inside the data folder, so PCs that share the data folder share the tiles. Backups contain the database only, so tiles are never backed up.
- Stored decompressed (`.hgt`) so a height can be read by seeking. The tile size (3601 or 1201 samples per side) is detected from the file length.
- **Download terrain** lists the tiles needed, with their count and an estimated size, before anything is fetched. Tiles download one at a time. A failure (offline, 404, timeout) is reported plainly and never retried in a loop. A 404 for an ocean-only square is recorded as "no land tile", not as an error. Samples in such a square count as sea level (0 m), and the profile says "open water assumed". The builder must first confirm from the dataset's documentation that a missing Skadi tile means no land. If that can't be confirmed, those samples give "?" instead (invariant 4).
- The request reveals only which 1° squares are wanted (no callsign, no login). AWS is the only host contacted.

### Dashboard (one station)

- After a lookup with a location, a **Path profile** button appears beside the bearing, for the band selected on the dashboard. If the tiles are missing it reads **Download terrain (n tiles, about X MB)**. With downloads off it says where to turn them on.
- It opens the same profile pop-up as the report.

### Profile pop-up

- Title: "N2LQH FM29pt → W3XYZ FN20ab · 112.4 mi · 294.6°". Band buttons for each band with a height; the clicked band is selected.
- A straight-baseline chart: terrain filled, the line of sight between the two mast tops, the shaded first Fresnel zone, and a red ring on the worst point. Each end is labelled with its call and antenna height ("(you)" on the operator's end). Hovering shows distance, ground height and clearance at that point.
- Below the chart: the verdict in words ("✗ Blocked at 31 mi: ridge 60 ft above the line of sight"), "Your antenna 40 ft (4 ft dish)", a far-end height box (changes the verdict live; not saved), the far-end location note, and the attribution line "Terrain: SRTM via AWS Terrain Tiles · k = 4/3".
- Mockup: `.superpowers/brainstorm/602-1797540956/content/profile-style.html`, option A (not committed).

### Stations report

- A new page, `/stations`, in the main navigation.
- Columns: Call, Name, Grid, Distance, Bearing, then one column per band with an antenna height. Every column sorts, ascending and descending. Band columns sort ✓, ◐, ✗, ?. Default: distance ascending.
- Filter: **Only clear on <band>**, which shows ✓ (and optionally ◐) rows for that band.
- Rows come from the `station` table. Stations with no location show "—" in every computed column.
- A **Download terrain for n stations · m tiles · about X MB** button appears when tiles are missing and downloads are allowed.
- Clicking a mark opens the profile pop-up on that band.

## Left to the builder

- Exact sample spacing, and how to interpolate between grid points (nearest or bilinear).
- Confirming the Skadi tile resolution and the exact attribution wording against `registry.opendata.aws/terrain-tiles` and the Tilezen docs, and recording both in `docs/decisions.md`.
- The chart's ECharts options and colours (follow the existing UI).
- Whether the report computes its rows on page load or in a background task, as long as the page doesn't freeze on a Pi.
- The names of the new modules, repository methods and migration.
- Adding `.superpowers/` to `.gitignore`.
- Tests: core verdicts against synthetic terrain (flat, a single ridge, a ridge inside only the Fresnel zone, curvature over a long flat path), a tile reader test against a small synthetic `.hgt` written by the test, a downloader test with a fake transport, and a store test for the new band columns.

## Requirements and docs to update

- `docs/requirements.md`: a new 4.10 (path profiles and the Stations report), plus acceptance tests in section 7.
- `docs/decisions.md`: a new numbered entry for this feature.
- `docs/user-guide.md`: Settings → Bands, Settings → Terrain, the Path profile button, and the Stations page.
