# -*- coding: utf-8 -*-
"""
Module M5 (Tầng 2 Logic): Truy vấn thuộc tính đa bảng, Topology, Buffer (ST_DWithin) và Thống kê trên PostGIS.
"""

from typing import Optional
from backend_api.db import rows_to_geojson


def get_roads(cur, road_class: Optional[str] = None, min_width: Optional[float] = None, search: Optional[str] = None):
    conditions = []
    params = []
    if road_class:
        conditions.append("r.road_class = %s")
        params.append(road_class)
    if min_width is not None:
        conditions.append("r.width_m >= %s")
        params.append(min_width)
    if search:
        conditions.append("(r.name ILIKE %s OR r.road_id ILIKE %s)")
        like = f"%{search}%"
        params.extend([like, like])

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    cur.execute(
        f"""
        SELECT r.road_id, r.name, r.road_class, r.surface, r.lanes, r.width_m, r.elev_m,
               r.length_m, r.oneway, r.maxspeed_kmh,
               r.from_node_id, r.to_node_id,
               fn.is_intersection AS from_is_intersection,
               tn.is_intersection AS to_is_intersection,
               ST_AsGeoJSON(r.geom)::json AS geom_json
        FROM roads r
        LEFT JOIN road_nodes fn ON fn.node_id = r.from_node_id
        LEFT JOIN road_nodes tn ON tn.node_id = r.to_node_id
        {where_sql}
        ORDER BY r.road_id;
        """,
        params,
    )
    rows = cur.fetchall()
    fc = rows_to_geojson(rows)
    fc["metadata"] = {"count": len(rows)}
    return fc


def get_trees(cur, health_status: Optional[str] = None, common_name: Optional[str] = None,
              min_height: Optional[float] = None, search: Optional[str] = None):
    conditions = []
    params = []
    if health_status:
        conditions.append("t.health_status = %s")
        params.append(health_status)
    if common_name:
        conditions.append("ts.common_name ILIKE %s")
        params.append(f"%{common_name}%")
    if min_height is not None:
        conditions.append("t.height_m >= %s")
        params.append(min_height)
    if search:
        conditions.append("(ts.common_name ILIKE %s OR t.tree_id ILIKE %s)")
        like = f"%{search}%"
        params.extend([like, like])

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    cur.execute(
        f"""
        SELECT t.tree_id, ts.common_name, ts.scientific_name AS species, ts.canopy_shape,
               ts.default_model_url AS model_3d_url,
               t.height_m, t.canopy_radius_m, t.trunk_diam_cm, t.health_status, t.planted_year,
               t.nearest_road_id, r.name AS nearest_road_name,
               ST_X(t.geom) AS lon, ST_Y(t.geom) AS lat, ST_Z(t.geom) AS elev_m,
               ST_AsGeoJSON(t.geom)::json AS geom_json
        FROM trees t
        JOIN tree_species ts ON ts.species_id = t.species_id
        LEFT JOIN roads r ON r.road_id = t.nearest_road_id
        {where_sql}
        ORDER BY t.tree_id;
        """,
        params,
    )
    rows = cur.fetchall()
    fc = rows_to_geojson(rows)
    fc["metadata"] = {"count": len(rows)}
    return fc


def get_building_details(cur, building_id: str):
    """Lấy chi tiết tòa nhà kèm các mức LOD, các mặt Topology UDM (building_faces) và đường tiếp cận."""
    cur.execute(
        """
        SELECT building_id, name, building_type, levels, height_m, ground_elev_m,
               roof_type, max_lod, lod3_model_url, area_m2, address, status,
               ST_AsGeoJSON(geom)::json AS geom_json
        FROM buildings
        WHERE building_id = %s;
        """,
        (building_id,),
    )
    bld = cur.fetchone()
    if not bld:
        raise ValueError(f"Không tìm thấy tòa nhà: {building_id}")

    cur.execute(
        """
        SELECT lod_level, model_format, model_url, min_distance_m, max_distance_m, description
        FROM building_lod
        WHERE building_id = %s
        ORDER BY lod_level;
        """,
        (building_id,),
    )
    lods = [dict(r) for r in cur.fetchall()]

    cur.execute(
        """
        SELECT face_id, surface_type, area_m2, ST_AsGeoJSON(geom)::json AS geom_json
        FROM building_faces
        WHERE building_id = %s
        ORDER BY face_id;
        """,
        (building_id,),
    )
    faces = cur.fetchall()

    cur.execute(
        """
        SELECT bra.road_id, r.name AS road_name, r.road_class, r.width_m,
               bra.distance_m, bra.access_type
        FROM building_road_access bra
        JOIN roads r ON r.road_id = bra.road_id
        WHERE bra.building_id = %s
        ORDER BY bra.distance_m ASC;
        """,
        (building_id,),
    )
    roads_access = [dict(r) for r in cur.fetchall()]

    b_dict = dict(bld)
    b_geom = b_dict.pop("geom_json", None)
    return {
        "building": {"type": "Feature", "geometry": b_geom, "properties": b_dict},
        "lod_levels": lods,
        "topology_faces": rows_to_geojson(faces),
        "road_access": roads_access,
    }


def spatial_buffer_query(cur, radius_m: float, building_id: Optional[str] = None,
                         road_id: Optional[str] = None, lon: Optional[float] = None, lat: Optional[float] = None):
    """
    Truy vấn không gian Buffer sử dụng ST_DWithin & ST_Buffer trên PostGIS (tận dụng chỉ mục GiST).
    """
    if building_id:
        ref_sql = "(SELECT geom FROM buildings WHERE building_id = %s)"
        ref_param = [building_id]
        source_desc = f"building:{building_id}"
    elif road_id:
        ref_sql = "(SELECT geom FROM roads WHERE road_id = %s)"
        ref_param = [road_id]
        source_desc = f"road:{road_id}"
    elif lon is not None and lat is not None:
        ref_sql = "ST_SetSRID(ST_MakePoint(%s, %s), 4326)"
        ref_param = [lon, lat]
        source_desc = f"point:({lon},{lat})"
    else:
        raise ValueError("Cần cung cấp building_id, road_id hoặc cặp tọa độ (lon, lat).")

    cur.execute(
        f"SELECT ST_AsGeoJSON(ST_Buffer(({ref_sql})::geography, %s)::geometry)::json AS buffer_geom;",
        [*ref_param, radius_m],
    )
    row_buf = cur.fetchone()
    if not row_buf or row_buf["buffer_geom"] is None:
        raise ValueError(f"Không tìm thấy đối tượng gốc: {source_desc}")

    cur.execute(
        f"""
        SELECT t.tree_id, ts.common_name, t.health_status, t.height_m, t.canopy_radius_m,
               ROUND(ST_Distance(t.geom::geography, ({ref_sql})::geography)::numeric, 2) AS distance_m,
               ST_AsGeoJSON(t.geom)::json AS geom_json
        FROM trees t
        JOIN tree_species ts ON ts.species_id = t.species_id
        WHERE ST_DWithin(t.geom::geography, ({ref_sql})::geography, %s)
        ORDER BY distance_m ASC;
        """,
        [*ref_param, *ref_param, radius_m],
    )
    trees_in = cur.fetchall()

    cur.execute(
        f"""
        SELECT b.building_id, b.name, b.building_type, b.levels, b.height_m,
               ROUND(ST_Distance(b.geom::geography, ({ref_sql})::geography)::numeric, 2) AS distance_m,
               ST_AsGeoJSON(b.geom)::json AS geom_json
        FROM buildings b
        WHERE ST_DWithin(b.geom::geography, ({ref_sql})::geography, %s)
        ORDER BY distance_m ASC;
        """,
        [*ref_param, *ref_param, radius_m],
    )
    buildings_in = cur.fetchall()

    return {
        "source": source_desc,
        "radius_m": radius_m,
        "buffer_polygon": {
            "type": "Feature",
            "geometry": row_buf["buffer_geom"],
            "properties": {"source": source_desc, "radius_m": radius_m},
        },
        "trees": rows_to_geojson(trees_in),
        "buildings": rows_to_geojson(buildings_in),
        "summary": {
            "trees_count": len(trees_in),
            "buildings_count": len(buildings_in),
        },
    }


def get_system_stats(cur):
    """Thống kê tổng hợp toàn bộ 8 bảng từ PostGIS."""
    cur.execute(
        """
        SELECT COUNT(*) AS total_buildings,
               COALESCE(ROUND(SUM(area_m2)::numeric, 2), 0) AS total_area_m2,
               COALESCE(ROUND(AVG(height_m)::numeric, 2), 0) AS avg_height_m,
               COALESCE(MAX(height_m), 0) AS max_height_m,
               COUNT(*) FILTER (WHERE max_lod = 3) AS lod3_buildings_count,
               (SELECT COUNT(*) FROM building_faces) AS topology_faces_count
        FROM buildings;
        """
    )
    b_stats = dict(cur.fetchone())

    cur.execute(
        """
        SELECT COUNT(*) AS total_roads,
               COALESCE(ROUND(SUM(length_m)::numeric, 2), 0) AS total_length_m,
               COALESCE(ROUND(AVG(width_m)::numeric, 2), 0) AS avg_width_m,
               (SELECT COUNT(*) FROM road_nodes) AS road_nodes_count,
               (SELECT COUNT(*) FROM building_road_access) AS building_road_links
        FROM roads;
        """
    )
    r_stats = dict(cur.fetchone())

    cur.execute(
        """
        SELECT COUNT(*) AS total_trees,
               (SELECT COUNT(*) FROM tree_species) AS species_count,
               COUNT(*) FILTER (WHERE health_status = 'good') AS good_count,
               COUNT(*) FILTER (WHERE health_status = 'fair') AS fair_count,
               COUNT(*) FILTER (WHERE health_status = 'needs_pruning') AS needs_pruning_count,
               COUNT(*) FILTER (WHERE health_status = 'poor') AS poor_count,
               COALESCE(ROUND(AVG(height_m)::numeric, 2), 0) AS avg_height_m
        FROM trees;
        """
    )
    t_stats = dict(cur.fetchone())

    return {
        "buildings": b_stats,
        "roads": r_stats,
        "trees": t_stats,
    }
