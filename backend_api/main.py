# -*- coding: utf-8 -*-
"""
TẦNG 2 (BUSINESS LOGIC LAYER) - FASTAPI APPLICATION
Kết nối PostgreSQL + PostGIS (8 bảng chuẩn IE402) phục vụ WebGIS xoay 3D (Tầng 1).
"""

from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend_api.db import get_db_cursor
from backend_api.services.lod_service import get_buildings_with_lod
from backend_api.services.query_service import (
    get_roads,
    get_trees,
    get_building_details,
    spatial_buffer_query,
    get_system_stats,
)
from backend_api.services.simulation_service import simulate_flood, simulate_shadow

app = FastAPI(
    title="WebGIS 3D API (Tầng 2 Logic - PostgreSQL + PostGIS)",
    description="API xử lý LOD1-LOD3, Topology UDM/Road Nodes, Buffer ST_DWithin và mô phỏng 3D.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["Hệ thống"])
def health_check():
    """Kiểm tra kết nối Tầng 2 -> Tầng 3 (PostgreSQL + PostGIS)."""
    with get_db_cursor() as cur:
        cur.execute("SELECT version() AS pg_version, PostGIS_Version() AS postgis_version;")
        info = dict(cur.fetchone())
    return {"status": "ok", "tier_2": "FastAPI", "tier_3": info}


@app.get("/api/layers/buildings", tags=["Lớp dữ liệu 3D & LOD"])
def api_get_buildings(
    camera_distance_m: Optional[float] = Query(None, ge=0, description="Khoảng cách camera (m) để tự động chọn LOD1/LOD2/LOD3"),
    lod: Optional[int] = Query(None, ge=1, le=3, description="Ép mức LOD cố định (1, 2 hoặc 3)"),
    building_type: Optional[str] = Query(None, description="Loại công trình (education, residential, commercial, public, utility)"),
    min_levels: Optional[int] = Query(None, ge=1, description="Số tầng tối thiểu"),
    min_height: Optional[float] = Query(None, ge=0, description="Chiều cao tối thiểu (m)"),
    search: Optional[str] = Query(None, description="Từ khóa tên hoặc mã tòa nhà"),
):
    with get_db_cursor() as cur:
        return get_buildings_with_lod(
            cur,
            camera_distance_m=camera_distance_m,
            forced_lod=lod,
            building_type=building_type,
            min_levels=min_levels,
            min_height=min_height,
            search=search,
        )


@app.get("/api/buildings/{building_id}/details", tags=["Lớp dữ liệu 3D & LOD"])
def api_building_details(building_id: str):
    """Lấy chi tiết tòa nhà kèm các mức LOD, các mặt Topology UDM (building_faces) và đường tiếp cận."""
    try:
        with get_db_cursor() as cur:
            return get_building_details(cur, building_id)
    except ValueError as ex:
        raise HTTPException(status_code=404, detail=str(ex))


@app.get("/api/layers/roads", tags=["Lớp dữ liệu 3D & LOD"])
def api_get_roads(
    road_class: Optional[str] = Query(None, description="Cấp đường (primary, secondary, residential, internal, footway)"),
    min_width: Optional[float] = Query(None, ge=0, description="Bề rộng mặt đường tối thiểu (m)"),
    search: Optional[str] = Query(None, description="Từ khóa tên hoặc mã đường"),
):
    with get_db_cursor() as cur:
        return get_roads(cur, road_class=road_class, min_width=min_width, search=search)


@app.get("/api/layers/trees", tags=["Lớp dữ liệu 3D & LOD"])
def api_get_trees(
    health_status: Optional[str] = Query(None, description="Tình trạng cây (good, fair, needs_pruning, poor)"),
    common_name: Optional[str] = Query(None, description="Tên loài cây"),
    min_height: Optional[float] = Query(None, ge=0, description="Chiều cao cây tối thiểu (m)"),
    search: Optional[str] = Query(None, description="Từ khóa tên loài hoặc mã cây"),
):
    with get_db_cursor() as cur:
        return get_trees(cur, health_status=health_status, common_name=common_name, min_height=min_height, search=search)


@app.get("/api/buffer", tags=["Truy vấn Không gian (PostGIS)"])
def api_spatial_buffer(
    radius_m: float = Query(50.0, gt=0, le=5000, description="Bán kính vùng đệm (mét)"),
    building_id: Optional[str] = Query(None, description="Mã tòa nhà làm tâm Buffer (VD: BLD_001)"),
    road_id: Optional[str] = Query(None, description="Mã đoạn đường làm tâm Buffer (VD: RD_001)"),
    lon: Optional[float] = Query(None, description="Kinh độ tâm Buffer"),
    lat: Optional[float] = Query(None, description="Vĩ độ tâm Buffer"),
):
    try:
        with get_db_cursor() as cur:
            return spatial_buffer_query(cur, radius_m=radius_m, building_id=building_id, road_id=road_id, lon=lon, lat=lat)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@app.get("/api/simulate/flood", tags=["Mô phỏng 3D"])
def api_simulate_flood(
    water_level_m: float = Query(1.0, ge=0.0, le=10.0, description="Mực nước ngập giả định (m)"),
):
    with get_db_cursor() as cur:
        return simulate_flood(cur, water_level_m=water_level_m)


@app.get("/api/simulate/shadow", tags=["Mô phỏng 3D"])
def api_simulate_shadow(
    hour: float = Query(15.0, ge=6.0, le=18.0, description="Giờ trong ngày (6.0 đến 18.0)"),
):
    with get_db_cursor() as cur:
        return simulate_shadow(cur, hour=hour)


@app.get("/api/stats", tags=["Thống kê"])
def api_stats():
    with get_db_cursor() as cur:
        return get_system_stats(cur)
