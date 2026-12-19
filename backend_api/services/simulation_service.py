# -*- coding: utf-8 -*-
"""
Module M6 (Tầng 2 Logic): Mô phỏng ngập lụt 3D & bóng đổ mặt trời trên PostGIS.
"""

import math
from backend_api.db import rows_to_geojson


def simulate_flood(cur, water_level_m: float):
    cur.execute(
        """
        SELECT building_id, name, building_type, height_m, ground_elev_m,
               ROUND(GREATEST(0, %s - ground_elev_m)::numeric, 2) AS flood_depth_m,
               CASE
                   WHEN %s <= ground_elev_m THEN 'an_toan'
                   WHEN (%s - ground_elev_m) < 0.5 THEN 'ngap_nhe'
                   ELSE 'ngap_sau'
               END AS flood_status,
               ST_AsGeoJSON(geom)::json AS geom_json
        FROM buildings
        ORDER BY flood_depth_m DESC, building_id;
        """,
        (water_level_m, water_level_m, water_level_m),
    )
    buildings = cur.fetchall()

    cur.execute(
        """
        SELECT road_id, name, road_class, width_m, elev_m, length_m,
               ROUND(GREATEST(0, %s - elev_m)::numeric, 2) AS flood_depth_m,
               CASE
                   WHEN %s <= elev_m THEN 'an_toan'
                   WHEN (%s - elev_m) < 0.3 THEN 'ngap_nhe'
                   ELSE 'ngap_sau'
               END AS flood_status,
               ST_AsGeoJSON(geom)::json AS geom_json
        FROM roads
        ORDER BY flood_depth_m DESC, road_id;
        """,
        (water_level_m, water_level_m, water_level_m),
    )
    roads = cur.fetchall()

    cur.execute(
        """
        SELECT t.tree_id, ts.common_name, t.health_status, ST_Z(t.geom) AS elev_m,
               ROUND(GREATEST(0, %s - ST_Z(t.geom))::numeric, 2) AS flood_depth_m,
               (ST_Z(t.geom) < %s) AS is_flooded,
               ST_AsGeoJSON(t.geom)::json AS geom_json
        FROM trees t
        JOIN tree_species ts ON ts.species_id = t.species_id
        ORDER BY flood_depth_m DESC, t.tree_id;
        """,
        (water_level_m, water_level_m),
    )
    trees = cur.fetchall()

    flooded_b = sum(1 for b in buildings if b["flood_status"] != "an_toan")
    flooded_r = sum(1 for r in roads if r["flood_status"] != "an_toan")
    flooded_t = sum(1 for t in trees if t["is_flooded"])

    return {
        "water_level_m": water_level_m,
        "summary": {
            "flooded_buildings": flooded_b,
            "total_buildings": len(buildings),
            "flooded_roads": flooded_r,
            "total_roads": len(roads),
            "flooded_trees": flooded_t,
            "total_trees": len(trees),
        },
        "buildings": rows_to_geojson(buildings),
        "roads": rows_to_geojson(roads),
        "trees": rows_to_geojson(trees),
    }


def compute_solar_angles(hour: float, latitude_deg: float = 10.87):
    clamped = max(6.0, min(18.0, float(hour)))
    day_progress = (clamped - 6.0) / 12.0
    altitude_deg = 5.0 + 73.0 * math.sin(day_progress * math.pi)
    azimuth_deg = 90.0 + 180.0 * day_progress
    shadow_bearing_deg = (azimuth_deg + 180.0) % 360.0
    return {
        "hour": clamped,
        "latitude_deg": latitude_deg,
        "solar_altitude_deg": round(altitude_deg, 2),
        "solar_azimuth_deg": round(azimuth_deg, 2),
        "shadow_bearing_deg": round(shadow_bearing_deg, 2),
    }


def simulate_shadow(cur, hour: float):
    solar = compute_solar_angles(hour)
    tan_alt = math.tan(math.radians(solar["solar_altitude_deg"]))
    bearing_rad = math.radians(solar["shadow_bearing_deg"])
    dir_east = round(math.sin(bearing_rad), 4)
    dir_north = round(math.cos(bearing_rad), 4)

    cur.execute("SELECT building_id, name, height_m, max_lod FROM buildings ORDER BY building_id;")
    b_rows = []
    for b in cur.fetchall():
        shadow_len = round(b["height_m"] / tan_alt, 2)
        b_rows.append({
            "building_id": b["building_id"],
            "name": b["name"],
            "height_m": b["height_m"],
            "max_lod": b["max_lod"],
            "shadow_length_m": shadow_len,
            "dx_m": round(shadow_len * dir_east, 2),
            "dy_m": round(shadow_len * dir_north, 2),
        })

    cur.execute(
        """
        SELECT t.tree_id, ts.common_name, t.height_m, t.canopy_radius_m
        FROM trees t
        JOIN tree_species ts ON ts.species_id = t.species_id
        ORDER BY t.tree_id;
        """
    )
    t_rows = []
    for t in cur.fetchall():
        shadow_len = round(t["height_m"] / tan_alt, 2)
        t_rows.append({
            "tree_id": t["tree_id"],
            "common_name": t["common_name"],
            "height_m": t["height_m"],
            "shadow_length_m": shadow_len,
            "dx_m": round(shadow_len * dir_east, 2),
            "dy_m": round(shadow_len * dir_north, 2),
        })

    return {
        "solar": solar,
        "shadow_direction_unit": {"east": dir_east, "north": dir_north},
        "buildings_shadows": b_rows,
        "trees_shadows": t_rows,
    }
