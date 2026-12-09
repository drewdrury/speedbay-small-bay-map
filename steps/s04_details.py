"""Step 04: parcel outlines and sale histories for the filtered parcels.

Outlines: statewide composite layer, simplified server side, WGS84 GeoJSON.
Sales: full deed histories where the county publishes them (Denver, Adams, Douglas, Boulder), plus the
single last-sale fields from the composite, the Denver city layer and the Arapahoe CAMA layer.
Hold start = the latest sale at or above sales.min_price_for_hold_start (deeds under it, such as
quitclaims and transfers into an LLC, are ignored). The latest transfer of any price is kept too.
"""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd

from lib.common import arcgis_query, chunks, interim_dir, load_config, log, raw_dir, sql_in

STEP = "04_details"
DEN_SALES = "https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_real_property_sales_and_transfers/FeatureServer/51"
ADAMS_SALES = "https://services3.arcgis.com/4PNQOtAivErR7nbT/ArcGIS/rest/services/Property_Sales/FeatureServer/0"
DOUG_SALES = "https://services.arcgis.com/seTexOicoRXDvRsJ/arcgis/rest/services/OpenData/FeatureServer/7"


def epoch_ms(v):
    try:
        return dt.datetime.utcfromtimestamp(float(v) / 1000).date()
    except (TypeError, ValueError, OSError):
        return None


def mdy(v):
    try:
        return dt.datetime.strptime(str(v).split(" ")[0], "%m/%d/%Y").date()
    except (TypeError, ValueError):
        return None


def fetch_outlines(cfg: dict, df: pd.DataFrame) -> None:
    p = raw_dir() / "parcel_outlines.geojson"
    if p.exists():
        return
    url, cc = cfg["composite"]["layer_url"], cfg["composite"]
    feats = []
    for county, g in df.groupby("county"):
        for ids in chunks(g.parcel_id.dropna().unique(), cc["outline_batch"]):
            feats += arcgis_query(url, f"countyName='{county}' AND parcel_id IN ({sql_in(ids)})",
                                  "countyName,parcel_id", geometry=True,
                                  extra={"maxAllowableOffset": cc["outline_simplify_deg"], "geometryPrecision": 6})
        log(STEP, f"{county}_outlines", sum(1 for f in feats if f["properties"]["countyName"] == county),
            f"of {g.parcel_id.nunique()} parcels")
    with open(p, "w") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f)


def fetch_sales(cfg: dict, df: pd.DataFrame) -> pd.DataFrame:
    p = raw_dir() / "sales_history.parquet"
    if p.exists():
        return pd.read_parquet(p)
    recs = []
    # Denver: PARID is the schedule number as an integer
    d = df[df.county == "Denver"]
    ids = {str(int(x)): x for x in d.parcel_id if str(x).isdigit()}
    for ch in chunks(ids.keys(), 200):
        for r in arcgis_query(DEN_SALES, f"PARID IN ({sql_in(ch, quote=False)})",
                              "PARID,SALE_YEAR,SALE_MONTHDAY,RECEPTION_DATE,SALE_PRICE,INSTRUMENT,GRANTEE", page=2000):
            md = str(int(r["SALE_MONTHDAY"] or 0)).zfill(4) if r.get("SALE_MONTHDAY") else None
            date = None
            if r.get("SALE_YEAR") and md and md != "0000":
                try:
                    date = dt.date(int(r["SALE_YEAR"]), int(md[:2]), int(md[2:]))
                except ValueError:
                    date = None
            if date is None and r.get("RECEPTION_DATE"):
                try:
                    date = dt.datetime.strptime(str(int(r["RECEPTION_DATE"])), "%Y%m%d").date()
                except ValueError:
                    pass
            recs.append(("Denver", ids[str(r["PARID"])], date, r.get("SALE_PRICE"), r.get("INSTRUMENT"), "city deed history"))
    # Adams by parcel number
    a = df[df.county == "Adams"]
    for ch in chunks(a.parcel_id.dropna().unique(), 200):
        for r in arcgis_query(ADAMS_SALES, f"parcelnb IN ({sql_in(ch)})", "parcelnb,saledt,salep,deedtype", page=2000):
            recs.append(("Adams", r["parcelnb"], epoch_ms(r["saledt"]), r.get("salep"), r.get("deedtype"), "county deed history"))
    # Douglas by account
    g = df[df.county == "Douglas"]
    acc2pid = dict(zip(g.account, g.parcel_id))
    for ch in chunks(g.account.dropna().unique(), 200):
        for r in arcgis_query(DOUG_SALES, f"ACCOUNT_NO IN ({sql_in(ch)})", "ACCOUNT_NO,SALE_DATE,SALE_PRICE,DEED_TYPE", page=2000):
            recs.append(("Douglas", acc2pid.get(r["ACCOUNT_NO"]), epoch_ms(r["SALE_DATE"]), r.get("SALE_PRICE"),
                         r.get("DEED_TYPE"), "county deed history"))
    # Boulder from Sales.csv by strap
    b = df[df.county == "Boulder"]
    strap2pid = dict(zip(b.account, b.parcel_id))
    s = pd.read_csv(raw_dir() / "boulder_Sales.csv", dtype=str)
    s = s[s.strap.str.strip().isin(strap2pid)]
    for r in s.itertuples():
        recs.append(("Boulder", strap2pid[r.strap.strip()], mdy(r.Tdate), r.price, r.deed_type, "county deed history"))
    out = pd.DataFrame(recs, columns=["county", "parcel_id", "date", "price", "deed", "source"])
    out["price"] = pd.to_numeric(out.price, errors="coerce")
    out.to_parquet(p, index=False)
    for c, n in out.groupby("county").size().items():
        log(STEP, f"{c}_sale_records", int(n))
    return out


def main() -> None:
    cfg = load_config()
    df = pd.read_parquet(interim_dir() / "parcels_filtered.parquet")
    fetch_outlines(cfg, df)
    sales = fetch_sales(cfg, df)

    # single last-sale fields as extra candidates
    extra = [pd.DataFrame({"county": df.county, "parcel_id": df.parcel_id, "date": df.saleDate.map(mdy),
                           "price": pd.to_numeric(df.salePrice, errors="coerce"), "deed": None,
                           "source": "statewide composite last sale"})]
    dcs = pd.read_parquet(interim_dir() / "denver_city_sale.parquet")
    extra.append(pd.DataFrame({"county": "Denver", "parcel_id": dcs.parcel_id, "date": dcs.SALE_DATE.map(epoch_ms),
                               "price": dcs.SALE_PRICE, "deed": None, "source": "city layer last sale"}))
    if "CAMA_SALE_DATE" in df:
        extra.append(pd.DataFrame({"county": df.county, "parcel_id": df.parcel_id,
                                   "date": df.CAMA_SALE_DATE.map(epoch_ms), "price": pd.to_numeric(df.CAMA_SALE_PRICE, errors="coerce"),
                                   "deed": None, "source": "Arapahoe CAMA last sale"}))
    allsales = pd.concat([sales] + extra, ignore_index=True)
    allsales = allsales[allsales.date.notna() & allsales.parcel_id.notna()]
    allsales["date"] = pd.to_datetime(allsales.date)
    allsales = allsales[allsales.date.dt.year >= 1900]

    minp = cfg["sales"]["min_price_for_hold_start"]
    key = ["county", "parcel_id"]
    latest_any = allsales.sort_values("date").groupby(key).tail(1).set_index(key)
    priced = allsales[allsales.price >= minp].sort_values("date").groupby(key).tail(1).set_index(key)
    hist = allsales[allsales.source.str.contains("history")].groupby(key).size().rename("sale_records")

    df = df.set_index(key)
    df["last_transfer_date"] = latest_any.date
    df["last_transfer_price"] = latest_any.price
    df["hold_start_date"] = priced.date
    df["hold_start_price"] = priced.price
    df["hold_start_source"] = priced.source
    df["sale_records"] = hist
    df = df.reset_index()
    df["sale_records"] = df.sale_records.fillna(0).astype(int)
    df["hold_start_note"] = ""
    nominal_only = df.hold_start_date.isna() & df.last_transfer_date.notna()
    df.loc[nominal_only, "hold_start_note"] = f"only transfers under ${minp:,}; hold start unknown"
    df.loc[df.last_transfer_date.isna(), "hold_start_note"] = "no sale on record"
    for c, g in df.groupby("county"):
        log(STEP, f"{c}_hold_start_known", int(g.hold_start_date.notna().sum()),
            f"of {len(g)}; nominal-only {int(nominal_only[g.index].sum())}")
    df.to_parquet(interim_dir() / "parcels_details.parquet", index=False)


if __name__ == "__main__":
    main()
