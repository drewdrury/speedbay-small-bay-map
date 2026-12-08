"""Step 02: Overture Maps buildings, addresses with a unit, and places over the 7-county bbox.

Reads the public Overture release on S3 (anonymous) with duckdb and caches three parquet files.
"""
from __future__ import annotations

import duckdb

from lib.common import load_config, log, raw_dir

STEP = "02_fetch_overture"


def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()
    c.sql("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial; SET s3_region='us-west-2';")
    return c


def main() -> None:
    cfg = load_config()
    o = cfg["overture"]
    rel = f"s3://overturemaps-us-west-2/release/{o['release']}"
    x0, y0, x1, y1 = o["bbox"]
    w = f"bbox.xmin > {x0} AND bbox.xmax < {x1} AND bbox.ymin > {y0} AND bbox.ymax < {y1}"
    rd = raw_dir()
    c = con()

    p = rd / "overture_buildings.parquet"
    if not p.exists():
        c.sql(f"""COPY (
            SELECT id, class, height, num_floors, sources[1].dataset AS src,
                   ST_Area_Spheroid(ST_FlipCoordinates(geometry)) AS area_m2,
                   ST_AsWKB(geometry) AS wkb
            FROM read_parquet('{rel}/theme=buildings/type=building/*')
            WHERE {w} AND ST_Area_Spheroid(ST_FlipCoordinates(geometry)) >= {o['min_building_m2']}
        ) TO '{p}' (FORMAT parquet)""")
    log(STEP, "buildings", c.sql(f"SELECT count(*) FROM '{p}'").fetchone()[0], f">= {o['min_building_m2']} m2")

    p = rd / "overture_unit_addresses.parquet"
    if not p.exists():
        c.sql(f"""COPY (
            SELECT id, number, street, unit, postcode,
                   ST_X(geometry) AS lon, ST_Y(geometry) AS lat
            FROM read_parquet('{rel}/theme=addresses/type=address/*')
            WHERE {w} AND unit IS NOT NULL AND trim(unit) <> ''
        ) TO '{p}' (FORMAT parquet)""")
    log(STEP, "unit_addresses", c.sql(f"SELECT count(*) FROM '{p}'").fetchone()[0])

    p = rd / "overture_places.parquet"
    if not p.exists():
        c.sql(f"""COPY (
            SELECT id, names.primary AS name, basic_category AS category, confidence,
                   ST_X(geometry) AS lon, ST_Y(geometry) AS lat
            FROM read_parquet('{rel}/theme=places/type=place/*')
            WHERE {w} AND names.primary IS NOT NULL
        ) TO '{p}' (FORMAT parquet)""")
    log(STEP, "places", c.sql(f"SELECT count(*) FROM '{p}'").fetchone()[0])


if __name__ == "__main__":
    main()
