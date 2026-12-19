# Phần thực hiện của Thành viên 2 (TV2) — PostgreSQL + PostGIS (8 Bảng) & Tầng 2 FastAPI

## 1. Cấu trúc Tầng 3: 8 bảng PostgreSQL + PostGIS (`database/schema_postgis.sql`)
- **3 lớp hình học 3D chính (`GEOMETRY 3D` + chỉ mục `GIST`):**
  1. `buildings` (`PolygonZ`, EPSG:4326)
  2. `roads` (`LineStringZ`, EPSG:4326)
  3. `trees` (`PointZ`, EPSG:4326)
- **1 bảng đa mức LOD:**
  4. `building_lod` (quan hệ `1–N` với `buildings`: LOD1, LOD2, LOD3 `.glb`)
- **2 bảng Topology:**
  5. `building_faces` (Topology 3D theo mô hình **UDM Chương 7**: `GroundSurface`, `WallSurface`, `RoofSurface` + `GIST`)
  6. `road_nodes` (Topology mạng đường: các nút giao lộ `PointZ` liên kết `from_node_id / to_node_id` trên `roads`)
- **1 bảng nối N–N & 1 bảng danh mục chuẩn hóa:**
  7. `building_road_access` (nối `buildings <-> roads` tự động bằng `ST_DWithin`)
  8. `tree_species` (danh mục loài cây, tên khoa học, mẫu `.glb`)

## 2. Cách kết nối PostGIS thật (Neon / Supabase miễn phí — 2 phút)
1. Vào **https://neon.tech** (hoặc **https://supabase.com**) đăng nhập GitHub/Google, tạo 1 project miễn phí (chọn khu vực Singapore).
2. Copy chuỗi **Connection String** (dạng `postgresql://...`), copy `.env.example` thành `.env` rồi dán vào dòng `DATABASE_URL=...`.
3. Chạy khởi tạo 8 bảng PostGIS + nạp dữ liệu:
   ```powershell
   cd D:\gis3d_project
   .\run_init_db.bat
   ```
4. Chạy API Tầng 2 tại **http://127.0.0.1:8000/docs**:
   ```powershell
   .\run_api.bat
   ```
