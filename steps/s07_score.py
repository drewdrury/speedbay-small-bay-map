"""Step 07: Fit Score (0 to 100) and tiers. Every weight and cut lives in config.yaml fit_score / tiers.

Years held run from the hold start (latest sale at or above the minimum price) to as_of_date. A parcel
with no priced sale on record gets 0 years-held points and cannot reach the top tier (needs 15+ years).
Owner-level score = the owner's best building. Only status == "target" rows are tiered; institutional owners get tier "institutional" (a map layer).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from lib.common import as_of_date, interim_dir, load_config, log

STEP = "07_score"


def band(v, bands, key="min"):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return 0
    for b in bands:
        if (key == "min" and v >= b["min"]) or (key == "before" and v < b["before"]):
            return b["points"]
    return 0


def main() -> None:
    cfg = load_config()
    fs, tiers = cfg["fit_score"], cfg["tiers"]
    df = pd.read_parquet(interim_dir() / "parcels_owners.parquet")
    asof = pd.Timestamp(as_of_date(cfg))

    df["years_held"] = ((asof - pd.to_datetime(df.hold_start_date)).dt.days / 365.25).round(1)
    df["pts_years_held"] = df.years_held.map(lambda v: band(v, fs["years_held"]))
    df["pts_building_sf"] = df.bldg_sf.map(lambda v: band(v, fs["building_sf"]))
    df["pts_owner_type"] = df.owner_class.map(fs["owner_type"]).fillna(0).astype(int)
    df["pts_older_building"] = df.year_built_oldest.map(lambda v: band(v, fs["older_building"], "before"))
    df["pts_out_of_state"] = np.where(df.out_of_state, fs["out_of_state_owner"], 0)
    mb = fs["multi_building_owner"]
    df["pts_multi_building"] = np.where(df.owner_qualifying_buildings.fillna(0) >= mb["min_buildings"], mb["points"], 0)
    pts = [c for c in df.columns if c.startswith("pts_")]
    df["fit_score"] = df[pts].sum(axis=1).astype(int)

    t = df.status == "target"
    df["top_tier"] = t & (df.fit_score >= tiers["top_tier_min_score"]) & (df.years_held >= tiers["top_tier_min_years_held"])
    df["call_first"] = df.top_tier & (df.fit_score >= tiers["call_first_min_score"])
    df["tier"] = np.select([df.call_first, df.top_tier, t, df.status == "institutional owner"],
                           ["call first", "top tier", "other target", "institutional"], "excluded")
    # ---- hold source and hold-unknown hint (report only, never scored)
    src = df.hold_start_source.fillna("")
    df["hold_source"] = np.select([src.str.contains("history"), src != ""], ["deed", "county sales table"], "none")
    df["hold_unknown"] = df.hold_start_date.isna()
    hy = tiers["hold_hint_min_years"]
    hyp = df.fit_score + band(float(hy), fs["years_held"])
    df["hold_hint_score"] = hyp.where(df.hold_unknown)
    df["hold_hint_would_be_top_tier"] = t & df.hold_unknown & (hyp >= tiers["top_tier_min_score"])
    cutoff = asof - pd.DateOffset(years=hy)
    df["hold_hint_built_15y"] = df.year_built_oldest <= cutoff.year
    df["hold_hint_entity_formed_15y"] = pd.to_datetime(df.sos_formed_date, errors="coerce") <= cutoff
    hw = tiers["hold_unknown_watch"]
    df["hold_unknown_watch"] = df.hold_hint_would_be_top_tier & bool(hw["enabled"]) & ~df.top_tier
    if hw.get("require_built_before_cutoff"):
        df["hold_unknown_watch"] &= df.hold_hint_built_15y.fillna(False).astype(bool)
    df.loc[df.hold_unknown_watch, "tier"] = hw["tier_value"]
    log(STEP, "hold_unknown_watch_parcels", int(df.hold_unknown_watch.sum()))
    owner_best = df[t].groupby("group_key").fit_score.max()
    df["owner_fit_score"] = df.group_key.map(owner_best)
    for c, g in df[t].groupby("county"):
        log(STEP, f"{c}_tiers", {"targets": len(g), "top_tier": int(g.top_tier.sum()), "call_first": int(g.call_first.sum())})
    log(STEP, "top_tier_buildings", int(df.top_tier.sum()))
    log(STEP, "call_first_buildings", int(df.call_first.sum()))
    df.to_parquet(interim_dir() / "parcels_scored.parquet", index=False)


if __name__ == "__main__":
    main()
