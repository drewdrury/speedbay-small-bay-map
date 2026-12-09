# Speed Bay small bay prospecting map (Denver metro)

> Concept prototype by Drew Drury. Not affiliated with or endorsed by Speed Bay Warehouse Solutions.
> Public information only, illustrative, not investment advice.

Finds industrial, warehouse and flex buildings of 20,000 SF or more (no maximum) in Denver, Jefferson,
Arapahoe, Adams, Douglas, Broomfield and Boulder counties. It names the recorded owner and mailing
address, estimates how long they have held the property and whether it is multi-tenant, and ranks owners
with a Fit Score for outreach.

## What is in this repo

| Folder | What it holds |
|---|---|
| `steps/`, `lib/`, `run.py`, `config.yaml` | The data pipeline (steps 01 to 08). Every threshold, type list and weight is in `config.yaml`. |
| `inputs/` | Hand-checked lists: corporate users, institutional owners and owner aliases, each line with its evidence. |
| `data/raw/2026-12-08/` | The exact raw pulls behind the published numbers: county assessor files, Overture buildings, places and unit addresses, parcel outlines and sale histories. |
| `data/interim/2026-12-08/` | Intermediate tables from each step (parquet), kept so any step can be rerun on its own. |
| `outputs/2026-12-08/` | Final outputs: `parcels_all.csv`, `owners_ranked.csv`, `top_tier.csv`, `owner_users_excluded.csv`, `institutional_owners.csv`, `hold_unknown_hint.csv`, `map.geojson`, `summary.json`. |
| `logs/` | One JSON line per step and county with the counts at each stage. |
| `site/` | Builders for the hub: `build_site.py` (one-pager, methodology, map data), `build_summary.py` (one-page PDF summary), the map and contribution pages, stylesheet and basemap assets. |
| `hub/` | The built hub from this run: `index.html` (one-pager), `map.html` (filterable map), `contribution.html` (DST and contribution tax path), `methodology.html`. |
| `pdf/` | The one-page summary as a PDF. |

## Recreate it

Python 3.11 or later. Run everything from the repo folder.

**1. Set up**

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

**2. Get the two statewide inputs.** Steps 03 and 06 read two statewide files that are too large for this repo:
the Colorado public parcel layer (owner, mailing address, situs, land use, last sale and centroid for every parcel)
and the Colorado Secretary of State business entities file. Both are pulled by step 01 of the companion repo
[drewdrury/flock-landlord-map](https://github.com/drewdrury/flock-landlord-map) (`python run.py --only 01`), which
writes them to its `data/raw/<date>/parcels/` and `data/raw/<date>/sos_entities.csv.gz`. Point
`composite.extract_dir` and `sos_entities_file` in `config.yaml` at those two paths. The layer itself is
`https://gis.colorado.gov/public/rest/services/Address_and_Parcel/Colorado_Public_Parcels/FeatureServer/0`.

**3a. Rerun on the saved raw data** (reproduces the published numbers):

```bash
RUN_DATE=2026-12-08 .venv/bin/python run.py --from 03
```

**3b. Or pull everything fresh** (county files and Overture change over time, so counts will move a little):

```bash
.venv/bin/python run.py                 # all steps, raw data saved under data/raw/<today>/
.venv/bin/python run.py --from 05       # resume from any step
```

Some county and state servers block cloud and data center addresses, so run the pulls from a home or office
connection.

**4. Rebuild the hub and the PDF summary**

```bash
.venv/bin/python site/build_site.py outputs/2026-12-08 hub
.venv/bin/python site/build_summary.py hub/data.json pdf/summary.html
cd hub && python3 -m http.server 8000   # then open http://localhost:8000
```

The map loads its data with fetch, so open the hub through a local server rather than double-clicking the file.
To make the PDF, open `pdf/summary.html` in a browser and print to PDF (Letter, default margins).

## Steps

| Step | What it does |
|---|---|
| 01_fetch_county | Building data from each county (see SOURCES.md), narrowed to industrial, warehouse and flex types |
| 02_fetch_overture | Overture buildings, addresses with a unit, and places over the 7-county bbox |
| 03_standardize | One row per parcel: building SF (sum of qualifying buildings), count, year built (oldest and SF-weighted), county units; joined to the statewide parcel composite for owner, mailing, situs, land use and centroid; size filter |
| 04_details | Parcel outlines (simplified) and sale histories; hold start = latest sale at or above $10,000 |
| 05_spatial | Unit addresses, building footprints and places inside each parcel; multi-tenant estimate; footprint vs county SF check |
| 06_owners | Name normalization, owner grouping (name plus mailing address, Secretary of State links), owner class, Speed Bay flag, owner-user exclusion |
| 07_score | Fit Score 0 to 100 and tiers |
| 08_export | CSVs, GeoJSON for a single-file Leaflet map, summary.json |

## Rules in plain words

- **Multi-tenant**: "likely" if the county lists 2+ units, Broomfield calls it "Industrial Multi", or 3+
  distinct suite or unit addresses sit inside the parcel. Otherwise "not verified". Nobody is dropped for it.
- **Owner-user**: the owner's mailing street is the property's street, or the owner name shares a rare word
  with a business located on the parcel. These are left out of the targets (no public source shows them
  for sale) and listed separately.
- **Corporate users**: operating companies confirmed at their own property by an Overture place or a web
  source (`inputs/corporate_users.csv`, one evidence line each) are owner-users too, reason "corporate user".
- **Review flag**: names that look like an operating company (INC/CORP/CO with no real estate word, or an
  operating word such as FOODS, MANUFACTURING, STORAGE) are flagged for a manual check. The flag never excludes.
- **Institutions**: `inputs/institutional_owners.csv`, each line with its evidence (press report or the
  Secretary of State principal office). Names with CENTER, SQUARE, PLAZA, PARK, BUILDING, VENTURE, OWNER and
  similar words are entities, never individuals. Institutional owners are not targets: status
  "institutional owner", tier value `institutional`. They stay in `parcels_all.csv`, `map.geojson` and summary.json
  so the map can show them as their own layer, and `institutional_owners.csv` rolls them up by owner group.
- **Self-storage**: not small bay. Owners whose name marks them as self-storage (Extra Space, CubeSmart, SELF STORAGE,
  MINI STORAGE and similar), or whose name has STORAGE with a self-storage business on the parcel, are owner-users
  with reason "self-storage".
- **Excluded owners**: government (including county names such as ARAPAHOE COUNTY), utilities, railroads,
  churches, schools, districts and hospitals.
- **Speed Bay owned**: owner name contains Speed Bay, or the parcel is in the Park Industrial portfolio and
  the latest deed went to a Speed Bay entity.
- **Assessor values**: `actual_value` is the county's own total actual value where its source is newer than the
  statewide composite (Denver, Adams, Douglas, Boulder, tax year 2026), else the composite `apprValTot`
  (Arapahoe, Jefferson, Broomfield). `assessed_value` only where the county publishes it (Denver, Adams, Douglas,
  Boulder); it is never computed. Each has a `_source` column. `owners_ranked.csv` sums them per owner group
  (`owner_actual_value`, `owner_assessed_value`, with `parcels_with_actual_value`). Values are not part of the Fit Score.
- **Fit Score**: years held 30, building SF 20, owner type 20, older building 10, out-of-state owner 10,
  owner with 2+ qualifying buildings 10. Top tier = score 60+ and held 15+ years. Call first = 75+ in the top tier.
- **Hold source**: `hold_source` is deed (deed history), county sales table (a single last-sale field) or
  none. With none the parcel is `hold_unknown`, gets 0 years-held points and cannot be top tier.
  Hold-unknown targets that would be top tier with 15+ years held, in a building at least 15 years old,
  form their own group "Hold unknown, worth a look" (tier value `hold_unknown_watch`). They are not top
  tier or call first but appear in every export, the map and summary.json (counts by county).
  `hold_unknown_hint.csv` adds year built and SOS formation date as rough hints.

## Outputs (`outputs/<run date>/`)

`parcels_all.csv`, `owner_users_excluded.csv`, `owners_ranked.csv`, `top_tier.csv`,
`institutional_owners.csv`, `hold_unknown_hint.csv`, `map.geojson`, `summary.json`. Owner names are not masked.
