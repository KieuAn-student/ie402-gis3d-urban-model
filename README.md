# IE402 — Hệ thống Mô hình hóa 3D Đô thị (Nhà LOD3, Đường, Cây xanh)

Dự án đồ án môn **Hệ thống Thông tin Địa lý 3 chiều (IE402)** xây dựng theo **kiến trúc 3 tầng**:
- **Tầng 1 (TV3):** Giao diện WebGIS xoay 3D, điều khiển LOD switching và mô phỏng bóng đổ / ngập 3D (`frontend_3d/`).
- **Tầng 2 (TV2):** Backend REST API bằng **FastAPI** (`backend_api/`) xử lý LOD1–LOD3, truy vấn thuộc tính, Buffer (`ST_DWithin`) và mô phỏng 3D.
- **Tầng 3 (TV2):** Hệ CSDL **PostgreSQL + PostGIS** gồm **8 bảng chuẩn** (`buildings`, `building_lod`, `building_faces` [SUDM], `road_nodes` [Arc-Node], `roads`, `building_road_access` [N–N], `tree_species`, `trees`) kèm chỉ mục không gian `GIST`.
- **Dữ liệu & Mô hình 3D (TV1):** Bộ dữ liệu GIS 3 lớp và mô hình tòa nhà **LOD3** / cây xanh 3D (`.glb`).

## Hướng dẫn nhanh cho thành viên trong nhóm
1. Cài thư viện:
   ```powershell
   pip install -r requirements.txt
   ```
2. Xin trưởng nhóm / TV2 file `.env` (chứa `DATABASE_URL` kết nối PostGIS dùng chung) và đặt tại thư mục gốc dự án *(không commit `.env` lên GitHub)*.
3. Khởi chạy API Tầng 2 (xem tài liệu Swagger tại `http://127.0.0.1:8000/docs`):
   ```powershell
   python -m uvicorn backend_api.main:app --reload --port 8000
   ```
4. Xem hướng dẫn chi tiết cho **TV2** tại [README_TV2.md](./README_TV2.md), [REPORT_TV2.md](./REPORT_TV2.md) và hướng dẫn tích hợp API cho **TV3** tại [API_CONTRACT_FOR_TV3.md](./API_CONTRACT_FOR_TV3.md).
