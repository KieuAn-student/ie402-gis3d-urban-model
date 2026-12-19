# -*- coding: utf-8 -*-
from contextlib import contextmanager
import psycopg2
from psycopg2.extras import RealDictCursor
from backend_api.config import get_db_settings


def open_pg_connection(dbname_override=None):
    cfg = get_db_settings()
    if cfg.database_url and not dbname_override:
        return psycopg2.connect(cfg.database_url)
    return psycopg2.connect(
        host=cfg.host,
        port=cfg.port,
        user=cfg.user,
        password=cfg.password,
        dbname=dbname_override or cfg.dbname,
        sslmode=cfg.sslmode,
    )


@contextmanager
def get_db_cursor():
    """Mở kết nối PostgreSQL + PostGIS và tự động đóng sau khi truy vấn xong."""
    conn = open_pg_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
    finally:
        conn.close()


def rows_to_geojson(rows, geom_key="geom_json"):
    """Chuyển danh sách bản ghi từ PostGIS thành chuẩn GeoJSON FeatureCollection."""
    features = []
    for row in rows:
        props = dict(row)
        geom = props.pop(geom_key, None)
        features.append({
            "type": "Feature",
            "geometry": geom,
            "properties": props,
        })
    return {"type": "FeatureCollection", "features": features}
