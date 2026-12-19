-- ==============================================================================
-- TẦNG 3 (DATA LAYER) - SCHEMA 8 BẢNG POSTGRESQL + POSTGIS (CHUẨN ĐỒ ÁN IE402)
-- Gồm:
--   • 3 lớp đối tượng 3D chính (buildings, roads, trees) với GEOMETRY 3D + GIST
--   • 1 bảng quản lý đa mức LOD (building_lod: LOD1 / LOD2 / LOD3)
--   • 2 bảng Topology (building_faces theo UDM 3D; road_nodes mạng giao thông)
--   • 1 bảng nối N-N (building_road_access) & 1 bảng danh mục (tree_species)
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS postgis;

DROP TABLE IF EXISTS building_road_access CASCADE;
DROP TABLE IF EXISTS building_faces CASCADE;
DROP TABLE IF EXISTS building_lod CASCADE;
DROP TABLE IF EXISTS trees CASCADE;
DROP TABLE IF EXISTS tree_species CASCADE;
DROP TABLE IF EXISTS roads CASCADE;
DROP TABLE IF EXISTS road_nodes CASCADE;
DROP TABLE IF EXISTS buildings CASCADE;

-- ------------------------------------------------------------------------------
-- 1. BẢNG NHÀ / CÔNG TRÌNH (buildings) - PolygonZ (EPSG:4326)
-- ------------------------------------------------------------------------------
CREATE TABLE buildings (
    building_id     VARCHAR(20) PRIMARY KEY,
    name            VARCHAR(150) NOT NULL,
    building_type   VARCHAR(50) NOT NULL CHECK (
                        building_type IN ('education', 'residential', 'commercial', 'public', 'utility')
                    ),
    levels          INTEGER NOT NULL CHECK (levels >= 1),
    height_m        DOUBLE PRECISION NOT NULL CHECK (height_m > 0),
    ground_elev_m   DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    roof_type       VARCHAR(30) NOT NULL DEFAULT 'flat' CHECK (
                        roof_type IN ('flat', 'gabled', 'hipped', 'complex')
                    ),
    max_lod         INTEGER NOT NULL DEFAULT 2 CHECK (max_lod IN (1, 2, 3)),
    lod3_model_url  TEXT,
    area_m2         DOUBLE PRECISION,
    address         VARCHAR(255),
    status          VARCHAR(30) NOT NULL DEFAULT 'active',
    geom            GEOMETRY(PolygonZ, 4326) NOT NULL
);

CREATE INDEX idx_buildings_geom ON buildings USING GIST (geom);
CREATE INDEX idx_buildings_type ON buildings (building_type);
CREATE INDEX idx_buildings_levels ON buildings (levels);

-- ------------------------------------------------------------------------------
-- 2. BẢNG ĐA MỨC CHI TIẾT TÒA NHÀ (building_lod) - Quan hệ 1-N với buildings
-- ------------------------------------------------------------------------------
CREATE TABLE building_lod (
    lod_id          SERIAL PRIMARY KEY,
    building_id     VARCHAR(20) NOT NULL REFERENCES buildings(building_id) ON DELETE CASCADE,
    lod_level       INTEGER NOT NULL CHECK (lod_level IN (1, 2, 3)),
    model_format    VARCHAR(20) NOT NULL DEFAULT 'geojson_3d',
    model_url       TEXT,
    min_distance_m  DOUBLE PRECISION NOT NULL DEFAULT 0,
    max_distance_m  DOUBLE PRECISION NOT NULL DEFAULT 10000,
    description     VARCHAR(255),
    UNIQUE (building_id, lod_level)
);

CREATE INDEX idx_building_lod_bid ON building_lod (building_id, lod_level);

-- ------------------------------------------------------------------------------
-- 3. BẢNG TOPOLOGY 3D TÒA NHÀ (building_faces) - Theo mô hình UDM (Chương 7)
--    Lưu từng mặt GroundSurface / WallSurface / RoofSurface của khối công trình
-- ------------------------------------------------------------------------------
CREATE TABLE building_faces (
    face_id         SERIAL PRIMARY KEY,
    building_id     VARCHAR(20) NOT NULL REFERENCES buildings(building_id) ON DELETE CASCADE,
    surface_type    VARCHAR(30) NOT NULL CHECK (
                        surface_type IN ('GroundSurface', 'WallSurface', 'RoofSurface')
                    ),
    area_m2         DOUBLE PRECISION,
    geom            GEOMETRY(PolygonZ, 4326) NOT NULL
);

CREATE INDEX idx_building_faces_geom ON building_faces USING GIST (geom);
CREATE INDEX idx_building_faces_bid ON building_faces (building_id, surface_type);

-- ------------------------------------------------------------------------------
-- 4. BẢNG TOPOLOGY MẠNG ĐƯỜNG (road_nodes) - Điểm nút giao lộ 3D
-- ------------------------------------------------------------------------------
CREATE TABLE road_nodes (
    node_id         VARCHAR(20) PRIMARY KEY,
    node_name       VARCHAR(120),
    is_intersection BOOLEAN NOT NULL DEFAULT FALSE,
    elev_m          DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    geom            GEOMETRY(PointZ, 4326) NOT NULL
);

CREATE INDEX idx_road_nodes_geom ON road_nodes USING GIST (geom);

-- ------------------------------------------------------------------------------
-- 5. BẢNG ĐƯỜNG GIAO THÔNG (roads) - LineStringZ (liên kết Topology from/to node)
-- ------------------------------------------------------------------------------
CREATE TABLE roads (
    road_id         VARCHAR(20) PRIMARY KEY,
    name            VARCHAR(150) NOT NULL,
    road_class      VARCHAR(50) NOT NULL CHECK (
                        road_class IN ('primary', 'secondary', 'residential', 'internal', 'footway')
                    ),
    surface         VARCHAR(30) NOT NULL DEFAULT 'asphalt',
    lanes           INTEGER NOT NULL DEFAULT 2 CHECK (lanes >= 1),
    width_m         DOUBLE PRECISION NOT NULL CHECK (width_m > 0),
    elev_m          DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    length_m        DOUBLE PRECISION,
    oneway          BOOLEAN NOT NULL DEFAULT FALSE,
    maxspeed_kmh    INTEGER DEFAULT 40,
    from_node_id    VARCHAR(20) REFERENCES road_nodes(node_id),
    to_node_id      VARCHAR(20) REFERENCES road_nodes(node_id),
    geom            GEOMETRY(LineStringZ, 4326) NOT NULL
);

CREATE INDEX idx_roads_geom ON roads USING GIST (geom);
CREATE INDEX idx_roads_class ON roads (road_class);

-- ------------------------------------------------------------------------------
-- 6. BẢNG NỐI N-N: TÒA NHÀ <-> ĐƯỜNG TIẾP CẬN (building_road_access)
-- ------------------------------------------------------------------------------
CREATE TABLE building_road_access (
    building_id     VARCHAR(20) NOT NULL REFERENCES buildings(building_id) ON DELETE CASCADE,
    road_id         VARCHAR(20) NOT NULL REFERENCES roads(road_id) ON DELETE CASCADE,
    distance_m      DOUBLE PRECISION NOT NULL,
    access_type     VARCHAR(30) NOT NULL DEFAULT 'frontage',
    PRIMARY KEY (building_id, road_id)
);

CREATE INDEX idx_bra_road ON building_road_access (road_id);

-- ------------------------------------------------------------------------------
-- 7. BẢNG DANH MỤC LOÀI CÂY (tree_species) - Chuẩn hóa thuộc tính thực vật
-- ------------------------------------------------------------------------------
CREATE TABLE tree_species (
    species_id        VARCHAR(20) PRIMARY KEY,
    common_name       VARCHAR(100) NOT NULL UNIQUE,
    scientific_name   VARCHAR(120),
    default_model_url TEXT NOT NULL DEFAULT '/models/tree_broadleaf.glb',
    canopy_shape      VARCHAR(30) NOT NULL DEFAULT 'round'
);

-- ------------------------------------------------------------------------------
-- 8. BẢNG CÂY XANH ĐÔ THỊ (trees) - PointZ (EPSG:4326)
-- ------------------------------------------------------------------------------
CREATE TABLE trees (
    tree_id         VARCHAR(20) PRIMARY KEY,
    species_id      VARCHAR(20) NOT NULL REFERENCES tree_species(species_id),
    nearest_road_id VARCHAR(20) REFERENCES roads(road_id) ON DELETE SET NULL,
    height_m        DOUBLE PRECISION NOT NULL CHECK (height_m > 0),
    canopy_radius_m DOUBLE PRECISION NOT NULL CHECK (canopy_radius_m > 0),
    trunk_diam_cm   DOUBLE PRECISION NOT NULL DEFAULT 25.0,
    health_status   VARCHAR(30) NOT NULL DEFAULT 'good' CHECK (
                        health_status IN ('good', 'fair', 'needs_pruning', 'poor')
                    ),
    planted_year    INTEGER,
    geom            GEOMETRY(PointZ, 4326) NOT NULL
);

CREATE INDEX idx_trees_geom ON trees USING GIST (geom);
CREATE INDEX idx_trees_health ON trees (health_status);
CREATE INDEX idx_trees_species ON trees (species_id);
