"""Copyright and licence notices, shown in Settings → About and stamped on the Windows
build (decision 41). The licence wording is GPLv3's own "How to Apply" notice."""

from beam_navigator import __version__

PRODUCT = "Beam Navigator"
HOLDER = "Terry Rossi, N2LQH"
COPYRIGHT = f"Copyright © 2026 {HOLDER}"
LICENSE_ID = "GPL-3.0-or-later"
SOURCE_URL = "https://github.com/n2lqh/beam-navigator"
CONTACT_EMAIL = "beam-navigator@n2lqh.com"
WALKTHROUGH_URL = "https://n2lqh.com/beam-navigator-screen-by-screen/"
STORY_URL = "https://n2lqh.com/projects/beam-navigator/"
TITLE = f"{PRODUCT} {__version__}"

LICENSE_NOTICE = [
    "This program is free software: you can redistribute it and/or modify it under the "
    "terms of the GNU General Public License as published by the Free Software Foundation, "
    "either version 3 of the License, or (at your option) any later version.",
    "This program is distributed in the hope that it will be useful, but WITHOUT ANY "
    "WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A "
    "PARTICULAR PURPOSE. See the GNU General Public License for more details.",
    "You should have received a copy of the GNU General Public License along with this "
    "program. If not, see https://www.gnu.org/licenses/.",
]

THIRD_PARTY = (
    "Beam Navigator is built on Python and open-source libraries, each under its own "
    "licence. Their notices are in THIRD_PARTY_NOTICES.txt, published with every release."
)

TERRAIN_CREDIT = (
    "Path profiles: SRTM terrain data courtesy of the U.S. Geological Survey, via AWS "
    "Terrain Tiles (registry.opendata.aws/terrain-tiles)."
)
