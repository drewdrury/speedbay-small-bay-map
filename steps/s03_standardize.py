"""Step 03: one row per parcel, joined to the statewide composite, then filtered.

Building SF is the sum of the industrial, warehouse and flex buildings on the parcel (config
industrial_types). Year built: oldest, and SF-weighted. Owner, mailing address, situs, land use,
last sale and centroid come from the statewide composite (Denver: the city's own parcel layer).
Assessor values: actual_value is the county's own total actual value where its source is newer than the
composite (Denver, Adams, Douglas, Boulder: current tax year pulls), else the composite apprValTot
(Jefferson: its 2025 reappraisal sheet is the same cycle, used only when the composite has none; Arapahoe:
CAMA Market_Val is not a total value; Broomfield: no value in its extract). assessed_value only where a county publishes it (Denver, Adams, Douglas, Boulder); never computed.
Funnel counts per county are logged at each stage and saved for the summary.
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from lib.common import interim_dir, load_config, log, raw_dir

STEP = "03_standardize"
COMP_COLS = ["parcel_id", "account", "owner", "owner2", "ownerAdd", "ownAddCty", "ownAddStt", "ownAddZip",
             "situsAdd", "sitAddCty", "landUseDsc", "saleDate", "salePrice", "apprValTot", "_lat", "_lon"]


def num(s) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def rollup(b: pd.DataFrame, key: str, county: str) -> pd.DataFrame:
    """Building rows (key, sf, year, btype, units) to one row per parcel key."""
    b = b.copy()
    b["sf"] = num(b.sf).fillna(0)
    b["year"] = num(b.year).where(lambda y: y > 1800)
    b["units"] = num(b.get("units", np.nan))
    b["yw"] = b.year * b.sf
    g = b.groupby(key)
    out = pd.DataFrame({
        "bldg_sf": g.sf.sum(),
        "bldg_count": g.size(),
        "year_built_oldest": g.year.min(),
        "_yw": g.yw.sum(min_count=1),
        "_sfy": g.apply(lambda d: d.loc[d.year.notna(), "sf"].sum()),
        "county_units": g.units.sum(min_count=1),
        "bldg_types": g.btype.agg(lambda s: "; ".join(sorted(set(map(str, s))))),
    })
    out["year_built_wtd"] = (out._yw / out._sfy.replace(0, np.nan)).round()
    out = out.drop(columns=["_yw", "_sfy"]).reset_index()
    out["county"] = county
    return out


def pos(s) -> pd.Series:
    """Values of 0 or less are blanks in the assessor files."""
    v = num(s)
    return v.where(v > 0)


def county_values(rd: Path) -> dict[str, pd.DataFrame]:
    """Per county: key -> src_actual_value, src_assessed_value, src_value_source (newer than the composite)."""
    out = {}
    d = pd.read_parquet(rd / "denver_values.parquet").drop_duplicates("SCHEDNUM")
    out["Denver"] = pd.DataFrame({"key": d.SCHEDNUM.astype(str), "src_actual_value": pos(d.APPRAISED_TOTAL_VALUE),
                                  "src_assessed_value": pos(d.ASSESSED_TOTAL_VALUE_LOCAL),
                                  "src_value_source": "Denver parcels layer"})
    a = pd.read_parquet(rd / "adams_values.parquet").drop_duplicates("ACCOUNTNO")
    a = a.groupby("PARCELNB")[["ACTTOTALVAL", "ASDTOTALVAL"]].sum(min_count=1).reset_index()
    out["Adams"] = pd.DataFrame({"key": a.PARCELNB.astype(str), "src_actual_value": pos(a.ACTTOTALVAL),
                                 "src_assessed_value": pos(a.ASDTOTALVAL), "src_value_source": "Adams Property_Values"})
    g = pd.read_parquet(rd / "douglas_values.parquet").drop_duplicates("ValueKey")
    g = g.groupby("ACCOUNT_NO")[["ACTUAL_VALUE", "ASSESSED_VALUE"]].sum(min_count=1).reset_index()
    out["Douglas"] = pd.DataFrame({"key": g.ACCOUNT_NO.astype(str), "src_actual_value": pos(g.ACTUAL_VALUE),
                                   "src_assessed_value": pos(g.ASSESSED_VALUE),
                                   "src_value_source": "Douglas Property_Values_Data"})
    # Arapahoe CAMA Market_Val is not the total actual value (median about 30% of the composite total), so
    # Arapahoe uses the composite apprValTot.
    b = pd.read_csv(rd / "boulder_Values.csv", dtype=str)
    b = b[b.tax_yr.str.strip() == b.tax_yr.str.strip().min()]
    b = b.assign(strap=b.strap.str.strip()).drop_duplicates("strap")
    out["Boulder"] = pd.DataFrame({"key": b.strap, "src_actual_value": pos(b.totalActualVal),
                                   "src_assessed_value": pos(b.totalAssessedVal),
                                   "src_value_source": "Boulder Values.csv tax year " + b.tax_yr.str.strip()})
    for c, v in out.items():
        out[c] = v.drop_duplicates("key")
    return out


def add_values(part: pd.DataFrame, vals: pd.DataFrame, key: str) -> pd.DataFrame:
    return part.merge(vals.rename(columns={"key": key}), on=key, how="left")


def load_composite(cfg: dict) -> pd.DataFrame:
    frames = []
    for c in cfg["counties"]:
        rows = []
        with gzip.open(Path(cfg["composite"]["extract_dir"]) / f"{c}.jsonl.gz", "rt") as f:
            for line in f:
                r = json.loads(line)
                rows.append({k: r.get(k) for k in COMP_COLS})
        d = pd.DataFrame(rows)
        d["county"] = c
        frames.append(d)
    return pd.concat(frames, ignore_index=True)


def main() -> None:
    cfg = load_config()
    it = cfg["industrial_types"]
    rd = raw_dir()
    funnel: dict[str, dict] = {c: {} for c in cfg["counties"]}

    comp = load_composite(cfg)
    for c, n in comp.groupby("county").size().items():
        funnel[c]["composite_parcels"] = int(n)

    vals = county_values(rd)
    parts = []
    # ---- Denver (parcel level, city layer)
    d = pd.read_parquet(rd / "denver_parcels.parquet")
    b = pd.DataFrame({"parcel_id": d.SCHEDNUM, "sf": d.COM_GROSS_AREA, "year": d.COM_ORIG_YEAR_BUILT,
                      "btype": d.D_CLASS_CN, "units": d.TOT_UNITS})
    den = rollup(b, "parcel_id", "Denver")
    den = den.merge(d.drop_duplicates("SCHEDNUM").rename(columns={"SCHEDNUM": "parcel_id"})[
        ["parcel_id", "OWNER_NAME", "OWNER_ADDRESS_LINE1", "OWNER_CITY", "OWNER_STATE", "OWNER_ZIP",
         "SITUS_ADDRESS_LINE1", "SALE_DATE", "SALE_PRICE"]], on="parcel_id", how="left")
    den["join_key"] = den.parcel_id
    den = add_values(den, vals["Denver"], "parcel_id")
    parts.append(den)

    # ---- Adams (building level)
    a = pd.read_parquet(rd / "adams_improvements.parquet")
    b = pd.DataFrame({"parcel_id": a.parcelnb, "sf": a.sf, "year": a.yrblt, "btype": a.bltasdesc})
    ad = rollup(b, "parcel_id", "Adams")
    ad["account"] = ad.parcel_id.map(a.drop_duplicates("parcelnb").set_index("parcelnb").accountno)
    ad["join_key"] = ad.parcel_id
    ad = add_values(ad, vals["Adams"], "parcel_id")
    parts.append(ad)

    # ---- Douglas (building level, keyed by account)
    a = pd.read_parquet(rd / "douglas_improvements.parquet")
    sf = num(a.IMPROVEMENT_SF).fillna(num(a.BUILT_AS_SF))
    b = pd.DataFrame({"account": a.ACCOUNT_NO, "sf": sf, "year": a.BUILT_YEAR, "btype": a.BUILT_AS,
                      "units": num(a.NO_OF_UNIT).where(lambda u: u > 0)})
    dg = rollup(b, "account", "Douglas")
    dg["join_key"] = dg.account
    dg = add_values(dg, vals["Douglas"], "account")
    parts.append(dg)

    # ---- Arapahoe (parcel level, primary building)
    a = pd.read_parquet(rd / "arapahoe_cama.parquet")
    b = pd.DataFrame({"parcel_id": a.PIN.fillna(a.PARCEL_ID), "sf": a.Heated_Area, "year": a.Yr_Built,
                      "btype": a.Bld_Style.fillna("DOR " + a.DOR_Code.astype(str))})
    b = b.drop_duplicates("parcel_id")
    ar = rollup(b, "parcel_id", "Arapahoe")
    ar = ar.merge(a.drop_duplicates("PIN")[["PIN", "Sale_Date", "Sale_Price"]].rename(
        columns={"PIN": "parcel_id", "Sale_Date": "CAMA_SALE_DATE", "Sale_Price": "CAMA_SALE_PRICE"}),
        on="parcel_id", how="left")
    ar["join_key"] = ar.parcel_id
    parts.append(ar)

    # ---- Jefferson (parcel level, 2025 reappraisal sheet)
    j = pd.read_excel(rd / "jefferson_commercial_values_2025.xlsx", engine="openpyxl")
    jt = j["Impr Type"].astype(str)
    j = j[jt.str.contains(it["Jefferson"]["include_regex"]) & ~jt.str.contains(it["Jefferson"]["exclude_regex"])]
    jf = pd.DataFrame({
        "account": (j.PIN.astype("int64") - 300000000).astype(str).str.zfill(6),
        "bldg_sf": num(j["Total Gross Area"]).fillna(0),
        "bldg_count": num(j["Total # of Blds"]).fillna(1).clip(lower=1).astype(int),
        "year_built_oldest": num(j.YOC).where(lambda y: y > 1800),
        "county_units": num(j["Total # of Units"]),
        "bldg_types": j["Impr Type"].astype(str),
        "jeff_pin": j.PIN.astype("int64").astype(str),
        "jeff_actual_value": pos(j["Total Actual Value"]),
    })
    jf["year_built_wtd"] = jf.year_built_oldest
    jf["county"] = "Jefferson"
    jf["join_key"] = jf.account
    parts.append(jf)

    # ---- Boulder (building level, keyed by strap = account)
    bb = pd.read_csv(rd / "boulder_Buildings.csv", dtype=str, encoding="latin-1")
    bc = it["Boulder"]
    design = bb.designCodeDscr.fillna("")
    keep = ((bb.bldgClass.str.strip().isin(bc["include_classes"]) | design.str.contains(bc["include_design_regex"]))
            & ~design.str.contains(bc["exclude_design_regex"]))
    bb = bb[keep]
    sf = num(bb.TotalFinishedSF)
    sf = sf.where(sf > 0, num(bb.mainfloorSF))
    b = pd.DataFrame({"account": bb.strap.str.strip(), "sf": sf, "year": bb.builtYear,
                      "btype": bb.designCodeDscr.fillna(bb.bldgClassDscr), "units": num(bb.UnitCount)})
    bo = rollup(b, "account", "Boulder")
    ap = pd.read_csv(rd / "boulder_Account_Parcels.csv", dtype=str)
    bo["parcel_id"] = bo.account.map(ap.drop_duplicates("strap").set_index("strap").Parcelno)
    bo["join_key"] = bo.account
    bo = add_values(bo, vals["Boulder"], "account")
    parts.append(bo)

    # ---- Broomfield (building rows)
    br = pd.read_excel(rd / "broomfield_gis_commercial_extract.xlsx", engine="openpyxl")
    bt = it["Broomfield"]
    st = br["Architectural Style"].astype(str)
    br = br[(br.ModelName == "COMMERCIAL") & st.str.contains(bt["include_regex"]) & ~st.str.contains(bt["exclude_regex"])]
    b = pd.DataFrame({"parcel_id": br["Parcel Number"].astype("int64").astype(str), "sf": br.SQFT,
                      "year": br["Actual Year Built"], "btype": br["Architectural Style"], "units": num(br.Units)})
    bm = rollup(b, "parcel_id", "Broomfield")
    multi = b.assign(m=b.btype.astype(str).str.contains(bt["multi_tenant_regex"])).groupby("parcel_id").m.any()
    bm["broomfield_multi"] = bm.parcel_id.map(multi).fillna(False)
    bm["account"] = bm.parcel_id.map(br.assign(p=b.parcel_id).drop_duplicates("p").set_index("p")["Account Number"])
    bm["join_key"] = bm.parcel_id
    parts.append(bm)

    df = pd.concat(parts, ignore_index=True)
    for c, n in df.groupby("county").size().items():
        funnel[c]["industrial_type_parcels"] = int(n)
        log(STEP, f"{c}_industrial_type_parcels", int(n), "any size")

    # ---- join composite
    comp_key = comp.parcel_id.where(~comp.county.isin(["Douglas", "Jefferson", "Boulder"]), comp.account)
    comp["join_key"] = comp_key.astype(str)
    comp = comp[comp.join_key.notna() & (comp.join_key != "None")].drop_duplicates(["county", "join_key"])
    comp = comp.rename(columns={"parcel_id": "comp_parcel_id", "account": "comp_account"})
    df = df.merge(comp, on=["county", "join_key"], how="left", indicator=True)
    df["in_composite"] = df.pop("_merge") == "both"
    df["parcel_id"] = df.comp_parcel_id.fillna(df.get("parcel_id"))
    df["account"] = df.account.fillna(df.comp_account)
    for c, g in df.groupby("county"):
        funnel[c]["matched_to_composite"] = int(g.in_composite.sum())
        log(STEP, f"{c}_matched_to_composite", int(g.in_composite.sum()), f"of {len(g)}")

    # Denver: prefer the city layer for owner, situs and sale
    den_m = df.county == "Denver"
    for dst, src in [("owner", "OWNER_NAME"), ("ownerAdd", "OWNER_ADDRESS_LINE1"), ("ownAddCty", "OWNER_CITY"),
                     ("ownAddStt", "OWNER_STATE"), ("ownAddZip", "OWNER_ZIP"), ("situsAdd", "SITUS_ADDRESS_LINE1")]:
        df.loc[den_m, dst] = df.loc[den_m, src].where(df.loc[den_m, src].notna(), df.loc[den_m, dst])

    # ---- assessor values (county source when newer than the composite, else composite apprValTot)
    comp_val = pos(df.apprValTot)
    df["actual_value_composite"] = comp_val
    use_src = df.src_actual_value.notna()
    df["actual_value"] = df.src_actual_value.where(use_src, comp_val)
    df["actual_value_source"] = np.where(use_src, df.src_value_source,
                                         np.where(comp_val.notna(), "composite apprValTot", None))
    jeff_fill = (df.county == "Jefferson") & df.actual_value.isna() & df.jeff_actual_value.notna()
    df.loc[jeff_fill, "actual_value"] = df.loc[jeff_fill, "jeff_actual_value"]
    df.loc[jeff_fill, "actual_value_source"] = "Jefferson 2025 reappraisal sheet"
    df["assessed_value"] = df.src_assessed_value
    df["assessed_value_source"] = np.where(df.assessed_value.notna(), df.src_value_source, None)
    df = df.drop(columns=["src_actual_value", "src_assessed_value", "src_value_source", "jeff_actual_value",
                          "apprValTot"])

    # ---- size filter
    fcfg = cfg["filter"]
    keep = df.bldg_sf >= fcfg["min_building_sf"]
    if fcfg.get("max_building_sf"):
        keep &= df.bldg_sf <= fcfg["max_building_sf"]
    df["has_location"] = df._lat.notna() & df._lon.notna()
    for c, g in df.groupby("county"):
        funnel[c]["sf_ge_min"] = int((keep & (df.county == c)).sum())
        funnel[c]["sf_ge_min_in_composite"] = int((keep & df.in_composite & (df.county == c)).sum())
        log(STEP, f"{c}_sf_ge_{fcfg['min_building_sf']}", funnel[c]["sf_ge_min"],
            f"in composite {funnel[c]['sf_ge_min_in_composite']}")
    out = df[keep & df.in_composite].copy()
    dropped = df[keep & ~df.in_composite]
    if len(dropped):
        dropped.to_csv(interim_dir() / "unmatched_to_composite.csv", index=False)
    log(STEP, "parcels_after_filter", len(out), f"unmatched dropped {len(dropped)}")
    out = out.drop(columns=[c for c in out.columns if c.isupper() and c not in ("CAMA_SALE_DATE", "CAMA_SALE_PRICE")]
                   + ["comp_parcel_id", "comp_account"], errors="ignore")
    out["broomfield_multi"] = out.broomfield_multi.fillna(False).astype(bool)
    for c in out.columns:
        if out[c].dtype == object:
            out[c] = out[c].map(lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) else str(v))
    out.to_parquet(interim_dir() / "parcels_filtered.parquet", index=False)
    # keep the Denver city sale fields for step 04
    den_sale = df.loc[den_m & keep, ["parcel_id", "SALE_DATE", "SALE_PRICE"]]
    den_sale.to_parquet(interim_dir() / "denver_city_sale.parquet", index=False)
    with open(interim_dir() / "funnel.json", "w") as f:
        json.dump(funnel, f, indent=1)


if __name__ == "__main__":
    main()
