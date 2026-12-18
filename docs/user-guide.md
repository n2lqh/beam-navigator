# Beam Navigator User Guide

To see every screen with pictures, read the [screen-by-screen walkthrough](https://n2lqh.com/beam-navigator-screen-by-screen/). For the story of how it came to be, read [North From Where? Building Beam Navigator](https://n2lqh.com/projects/beam-navigator/).

## Why I wrote Beam Navigator

As a new weak-signal operator, I struggle to follow the nets. Many times the net controller knows the "regulars" and might be a little lax in telling others where they are pointing the beam. In addition, we need to know our bearing from the net controller.

After the nets, the controllers publish the roll call, and that is helpful for the next time.

Beam Navigator should help attendees and net controllers have a better, more productive net.

— Terry, N2LQH

## Features and benefits

### For attendees

| Feature | What it does for you |
|---|---|
| Bearing and distance from your own station to a callsign with a known location, or any grid, state or heading | You know where to point without working it out. |
| Live net screen: the **Net control** line with your bearing to them, and the compass that works out where net control must point to hear you, calculated directly rather than by adding 180° | You know whether a call is for you, even when the controller doesn't say. |
| Announced sector keys and the **YOUR SECTOR IS UP** banner | You can tell when a call is for your direction, even if you aren't one of the regulars. |
| One **Target** and **Rotate to net control** | You always see what Rotate will turn to; one press turns the beam back to net control. |
| **I hear** and **Regulars not heard yet** on the live net screen | Follow a net with no roster: point at anyone you hear, and they are remembered for next time. |
| **Close my session** with notes | Your notes come back at the next session of the same net. |
| **Use for tonight** / **Save for this net** for net control | Bearings stay right when someone else runs the net, and a net with no net control can be fixed for good. |
| Importing the roll call the controller publishes after a net | The stations and grids are saved, so the next net starts with them known. |
| Nets, past sessions and participants | You see who usually checks in, and from where. |
| Optional QRZ lookups | Names and grids for calls you don't know yet. |

### For net controllers

| Feature | What it does for you |
|---|---|
| A keyboard-first entry line, like a contest logger, that fills in from history and QRZ | Logging is faster. |
| Partial-call matching ranked by attendance, and the duplicate check | Regulars come up after two or three characters, and nobody is logged twice. |
| Info panel with bearing and distance from net control, attendance and notes | You know where to point for each station. |
| Roll-call export (text, CSV, JSON) with bearings labelled "from net control" | A ready-to-publish list that helps everyone next time. |
| Example nets and `*.beamnet.json` sharing | Net details are easy to pass around. |

### For everyone

| Feature | What it does for you |
|---|---|
| The rotator moves only when you press Rotate, Rotate to net control or Stop (or their keys); new rotators start in simulation | No surprises at the tower. |
| Works with no internet connection | Nothing stops when the network does. |
| Backup and restore to one file | Your stations, nets and history are safe and can move to a new computer. |
| Path profiles and the Stations page | See the terrain between you and a station and how workable it is on each band you have: Easy, Good, Workable, Tough or Unlikely. |

## What it does and doesn't do

Beam Navigator tells you **which way to point** a directional antenna, and turns the rotator when you ask. Type a callsign, grid square or shortcode, or paste a net roster, and you get true bearings and distances **from your own station**. Net controllers use the same app to log check-ins quickly.

It is for beams on 10 m and up: 10 m, 6 m, 2 m, 222, 432, 902, 1296 MHz and microwave. Weak-signal VHF/UHF nets are the main use. Without a rotator you get everything except the Rotate button.

It does **not** control your radio (no CAT), track satellites or the Moon, control elevation, sync to the cloud, show maps, or move anything by itself. Bearings printed in a roster by a net controller are shown as "Published" for reference; your own heading is always worked out from your station.

## Installing

### Windows

Download `BeamNavigatorSetup.exe` from the release page and run it. No Python is needed, and no administrator password: it installs for your Windows user only.

1. Because the installer is not signed, Windows may say **Windows protected your PC**. Choose **More info**, then **Run anyway**.
2. Accept the licence, choose whether you want a desktop icon, and press **Install**. Leave **Launch Beam Navigator** ticked to start it straight away.
3. From then on, start it from the **Start menu** (type "Beam Navigator") or the desktop icon. The first start takes a few seconds while the program unpacks; wait for the browser rather than starting it again.

Beam Navigator runs quietly in the background and shows itself in your browser; there is no other window. **To stop it, press Quit** at the top right of any page. Closing the browser tab does not stop it. If you start it again while it is already running, your browser simply opens the running copy.

To update, run the new `BeamNavigatorSetup.exe`; it replaces the program (it asks to close a running copy first). To remove it, use **Settings → Apps → Installed apps → Beam Navigator → Uninstall**. Updating and uninstalling never touch your stations, nets and history, which live in your data folder (below).

The release also has the plain program, `BeamNavigator.exe`, for running without installing: put it anywhere and double-click it. It has no Start menu entry.

To give the program options such as `--port` (below), open a Command Prompt in the folder where `BeamNavigator.exe` is (the installer puts it in `%LOCALAPPDATA%\Programs\Beam Navigator`) and type, for example, `BeamNavigator.exe --port 8090`. What the server would have printed goes to `beamnav.log` in this PC's own data folder (below).

To build the program and installer yourself from the project folder (with the app stopped, and Inno Setup 6 installed once with `winget install --id JRSoftware.InnoSetup --exact --scope user`): `uv run python packaging/build_windows.py`. The files appear in `dist`.

### macOS, Linux and Raspberry Pi

1. Install uv from https://docs.astral.sh/uv/.
2. Install Beam Navigator from a copy of the project folder: `uv tool install <path to the beam_navigator folder>`.
3. Run `beamnav-ui`. Your browser opens Beam Navigator. Press Ctrl+C in the terminal to stop it. If the command isn't found, run `uv tool update-shell` and open a new terminal.

### Options

- `--port 8090` runs on another port, for example to run a second copy.
- `--data-dir <folder>` uses another data folder for this run, for example a test copy. It wins over the folder chosen in Settings → Data.
- `--no-browser` starts without opening a browser tab.

### Where your data lives

Everything is in one database file, `beamnav.db`, in your user data folder:

- Windows: `%LOCALAPPDATA%\beam-navigator`
- macOS: `~/Library/Application Support/beam-navigator`
- Linux and Raspberry Pi: `~/.local/share/beam-navigator`

The Windows program and `beamnav-ui` use the same folder, so they see the same data. Your QRZ login is not in this folder (see QRZ lookups). To keep the data in a folder shared with your other PCs, see **Sharing your data between PCs**.

## First run: the Welcome wizard

Until a station is active, opening Beam Navigator shows **Welcome to Beam Navigator**, in three steps.

1. **Your station.** Enter your callsign (optional), home grid, units (km or mi) and time zone (for net times). **Time zone** is a list: type a few letters, such as `New_York` or `Chicago`, to find yours; it starts on this computer's zone. Press **Next**. If you already have saved stations, they are listed under **Use a saved station**; press **Use** on one instead. If the form was filled from a saved station it says **Editing** and the station's name, with **New station instead** to enter a different one. Moving to a new computer? Use **Restore a backup instead** (see Backup and restore).
2. **Example nets.** Beam Navigator offers example nets from a published Pack Rats schedule. They are marked **Example — unverified** until you check them. Choose **Add examples** or **No thanks**. They include past rosters, so their stations are known from the start.
3. **Next steps.** Links to set up a rotator, add your QRZ login and change keyboard shortcuts. Press **Finish**.

**Skip for now** opens the dashboard for this visit only; the wizard comes back next time until a station is active. What you typed is remembered, even if it was refused (for example a grid that isn't valid).

## The dashboard

Type a target in the big **Target** box and press Enter. You see what it resolved to and where that came from, its **grid** when it has one, the **true bearing** (one decimal place), the 16-point compass name, and the **distance** in your units. On bands set to long path (10 m and 6 m by default; Settings → Bands), the long-path bearing and distance are shown too.

### What you can type

Input is not case-sensitive.

| Type | Example | Gives |
|---|---|---|
| Heading | `247`, `247°` | That bearing, no distance. `360` becomes 0. |
| Compass point | `N`, `NE`, `NNW` | The 16-point bearing (N 0, NNE 22.5 … NNW 337.5), no distance. |
| Grid | `FN20`, `FN20ok`, `FM29pt42` | The centre of that grid square. |
| US state, DC or Canadian province | `NJ`, `PA`, `ON` | The centre of the state or province, labelled "centroid". If you set your home state or province in Settings → Station, typing it says you are in it, with nothing to turn to. |
| Alias | `CLUB` | Whatever you set the alias to (Settings → Aliases). |
| Callsign | `W2KV`, `K1ABC/P` | The station's saved location. |

`NE` means Northeast; Nebraska is offered as a one-click alternative. To force a type, start with `st:`, `dir:`, `grid:` or `call:` (for example `st:NE`, `call:W2KV`).

### When a grid isn't known

Beam Navigator never guesses a location. For a callsign with no known grid it shows **Grid needed** with a **Grid** box: type the grid and press **Use grid** to see the bearing. Saving that grid to the station is your choice (**Save grid to …**).

If you have a QRZ login (see QRZ lookups), the call is looked up automatically ("Looking up … on QRZ…"). An exact QRZ location gives the bearing, labelled QRZ; **Save this station** keeps it. If QRZ only knows roughly where the station is (a ZIP code or state), you get **Show approximate bearing** instead. **Look up on QRZ** opens the station's page on QRZ.com in your browser.

### Rotate

With a rotator set up for the selected band (Settings → Rotators), the button shows exactly what will happen, for example "Rotate VHF to 294.6°", with the planned move above it. While the rotator is in simulation the button ends with "(simulated)". Nothing turns until you press it, or press Ctrl+Enter after clicking outside the Target box (keys do nothing while you are typing in a box). **Read position** asks the rotator where it is. **Stop** appears when the rotator supports it; it does not replace the stop on your rotator controller.

## Importing a roster

After a net, the controller usually publishes the roll call. Choose **Import**, paste the list (or **Paste from clipboard**), choose the net and date, and press **Parse**. No net yet? **New net** on the same page creates one.

The review table shows each station with its bearing and distance **from you**. A bearing printed in the roster is shown as **Published** for reference only. A station the roster gives no grid for is filled in from your saved records, then from QRZ (when automatic QRZ lookup is on, one call at a time), and the row says **from saved record** or **from QRZ**; such a grid goes with this session but is never saved as if the roster had said it. You can fix names and grids, leave rows out and pick the net controller. Anything Beam Navigator can't read is kept as an "Unparsed text" row, never thrown away. Press **Save**.

The stations and grids are saved for next time (a roster never overwrites a station you saved yourself), and the original text is kept with the session. If a station's grid came from an earlier roster and this roster gives a different one, the row shows **Replace earlier roster grid …**: tick it to use the new grid, or leave it to keep the old one. Importing again for a net and date that already has an imported list asks whether to **Replace** it or **Cancel**: a net has one session per night.

## Comparing with net control's list

A net has one session per night. If you followed the net yourself and net control later publishes the official list, paste it on **Import** as usual, pick the net and date, and press **Parse**. Because you already have a session for that night, **Save** is replaced by **Compare with my session**. Press it to see three groups:

- **Net control had, you didn't**: each station is ticked. Untick any you don't want, then press **Add ticked stations**. The groups then close, leaving "Added N stations" and **Open live net**; press **Compare with my session** again to see what's left.
- **You had, net control didn't**: shown only. Nothing is removed.
- **On both lists**: shown only. A name or grid that differs is highlighted, and your log isn't changed.

The added stations go into your session for that night, marked **Not heard** with the note "From net control's list", so your own log stays truthful and they count as regulars next time. With a QRZ login, QRZ fills in any missing name, grid or QTH and replaces a rough 4-character grid with its exact 6-character one (only when QRZ's position came from the station or its address). This works even after you've closed the session, which stays closed. The pasted list is kept with your session. Your own callsign is left out of the comparison.

## Nets and history

**Nets** lists your nets in week order from today: today's nets first (favourites, then by start time), then the rest of the week, then nets with no schedule. Use **Search nets** (name, frequency, band or controller), the star to mark favourites, and **Favourites only** to show just those. Each net has **Edit**, **Duplicate** and **Export**; **New net** adds one, and **Import nets (\*.beamnet.json)** adds nets from a file someone shared. Importing never overwrites a net with the same name. In the net form, **Time zone** is a list you can type into to search; a new net starts on your station's time zone, and **Same as my station** keeps a net on whatever your station uses.

Open a net to see its next occurrence, default controller, past **Sessions** and **Participants** (callsign, last grid, sessions attended, last seen). **Start session** begins tonight's session; each session has **Open** (the live net screen) and **Net control**.

Example nets are labelled **Example — unverified**. When you have checked one, open **Edit**, tick **I've checked these details** and press **Save**.

## Following a net (live net screen)

Open a session to follow the net. The **Beam** panel is on the left (at the top on a narrow window); everything you pick from is on the right: the **I hear** box at the top, then the Tonight and Regulars lists, so the box stays in view however long the list gets. On a narrower window the right side wraps or scrolls on its own; the Beam panel never slides out of view.

**One idea: there is one Target.** Whatever you picked last is the Target, and **Rotate** turns the antenna to it. The Target card always says who it is, which way, and where it came from (Net control, Tonight list, Regulars, Typed or I hear). Clicking, typing and pressing Enter never move the antenna; only **Rotate** (Ctrl+Enter) and **Rotate to net control** (Home) do. If Rotate is greyed out, the sentence under it says why.

- **Net control** at the top shows who is running the net and your bearing and distance to them, with a button to fix it:
  - **Change…** when it is known;
  - **Add grid…** when only the callsign is known ("location unknown");
  - **Set net control…** when the net has none ("not set").

  The dialog takes a callsign, grid, or a bearing you measured, and (with a QRZ login) **Get grid from QRZ**. **Use for tonight** changes this session only, for when someone else is running the net. **Save for this net** also makes it the net's net control, so every future session starts with it.
- **Rotate to net control** (or Home) makes net control the Target and turns the beam in one press.
- **Net control is pointing**: when the controller announces a direction ("anyone to the northeast?"), press its number-pad key (8 N, 9 NE, 6 E, 3 SE, 2 S, 1 SW, 4 W, 7 NW) or click it. Clicking also makes that direction the Target (S is 180°), so **Rotate** turns your antenna there; the click itself never moves anything. When the controller just calls a station, type the call in **I hear** (or click the station in a list): the compass lights the way net control points to reach them and reads, say, **Net control is probably pointing SW**: "probably" because it is worked out from the station's location, not heard. It also gives net control's exact heading, and the line under it gives both headings: for example "To follow net control, point to 348°. To hear WA3EBS, point to 286° WNW." The two differ most for nearby stations. **Use 348°** makes net control's heading the Target, so **Rotate** turns your antenna the same way as his; the button itself never moves anything. When you press or click a direction yourself it reads **Net control is pointing NE**. If it is your sector, a large **YOUR SECTOR IS UP** banner appears. It is worked out from net control's location directly, not by adding 180°, and it never claims the controller can hear you. If it is not your sector it says which direction to wait for, for example "Not your sector — wait for NE. You are NE of net control." If net control's location is unknown, it says "Controller location unknown — can't tell if this call is for you."
- **Stop** (under Rotate to net control) sends the rotator's stop command, as on the Dashboard. It does not replace the rotator controller's own stop.
- **I hear**: one box for everything. The same boxes as the net control entry line (Call → Name → Grid → QTH → Report → Notes). Type the callsign of a station you hear: its details fill in from what Beam Navigator knows (then QRZ, when the saved record has no name or only a 4-character grid), with no need to step through the boxes, and one **Enter** fills them and logs the station. As soon as the call is whole it becomes the Target, so **Ctrl+Enter** turns the antenna to it straight from the box; Enter logs it. Type a grid, alias or direction (`FN20`, `270`, `W`) instead and Enter points at it ("Typed") without logging anything. Typing never hides anyone in the lists below. A new callsign clears the line, so the last station's grid or report never sticks to the next one; **Clear** empties it. The station is remembered for the next net. It is not marked Heard, since the call usually comes from net control's announcement: set that yourself. **Direction** shows which way they are as soon as there is a grid; **Aim to <call>** makes them the Target (nothing turns until you press Rotate or Ctrl+Enter).
- Mark each station **Heard**, **Weak**, **Not heard** or **Via relay**. These are private to you. New check-ins start at **—** until you choose. **Remove from tonight** takes a mistaken check-in off tonight's list after asking. **Delete callsign (typo)…** is for a callsign that was never real: after asking, it removes every check-in of that call from every session of every net, closed ones too, and its saved station, so it stops showing up as a regular. A closed session can't be changed until you press **Reopen**.
- **Tonight** lists the stations in this session; sort it by **Check-in order**, **Callsign**, **Direction** or **Distance**.
- **Regulars not heard yet** lists everyone who has checked in to this net before, with bearing, distance, attendance and last check-in. Sort by **Last check-in**, **Callsign**, **Grid** or **Direction**. Click a regular to make them the Target; press **Add** to put them in tonight's list (their heard state starts at **—**). **Delete (typo)** on a regular's row deletes that callsign everywhere, as above, after asking.
- **Close my session…** when the net ends. Add **Notes for next time** ("K3WGR weak from 40°, try 30°") and they appear as **Last time** at the top of the next session of this net, on both screens. A closed session is read-only, but you can still type a call or grid in the first box to aim, and rotate; pressing Enter on a call there says to press **Reopen**, which makes the session editable again. Closing notes are private: they are never exported.

## Running a net (net control)

Open **Net control** for a session. Type in the entry line, left to right: **Callsign → Name → Grid → QTH → Report → Notes**.

- In Callsign, the first **Enter** fills in Name, Grid and QTH from history (or from QRZ, marked "Filled from QRZ.") and moves to Name; the next **Enter** logs the check-in. In other fields, Enter logs.
- **Tab** and **Shift+Tab** move between fields. **Space** moves on from Callsign and Grid (a space can't be typed there); in the other fields it types a space. **Escape** clears the line.
- While you type a callsign, matching stations are listed, the most regular first; the arrow keys choose one.
- A new station shows "New station — name and grid needed". Logging with blanks is allowed.
- If the name or grid differs from what's saved, choose **This session only** or **Update station record**.
- A callsign already logged offers **Update existing** instead of logging it twice.
- The info panel shows the station's details, bearing and distance from net control, attendance and notes. **Station note** (or Alt+N) adds a note that stays with the station.

**Export** the roll call as **Text**, **CSV** or **JSON**. Bearings are labelled "from net control"; if net control's location isn't known, they are from your own station and say so. Distances use your units. Names and QTHs are tidied into proper case. **Include report** and **Include notes** are on unless you untick them. Your private heard marks are never exported.

## Rotators

Set rotators up in Settings → Rotators. **A new rotator always starts in simulation**: Rotate moves a pretend rotor so you can try everything safely.

- **Adapter:** `simulation` (no hardware), `pstrotator` (PstRotator or PstRotatorAz on Windows, over UDP, usually port 12000; replies come back on the next port up), or `hamlib` (Hamlib's rotctld, over TCP, usually port 4533).
- **Host:** the computer running PstRotator or rotctld; `127.0.0.1` means this computer.
- **Travel preset, Travel start and Travel end:** the rotor's mechanical range. A north-stop rotor turns 0–360°, a south-stop rotor 180–540°, a Yaesu 450° rotor 0–450°. Headings outside the range are refused, never wrapped. With a 450° rotor, Beam Navigator shows which way it plans to go; PstRotatorAz chooses its own path.
- **Offset:** rotor heading = true bearing + offset. If the beam points at true north when the rotor reads 5°, enter 5.
- **Speed** (optional) gives a time estimate. **Bands it serves** makes it the default rotator for those bands. On the live net screen, a net's **Preferred rotator** (set in the net's Edit dialog) is used instead.

Changing a rotator's adapter, host or port puts it back in simulation until it passes again. To go live, press **Test connection**. Only after it passes can you turn on the **Simulation** switch; it then reads **Live: Rotate turns the real antenna**. **Test move in simulation** always uses a pretend rotor.

If the rotator reports no position, Beam Navigator says **"Command sent — position unverified"** rather than claiming the beam got there. Errors and timeouts are reported and never retried by themselves.

On Windows, the first time Beam Navigator listens for PstRotator's replies, Windows Firewall may ask whether to allow it. Allow it. Windows often marks a new home network as **Public**: if Test connection still fails, set your home network to **Private** (Windows Settings → Network & internet → your connection → Network profile type), or allow Beam Navigator on Public networks too. If you pressed Cancel at the prompt, allow it later in Windows Security → Firewall & network protection → Allow an app through firewall.

## QRZ lookups

QRZ lookups are optional; everything else works without them. They need a QRZ.com login with an **XML Data subscription**. Enter your username and password in Settings → QRZ and press **Save**. Your login is kept in your computer's credential store (Windows Credential Manager, macOS Keychain or the Linux keyring), never in Beam Navigator's files or backups. **Test login** checks it; **Clear** removes it.

With **Look up calls automatically when nothing is saved for them** on, a callsign with no saved grid is looked up when you enter it. QRZ only fills blanks: it never overwrites a grid from a roster or one you typed. On screen, QRZ details are marked as from QRZ; once you save the station or log the check-in, they are kept like your other station details. One exception: a 4-character grid such as `FM29` covers a square about 100 miles wide, so when QRZ has an exact grid inside that same square, QRZ's grid replaces it.

**Time zone from QRZ** (Settings → Station) fills in the time zone QRZ gives your callsign; press **Save station** to keep it. A new station profile does this by itself when you enter the callsign, unless you have already picked a zone. QRZ only names time zones for US calls; elsewhere, pick yours from the list.

**Get exact grids from QRZ** (Settings → QRZ) does the same for every saved station that has only a 4-character grid or none. The button shows how many there are. It uses QRZ answers already saved and asks QRZ only for the rest, one call at a time, and only when you press it. A grid changes only when QRZ's grid lies inside the saved square; stations QRZ puts in a different square are listed for you to check, and nothing about them changes.

## Path profiles and the Stations page

A path profile shows the ground between your station and another one, with the earth's curve built in, the straight line of sight between the two antennas, and the first Fresnel zone for the band (dashed).

Each band gets a **contact rating** for the mode you pick (**SSB**, **CW** or **FT8**; SSB to start): **Easy** (20 dB or more to spare), **Good** (10 to 20 dB), **Workable** (0 to 10 dB), **Tough** (up to 10 dB short: worth a try, a better far end or a little enhancement may get through) or **Unlikely**. It comes from your power, antenna gain and feed-line loss on that band, the far end's station, the distance, and the extra loss of bending over the horizon and hills of the actual terrain (ITU-R P.526 diffraction, or ITU-R P.452 troposcatter on longer paths, whichever is easier), plus water vapour and oxygen from 10 GHz up. Both directions are worked out and the weaker one counts. The red ring on the chart marks where the signal bends: **horizon at …** over smooth ground, **hill at …** where terrain adds to it. The rating is for normal conditions: tropo openings, ducting and rain are not in it, so a real contact can beat it.

**?** means it can't tell, and says why: no power or gain set for the band, no location, a grid too coarse (a 4-character grid is about 100 miles wide), terrain not downloaded, beyond your profile range, or a gap in the elevation data.

**Setting up.**
1. In Settings → Bands, give each band you have an **Antenna height** above ground (feet for a miles profile, metres for km), its **Power (W)**, **Gain (dBi)** and, if you know it, **Feed-line loss (dB)** (blank is 0), and, if you like, a note such as "4 ft dish". A band with no height has no profile; one with no power or gain has a profile but no rating. Heights belong to the active station profile, so a rover profile keeps its own. Microwave bands are not in the starting list: add them there, for example `3 cm` at `10368` MHz.
2. In Settings → Station, **Far-end antenna height** is the height assumed for the other station (blank: 30 ft or 10 m). You can change it for one path in the profile window. **Far-end power (W)** and **Far-end antenna gain (dBi)** describe the other station too; blank means equipped like you on each band. Big contest stations usually beat that guess.
3. In Settings → Terrain, switch on **Allow terrain downloads**. Elevation comes from the SRTM data (about 30 m detail) published as AWS Terrain Tiles. Each 1° square is about 26 MB on disk and is downloaded once, only when you press **Download terrain**; after that, profiles in that area work offline. **Profile range** (300 mi by default) keeps far-away stations from asking for terrain. The tab shows how much terrain is on disk and has **Delete downloaded terrain**. The terrain lives in a `terrain` folder in your data folder; backups don't include it.

**One station.** After a lookup on the dashboard, **Path profile** opens the profile for the band chosen there; band buttons switch bands. Beside it, the rating for that band on SSB, such as "2 m: Good (SSB)". If terrain is missing, the button reads **Download terrain** with the number of tiles and their size; a station past your profile range says so instead. Each end of the chart is labelled with its call and antenna height, yours marked "(you)". Hover anywhere on the chart for distance and heights. Above it, the **SSB / CW / FT8** picker; below it, the rating with the dB to spare and the path loss broken down, then **Link budget**, which opens to show every step from transmit power through each loss and gain to the received signal, the noise, what the mode needs and the dB to spare (for the weaker direction: the end with less power sends), your antenna, the far-end height box and, when the far end is only a grid centre or a QRZ address, how sure that position is.

**Every station.** The **Stations** page lists every saved station (except your own call) with distance, bearing and a rating for each band that has an antenna height. Pick the mode with **SSB / CW / FT8**. Click any column heading to sort (a band sorts by its dB to spare); click again to reverse. Hover a rating for the dB to spare in all three modes and the path loss, or for the reason behind a **?**; click it for the profile. **Only workable on** shows only stations Workable or better on one band (tick **include Tough** to add those). If terrain is missing, **Download terrain** says for how many stations and how much it is.

Nothing on these screens moves the rotator.

## Keyboard shortcuts

### Dashboard and live net

| Action | Default key |
|---|---|
| Rotate to the target | Ctrl+Enter |
| Rotate to net control | Home |
| Announce sector N | Numpad 8 |
| Announce sector NE | Numpad 9 |
| Announce sector E | Numpad 6 |
| Announce sector SE | Numpad 3 |
| Announce sector S | Numpad 2 |
| Announce sector SW | Numpad 1 |
| Announce sector W | Numpad 4 |
| Announce sector NW | Numpad 7 |

The sector keys and Rotate to net control work on the live net screen. These keys do nothing while you are typing in a box.

### Net control entry line

| Action | Default key |
|---|---|
| Next field | Tab |
| Previous field | Shift+Tab |
| Log the check-in | Enter |
| Clear the line | Escape |
| Add a station note | Alt+N |
| Next suggestion | ArrowDown |
| Previous suggestion | ArrowUp |

### Changing a key

In Settings → Keys, press **Change** next to an action, then press the new key; Escape cancels. **Reset** puts one back, **Reset all keys** puts them all back. Some keys are refused, with the reason: keys the browser keeps for itself (such as Ctrl+W, Ctrl+N or F5), a key already used in the same group, and keys that would type a character on the entry line. Keys that move the rotator (Rotate and Rotate to net control) need Ctrl or Alt, or a key that never types, such as F9, Home or a number-pad key. Space always moves on from Callsign and Grid. If you change keys while the net control screen is open, reload that page to use them.

## Backup and restore

In Settings → Data:

- **Back up** downloads everything (stations, nets, history, rotators and settings) as one file, named like `beamnav-backup-2026-10-29-1507.db`. Your QRZ login is not in it.
- **Restore from a backup (.db)** checks the file first. If it isn't a Beam Navigator backup, is damaged, or comes from a newer version, it says so and nothing changes. Otherwise it asks you to confirm. Your current data is saved first in the `backups` folder inside your data folder, then the backup replaces it.
- **After a restore, every rotator is in simulation.** Run Test connection and switch Live back on. Reload any other open Beam Navigator pages.

### Sharing your data between PCs

In Settings → Data → **Data folder**, type a folder every PC can reach, for example `\\SHACK\BeamNavigator`, and press **Use this folder**. If the folder is empty your data is copied there; if it already has Beam Navigator data (from your other PC), that data is used as it is and nothing is overwritten. Quit and start Beam Navigator again to switch. Do the same on the other PC. **Use this PC's own folder** goes back to the folder above.

Only one PC can have the data open at a time: two at once could damage it. While one PC has it, the other shows **Beam Navigator's data is in use**, naming that PC and when it opened it. Quit Beam Navigator there first. If it isn't running there (left running, or it crashed), press **Take over**: the first PC stops using the data within ten seconds. Quit gives the data back. If the shared folder can't be reached when Beam Navigator starts, it says so and stops rather than quietly using another folder; delete `data-folder.txt` in this PC's own folder to go back to it.

## About and licence

Settings → About shows the version, the copyright, the licence, and links to the screen-by-screen walkthrough and the story behind Beam Navigator. Beam Navigator is free software under the GNU General Public License, version 3 or later, and comes with no warranty. The source code is at https://github.com/n2lqh/beam-navigator. The libraries it is built on are listed, with their own licences, in `THIRD_PARTY_NOTICES.txt`, published with each release.

## Troubleshooting

- **"Port 8080 is already in use…"** Another program is using port 8080 (a running Beam Navigator would simply open in your browser instead). Start Beam Navigator with `--port` and another number (on Windows, from a Command Prompt: `BeamNavigator.exe --port 8090`).
- **Beam Navigator seems to be running but no window is open.** Start it again: your browser opens the running copy. Press **Quit** there to stop it.
- **"Command sent — position unverified"** The rotator doesn't report its position, so Beam Navigator can't confirm where the beam is. Watch your rotator controller.
- **The rotator doesn't respond (PstRotator).** Check PstRotator is running and its UDP port matches the Port in Settings → Rotators, and that Windows Firewall allows Beam Navigator on your home network (see Rotators).
- **"Set up your station first: Settings → Station."** No station is active. Finish the Welcome wizard, or activate a station in Settings → Station.
- **"This is not a Beam Navigator backup."**, **"This backup is damaged and can't be restored."** or **"This backup is from a newer Beam Navigator…"** Nothing was changed. Check you chose the right file, or update Beam Navigator first.
- **"Cannot listen for the reply on UDP port 12001; another program may be using it"** Another program (HRD Logbook, for example) is using PstRotator's reply port. Close it and try again.
- **QRZ messages:**
  - "QRZ can't be reached. Everything else works offline." No connection; try later.
  - "Set up your QRZ login in Settings → QRZ."
  - "Your QRZ login has no XML Data subscription, so QRZ sends limited data."
  - "QRZ refused service for this login; try again tomorrow."
  - "This computer has no credential store, so QRZ lookup is unavailable." Common on a Raspberry Pi with no desktop keyring. Everything else works.
