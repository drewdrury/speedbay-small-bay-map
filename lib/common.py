"""Shared helpers: config, paths, run log, HTTP with retries, ArcGIS paging."""
from __future__ import annotations

import datetime as dt
import json
import os
import time
import warnings
from pathlib import Path

import requests
import yaml

warnings.filterwarnings("ignore", message="This pattern is interpreted as a regular expression")
warnings.filterwarnings("ignore", category=FutureWarning)

ROOT = Path(__file__).resolve().parents[1]


def load_config() -> dict:
    with open(ROOT / "config.yaml") as f:
        return yaml.safe_load(f)


def run_date() -> str:
    """Date stamp for raw pulls. Override with RUN_DATE=YYYY-MM-DD to reuse an earlier pull."""
    return os.environ.get("RUN_DATE") or dt.date.today().isoformat()


def as_of_date(cfg: dict) -> dt.date:
    v = cfg.get("as_of_date")
    return dt.date.fromisoformat(v) if v else dt.date.fromisoformat(run_date())


def _mk(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def raw_dir() -> Path:
    return _mk(ROOT / "data" / "raw" / run_date())


def interim_dir() -> Path:
    return _mk(ROOT / "data" / "interim" / run_date())


def out_dir(cfg: dict) -> Path:
    return _mk(ROOT / cfg["outputs"]["dir"] / run_date())


# ---------------------------------------------------------------- run log
def log_path() -> Path:
    return _mk(ROOT / "logs") / f"run_{run_date()}.jsonl"


def log(step: str, metric: str, value, note: str = "") -> None:
    rec = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "step": step,
           "metric": metric, "value": value, "note": note}
    with open(log_path(), "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")
    print(f"[{step}] {metric}: {value} {note}".rstrip(), flush=True)


# ---------------------------------------------------------------- HTTP
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "Mozilla/5.0 (public-records research script)"


def get(url: str, params: dict | None = None, retries: int = 5, method: str = "GET",
        as_json: bool = True, timeout: int = 180):
    last = None
    for attempt in range(retries):
        try:
            if method == "POST":
                r = SESSION.post(url, data=params, timeout=timeout)
            else:
                r = SESSION.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            if not as_json:
                return r.content
            data = r.json()
            if isinstance(data, dict) and "error" in data:
                raise RuntimeError(f"ArcGIS error: {data['error']}")
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Request failed after {retries} tries: {url} -> {last}")


def download(url: str, dest: Path) -> Path:
    """Download once per run date; reuse the file if it is already there."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.write_bytes(get(url, as_json=False, timeout=600))
    return dest


def arcgis_query(layer_url: str, where: str, out_fields: str = "*", page: int = 1000,
                 geometry: bool = False, extra: dict | None = None) -> list[dict]:
    """Page through an ArcGIS REST layer with resultOffset. Returns attribute dicts
    (or GeoJSON features when geometry=True)."""
    out, offset = [], 0
    while True:
        p = {"where": where, "outFields": out_fields, "resultOffset": offset,
             "resultRecordCount": page, "orderByFields": "OBJECTID",
             "returnGeometry": "true" if geometry else "false",
             "f": "geojson" if geometry else "json"}
        if geometry:
            p["outSR"] = 4326
        p.update(extra or {})
        d = get(f"{layer_url}/query", p, method="POST")
        feats = d.get("features", [])
        out.extend(feats if geometry else [f["attributes"] for f in feats])
        exceeded = d.get("exceededTransferLimit") or d.get("properties", {}).get("exceededTransferLimit")
        if not feats or (len(feats) < page and not exceeded):
            break
        offset += len(feats)
    return out


def sql_in(values, quote: bool = True) -> str:
    vals = sorted(set(str(v) for v in values if v is not None and str(v) != ""))
    if quote:
        return ",".join("'" + v.replace("'", "''") + "'" for v in vals)
    return ",".join(vals)


def chunks(seq, n):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]
