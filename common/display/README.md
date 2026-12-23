# LEPacy 3D Detector Displays (`common/display/` & `extern/nodehammer`)

Interactive physically-based 3D detector displays for all four LEP experiments (**ALEPH**, **DELPHI**, **L3**, **OPAL**), powered by [`nodehammer`](../../extern/nodehammer/) and driven directly from any canonical LEPacy SQLite database.

## Architecture

- **`extern/nodehammer/`** — Git submodule tracking upstream [`paulgessinger/nodehammer`](https://github.com/paulgessinger/nodehammer) (`main`).
- **`common/python/lepacy_display/`** (`lepacy-display` CLI / `python3 -m lepacy_display`) — Zero-dependency converter translating any LEPacy canonical SQLite geometry (`mm`, row-major rigid transforms with `det(R) = -1` reflection factoring, subsystem/material/sensitivity tags) into Nodehammer semantic scenes (`.nhb.zst`) and self-contained `.nhproj` project archives.
- **`common/display/lepacy_sqlite_to_nhb.py`** — Direct CLI wrapper for SQLite → `.nhb.zst` / `.json` conversion.
- **Per-experiment classic LEP poster styles:**
  - `experiments/aleph/display/aleph.toml` (`$LEPACY_ALEPH_DISPLAY_STYLE`)
  - `experiments/delphi/display/delphi.toml` (`$LEPACY_DELPHI_DISPLAY_STYLE`)
  - `experiments/l3/display/l3.toml` (`$LEPACY_L3_DISPLAY_STYLE`)
  - `experiments/opal/display/opal.toml` (`$LEPACY_OPAL_DISPLAY_STYLE`)

Generated binary artifacts (`.nhb.zst`, `.nhproj`, rendered PNGs) are intentionally kept out of git and produced on demand from any historical LEP1/LEP2 SQLite database.

## 1. Initialize and Build `extern/nodehammer`

Make sure the submodule is initialized (`git clone --recurse-submodules ...` or `git submodule update --init --recursive`):

```bash
cd extern/nodehammer
just deps          # installs Conan deps (viewer=True, RelWithDebInfo, Ninja)
just configure
just build-nodehammer
```

Once built at `extern/nodehammer/build/RelWithDebInfo/nodehammer`, sourcing `build/thislepacy.sh` (or `install/bin/thislepacy.sh`) automatically adds `nodehammer` to `PATH` and exports `NODEHAMMER_BIN`.

## 2. Generate Styled `.nhproj` Archives from Any LEPacy SQLite DB

```bash
source build/thislepacy.sh

# Auto-detects experiment from SQLite epochs table and uses experiments/<exp>/display/<exp>.toml:
python3 -m lepacy_display pack /tmp/aleph_1994.sqlite  -o /tmp/aleph_1994.nhproj
python3 -m lepacy_display pack /tmp/delphi_1994.sqlite -o /tmp/delphi_1994.nhproj
python3 -m lepacy_display pack /tmp/l3_1994.sqlite     -o /tmp/l3_1994.nhproj
python3 -m lepacy_display pack /tmp/opal_1994.sqlite   -o /tmp/opal_1994.nhproj
```

Or run the two stages explicitly:

```bash
python3 -m lepacy_display convert /tmp/delphi_1994.sqlite -o /tmp/delphi_1994.nhb.zst
nodehammer project pack \
  -c "$LEPACY_DELPHI_DISPLAY_STYLE" \
  -i /tmp/delphi_1994.nhb.zst \
  -o /tmp/delphi_1994.nhproj
```

## 3. Open in the Interactive Viewer (Native or Browser)

```bash
# Open with a 90-degree azimuthal cutaway in the native viewer:
nodehammer viewer open /tmp/aleph_1994.nhproj  --angle-cut --cut-start 0 --cut-end 90
nodehammer viewer open /tmp/delphi_1994.nhproj --angle-cut --cut-start 0 --cut-end 90
nodehammer viewer open /tmp/l3_1994.nhproj     --angle-cut --cut-start 0 --cut-end 90
nodehammer viewer open /tmp/opal_1994.nhproj   --angle-cut --cut-start 0 --cut-end 90
```

You can also drag and drop any generated `.nhproj` archive straight onto the hosted Nodehammer web viewer at <https://paulgessinger.github.io/nodehammer/app/>.

## Classic 4-Detector LEP Poster Palettes

- **ALEPH** (`experiments/aleph/display/aleph.toml`): Dusty rose-mauve muon shell (`MU`), vermilion red-orange HCAL yoke (`HC`), medium blue solenoid coil (`CO`), olive-green ECAL (`EC`), salmon-pink TPC (`TP`), warm gold ITC/VDET (`IT`, `VD`), ochre-gold quadrupoles (`QU`), terracotta LCAL/SICAL (`LC`, `SI`).
- **DELPHI** (`experiments/delphi/display/delphi.toml`): Cerulean-blue HCAL yoke (`HAB`, `HAF`), navy muon chambers (`MUB`, `MUF`, `MUS`), light steel-silver coil (`COI`), amber-orange HPC/EMF (`HPC`, `EMF`), sunlit yellow Barrel & Forward RICH (`RIB`, `RIF`), rose-pink TPC (`TPC`), coral-red OD/FCA/FCB.
- **L3** (`experiments/l3/display/l3.toml`): Peach-apricot Barrel Yoke (`MAGN_YOKE`), dusty rose-pink Main Coil (`MAGN_COIL`), emerald-green Magnet Doors (`MAGN_DOOR`), mint-green Muon Detector (`MUB`), silver-grey Support Tube (`STUB`), dusty lavender HCAL (`HCAL`), golden-peach BGO (`BGO`), royal-blue TEC (`TEC`), cyan SMD (`SMD`).
- **OPAL** (`experiments/opal/display/opal.toml`): Seafoam-mint Endcap Muon walls (`ME`), cobalt-blue Barrel Muon chambers (`MB`), canary-yellow HCAL (`HB`, `HE`, `HP`), turquoise-teal ECAL & presamplers (`EB`, `EE`, `TB`, `PB`, `PE`), charcoal coil (`CO`), vivid crimson-red Jet Chamber (`CJ`), violet vertex chambers (`CV`, `CZ`, `SI`).
