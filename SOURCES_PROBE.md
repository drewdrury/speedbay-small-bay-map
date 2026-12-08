# Speed Bay small bay map: source probe (2026-12-08)

Target: industrial / warehouse / flex buildings ≥ 20,000 SF in Denver, Jefferson, Arapahoe, Adams, Douglas, Broomfield and Boulder counties. Per parcel: building SF, year built, owner name and mailing address, last sale date and price, multi-tenant signal.

Everything below was hit live on 2026-12-08. Counts are from live queries. No data was copied from the Flock folder; the downloads used for counting sit in a scratch folder outside this project.

## TL;DR

| Need | Source | Coverage |
|---|---|---|
| Parcel geometry, owner, mailing address, sale date and price | Statewide OIT composite parcel layer (same layer Flock used) | All 7 counties (Boulder `landUseDsc` is null) |
| Building SF and year built | One county source each (table below) | All 7 counties have a free source that works |
| Multi-tenant signal | Overture addresses (CO statewide address points) with `unit`, plus county unit fields where present | 410k unit-bearing addresses in the metro bbox |
| Footprint cross-check | Overture buildings (area, height, class) | 1.395M buildings; 1,280 are ≥ 20k SF footprint with an industrial, warehouse or manufacture class |

Live counts of ≥ 20k SF industrial, warehouse and flex buildings or parcels: Denver 970 parcels · Adams 942 bldgs · Arapahoe 527 parcels · Boulder 410 bldgs (337 accounts) · Jefferson 366 parcels · Douglas 177 bldgs · Broomfield 82 parcels. That is about 3,100 parcels across the metro before de-dup and QA.

## 1. Existing Flock raw data (read-only): `flock-landlord-map/data/raw/2026-12-04/` (361 MB)

- `parcels/<County>.jsonl.gz`: 45 counties. Records come from `https://gis.colorado.gov/public/rest/services/Address_and_Parcel/Colorado_Public_Parcels/FeatureServer/0`. Kept fields are parcel_id, account, owner, owner2, ownerAdd/Cty/Stt/Zip, situsAdd, landUseDsc, saleDate, salePrice, apprValTot, plus `_lat`/`_lon` centroids. Every county includes its commercial and industrial parcels, but there is **no polygon geometry** and **no building SF or year built**. The layer schema has no building fields at all (it has landSqft, landAcres, zoningDesc, Shape).
  - Metro sizes: Adams 11.6 MB, Arapahoe 19.1, Boulder 9.6, Broomfield 1.8, Denver 14.5, Douglas 11.6, Jefferson (also present).
- `parcel_shapes/<County>.jsonl.gz`: 7 metro counties, `[parcel_id, polygon]`, a **Flock residential subset only**. Coverage of matched IND/COMM parcels: Jefferson 431/1,966, Arapahoe 892/4,610, Douglas 49/3,192, Adams 0/7,430. **Industrial geometry has to be re-pulled from the OIT layer or the county layers.**
- `county_fill/`: slim extracts. Adams improvements (parcelnb, proptype), Boulder account→parcel and buildings (class and units only), Douglas location, improvements and sales. None of them has SF or year built.
- Other files: ACS CSVs, rental licenses, `sos_entities.csv.gz` (182 MB, CO SOS business entities, useful later for LLC owner lookups), TIGER roads, probe JSONs.

### landUseDsc values matching IND|WARE|FLEX|MANUF|STORAGE|COMM (composite parcels)

**Denver** (240,257 parcels; 18,104 matched): VACANT LAND /GENERAL COMMON ELEMENTS 5714 · INDUSTRIAL-WAREHOUSE 2324 · COMMERCIAL-CONDOMINIUM 1729 · COMMERCIAL-MISC IMPS 1715 · COMMERCIAL-OFFICE 1660 · COMMERCIAL-RETAIL 1563 · COMMERCIAL-RESTAURANT 791 · INDUSTRIAL-AUTO SERVICE GARAGE 360 · INDUSTRIAL-CHURCH 333 · INDUSTRIAL-SCHOOL 286 · COMMERCIAL-SHOPPING CENTER 203 · COMMERCIAL-MEDICAL OFFICE 176 · COMMERCIAL-HOTEL 117 · INDUSTRIAL-AUTO DEALER 109 · INDUSTRIAL-FACTORY 104 · INDUSTRIAL-CONV STORE W/PUMPS 102 · INDUSTRIAL-MISC RECREATION 92 · COMMERCIAL-FINANCIAL OFFICE 79 · INDUSTRIAL-SERVICE STATION 77 · COMMERCIAL-PARKING GARAGE 65 · INDUSTRIAL-PRESCHOOL 63 · INDUSTRIAL-MEETING HALL 61 · INDUSTRIAL-CAR WASH 46 · WAREHOUSE W/MIXED USE 37 · INDUSTRIAL-VETERINARY 34 · COMMERCIAL 33 · INDUSTRIAL-FOOD PROCESSING 33 · INDUSTRIAL-CONVERTED CHURCH 28 · COMMERCIAL-MOTEL 26 · INDUSTRIAL-CEMETERY BLDG 22 · OTHER COMMERCIAL P.I. 21 · INDUSTRIAL-SHIPPING TERMINAL 18 · COMMERCIAL-THEATER 15 · INDUSTRIAL-MORTUARY 14 · INDUSTRIAL-HEALTH CLUB 12 · INDUSTRIAL-PRINTING PLANT 10 · INDUSTRIAL-MEAT PACKING 9 · INDUSTRIAL-DRY CLEANING 8 · INDUSTRIAL-GREENHOUSE 5 · INDUSTRIAL-GRAIN ELEVATOR 3 · INDUSTRIAL-CITY CLUB 2 · INDUSTRIAL-BOWLING ALLEY 2 · GENERAL COMMON ELEMENTS 2 · INDUSTRIAL-BRICK PLANT 1
*(Denver uses "INDUSTRIAL-" for many non-industrial uses such as churches and schools. Filter on the WAREHOUSE, FACTORY, PROCESSING, TERMINAL, PRINTING and PACKING values.)*

**Jefferson** (258,817; 1,966 matched): Industrial/Condo 884 · R&D/Flex 606 · Office/Warehouse 119 · Storage Warehouse 102 · Warehouse/Condo 82 · Manufacturing Warehouse 77 · Mini-Warehouse 77 · Mega Warehouse 8 · Shopping Center - Community 5 · Multi Use Storage 4 · Cold Storage 1 · Light Commercial Storage 1. (49,995 are null.)

**Arapahoe** (231,438; 4,610 matched): Commercial Condo 1871 · Manufactured Housing 1364 (false positive) · Warehouse/Storage 1296 · Partially Exempt Commercial 61 · Manufacturing/Processing 16 · Multi-Use (Commercial) 2

**Adams** (188,475; 7,430 matched): Commercial 6726 · Industrial 704 (coarse classes only)

**Douglas** (164,818; 3,192 matched): Commercial 2330 · Industrial 862 (coarse)

**Broomfield** (27,476; 1,625 matched): Common Area Residential 995 · Commercial Land 187 · Industrial Flex 110 · Common Area Commercial 61 · Garage Storage 54 · Industrial / Manufacturing 39 · Office / Warehouse 37 · Industrial Land 36 · Industrial Light 27 · Warehouse Distribution 22 · Warehouse Storage 20 · Mini Storage 15 · Mixed Use Commercial 14 · Mixed Use Residential / Commercial 7 · Community Center 1

**Boulder** (144,551): `landUseDsc` is **null for every record**, so it has to be classified from the county Buildings file.

## 2. County building SF and year built sources (all hit live)

### Denver: Open Data Catalog parcels layer (best single source)
- `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_PROP_PARCELS_A/FeatureServer/245`. ArcGIS FeatureServer with polygons, 240,568 records, maxRecordCount 2000.
- Fields: `SCHEDNUM` (parcel id = composite parcel_id), `OWNER_NAME`, `OWNER_ADDRESS_LINE1/2`, `OWNER_CITY/STATE/ZIP`, `SITUS_ADDRESS_LINE1`, `D_CLASS_CN`, `COM_GROSS_AREA`, `COM_NET_AREA`, `COM_ORIG_YEAR_BUILT`, `COM_STRUCTURE_TYPE` (e.g. "398: WAREHOUSE"), `TOT_UNITS`, `SALE_DATE`, `SALE_PRICE`, `LAND_AREA`, `ZONE_10`.
- **970** parcels with COM_GROSS_AREA ≥ 20,000 and D_CLASS_CN in INDUSTRIAL-WAREHOUSE (871), FACTORY, FOOD PROCESSING, SHIPPING TERMINAL, WAREHOUSE W/MIXED USE, PRINTING, MEAT PACKING, AUTO SERVICE GARAGE.
- Supporting layers: `ODC_real_property_apartment_and_commercial_characteristics/FeatureServer/49` (28,235 rows: PARID, GROSS_AREA, NET_AREA, NO_FLOORS, ORIG_YOC, TOT_UNITS, owner fields) · `ODC_real_property_sales_and_transfers/FeatureServer/51` (PARID, SALE_YEAR, SALE_MONTHDAY, SALE_PRICE, GRANTOR, GRANTEE) · `ODC_CITY_LOC_ADDRESSPUBLIC_P/FeatureServer/31` (417,393 address points; UNIT_TYPE Ste 11,773, Unit 117,209, # 3,558, Bldg 2,055).
- Terms: Denver Open Data Catalog is published under CC BY 3.0 (from memory; I did not re-check it in this probe).

### Adams: county ArcGIS Online
- Improvements: `https://services3.arcgis.com/4PNQOtAivErR7nbT/ArcGIS/rest/services/Property_Improvements/FeatureServer/0`. Table with **one row per building**, 170,610 rows. Fields: `accountno`, `parcelnb` (= composite parcel_id), `bldgid`, `bltasdesc`, `proptype`, `yrblt`, `sf`.
- **942** buildings with sf ≥ 20,000 and bltasdesc in Distribution Warehouse (457), Mega Warehouse (96), Indust Lght Manufacturing (94), Storage Warehouse (76), Industrial Flex Mall Building (64), Mini Warehouse (58), Service Garage (55), Transit Warehouse (19), Cold Storage (14), and others. proptype has no "Industrial" value; industrial buildings sit under "Commercial".
- Sales: `.../Property_Sales/FeatureServer/0` (771,850 rows: accountno, parcelnb, saledt, salep, deedtype, grantor, grantee).
- Also in this org: `Building_Footprints`, `Addresses` FeatureServers.

### Douglas: county OpenData FeatureServer
- `https://services.arcgis.com/seTexOicoRXDvRsJ/arcgis/rest/services/OpenData/FeatureServer`. Layers used: 1 Property_Owner_Data (ACCOUNT_NO, OWNER_NAME, MAILING_ADDRESS_LINE_1/2, MAILING_CITY_NAME, MAILING_STATE, MAILING_ZIP_CODE) · 5 Property_Location_Data (ACCOUNT_NO, STATE_PARCEL_NO, address, **UNIT_NO**) · 7 Property_Sales_Data (687,842 rows: SALE_DATE epoch ms, SALE_PRICE, DEED_TYPE, GRANTOR, GRANTEE) · **8 Property_Improvements_Data** (151,458 rows, one per building).
- Layer 8 fields: `ACCOUNT_NO`, `BUILDING_ID`, `BUILT_AS`, `PROPERTY_TYPE_CODE`, `IMPROVEMENT_SF`, `BUILT_AS_SF`, `BUILT_YEAR`, `NO_OF_UNIT`, `NO_OF_STORY`, `AVERAGE_STORY_HEIGHT`, `SPRINKLER_COVERAGE_SF`.
- **177** buildings with IMPROVEMENT_SF ≥ 20,000 and an industrial BUILT_AS (Flex Mall 51, Distribution WH 34, Mini WH 24, Service Garage 22, Light Mfg 20, Storage WH 14, Eng & Research 7, LI Shell 4). `NO_OF_UNIT` is populated but sparse: only 5 of the core industrial set have >1. Example: an 8-unit, 24,000 SF flex building from 1999.

### Arapahoe: county CAMA MapServer
- `https://gis.arapahoegov.com/arcgis/rest/services/CustomCAMA_WM/MapServer/0` (Parcels, 234,791). Fields: `PARCEL_ID`/`PIN` (= composite parcel_id format 1971-28-2-10-008), `LUC`, `DOR_Code`, `Bld_Style`, `Yr_Built`, `Eff_Year`, `Heated_Area`, `Sale_Date`, `Sale_Price`, `Market_Val`. **Parcel-level primary building only**; there is no per-building table and no unit count.
- **527** parcels with Heated_Area ≥ 20,000 and DOR_Code 2235/3215/3230 or an industrial or warehouse Bld_Style (Industrial Flex 163, Warehouse Storage 67, Mini 67, Light Mfg 39, Distribution 26, and others).
- Owner and mailing: `https://gis.arapahoegov.com/arcgis/rest/services/OpenDataService/FeatureServer/0` (Owner, Owner_Mail_Address, Owner_City_State_Zip, PUC, Sale_Date, Price, Unit). Address points: same service, layer 4.
- Other CAMA layers include 43 Sales, 69 to 74 Roofprints, and 57 Assessor Permits. Heated_Area for warehouses needs a QA check against footprints.

### Jefferson: assessor spreadsheet (no ArcGIS endpoint found; gis.jeffco.us returns 404)
- `https://www.jeffco.us/DocumentCenter/View/51078/Commercial-Values-2025-Reappraisal-XLS` (xlsx, 1.4 MB, 9,252 commercial parcels). Linked from `https://www.jeffco.us/4593/20252026-Property-Valuation-and-Appeal-I`.
- Fields: `PIN`, `Situs Address`, `City`, `NBHD`, `Total # of Blds`, **`Total # of Units`**, `Total Gross Area`, `Impr Type`, `Style`, `YOC`, `EYOC`, `Land SqFt`, `Total Actual Value`, `Leased SqFt`, `Vacancy`, `NOI`, `Cap Rate`, `Dor Code`.
- **366** parcels with Total Gross Area ≥ 20,000 and an industrial Impr Type (R&D/Flex 193, Mini-WH 72, Mfg WH 43, Storage WH 22, Office/WH 18, Industrial/Condo 8, Mega WH 8, and others). **94 of those have Units > 1**, a direct multi-tenant signal.
- Join: composite `account` = `PIN − 300000000` matched 8,918 of 9,252 (96%), and 1,578 of the 1,629 ≥ 20k parcels. Owner, mailing and sale come from the composite.
- Bonus: `.../View/51128/Commercial-Qualified-SalesXLS` (543 sales with grantor, grantee, price, gross area, units, x/y) and `.../View/51077` (data dictionary).
- The values file is a 2025 reappraisal snapshot, refreshed each cycle.

### Boulder: assessor public CSVs
- Base `https://assessor.boco.solutions/ASR_PublicDataFiles/`. The directory listing returns 403, but the files download directly:
  - `Buildings.csv` (60 MB, 180,381 building rows): strap, bld_num, designCodeDscr, bldgClass, bldgClassDscr, builtYear, EffectiveYear, mainfloorSF, **TotalFinishedSF**, Stories, **UnitCount**
  - `Account_Parcels.csv` (strap → Parcelno = composite parcel_id) · `Owner_Address.csv` (owner_name, mailingAddr1/2, mailingCity/State/Zip, situs incl. `str_unit`) · `Sales.csv` (strap, Tdate, price, deed_type) · `Values.csv` · `Land.csv` · `Permits.csv`
- **410** buildings (337 accounts) with TotalFinishedSF ≥ 20,000 and bldgClass 2235 Warehouse/Storage, 3215 Manufacturing/Processing or 3230 Industrial Condo, or a design of IND FLEX or WAREHOUSE.
- Geometry: `https://maps.bouldercounty.org/arcgis/rest/services/PARCELS/PARCELS_OWNER/FeatureServer` (listed, not queried) or the OIT composite.

### Broomfield: assessor xlsx extract
- `https://broomfield.org/DocumentCenter/View/39342/GIS-Commercial-Extract` (xlsx "GIS Commercial Extract 5-1-2026", 2,034 rows). Linked from `https://broomfield.org/3786/Assessor-Data-Files-and-Open-Data`.
- Fields: `Account Number`, `Parcel Number` (= composite parcel_id), `Situs Address`, `ModelName` (COMMERCIAL or LAND rows), `Property Code`, `Actual Year Built`, `Architectural Style`, `Stories`, `Units`, `SQFT`, `AREA_EFF`, `AREA_HTD`.
- **82** parcels with summed SQFT ≥ 20,000 and an industrial, warehouse or storage style. Architectural Style itself separates **"Industrial Single …" from "Industrial Multi …"**, which works as a multi-tenant flag.
- Commercial condo extract: `/DocumentCenter/View/39339`. Open data portal at `http://opendata.broomfield.org/` returns 200.

### Terms of use
None of these sources is behind a login or paywall. Most are standard assessor disclaimers ("as-is, not for legal use"). Denver is CC BY (see above). I have **not** reviewed each county's terms page line by line. Do that before anything is published externally.

## 3. Overture Maps (duckdb 1.4.5 in `.venv/`)
- Latest release: **`2026-11-18.0`** (the previous one is 2026-10-21.0). Path `s3://overturemaps-us-west-2/release/2026-11-18.0/theme=…`, anonymous, region us-west-2.
- 7-county bbox `-105.70, 39.12, -103.70, 40.27` (slightly over-inclusive at the edges). One full-bbox scan takes about 55 s.
  - **Buildings: 1,395,064.** `height` is present on 1,019,396 and `num_floors` on only 19,247. Footprints ≥ 20,000 SF: 10,824, of which **1,280** have class industrial, warehouse or manufacture (class is often null, so footprint size plus parcel land use is the better filter). Sources in a test box were OSM 90%, Esri Community Maps 9% and Microsoft ML 1%.
  - **Addresses: 1,573,222, of which 410,319 have `unit`.** All of them come from `us/co/statewide` (the state address points). Unit strings look like "Ste 102" and "Unit 200". Test box (I-70 / Montbello): 5,343 addresses, 2,039 with units, top industrial addresses at 100, 92 and 86 units (12444 E Albrook Dr, 10425 E 31st Ave, 4325 N Carson St).
- Fields used: buildings `id, geometry, bbox, height, num_floors, class, subtype, sources`; addresses `id, geometry, number, street, unit, postcode, address_levels, sources`.
- Multi-tenant signal plan: spatially join unit addresses to the industrial parcel polygons and count distinct units per parcel.

## Recommended build path
1. Pull industrial parcel polygons, owner, mailing and sale from the OIT composite for the 7 counties (filter by the county source's parcel ids, not by landUseDsc).
2. Join building SF and year built per county as described above. Sum building rows to the parcel for Adams, Douglas and Boulder.
3. Multi-tenant score: Overture unit-address count per parcel, plus county units (Jefferson Units, Broomfield "Multi" style, Douglas NO_OF_UNIT, Boulder UnitCount, Denver TOT_UNITS).
4. QA SF against Overture footprint area.
