"""Step 01: fetch each county's building data (sources documented in SOURCES.md).

Server side we only narrow to industrial, warehouse and flex building types (all sizes), so the
size filter and the funnel counts happen in step 03. Raw pulls land in data/raw/<run date>/.
"""
from __future__ import annotations

import pandas as pd

from lib.common import arcgis_query, download, load_config, log, raw_dir, sql_in

STEP = "01_fetch_county"

DENVER = "https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_PROP_PARCELS_A/FeatureServer/245"
ADAMS_IMPS = "https://services3.arcgis.com/4PNQOtAivErR7nbT/ArcGIS/rest/services/Property_Improvements/FeatureServer/0"
DOUGLAS = "https://services.arcgis.com/seTexOicoRXDvRsJ/arcgis/rest/services/OpenData/FeatureServer"
ARAP_CAMA = "https://gis.arapahoegov.com/arcgis/rest/services/CustomCAMA_WM/MapServer/0"
JEFF_XLSX = "https://www.jeffco.us/DocumentCenter/View/51078/Commercial-Values-2025-Reappraisal-XLS"
BOULDER = "https://assessor.boco.solutions/ASR_PublicDataFiles"
BROOM_XLSX = "https://broomfield.org/DocumentCenter/View/39342/GIS-Commercial-Extract"
ADAMS_VALUES = "https://services3.arcgis.com/4PNQOtAivErR7nbT/ArcGIS/rest/services/Property_Values/FeatureServer/0"
DOUGLAS_VALUES = f"{DOUGLAS}/4"


def save(df: pd.DataFrame, name: str) -> None:
    df.to_parquet(raw_dir() / f"{name}.parquet", index=False)
    log(STEP, f"{name}_rows", len(df))


def by_accounts(layer: str, key: str, accounts, fields: str, chunk: int = 200) -> pd.DataFrame:
    """Query a layer for a list of account numbers, in chunks."""
    acc = sorted({str(a).strip() for a in accounts if pd.notna(a) and str(a).strip()})
    rows = []
    for i in range(0, len(acc), chunk):
        rows += arcgis_query(layer, f"{key} IN ({sql_in(acc[i:i + chunk])})", fields, page=2000)
    return pd.DataFrame(rows)


def fetch_values(rd, it: dict) -> None:
    """Assessor actual and assessed values, where the county publishes them (Arapahoe Market_Val and
    Jefferson Total Actual Value already come with the building pulls; Broomfield's extract has none)."""
    p = rd / "denver_values.parquet"
    if not p.exists():
        rows = arcgis_query(DENVER, f"D_CLASS_CN IN ({sql_in(it['Denver'])})",
                            "SCHEDNUM,APPRAISED_TOTAL_VALUE,ASSESSED_TOTAL_VALUE_LOCAL,ASSESSED_TOTAL_VALUE_SCH",
                            page=2000)
        save(pd.DataFrame(rows), "denver_values")
    p = rd / "adams_values.parquet"
    if not p.exists():
        a = pd.read_parquet(rd / "adams_improvements.parquet")
        save(by_accounts(ADAMS_VALUES, "ACCOUNTNO", a.accountno,
                         "ACCOUNTNO,PARCELNB,DATECHG,ACTTOTALVAL,ASDTOTALVAL,ALTASDTOTALVAL"), "adams_values")
    p = rd / "douglas_values.parquet"
    if not p.exists():
        a = pd.read_parquet(rd / "douglas_improvements.parquet")
        save(by_accounts(DOUGLAS_VALUES, "ACCOUNT_NO", a.ACCOUNT_NO,
                         "ACCOUNT_NO,ValueKey,ACTUAL_VALUE,ASSESSED_VALUE,VALUATION_TYPE_CODE,etl_write_date"),
             "douglas_values")
    download(f"{BOULDER}/Values.csv", rd / "boulder_Values.csv")


def main() -> None:
    cfg = load_config()
    it = cfg["industrial_types"]
    rd = raw_dir()

    p = rd / "denver_parcels.parquet"
    if not p.exists():
        rows = arcgis_query(DENVER, f"D_CLASS_CN IN ({sql_in(it['Denver'])})",
                            "SCHEDNUM,OWNER_NAME,OWNER_ADDRESS_LINE1,OWNER_ADDRESS_LINE2,OWNER_CITY,OWNER_STATE,"
                            "OWNER_ZIP,SITUS_ADDRESS_LINE1,SITUS_CITY,D_CLASS_CN,COM_GROSS_AREA,COM_NET_AREA,"
                            "COM_ORIG_YEAR_BUILT,COM_STRUCTURE_TYPE,TOT_UNITS,SALE_DATE,SALE_PRICE,LAND_AREA",
                            page=2000)
        save(pd.DataFrame(rows), "denver_parcels")

    ms = sql_in(it["marshall_swift"])
    p = rd / "adams_improvements.parquet"
    if not p.exists():
        rows = arcgis_query(ADAMS_IMPS, f"bltasdesc IN ({ms})",
                            "accountno,parcelnb,bldgid,bltasdesc,proptype,yrblt,sf", page=2000)
        save(pd.DataFrame(rows), "adams_improvements")

    p = rd / "douglas_improvements.parquet"
    if not p.exists():
        rows = arcgis_query(f"{DOUGLAS}/8", f"BUILT_AS IN ({ms})",
                            "ACCOUNT_NO,BUILDING_ID,BUILT_AS,PROPERTY_TYPE_CODE,IMPROVEMENT_SF,BUILT_AS_SF,"
                            "BUILT_YEAR,NO_OF_UNIT,NO_OF_STORY,AVERAGE_STORY_HEIGHT", page=2000)
        save(pd.DataFrame(rows), "douglas_improvements")

    p = rd / "arapahoe_cama.parquet"
    if not p.exists():
        a = it["Arapahoe"]
        where = (f"Bld_Style IN ({sql_in(a['styles'])}) OR "
                 f"(Bld_Style IS NULL AND DOR_Code IN ({sql_in(a['dor_codes_when_style_blank'])}))")
        rows = arcgis_query(ARAP_CAMA, where,
                            "PARCEL_ID,PIN,LUC,DOR_Code,Bld_Style,Yr_Built,Eff_Year,Heated_Area,Sale_Date,"
                            "Sale_Price,Market_Val", page=1000)
        save(pd.DataFrame(rows), "arapahoe_cama")

    download(JEFF_XLSX, rd / "jefferson_commercial_values_2025.xlsx")
    download(BROOM_XLSX, rd / "broomfield_gis_commercial_extract.xlsx")
    for f in ["Buildings", "Account_Parcels", "Owner_Address", "Sales"]:
        download(f"{BOULDER}/{f}.csv", rd / f"boulder_{f}.csv")
    log(STEP, "downloads_ok", "jefferson, broomfield, boulder x4")
    fetch_values(rd, it)


if __name__ == "__main__":
    main()
