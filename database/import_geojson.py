# -*- coding: utf-8 -*-
"""
Script nạp dữ liệu GeoJSON thật từ Thành viên 1 (QGIS) vào 8 bảng PostGIS (Tầng 3).
Cách dùng:
    python database/import_geojson.py --buildings data_qgis/buildings.geojson --roads data_qgis/roads.geojson --trees data_qgis/trees.geojson
"""

import argparse
import json
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backend_api.db import open_pg_connection
from database.init_db import build_building_faces_wkt


def _extract_ring(geom):
    if geom["type"] == "Polygon":
        return geom["coordinates"][0]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"][0][0]
    return []


def import_buildings(cur, path: str):
    with open(path, "r", encoding="utf-8") as f:
        fc = json.load(f)
    count = 0
    for idx, feat in enumerate(fc.get("features", []), 1):
        p = feat.get("properties", {})
        bid = p.get("building_id") or f"BLD_{idx:03d}"
        name = p.get("name") or f"Công trình {bid}"
        btype = p.get("building_type", "public")
        levels = int(p.get("levels") or 1)
        height_m = float(p.get("height_m") or levels * 3.5)
        ground_elev_m = float(p.get("ground_elev_m") or 0.0)
        roof_type = p.get("roof_type", "flat")
        max_lod = int(p.get("max_lod") or (3 if p.get("lod3_model_url") else 2))
        lod3_url = p.get("lod3_model_url")
        geom_json = json.dumps(feat["geometry"])

        cur.execute(
            """
            INSERT INTO buildings (
                building_id, name, building_type, levels, height_m, ground_elev_m,
                roof_type, max_lod, lod3_model_url, area_m2, address, status, geom
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                ROUND(ST_Area(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)::geography)::numeric, 2),
                %s, %s,
                ST_Force3DZ(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), %s)
            )
            ON CONFLICT (building_id) DO UPDATE SET
                name = EXCLUDED.name, height_m = EXCLUDED.height_m,
                levels = EXCLUDED.levels, max_lod = EXCLUDED.max_lod,
                lod3_model_url = EXCLUDED.lod3_model_url, geom = EXCLUDED.geom;
            """,
            (
                bid, name, btype, levels, height_m, ground_elev_m, roof_type, max_lod, lod3_url,
                geom_json, p.get("address"), p.get("status", "active"), geom_json, ground_elev_m,
            ),
        )

        # Cập nhật bảng LOD & Topology mặt 3D (building_faces)
        cur.execute("DELETE FROM building_faces WHERE building_id = %s;", (bid,))
        ring = _extract_ring(feat["geometry"])
        if len(ring) >= 4:
            ring_3d = [(c[0], c[1], c[2] if len(c) > 2 else ground_elev_m) for c in ring]
            for stype, fwkt, wall_info in build_building_faces_wkt(ring_3d, ground_elev_m, height_m):
                if wall_info is None:
                    cur.execute(
                        """
                        INSERT INTO building_faces (building_id, surface_type, area_m2, geom)
                        VALUES (%s, %s, ROUND(ST_Area(ST_Force2D(ST_GeomFromText(%s, 4326))::geography)::numeric, 2), ST_GeomFromText(%s, 4326));
                        """,
                        (bid, stype, fwkt, fwkt),
                    )
                else:
                    base_line_wkt, h_m = wall_info
                    cur.execute(
                        """
                        INSERT INTO building_faces (building_id, surface_type, area_m2, geom)
                        VALUES (%s, %s, ROUND((ST_Length(ST_GeomFromText(%s, 4326)::geography) * %s)::numeric, 2), ST_GeomFromText(%s, 4326));
                        """,
                        (bid, stype, base_line_wkt, h_m, fwkt),
                    )
        count += 1
    print(f"[IMPORT] Đã nạp {count} tòa nhà (+ building_faces) từ {path}")


def import_roads(cur, path: str):
    with open(path, "r", encoding="utf-8") as f:
        fc = json.load(f)
    count = 0
    for idx, feat in enumerate(fc.get("features", []), 1):
        p = feat.get("properties", {})
        rid = p.get("road_id") or f"RD_{idx:03d}"
        elev_m = float(p.get("elev_m") or 0.0)
        geom_json = json.dumps(feat["geometry"])
        cur.execute(
            """
            INSERT INTO roads (
                road_id, name, road_class, surface, lanes, width_m, elev_m,
                length_m, oneway, maxspeed_kmh, geom
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s,
                ROUND(ST_Length(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)::geography)::numeric, 2),
                %s, %s,
                ST_Force3DZ(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), %s)
            )
            ON CONFLICT (road_id) DO UPDATE SET
                name = EXCLUDED.name, width_m = EXCLUDED.width_m, geom = EXCLUDED.geom;
            """,
            (
                rid, p.get("name") or f"Đường {rid}", p.get("road_class", "residential"),
                p.get("surface", "asphalt"), int(p.get("lanes") or 2), float(p.get("width_m") or 6.0),
                elev_m, geom_json, bool(p.get("oneway", False)), int(p.get("maxspeed_kmh") or 40),
                geom_json, elev_m,
            ),
        )
        count += 1
    print(f"[IMPORT] Đã nạp {count} đoạn đường từ {path}")


def rebuild_building_road_access(cur):
    cur.execute("TRUNCATE TABLE building_road_access;")
    cur.execute(
        """
        INSERT INTO building_road_access (building_id, road_id, distance_m, access_type)
        SELECT b.building_id, r.road_id,
               ROUND(ST_Distance(b.geom::geography, r.geom::geography)::numeric, 2),
               CASE WHEN r.road_class IN ('primary', 'secondary') THEN 'main_access' ELSE 'side_access' END
        FROM buildings b
        JOIN roads r ON ST_DWithin(b.geom::geography, r.geom::geography, 55);
        """
    )
    print("[IMPORT] Đã cập nhật lại bảng nối N-N building_road_access bằng ST_DWithin.")


def import_trees(cur, path: str):
    with open(path, "r", encoding="utf-8") as f:
        fc = json.load(f)
    count = 0
    for idx, feat in enumerate(fc.get("features", []), 1):
        p = feat.get("properties", {})
        tid = p.get("tree_id") or f"TR_{idx:03d}"
        cname = p.get("common_name") or "Cây xanh"
        murl = p.get("model_3d_url", "/models/tree_broadleaf.glb")
        sci = p.get("species")

        cur.execute("SELECT species_id FROM tree_species WHERE common_name = %s;", (cname,))
        row_sp = cur.fetchone()
        if not row_sp:
            sid = f"SP_{abs(hash(cname)) % 100000:05d}"
            cur.execute(
                """
                INSERT INTO tree_species (species_id, common_name, scientific_name, default_model_url)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (common_name) DO UPDATE SET default_model_url = EXCLUDED.default_model_url
                RETURNING species_id;
                """,
                (sid, cname, sci, murl),
            )
            sid = cur.fetchone()[0]
        else:
            sid = row_sp[0]

        geom_json = json.dumps(feat["geometry"])
        elev_m = float(p.get("elev_m") or 0.0)
        cur.execute(
            """
            INSERT INTO trees (
                tree_id, species_id, nearest_road_id, height_m, canopy_radius_m,
                trunk_diam_cm, health_status, planted_year, geom
            )
            VALUES (
                %s, %s,
                (
                    SELECT r.road_id FROM roads r
                    ORDER BY ST_Distance(r.geom::geography, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)::geography) ASC
                    LIMIT 1
                ),
                %s, %s, %s, %s, %s,
                ST_Force3DZ(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), %s)
            )
            ON CONFLICT (tree_id) DO UPDATE SET
                species_id = EXCLUDED.species_id, health_status = EXCLUDED.health_status, geom = EXCLUDED.geom;
            """,
            (
                tid, sid, geom_json,
                float(p.get("height_m") or 8.0), float(p.get("canopy_radius_m") or 2.5),
                float(p.get("trunk_diam_cm") or 25.0), p.get("health_status", "good"),
                p.get("planted_year"), geom_json, elev_m,
            ),
        )
        count += 1
    print(f"[IMPORT] Đã nạp {count} cây xanh từ {path}")


def main():
    parser = argparse.ArgumentParser(description="Nạp GeoJSON từ QGIS vào 8 bảng PostGIS (Tầng 3)")
    parser.add_argument("--buildings", help="Đường dẫn buildings.geojson")
    parser.add_argument("--roads", help="Đường dẫn roads.geojson")
    parser.add_argument("--trees", help="Đường dẫn trees.geojson")
    args = parser.parse_args()

    conn = open_pg_connection()
    cur = conn.cursor()
    try:
        if args.buildings:
            import_buildings(cur, args.buildings)
        if args.roads:
            import_roads(cur, args.roads)
        if args.buildings or args.roads:
            rebuild_building_road_access(cur)
        if args.trees:
            import_trees(cur, args.trees)
        conn.commit()
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
