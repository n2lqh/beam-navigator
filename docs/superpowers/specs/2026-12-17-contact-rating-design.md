# Contact rating — design

Status: draft for the owner's approval, 2026-12-17. Builds on
`2026-12-17-path-profile-design.md` (branch `path-profile`).

## Why

The path profile shipped with a line-of-sight test: ✓ clear, ◐ marginal, ✗ blocked.
On the owner's first real check it called N2NT (37 mi, flat New Jersey) blocked on every
band, a station he works easily. The maths was right: with 60 ft here and 30 ft there the
radio horizon (4/3 earth) is about 19 mi, so the earth's curve sits about 45 m above the
straight line. The question was wrong. VHF and UHF go well past the horizon by
diffraction and troposcatter; line of sight only decides things on the higher microwave
bands and behind real ridges.

The owner wants a rating that answers "can I work them, and on which band?" in plain
words.

## Goals

- For each band with a height, a word: **Easy / Good / Workable / Tough / Unlikely**,
  from the estimated margin in dB over what the chosen mode needs.
- A **Mode** picker (SSB / CW / FT8), default **SSB**, on the Stations page and in the
  profile dialog. Hover shows the margin for all three modes.
- The rating uses the real terrain profile already downloaded, the owner's power, gain
  and feed-line loss per band, and an assumed far-end station.

## Non-goals

- Tropo openings, ducting, rain fade, aircraft scatter, EME, meteor scatter. The rating
  is for normal conditions; the hover text says so.
- Antenna patterns or pointing error: both antennas are assumed aimed at each other.
- Any change to the rotator, the bearing or the QRZ lookup.

## Anti-goals

- A confident "Unlikely" on a path the owner works routinely. Where the model is
  uncertain it must lean optimistic and say what it assumed.
- Invented station data: a band with no power or gain gets "?" and the reason, never a
  default power.

## Owner's decisions

- Approach: station-aware rating (2026-12-17), over a terrain-only scale or calibration
  from known contacts.
- Mode is a picker, default SSB (2026-12-17).
- The far end, by default, is equipped like the owner on that band (same power, gain,
  feed-line loss) at the station profile's far-end height; overridable in the station
  profile like the far-end height. *(Proposed in conversation; confirm on approval.)*

## What the operator enters

Settings → Bands, each band row, beside height and note:

| Field | Unit | Blank means |
|---|---|---|
| Power | W | band is not rated ("?": set power and gain) |
| Antenna gain | dBi | band is not rated |
| Feed-line loss | dB | 0 |

Settings → Station (per station profile), beside far-end height:

| Field | Blank means |
|---|---|
| Far-end power (W) | same as mine on each band |
| Far-end gain (dBi) | same as mine on each band |

Storage: migration `0011`: `antenna.power_w REAL`, `antenna.gain_dbi REAL`,
`antenna.feedline_db REAL`; `operator_profile.far_end_power_w REAL`,
`operator_profile.far_end_gain_dbi REAL`. All nullable. Bounds: power 0 < P ≤ 1500 W
(US legal limit; the app is used elsewhere, so the bound is a sanity check, not a rule:
*builder's call* whether to allow more), gain −10…60 dBi, feed-line 0…30 dB.

## The calculation (core/, pure)

For one band, one path, one mode:

1. **Path loss** L = free-space loss + over-the-horizon loss + gas absorption.
   - Free space: 32.45 + 20 log f(MHz) + 20 log d(km).
   - Over the horizon: **ITU-R P.526 delta-Bullington** method over the sampled
     profile (heights above sea level + antenna heights, 4/3 earth), which is P.526's
     method for general terrain paths. It gives 0 dB on clear paths, the knife-edge
     J(ν) loss behind a ridge, and the smooth-earth loss on long flat paths.
   - **Troposcatter**: ITU-R P.452 median (p = 50 %) troposcatter loss, using the
     angular distance from the profile's horizon angles. The path loss is the lower of
     (free space + diffraction) and troposcatter. *My call: P.452 blends the two more
     elaborately; taking the lower is the optimistic side of the anti-goal.*
   - Gas absorption: ITU-R P.676 standard-atmosphere specific attenuation for bands
     ≥ 10 GHz, times distance; ignored below.
2. **Received power** Pr = Ptx(dBm) − feed-line loss(tx) + Gtx − L + Grx − feed-line
   loss(rx). The path is reciprocal, so one direction is computed: me → far end with the
   far end's receiver (equipped as above).
3. **Noise** N = −174 dBm/Hz + 10 log B + F, where F combines external noise Fa from
   ITU-R P.372 **rural** man-made noise (Fa = 67.2 − 27.7 log f(MHz), floored at 0 dB)
   with a receiver noise figure of 2 dB: F = 10 log(10^(Fa/10) + 10^(2/10) − 1).
   *My call: rural fits a VHF/UHF station; residential would add about 5 dB on 6 m.
   Builder may expose it later; not now.*
4. **Mode needs** (bandwidth B, required SNR in B):

   | Mode | B | SNR needed |
   |---|---|---|
   | SSB | 2400 Hz | +10 dB (comfortable copy) |
   | CW | 500 Hz | +3 dB |
   | FT8 | 2500 Hz | −20 dB |

   *My call: published figures; FT8's decoder reaches about −24 dB, −20 dB leaves room.*
5. **Margin** M = Pr − N − SNR needed.

| Margin | Word |
|---|---|
| ≥ 20 dB | Easy |
| 10 to < 20 | Good |
| 0 to < 10 | Workable |
| −10 to < 0 | Tough (worth trying; fading or a better far end may get through) |
| < −10 | Unlikely |
| no data | ? with the reason |

Beyond-range and coverage rules are unchanged: past the profile range (300 mi default)
the row shows "?" with "beyond profile range". Missing tiles still show "?" and offer
Download terrain.

## What changes on screen

- **Stations page:** each band column shows the word (with a colour), sortable by the
  margin behind it, clicking opens the profile. Mode picker beside the filter. Filter
  becomes "Only workable on [band]" (Workable or better), with "include Tough".
  Hover: "Good: 14 dB to spare on SSB · CW 21 dB · FT8 44 dB · normal conditions".
- **Profile dialog:** chart unchanged (terrain, line of sight, Fresnel, both ends
  labelled). Mode picker. Per band: "2 m: Good, 14 dB to spare on SSB — path loss
  142 dB: 125 free space, 17 beyond the horizon". The red ring marks the main
  diffraction edge and is labelled "horizon at 19 mi" or "hill at 19 mi", not
  "blocked".
- **Dashboard lookup:** under the bearing, one line for the selected band and SSB:
  "2 m: Good (SSB)", beside the Path profile button. *My call: the per-callsign lookup
  was one of the two features asked for; one line makes it answer the question without
  opening the dialog.*
- The ✓/◐/✗ marks and their legend are removed everywhere.

## Testing

- Core: free-space loss against hand values; delta-Bullington gives 0 on a clear path,
  matches the P.526 knife-edge J(ν) formula for a single sharp ridge, and rises
  smoothly with distance on a flat profile; troposcatter below diffraction on long flat
  paths; margin and word boundaries; noise per band.
- Store: migration 0011, bounds, blanks.
- UI: picker default SSB; changing mode changes words; "?" for a band with no power;
  sort by margin; no rotator call anywhere (existing fake).
- **Acceptance (owner, manual):** N2NT on 6 m and 2 m rates Good or Easy on SSB; a
  station the owner cannot work rates Tough or Unlikely.

## Left to the builder

File layout inside `core/`, the exact delta-Bullington implementation details from
P.526, colours, wording of reasons.
