# -*- coding: utf-8 -*-
"""
Khởi tạo Tầng 3 (PostgreSQL + PostGIS - Bộ 8 bảng):
- Nếu dùng Cloud PostGIS (Neon/Supabase) qua DATABASE_URL: chạy thẳng schema_postgis.sql.
- Nếu dùng Docker/Local PostGIS: tự tạo database nếu chưa có rồi nạp dữ liệu 8 bảng.
- Tự động sinh:
  1) 3 bảng hình học 3D chính (buildings, roads, trees) + GIST Index
  2) Bảng LOD (building_lod)
  3) 2 bảng Topology (building_faces theo UDM & road_nodes mạng đường)
  4) Bảng danh mục (tree_species) & Bảng nối N-N (building_road_access bằng ST_DWithin)
"""

import os
import sys
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backend_api.config import get_db_settings
from backend_api.db import open_pg_connection
from database.sample_data import BUILDINGS_SAMPLE, ROADS_SAMPLE, TREES_SAMPLE


def polygon_wkt(coords):
    pts = ", ".join(f"{x} {y} {z}" for x, y, z in coords)
    return f"POLYGON Z(({pts}))"


def linestring_wkt(coords):
    pts = ", ".join(f"{x} {y} {z}" for x, y, z in coords)
    return f"LINESTRING Z({pts})"


def build_building_faces_wkt(coords, ground_z, height_m):
    """Sinh danh sách các mặt Topology UDM (GroundSurface, RoofSurface, WallSurface) cho tòa nhà."""
    top_z = round(ground_z + height_m, 2)
    ground_pts = [(x, y, ground_z) for x, y, _ in coords]
    roof_pts = [(x, y, top_z) for x, y, _ in coords]
    faces = [
        ("GroundSurface", polygon_wkt(ground_pts), None),
        ("RoofSurface", polygon_wkt(roof_pts), None),
    ]
    for i in range(len(coords) - 1):
        x1, y1, _ = coords[i]
        x2, y2, _ = coords[i + 1]
        wall_pts = [(x1, y1, ground_z), (x2, y2, ground_z), (x2, y2, top_z), (x1, y1, top_z), (x1, y1, ground_z)]
        base_line_wkt = f"LINESTRING({x1} {y1}, {x2} {y2})"
        faces.append(("WallSurface", polygon_wkt(wall_pts), (base_line_wkt, height_m)))
    return faces


def ensure_database_exists(cfg):
    if cfg.database_url:
        return  # Cloud DB (Supabase/Neon) đã tạo sẵn database
    conn = open_pg_connection(dbname_override="postgres")
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (cfg.dbname,))
    if not cur.fetchone():
        cur.execute(f'CREATE DATABASE "{cfg.dbname}" ENCODING \'UTF8\';')
        print(f"[DB] Đã tạo database '{cfg.dbname}'.")
    cur.close()
    conn.close()


def init_schema_and_seed():
    cfg = get_db_settings()
    ensure_database_exists(cfg)

    conn = open_pg_connection()
    cur = conn.cursor()

    schema_path = os.path.join(os.path.dirname(__file__), "schema_postgis.sql")
    with open(schema_path, "r", encoding="utf-8") as f:
        cur.execute(f.read())
    print("[DB] Đã khởi tạo extension PostGIS và 8 bảng chuẩn (kèm chỉ mục GIST).")

    # 1. Nạp buildings + building_lod + building_faces (Topology UDM)
    for b in BUILDINGS_SAMPLE:
        wkt = polygon_wkt(b["coords"])
        cur.execute(
            """
            INSERT INTO buildings (
                building_id, name, building_type, levels, height_m, ground_elev_m,
                roof_type, max_lod, lod3_model_url, area_m2, address, status, geom
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                ROUND(ST_Area(ST_GeomFromText(%s, 4326)::geography)::numeric, 2),
                %s, %s, ST_GeomFromText(%s, 4326)
            );
            """,
            (
                b["building_id"], b["name"], b["building_type"], b["levels"], b["height_m"],
                b["ground_elev_m"], b["roof_type"], b["max_lod"], b["lod3_model_url"],
                wkt, b["address"], b["status"], wkt,
            ),
        )

        lod_defs = [(1, "geojson_3d", None, 400, 10000, "LOD1: Khối hộp Extrusion")]
        if b["max_lod"] >= 2:
            lod_defs.append((2, "geojson_3d", None, 150, 400, f"LOD2: Khối + mái ({b['roof_type']})"))
        if b["max_lod"] == 3 and b["lod3_model_url"]:
            lod_defs.append((3, "glb", b["lod3_model_url"], 0, 150, "LOD3: Mô hình chi tiết (.glb)"))
        for lvl, fmt, url, dmin, dmax, desc in lod_defs:
            cur.execute(
                """
                INSERT INTO building_lod (building_id, lod_level, model_format, model_url, min_distance_m, max_distance_m, description)
                VALUES (%s, %s, %s, %s, %s, %s, %s);
                """,
                (b["building_id"], lvl, fmt, url, dmin, dmax, desc),
            )

        for stype, fwkt, wall_info in build_building_faces_wkt(b["coords"], b["ground_elev_m"], b["height_m"]):
            if wall_info is None:
                cur.execute(
                    """
                    INSERT INTO building_faces (building_id, surface_type, area_m2, geom)
                    VALUES (
                        %s, %s,
                        ROUND(ST_Area(ST_Force2D(ST_GeomFromText(%s, 4326))::geography)::numeric, 2),
                        ST_GeomFromText(%s, 4326)
                    );
                    """,
                    (b["building_id"], stype, fwkt, fwkt),
                )
            else:
                base_line_wkt, h_m = wall_info
                cur.execute(
                    """
                    INSERT INTO building_faces (building_id, surface_type, area_m2, geom)
                    VALUES (
                        %s, %s,
                        ROUND((ST_Length(ST_GeomFromText(%s, 4326)::geography) * %s)::numeric, 2),
                        ST_GeomFromText(%s, 4326)
                    );
                    """,
                    (b["building_id"], stype, base_line_wkt, h_m, fwkt),
                )

    # 2. Sinh road_nodes (Topology mạng đường) và nạp roads
    nodes_map = {}
    node_usage = {}

    def get_or_create_node(pt):
        key = (round(pt[0], 5), round(pt[1], 5))
        if key not in nodes_map:
            nid = f"ND_{len(nodes_map) + 1:03d}"
            nodes_map[key] = (nid, pt[0], pt[1], pt[2])
            node_usage[nid] = 0
        nid = nodes_map[key][0]
        node_usage[nid] += 1
        return nid

    road_node_pairs = []
    for r in ROADS_SAMPLE:
        from_id = get_or_create_node(r["coords"][0])
        to_id = get_or_create_node(r["coords"][-1])
        road_node_pairs.append((r, from_id, to_id))

    for _, (nid, lon, lat, z) in nodes_map.items():
        is_inter = node_usage[nid] > 1
        cur.execute(
            """
            INSERT INTO road_nodes (node_id, node_name, is_intersection, elev_m, geom)
            VALUES (%s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s, %s), 4326));
            """,
            (nid, f"Nút {nid}" + (" (Giao lộ)" if is_inter else ""), is_inter, z, lon, lat, z),
        )

    for r, from_id, to_id in road_node_pairs:
        wkt = linestring_wkt(r["coords"])
        cur.execute(
            """
            INSERT INTO roads (
                road_id, name, road_class, surface, lanes, width_m, elev_m,
                length_m, oneway, maxspeed_kmh, from_node_id, to_node_id, geom
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s,
                ROUND(ST_Length(ST_GeomFromText(%s, 4326)::geography)::numeric, 2),
                %s, %s, %s, %s, ST_GeomFromText(%s, 4326)
            );
            """,
            (
                r["road_id"], r["name"], r["road_class"], r["surface"], r["lanes"],
                r["width_m"], r["elev_m"], wkt, r["oneway"], r["maxspeed_kmh"],
                from_id, to_id, wkt,
            ),
        )

    # 3. Tự động điền bảng nối N-N (building_road_access) bằng ST_DWithin trong PostGIS (bán kính 55m)
    cur.execute(
        """
        INSERT INTO building_road_access (building_id, road_id, distance_m, access_type)
        SELECT b.building_id, r.road_id,
               ROUND(ST_Distance(b.geom::geography, r.geom::geography)::numeric, 2) AS dist_m,
               CASE WHEN r.road_class IN ('primary', 'secondary') THEN 'main_access' ELSE 'side_access' END
        FROM buildings b
        JOIN roads r ON ST_DWithin(b.geom::geography, r.geom::geography, 55);
        """
    )

    # 4. Nạp danh mục tree_species và bảng trees (tự tìm nearest_road_id bằng ST_Distance)
    species_seen = {}
    for t in TREES_SAMPLE:
        _, cname, sci, _, _, _, _, _, murl, _, _, _ = t
        if cname not in species_seen:
            sid = f"SP_{len(species_seen) + 1:03d}"
            shape = "palm" if "Cau" in cname else "tall_cone" if "tall" in murl else "round"
            species_seen[cname] = sid
            cur.execute(
                """
                INSERT INTO tree_species (species_id, common_name, scientific_name, default_model_url, canopy_shape)
                VALUES (%s, %s, %s, %s, %s);
                """,
                (sid, cname, sci, murl, shape),
            )

    for t in TREES_SAMPLE:
        tid, cname, _, h, rad, diam, health, yr, _, lon, lat, z = t
        sid = species_seen[cname]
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
                    ORDER BY ST_Distance(r.geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) ASC
                    LIMIT 1
                ),
                %s, %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s, %s), 4326)
            );
            """,
            (tid, sid, lon, lat, h, rad, diam, health, yr, lon, lat, z),
        )

    conn.commit()
    cur.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM buildings),
            (SELECT COUNT(*) FROM building_lod),
            (SELECT COUNT(*) FROM building_faces),
            (SELECT COUNT(*) FROM road_nodes),
            (SELECT COUNT(*) FROM roads),
            (SELECT COUNT(*) FROM building_road_access),
            (SELECT COUNT(*) FROM tree_species),
            (SELECT COUNT(*) FROM trees);
        """
    )
    counts = cur.fetchone()
    print(
        f"[DB] Nạp xong 8 bảng PostGIS: buildings={counts[0]}, building_lod={counts[1]}, "
        f"building_faces={counts[2]}, road_nodes={counts[3]}, roads={counts[4]}, "
        f"building_road_access={counts[5]}, tree_species={counts[6]}, trees={counts[7]}."
    )
    cur.close()
    conn.close()


if __name__ == "__main__":
    init_schema_and_seed()
