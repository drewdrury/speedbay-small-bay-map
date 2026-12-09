"""Step 08: outputs in outputs/<run date>/.

  parcels_all.csv            every filtered parcel, owners unmasked, status and score columns
  owner_users_excluded.csv   owner-users kept out of the targets, with the reason
  owners_ranked.csv          one row per target owner group, ranked by owner Fit Score then SF
  top_tier.csv               top-tier buildings (call first marked)
  institutional_owners.csv   one row per institutional owner group (not targets; separate map layer)
  map.geojson                points for every filtered parcel plus simplified parcel outlines
  summary.json               funnel per county, score distribution, tier counts, largest owners
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from lib.common import interim_dir, load_config, log, out_dir, raw_dir

STEP = "08_export"

COLS = ["county", "parcel_id", "account", "situs", "situs_city", "landUseDsc", "bldg_types", "bldg_sf", "bldg_count",
        "year_built_oldest", "year_built_wtd", "county_units", "multi_tenant", "multi_tenant_reason",
        "overture_unit_addresses", "overture_footprint_sf", "footprint_vs_sf_ratio", "footprint_agrees",
        "owner_name", "owner_name2", "owner_class", "institution_name", "mail_street", "mail_city", "mail_state",
        "mail_zip", "out_of_state", "group_key", "group_name", "group_member_names", "sos_link_reason", "alias_evidence",
        "owner_qualifying_parcels", "owner_qualifying_buildings", "owner_qualifying_sf",
        "actual_value", "actual_value_source", "actual_value_composite", "assessed_value", "assessed_value_source",
        "hold_start_date", "hold_start_price", "hold_start_source", "hold_source", "hold_unknown", "sos_formed_date", "hold_start_note", "last_transfer_date",
        "last_transfer_price", "sale_records", "years_held", "pts_years_held", "pts_building_sf", "pts_owner_type",
        "pts_older_building", "pts_out_of_state", "pts_multi_building", "fit_score", "owner_fit_score", "tier",
        "status", "owner_user_reason", "corporate_user", "corporate_user_evidence", "review_flag", "speed_bay", "places_inside", "lat", "lon"]


def owner_rollup(t: pd.DataFrame) -> pd.DataFrame:
    g = t.sort_values("fit_score", ascending=False).groupby("group_key")
    r = pd.DataFrame({
        "owner": g.group_name.first(),
        "owner_member_names": g.group_member_names.first(),
        "owner_class": g.owner_class.first(),
        "owner_fit_score": g.fit_score.max(),
        "best_tier": g.tier.agg(lambda s: next((x for x in ["call first", "top tier", "hold_unknown_watch"]
                                                if (s == x).any()), "other target")),
        "buildings": g.bldg_count.sum(),
        "parcels": g.size(),
        "total_sf": g.bldg_sf.sum(),
        "owner_actual_value": g.actual_value.sum(min_count=1),
        "owner_assessed_value": g.assessed_value.sum(min_count=1),
        "parcels_with_actual_value": g.actual_value.count(),
        "top_tier_parcels": g.top_tier.sum(),
        "hold_unknown_watch_parcels": g.hold_unknown_watch.sum(),
        "max_years_held": g.years_held.max(),
        "oldest_year_built": g.year_built_oldest.min(),
        "multi_tenant_likely_parcels": g.multi_tenant.agg(lambda s: int((s == "likely").sum())),
        "counties": g.county.agg(lambda s: ", ".join(sorted(set(s)))),
        "best_property": g.situs.first(),
        "best_property_city": g.situs_city.first(),
        "mail_street": g.mail_street.first(),
        "mail_city": g.mail_city.first(),
        "mail_state": g.mail_state.first(),
        "mail_zip": g.mail_zip.first(),
        "out_of_state": g.out_of_state.any(),
        "alias_evidence": g.alias_evidence.first(),
        "review_flag": g.review_flag.agg(lambda s: next((x for x in s if x), "")),
        "hold_unknown_parcels": g.hold_unknown.sum(),
        "sos_link_reason": g.sos_link_reason.agg(lambda s: "; ".join(sorted(set(x for x in s if x)))),
    }).reset_index()
    tier_rank = r.best_tier.map({"call first": 0, "top tier": 1, "hold_unknown_watch": 2, "other target": 3})
    r = r.assign(_t=tier_rank).sort_values(["_t", "owner_fit_score", "total_sf"], ascending=[True, False, False])
    r = r.drop(columns="_t")
    r.insert(0, "rank", range(1, len(r) + 1))
    return r


def geojson(df: pd.DataFrame, cfg: dict, path) -> float:
    keep = {(c, p) for c, p in zip(df.county, df.parcel_id)}
    props = df.set_index(["county", "parcel_id"])
    feats = []
    with open(raw_dir() / "parcel_outlines.geojson") as f:
        outl = json.load(f)["features"]

    def r6(x):
        return [r6(v) for v in x] if isinstance(x, list) else round(x, 5)

    for ft in outl:
        k = (ft["properties"]["countyName"], ft["properties"]["parcel_id"])
        if k in keep and ft.get("geometry"):
            feats.append({"type": "Feature", "geometry": {"type": ft["geometry"]["type"],
                                                          "coordinates": r6(ft["geometry"]["coordinates"])},
                          "properties": {"kind": "outline", "county": k[0], "parcel_id": k[1]}})
    for r in df.itertuples():
        if pd.isna(r.lat) or pd.isna(r.lon):
            continue
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(float(r.lon), 5), round(float(r.lat), 5)]},
                      "properties": {"kind": "point", "county": r.county, "parcel_id": r.parcel_id, "address": r.situs,
                                     "city": r.situs_city, "owner": r.owner_name, "owner_group": r.group_name,
                                     "owner_class": r.owner_class, "sf": int(r.bldg_sf), "bldgs": int(r.bldg_count),
                                     "year_built": None if pd.isna(r.year_built_oldest) else int(r.year_built_oldest),
                                     "years_held": None if pd.isna(r.years_held) else float(r.years_held),
                                     "multi_tenant": r.multi_tenant, "score": int(r.fit_score), "tier": r.tier,
                                     "status": r.status, "out_of_state": bool(r.out_of_state)}})
    with open(path, "w") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f, separators=(",", ":"))
    mb = path.stat().st_size / 1e6
    log(STEP, "geojson_mb", round(mb, 2), f"target < {cfg['outputs']['geojson_target_mb']}")
    return mb


def main() -> None:
    cfg = load_config()
    od = out_dir(cfg)
    df = pd.read_parquet(interim_dir() / "parcels_scored.parquet").rename(columns={"_lat": "lat", "_lon": "lon"})
    df = df.sort_values(["fit_score", "bldg_sf"], ascending=[False, False])
    df[COLS].to_csv(od / "parcels_all.csv", index=False)
    df.loc[df.status == "excluded: owner-user", COLS].to_csv(od / "owner_users_excluded.csv", index=False)
    t = df[df.status == "target"]
    t.loc[t.top_tier, COLS].to_csv(od / "top_tier.csv", index=False)
    r = owner_rollup(t)
    r.to_csv(od / "owners_ranked.csv", index=False)
    inst = df[df.status == "institutional owner"]
    ir = (inst.groupby("group_key").agg(
        owner=("group_name", "first"), institution=("institution_name", lambda x: next((v for v in x if v), "")),
        parcels=("parcel_id", "size"), buildings=("bldg_count", "sum"), total_sf=("bldg_sf", "sum"),
        counties=("county", lambda x: ", ".join(sorted(set(x)))), member_names=("group_member_names", "first"),
        mail_city=("mail_city", "first"), mail_state=("mail_state", "first"))
          .sort_values("total_sf", ascending=False).reset_index())
    ir.to_csv(od / "institutional_owners.csv", index=False)
    mb = geojson(df, cfg, od / "map.geojson")

    # ---- summary
    with open(interim_dir() / "funnel.json") as f:
        funnel = json.load(f)
    for c, g in df.groupby("county"):
        fc = funnel.setdefault(c, {})
        fc["after_size_filter"] = len(g)
        for s, n in g.status.value_counts().items():
            fc[s] = int(n)
        fc["top_tier"] = int(g.top_tier.sum())
        fc["call_first"] = int(g.call_first.sum())
        fc["multi_tenant_likely"] = int((g.multi_tenant == "likely").sum())
    hu = t[t.hold_unknown]
    w = hu[hu.hold_hint_would_be_top_tier]
    hold_hint = {
        "note": "Report only, not scored. Hold-unknown targets that would reach the top tier if held 15+ years; "
                "year built and SOS entity formation date are rough hints of a long hold.",
        "hold_unknown_targets": len(hu),
        "hold_source_counts_targets": t.hold_source.value_counts().to_dict(),
        "would_be_top_tier": {"parcels": len(w), "owners": int(w.group_key.nunique()), "sf": int(w.bldg_sf.sum())},
        "of_which_built_15y_ago": int(w.hold_hint_built_15y.sum()),
        "of_which_entity_formed_15y_ago": int(w.hold_hint_entity_formed_15y.sum()),
        "of_which_both": int((w.hold_hint_built_15y & w.hold_hint_entity_formed_15y).sum()),
        "would_be_call_first_score_75": int((w.hold_hint_score >= 75).sum()),
        "by_county": w.county.value_counts().to_dict(),
    }
    w.sort_values("bldg_sf", ascending=False)[COLS].to_csv(od / "hold_unknown_hint.csv", index=False)
    cu = df[df.corporate_user != ""].groupby("corporate_user").agg(
        parcels=("parcel_id", "size"), sf=("bldg_sf", "sum"), evidence=("corporate_user_evidence", "first"))
    sb = pd.read_csv(interim_dir() / "speed_bay_known_parcels.csv") if (interim_dir() / "speed_bay_known_parcels.csv").exists() else pd.DataFrame()

    def value_block(x):
        return {"parcels": len(x), "with_actual_value": int(x.actual_value.notna().sum()),
                "actual_value_coverage": round(float(x.actual_value.notna().mean()), 4) if len(x) else None,
                "total_actual_value": int(x.actual_value.sum()),
                "with_assessed_value": int(x.assessed_value.notna().sum()),
                "total_assessed_value": int(x.assessed_value.sum())}

    assessor_values = {
        "note": "actual_value is the county's own total actual value where that source is newer than the statewide "
                "composite, else the composite apprValTot. assessed_value only where the county publishes it "
                "(Denver, Adams, Douglas, Boulder); never computed. Totals cover parcels with a value.",
        "targets": value_block(t),
        "targets_by_county": {c: value_block(t[t.county == c]) for c in sorted(df.county.unique())},
        "top_tier": value_block(df[df.top_tier]),
        "call_first": value_block(df[df.call_first]),
        "actual_value_source_counts_targets": t.actual_value_source.fillna("none").value_counts().to_dict(),
    }

    def tier_block(m):
        x = df[m]
        return {"buildings": int(x.bldg_count.sum()), "parcels": len(x), "owners": int(x.group_key.nunique()),
                "sf": int(x.bldg_sf.sum())}

    cf = r[r.best_tier == "call first"].sort_values("total_sf", ascending=False)
    allown = (df[df.owner_class != "excluded"].groupby("group_name")
              .agg(total_sf=("bldg_sf", "sum"), parcels=("parcel_id", "size"), owner_class=("owner_class", "first"),
                   institution=("institution_name", "first"), mail_state=("mail_state", "first"),
                   statuses=("status", lambda s: ", ".join(sorted(set(s)))))
              .sort_values("total_sf", ascending=False).head(cfg["outputs"]["largest_owners_report"]).reset_index())
    with open(interim_dir() / "footprint_agreement.json") as f:
        fpa = json.load(f)
    summary = {
        "run_date": out_dir(cfg).name, "as_of_date": cfg["as_of_date"],
        "filter": cfg["filter"],
        "funnel_by_county": funnel,
        "totals": {"parcels_after_size_filter": len(df), "targets": len(t),
                   "institutional_owner_parcels": len(inst), "institutional_owner_groups": int(inst.group_key.nunique()),
                   "institutional_owner_sf": int(inst.bldg_sf.sum()),
                   "owner_users_excluded": int((df.status == "excluded: owner-user").sum()),
                   "self_storage_parcels": int(df.self_storage.sum()),
                   "government_etc_excluded": int(df.status.str.startswith("excluded: government").sum()),
                   "speed_bay_owned": int(df.speed_bay.sum()),
                   "multi_tenant_likely_targets": int((t.multi_tenant == "likely").sum()),
                   "corporate_user_parcels": int((df.corporate_user != "").sum()),
                   "review_flag_targets": int((t.review_flag != "").sum()),
                   "hold_start_unknown_targets": int(t.hold_start_date.isna().sum())},
        "hold_unknown_hint": hold_hint,
        "assessor_values": assessor_values,
        "corporate_users": cu.sort_values("sf", ascending=False).reset_index().to_dict("records"),
        "score_distribution_targets": {f"{b}-{b + 9}": int(((t.fit_score >= b) & (t.fit_score <= b + 9)).sum())
                                       for b in range(0, 100, 10)},
        "top_tier": tier_block(df.top_tier),
        "call_first": tier_block(df.call_first),
        "hold_unknown_watch": {**tier_block(df.hold_unknown_watch),
                               "label": cfg["tiers"]["hold_unknown_watch"]["label"],
                               "by_county": {c: tier_block(df.hold_unknown_watch & (df.county == c))
                                             for c in sorted(df.county.unique())},
                               "top_owners_by_sf": r[r.best_tier == "hold_unknown_watch"].sort_values(
                                   "total_sf", ascending=False).head(cfg["outputs"]["top_owners_in_summary"])[
                                   ["owner", "owner_class", "buildings", "total_sf", "hold_unknown_parcels",
                                    "oldest_year_built", "out_of_state", "mail_state"]].to_dict("records")},
        "institutional_owners_top": ir.head(cfg["outputs"]["largest_owners_report"])[
            ["owner", "institution", "parcels", "total_sf", "counties"]].to_dict("records"),
        "largest_call_first_owners": cf.head(cfg["outputs"]["top_owners_in_summary"])[
            ["owner", "owner_class", "owner_fit_score", "buildings", "total_sf", "max_years_held", "counties", "mail_state"]
        ].to_dict("records"),
        "largest_owners_by_qualifying_sf": allown.to_dict("records"),
        "speed_bay_known_parcels": sb.to_dict("records"),
        "footprint_agreement": fpa,
        "geojson_mb": round(mb, 2),
    }
    with open(od / "summary.json", "w") as f:
        json.dump(summary, f, indent=1, default=lambda o: None if (isinstance(o, float) and np.isnan(o)) else str(o))
    log(STEP, "outputs_written", str(od))


if __name__ == "__main__":
    main()
