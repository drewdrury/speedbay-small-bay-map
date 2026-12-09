"""Step 05: spatial joins with Overture, multi-tenant estimate, footprint agreement.

Per parcel outline:
  - overture_unit_addresses: distinct addresses with a unit (suite, unit, #) inside the parcel
  - overture_footprint_sf: summed footprint of Overture buildings whose centroid is inside the parcel
  - places_inside: names of Overture places inside the parcel (used for the owner-user test)
Multi-tenant: "likely" when county units >= min_county_units, Broomfield "Industrial Multi" style, or
>= min_overture_unit_addresses distinct unit addresses. Otherwise "not verified". Nobody is dropped here.
"""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from lib.common import interim_dir, load_config, log, raw_dir

STEP = "05_spatial"
M2_TO_SF = 10.7639


def main() -> None:
    cfg = load_config()
    mt = cfg["multi_tenant"]
    rd = raw_dir()
    df = pd.read_parquet(interim_dir() / "parcels_details.parquet")

    c = duckdb.connect()
    c.sql("INSTALL spatial; LOAD spatial;")
    c.sql(f"""CREATE TABLE parcels AS
        SELECT feature.properties.countyName::VARCHAR AS county, feature.properties.parcel_id::VARCHAR AS parcel_id,
               ST_MakeValid(ST_Union_Agg(ST_GeomFromGeoJSON(feature.geometry))) AS geom
        FROM (SELECT unnest(features) AS feature FROM read_json('{rd / 'parcel_outlines.geojson'}', maximum_object_size=200000000))
        WHERE feature.geometry IS NOT NULL
        GROUP BY 1, 2""")
    log(STEP, "parcel_outlines_loaded", c.sql("SELECT count(*) FROM parcels").fetchone()[0])

    units = c.sql(f"""
        SELECT p.county, p.parcel_id,
               count(DISTINCT upper(a.number || ' ' || a.street || ' ' || a.unit)) AS overture_unit_addresses,
               string_agg(DISTINCT a.number || ' ' || a.street, ' | ') AS overture_unit_streets
        FROM parcels p JOIN '{rd / 'overture_unit_addresses.parquet'}' a
          ON ST_Intersects(p.geom, ST_Point(a.lon, a.lat))
        GROUP BY 1, 2""").df()
    fp = c.sql(f"""
        SELECT p.county, p.parcel_id, sum(b.area_m2) * {M2_TO_SF} AS overture_footprint_sf,
               count(*) AS overture_buildings, max(b.height) AS overture_max_height_m
        FROM parcels p JOIN '{rd / 'overture_buildings.parquet'}' b
          ON ST_Intersects(p.geom, ST_Centroid(b.wkb::GEOMETRY))
        GROUP BY 1, 2""").df()
    pl = c.sql(f"""
        SELECT p.county, p.parcel_id, string_agg(DISTINCT pl.name, ' | ') AS places_inside,
               count(DISTINCT pl.name) AS places_count
        FROM parcels p JOIN '{rd / 'overture_places.parquet'}' pl
          ON ST_Intersects(p.geom, ST_Point(pl.lon, pl.lat))
        GROUP BY 1, 2""").df()
    has_outline = c.sql("SELECT county, parcel_id, true AS has_outline FROM parcels").df()

    key = ["county", "parcel_id"]
    for t in (units, fp, pl, has_outline):
        df = df.merge(t, on=key, how="left")
    df["has_outline"] = df.has_outline.fillna(False).astype(bool)
    df["overture_unit_addresses"] = df.overture_unit_addresses.fillna(0).astype(int)
    df["places_count"] = df.places_count.fillna(0).astype(int)

    # ---- multi-tenant estimate
    cu = pd.to_numeric(df.county_units, errors="coerce")
    bmulti = df.get("broomfield_multi", pd.Series(False, index=df.index)).fillna(False).astype(bool)
    r_units = cu >= mt["min_county_units"]
    r_ov = df.overture_unit_addresses >= mt["min_overture_unit_addresses"]
    reasons = []
    for u, b, o, n, k in zip(r_units, bmulti, r_ov, cu, df.overture_unit_addresses):
        r = []
        if u:
            r.append(f"county units {int(n)}")
        if b:
            r.append("Broomfield Industrial Multi style")
        if o:
            r.append(f"{k} Overture unit addresses")
        reasons.append("; ".join(r))
    df["multi_tenant_reason"] = reasons
    df["multi_tenant"] = np.where(df.multi_tenant_reason != "", "likely", "not verified")
    for cty, g in df.groupby("county"):
        log(STEP, f"{cty}_multi_tenant_likely", int((g.multi_tenant == "likely").sum()), f"of {len(g)}")

    # ---- footprint vs county SF agreement
    ok = df.overture_footprint_sf.notna() & (df.bldg_sf > 0)
    rel = (df.overture_footprint_sf - df.bldg_sf).abs() / df.bldg_sf
    df["footprint_vs_sf_ratio"] = (df.overture_footprint_sf / df.bldg_sf).round(2)
    df["footprint_agrees"] = np.where(ok, rel <= mt["footprint_agreement_tolerance"], None)
    agree = {}
    for cty, g in df[ok].groupby("county"):
        a = float(g.footprint_agrees.astype(bool).mean())
        agree[cty] = {"compared": len(g), "agree_rate": round(a, 3),
                      "median_ratio": round(float(g.footprint_vs_sf_ratio.median()), 2)}
        log(STEP, f"{cty}_footprint_agree_rate", round(a, 3), f"n={len(g)} median ratio {agree[cty]['median_ratio']}")
    log(STEP, "parcels_without_outline", int((~df.has_outline).sum()))
    pd.Series(agree).to_json(interim_dir() / "footprint_agreement.json")
    df.to_parquet(interim_dir() / "parcels_spatial.parquet", index=False)


if __name__ == "__main__":
    main()
