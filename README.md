# Speed Bay small bay prospecting map (Denver metro)

> Concept prototype by Drew Drury. Not affiliated with or endorsed by Speed Bay Warehouse Solutions.
> Public information only, illustrative, not investment advice.

Finds industrial, warehouse and flex buildings of 20,000 SF or more (no maximum) in Denver, Jefferson,
Arapahoe, Adams, Douglas, Broomfield and Boulder counties. It names the recorded owner and mailing
address, estimates how long they have held the property and whether it is multi-tenant, and ranks owners
with a Fit Score for outreach.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run.py                 # all steps
.venv/bin/python run.py --from 03       # resume from a step
RUN_DATE=2026-12-08 .venv/bin/python run.py --from 03   # rerun on an earlier raw pull
```

Every threshold, type list and weight is in `config.yaml`. Each run appends to `logs/run_<date>.jsonl`
(counts per county at every stage). `data/` and `outputs/` are gitignored.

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

## Hub pages

`site/build_site.py outputs/<date> <out dir>` builds the overview, map, methodology and DST and contribution pages from one run, so every number ties to the outputs.
