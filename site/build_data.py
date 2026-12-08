"""Build the site's data files from one pipeline run (outputs/<date>/).

usage: python build_data.py <outputs/DATE dir> <site out dir>
Writes data.json (one record per parcel shown on the map, plus summary figures) and
outlines.json (parcel outlines, delta-encoded). Every number on the pages comes from here.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd

SRC, DEST = Path(sys.argv[1]), Path(sys.argv[2])
DEST.mkdir(parents=True, exist_ok=True)

p = pd.read_csv(SRC / "parcels_all.csv", low_memory=False)
for _c in ["actual_value", "assessed_value"]:
    if _c not in p.columns:
        p[_c] = float("nan")
o = pd.read_csv(SRC / "owners_ranked.csv")
s = json.loads((SRC / "summary.json").read_text())


def tier_of(r):
    if str(r.status).startswith("institutional") or (r.status == "target" and r.owner_class == "institution"):
        return "inst"
    if r.status == "excluded: Speed Bay owned":
        return "sb"
    if r.status != "target":
        return None
    return {"call first": "call", "top tier": "top", "hold_unknown_watch": "hold"}.get(r.tier, "other")


def nz(v, nd=None):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return round(float(v), nd) if nd is not None else int(round(float(v)))


def txt(v):
    return "" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v).strip()


CLASS = {"individual": "Individual", "trust_estate": "Trust or estate", "private_entity": "Private LLC or partnership",
         "institution": "Institution"}
p["t"] = p.apply(tier_of, axis=1)
show = p[p.t.notna()].copy()
recs = []
for r in show.itertuples():
    recs.append({
        "id": f"{r.county}|{r.parcel_id}", "c": r.county, "a": txt(r.situs).title(), "ci": txt(r.situs_city).title(),
        "o": txt(r.group_name) or txt(r.owner_name), "on": txt(r.owner_name), "oc": CLASS.get(r.owner_class, "Other"),
        "inst": txt(r.institution_name), "t": r.t, "s": nz(r.fit_score), "sf": nz(r.bldg_sf), "b": nz(r.bldg_count),
        "yb": nz(r.year_built_oldest), "av": nz(r.actual_value), "asv": nz(r.assessed_value), "yh": nz(r.years_held, 1), "hu": bool(r.hold_unknown) if r.t != "sb" else False,
        "oos": bool(r.out_of_state), "mc": txt(r.mail_city).title(), "ms": txt(r.mail_state).upper(),
        "mt": txt(r.multi_tenant) == "likely", "mtr": txt(r.multi_tenant_reason), "rf": txt(r.review_flag),
        "osf": nz(r.owner_qualifying_sf), "ob": nz(r.owner_qualifying_buildings), "op": nz(r.owner_qualifying_parcels),
        "hs": txt(r.hold_start_date)[:10], "pts": [nz(getattr(r, k)) for k in
            ["pts_years_held", "pts_building_sf", "pts_owner_type", "pts_older_building", "pts_out_of_state", "pts_multi_building"]],
        "lat": round(float(r.lat), 5), "lon": round(float(r.lon), 5),
    })

# owner rollups for tables (targets only, institutions out)
tg = show[show.t.isin(["call", "top", "hold", "other"])]
own = (tg.groupby(tg.group_name.fillna(tg.owner_name))
       .agg(sf=("bldg_sf", "sum"), val=("actual_value", lambda x: x.sum(min_count=1)), bldgs=("bldg_count", "sum"), parcels=("parcel_id", "count"), cls=("owner_class", "first"),
            best=("fit_score", "max"), yrs=("years_held", "max"), oldest=("year_built_oldest", "min"),
            state=("mail_state", "first"), city=("mail_city", "first"),
            call=("t", lambda x: (x == "call").sum()), top=("t", lambda x: (x == "top").sum()),
            hold=("t", lambda x: (x == "hold").sum()), counties=("county", lambda x: ", ".join(sorted(set(x)))))
       .reset_index().rename(columns={"index": "owner"}))
own.columns = ["owner"] + list(own.columns[1:])
own["best_tier"] = own.apply(lambda r: "call" if r.call else "top" if r.top else "hold" if r.hold else "other", axis=1)


def orow(r):
    return {"owner": r.owner, "cls": CLASS.get(r.cls, "Other"), "sf": nz(r.sf), "val": nz(r.val), "b": nz(r.bldgs), "p": nz(r.parcels),
            "score": nz(r.best), "yrs": nz(r.yrs, 1), "oldest": nz(r.oldest), "state": txt(r.state).upper(),
            "city": txt(r.city).title(), "tier": r.best_tier, "counties": r.counties,
            "call": nz(r.call), "top": nz(r.top), "hold": nz(r.hold)}


priv = own[own.cls.isin(["private_entity"])].sort_values("sf", ascending=False).head(15)
tiered = own[own.best_tier.isin(["call", "top"])].sort_values(["best_tier", "sf"], ascending=[True, False])
callo = own[own.best_tier == "call"].sort_values("sf", ascending=False)
holdo = own[own.best_tier == "hold"].sort_values("sf", ascending=False).head(10)


def agg(mask):
    d = show[mask]
    return {"parcels": int(len(d)), "buildings": nz(d.bldg_count.sum()), "sf": nz(d.bldg_sf.sum()), "val": nz(d.actual_value.sum(min_count=1)),
            "owners": int(d.group_name.fillna(d.owner_name).nunique())}


counties = ["Denver", "Adams", "Arapahoe", "Jefferson", "Boulder", "Douglas", "Broomfield"]
by_c = []
for c in counties:
    f = s["funnel_by_county"].get(c, {})
    m = show.county == c
    by_c.append({"c": c, "industrial": f.get("industrial_type_parcels"), "sized": f.get("after_size_filter"),
                 "targets": int((m & show.t.isin(["call", "top", "hold", "other"])).sum()),
                 "call": int((m & (show.t == "call")).sum()), "top": int((m & (show.t == "top")).sum()),
                 "hold": int((m & (show.t == "hold")).sum()), "inst": int((m & (show.t == "inst")).sum()),
                 "sf": nz(show[m & show.t.isin(["call", "top", "hold", "other"])].bldg_sf.sum())})

# landscape: target SF by owner class and by vintage
def vint(y):
    if y is None or (isinstance(y, float) and math.isnan(y)):
        return "Unknown"
    return "Before 1970" if y < 1970 else "1970s" if y < 1980 else "1980s" if y < 1990 else "1990 to 2004" if y < 2005 else "2005 or later"


tg = tg.assign(v=tg.year_built_oldest.map(vint))
land = {
    "by_class": {CLASS.get(k, k): {"sf": nz(v.bldg_sf.sum()), "parcels": int(len(v))} for k, v in tg.groupby("owner_class")},
    "by_vintage": {k: {"sf": nz(v.bldg_sf.sum()), "parcels": int(len(v))} for k, v in tg.groupby("v")},
    "oos": {"sf": nz(tg[tg.out_of_state == True].bldg_sf.sum()), "parcels": int((tg.out_of_state == True).sum())},  # noqa: E712
    "hold20": {"sf": nz(tg[tg.years_held >= 20].bldg_sf.sum()), "parcels": int((tg.years_held >= 20).sum())},
}
T = s["totals"]
out = {
    "asof": s["as_of_date"], "min_sf": s["filter"]["min_building_sf"],
    "totals": {"industrial": sum(f.get("industrial_type_parcels", 0) for f in s["funnel_by_county"].values()),
               "sized": T["parcels_after_size_filter"], "owner_users": T["owner_users_excluded"],
               "gov": T["government_etc_excluded"], "speedbay": T["speed_bay_owned"],
               "targets": agg(show.t.isin(["call", "top", "hold", "other"])), "inst": agg(show.t == "inst"),
               "call": agg(show.t == "call"), "top": agg(show.t.isin(["call", "top"])), "top_only": agg(show.t == "top"),
               "hold": agg(show.t == "hold"), "corporate": T.get("corporate_user_parcels"),
               "mt_likely": int((show.t.isin(["call", "top", "hold", "other"]) & (show.multi_tenant == "likely")).sum()),
               "no_hold": int((show.t.isin(["call", "top", "hold", "other"]) & (show.hold_unknown == True)).sum())},  # noqa: E712
    "by_county": by_c, "landscape": land,
    "private_top": [orow(r) for r in priv.itertuples()],
    "call_owners": [orow(r) for r in callo.itertuples()],
    "hold_owners": [orow(r) for r in holdo.itertuples()],
    "score_dist": s.get("score_distribution_targets"),
    "footprint": s.get("footprint_agreement"),
    "parcels": recs,
}
(DEST / "data.json").write_text(json.dumps(out, separators=(",", ":")))

# outlines: delta-encoded rings x 1e5, keyed by record id
ids = set(show.county + "|" + show.parcel_id.astype(str))
g = json.loads((SRC / "map.geojson").read_text())
outl = {}
for f in g["features"]:
    pr = f["properties"]
    if pr.get("kind") != "outline":
        continue
    k = f"{pr['county']}|{pr['parcel_id']}"
    if k not in ids:
        continue
    geom = f["geometry"]
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    rings = []
    for poly in polys:
        ring = poly[0]
        flat, px, py = [], 0, 0
        for x, y in ring:
            xi, yi = round(x * 1e5), round(y * 1e5)
            flat += [xi - px, yi - py]
            px, py = xi, yi
        rings.append(flat)
    outl.setdefault(k, []).extend(rings)
(DEST / "outlines.json").write_text(json.dumps(outl, separators=(",", ":")))
print(len(recs), "records;", len(outl), "outlines;",
      round((DEST / "data.json").stat().st_size / 1e6, 2), "MB data;", round((DEST / "outlines.json").stat().st_size / 1e6, 2), "MB outlines")
print(json.dumps(out["totals"], indent=0))
