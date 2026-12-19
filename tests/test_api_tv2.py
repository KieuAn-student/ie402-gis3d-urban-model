# -*- coding: utf-8 -*-
"""
Bộ kiểm thử tự động cho Tầng 2 Logic (FastAPI) + Query PostGIS 8 bảng.
Chạy kiểm thử:
    python -m unittest tests/test_api_tv2.py -v
"""

import os
import sys
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backend_api.main import app
from backend_api.services.lod_service import resolve_lod_level
from backend_api.services.simulation_service import compute_solar_angles
from database.init_db import build_building_faces_wkt
from database.sample_data import BUILDINGS_SAMPLE


class FakeCursor:
    """Giả lập cursor trả về từ PostgreSQL + PostGIS."""
    def __init__(self, responses):
        self.responses = list(responses)
        self.queries = []
        self._last = None

    def execute(self, sql, params=None):
        self.queries.append((sql, params))
        if self.responses:
            self._last = self.responses.pop(0)
        else:
            self._last = []

    def fetchone(self):
        if isinstance(self._last, list):
            return self._last[0] if self._last else None
        return self._last

    def fetchall(self):
        return self._last if isinstance(self._last, list) else []


def make_fake_db(responses):
    fake_cur = FakeCursor(responses)

    @contextmanager
    def _ctx():
        yield fake_cur

    return fake_cur, _ctx


class TestTV2PostGIS8Tables(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_udm_faces_generation(self):
        b = BUILDINGS_SAMPLE[0]
        faces = build_building_faces_wkt(b["coords"], b["ground_elev_m"], b["height_m"])
        types = [f[0] for f in faces]
        # 1 GroundSurface + 1 RoofSurface + 4 WallSurface = 6 mặt
        self.assertEqual(len(faces), 6)
        self.assertEqual(types.count("GroundSurface"), 1)
        self.assertEqual(types.count("RoofSurface"), 1)
        self.assertEqual(types.count("WallSurface"), 4)

    def test_lod_switching_thresholds(self):
        self.assertEqual(resolve_lod_level(camera_distance_m=600), 1)
        self.assertEqual(resolve_lod_level(camera_distance_m=250), 2)
        self.assertEqual(resolve_lod_level(camera_distance_m=80), 3)
        self.assertEqual(resolve_lod_level(camera_distance_m=80, forced_lod=1), 1)

    def test_solar_angles_range(self):
        noon = compute_solar_angles(12.0)
        morning = compute_solar_angles(7.0)
        self.assertGreater(noon["solar_altitude_deg"], morning["solar_altitude_deg"])
        self.assertAlmostEqual(noon["solar_azimuth_deg"], 180.0)

    def test_api_buildings_lod3(self):
        sample_row = [{
            "building_id": "BLD_001", "name": "Tòa nhà E", "building_type": "education",
            "levels": 5, "height_m": 21.0, "ground_elev_m": 1.6, "roof_type": "gabled",
            "max_lod": 3, "active_lod": 3, "active_model_url": "/models/toa_nha_e_lod3.glb",
            "area_m2": 1240.5, "address": "UIT", "status": "active",
            "center_lon": 106.8028, "center_lat": 10.8702,
            "geom_json": {"type": "Polygon", "coordinates": [[[106.8, 10.87, 1.6]]]},
        }]
        fake_cur, fake_ctx = make_fake_db([sample_row])
        with patch("backend_api.main.get_db_cursor", fake_ctx):
            res = self.client.get("/api/layers/buildings?camera_distance_m=90&min_levels=3")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["metadata"]["requested_lod"], 3)
        self.assertIn("ST_AsGeoJSON", fake_cur.queries[0][0])

    def test_api_building_details_topology_and_join(self):
        bld = {
            "building_id": "BLD_001", "name": "Tòa nhà E", "building_type": "education",
            "levels": 5, "height_m": 21.0, "ground_elev_m": 1.6, "roof_type": "gabled",
            "max_lod": 3, "lod3_model_url": "/models/toa_nha_e_lod3.glb",
            "area_m2": 1240.5, "address": "UIT", "status": "active",
            "geom_json": {"type": "Polygon", "coordinates": []},
        }
        lods = [{"lod_level": 1}, {"lod_level": 2}, {"lod_level": 3}]
        faces = [
            {"face_id": 1, "surface_type": "GroundSurface", "area_m2": 1240.5, "geom_json": {"type": "Polygon", "coordinates": []}},
            {"face_id": 2, "surface_type": "RoofSurface", "area_m2": 1240.5, "geom_json": {"type": "Polygon", "coordinates": []}},
        ]
        access = [{"road_id": "RD_002", "road_name": "Đường trục Tòa E", "road_class": "secondary", "width_m": 9.0, "distance_m": 11.2, "access_type": "main_access"}]
        fake_cur, fake_ctx = make_fake_db([bld, lods, faces, access])
        with patch("backend_api.main.get_db_cursor", fake_ctx):
            res = self.client.get("/api/buildings/BLD_001/details")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(len(data["lod_levels"]), 3)
        self.assertEqual(len(data["topology_faces"]["features"]), 2)
        self.assertEqual(data["road_access"][0]["road_id"], "RD_002")

    def test_api_buffer_endpoint_postgis(self):
        buf_row = {"buffer_geom": {"type": "Polygon", "coordinates": [[[106.8, 10.87]]]}}
        tree_rows = [{
            "tree_id": "TR_001", "common_name": "Sao đen", "health_status": "good",
            "height_m": 12.5, "canopy_radius_m": 4.0, "distance_m": 18.5,
            "geom_json": {"type": "Point", "coordinates": [106.8025, 10.8699, 1.1]},
        }]
        bld_rows = []
        fake_cur, fake_ctx = make_fake_db([buf_row, tree_rows, bld_rows])
        with patch("backend_api.main.get_db_cursor", fake_ctx):
            res = self.client.get("/api/buffer?building_id=BLD_001&radius_m=50")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["summary"]["trees_count"], 1)
        self.assertIn("ST_DWithin", fake_cur.queries[1][0])

    def test_api_simulate_flood_and_shadow(self):
        flood_b = [{
            "building_id": "BLD_007", "name": "Nhà xe", "building_type": "utility",
            "height_m": 4.8, "ground_elev_m": 0.4, "flood_depth_m": 0.6,
            "flood_status": "ngap_sau", "geom_json": {"type": "Polygon", "coordinates": []},
        }]
        _, fake_ctx1 = make_fake_db([flood_b, [], []])
        with patch("backend_api.main.get_db_cursor", fake_ctx1):
            r_flood = self.client.get("/api/simulate/flood?water_level_m=1.0")
        self.assertEqual(r_flood.status_code, 200)
        self.assertEqual(r_flood.json()["summary"]["flooded_buildings"], 1)

        shadow_b = [{"building_id": "BLD_001", "name": "Tòa nhà E", "height_m": 21.0, "max_lod": 3}]
        _, fake_ctx2 = make_fake_db([shadow_b, []])
        with patch("backend_api.main.get_db_cursor", fake_ctx2):
            r_sh = self.client.get("/api/simulate/shadow?hour=15.5")
        self.assertEqual(r_sh.status_code, 200)
        self.assertGreater(r_sh.json()["buildings_shadows"][0]["shadow_length_m"], 0)


if __name__ == "__main__":
    unittest.main()
