# -*- coding: utf-8 -*-
"""
Module M2 (Tầng 2 Logic): Điều phối đa mức chi tiết LOD (LOD1 -> LOD2 -> LOD3) trên PostGIS.
"""

from typing import Optional
from backend_api.db import rows_to_geojson


def resolve_lod_level(camera_distance_m: Optional[float] = None, forced_lod: Optional[int] = None) -> int:
    """
    Quyết định mức LOD dựa trên khoảng cách camera (LOD switching):
      - camera_distance_m > 400m          -> LOD 1 (Khối hộp đơn giản)
      - 150m <= camera_distance_m <= 400m -> LOD 2 (Khối + mái)
      - camera_distance_m < 150m          -> LOD 3 (Mô hình chi tiết .glb nếu tòa nhà có)
    """
    if forced_lod in (1, 2, 3):
        return forced_lod
    if camera_distance_m is None:
        return 2
    if camera_distance_m > 400:
        return 1
    if camera_distance_m >= 150:
        return 2
    return 3


def get_buildings_with_lod(cur, camera_distance_m: Optional[float] = None, forced_lod: Optional[int] = None,
                           building_type: Optional[str] = None, min_levels: Optional[int] = None,
                           min_height: Optional[float] = None, search: Optional[str] = None):
    """Truy vấn tòa nhà từ PostGIS kèm logic chọn mức LOD hiển thị phù hợp."""
    requested_lod = resolve_lod_level(camera_distance_m, forced_lod)

    geom_expr = (
        "ST_AsGeoJSON(ST_SimplifyPreserveTopology(b.geom, 0.00003))::json"
        if requested_lod == 1
        else "ST_AsGeoJSON(b.geom)::json"
    )

    conditions = []
    params = []
    if building_type:
        conditions.append("b.building_type = %s")
        params.append(building_type)
    if min_levels is not None:
        conditions.append("b.levels >= %s")
        params.append(min_levels)
    if min_height is not None:
        conditions.append("b.height_m >= %s")
        params.append(min_height)
    if search:
        conditions.append("(b.name ILIKE %s OR b.building_id ILIKE %s)")
        like = f"%{search}%"
        params.extend([like, like])

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    sql = f"""
        SELECT
            b.building_id,
            b.name,
            b.building_type,
            b.levels,
            b.height_m,
            b.ground_elev_m,
            b.roof_type,
            b.max_lod,
            LEAST(%s, b.max_lod) AS active_lod,
            CASE
                WHEN LEAST(%s, b.max_lod) = 3 THEN b.lod3_model_url
                ELSE NULL
            END AS active_model_url,
            b.area_m2,
            b.address,
            b.status,
            ST_X(ST_Centroid(b.geom)) AS center_lon,
            ST_Y(ST_Centroid(b.geom)) AS center_lat,
            {geom_expr} AS geom_json
        FROM buildings b
        {where_sql}
        ORDER BY b.building_id;
    """
    cur.execute(sql, [requested_lod, requested_lod, *params])
    rows = cur.fetchall()
    fc = rows_to_geojson(rows)
    fc["metadata"] = {
        "requested_lod": requested_lod,
        "camera_distance_m": camera_distance_m,
        "count": len(rows),
    }
    return fc
