# BÁO CÁO KỸ THUẬT PHẦN THÀNH VIÊN 2 (TV2)
## ĐỀ TÀI: MÔ HÌNH HÓA 3D NHÀ (LOD3), ĐƯỜNG, CÂY XANH; TRỰC QUAN HÓA, MÔ PHỎNG VÀ TRUY VẤN THUỘC TÍNH
**Môn học:** Hệ thống Thông tin Địa lý 3 chiều (IE402)  
**Vai trò TV2:** Thiết kế & Cài đặt Tầng 3 (PostgreSQL + PostGIS) và Tầng 2 (Logic Backend FastAPI)

---

## 1. CƠ SỞ LÝ THUYẾT & ĐỐI CHIẾU LỰA CHỌN MÔ HÌNH (THEO BÀI GIẢNG IE402)

### 1.1. Lựa chọn mô hình biểu diễn dữ liệu 3D (Chương 3, 5, 6)
Theo lý thuyết các mô hình B-Rep (Chương 3) và ma trận chọn mô hình (Chương 6, Slide 11), TV2 so sánh 4 mô hình B-Rep tiêu biểu để chọn cấu trúc lưu trữ phù hợp cho CSDL Tầng 3:

| Mô hình B-Rep | Ngữ nghĩa Face (`SurfaceType`) | Quan hệ Topology 2 chiều | Nhóm đối tượng (`Complex`) | Độ nặng dữ liệu | Đánh giá áp dụng vào đồ án |
|---|---|---|---|---|---|
| **SSM** | Không | Không đầy đủ | Không | Nhẹ | Thiếu phân loại mái/tường khi phân tích bóng đổ & cao độ. |
| **3D FDS** | Không (trung lập) | Đầy đủ | Không | Trung bình–Cao | Phức tạp khi chỉ cần truy vấn đô thị web. |
| **UDM** | Có đầy đủ (`Wall/Roof/Ground/Closure`) | Đầy đủ | Có (`Complex`) | Cao | Tốt cho công trình đơn lẻ chi tiết nhưng nặng cho toàn khu. |
| **SUDM (Đã chọn)** | **Có rút gọn (`Wall/Roof/Ground`)** | Rút gọn | Tùy chọn | **Trung bình (Tối ưu)** | **Cân bằng tốt nhất giữa ngữ nghĩa bề mặt và hiệu năng WebGIS.** |

- **Đối với Nhà / Công trình:** Kết hợp **SUDM** (lưu mặt `GroundSurface`, `WallSurface`, `RoofSurface` trong `building_faces`) với **Mô hình đa độ phân giải (Multi-resolution / CityGML LOD1–LOD3 — Chương 5)** và kỹ thuật **LOD switching** theo khoảng cách camera (`>400m` $\to$ LOD1, `150–400m` $\to$ LOD2, `<150m` $\to$ LOD3 `.glb`).
- **Đối với Đường giao thông:** Áp dụng mô hình mạng **Arc-Node** (Chương 3) tách `road_nodes` (nút giao lộ 3D) và `roads` (`from_node_id`, `to_node_id`).
- **Đối với 4 thành phần dữ liệu GIS 3D (Chương 7, Slide 7):** CSDL lưu đầy đủ cả **Hình học** (`GEOMETRY ...Z, 4326`), **Thuộc tính**, **Topology** (`building_faces`, `road_nodes`, `building_road_access`), và **Metadata** (hệ tọa độ `SRID=4326`, mức `max_lod`, ngưỡng khoảng cách LOD).

### 1.2. Lựa chọn hệ quản trị CSDL theo 5 tiêu chí (Chương 7, Slide 15–16)
| 5 tiêu chí | PostgreSQL + PostGIS (Đã chọn) | Oracle Spatial | SQL Server Spatial |
|---|---|---|---|
| 1. Hỗ trợ 3D | **Tốt** (`PolygonZ`, `LineStringZ`, `PointZ`, `PolyhedralSurface`) | Rất tốt (`SDO_GEOMETRY` 3D) | Hạn chế (chủ yếu 2D, `z` là thuộc tính) |
| 2. Hiệu năng & quy mô | Rất tốt quy mô khuôn viên/phường/quận, chỉ mục **R-Tree (`GiST`)** | Cực mạnh quy mô quốc gia | Tốt quy mô vừa hệ Microsoft |
| 3. Chi phí & bản quyền | **Miễn phí 100%**, mã nguồn mở (Neon/Supabase miễn phí) | Thương mại, chi phí rất cao | Thương mại |
| 4. Chuẩn OGC | **Đầy đủ** (`Simple Features`, `WKT/GeoJSON`, `ST_*`) | Đầy đủ | Phần lớn OGC 2D |
| 5. Năng lực đội ngũ | Dễ cài đặt, cộng đồng lớn, tích hợp mượt Python/FastAPI | Phức tạp, cần DBA chuyên sâu | Phụ thuộc .NET |

---

## 2. THIẾT KẾ CSDL 3 MỨC & CẤU TRÚC 8 BẢNG POSTGIS (TẦNG 3)

Tuân thủ nguyên tắc thiết kế từ trên xuống (Chương 7, Slide 5–6):
1. **Mức Quan niệm:** Xác định các thực thể (`ToaNha`, `MatCongTrinh`, `MucLOD`, `NutDuong`, `DoanDuong`, `LoaiCay`, `CayXanh`) và quan hệ (`ToaNha 1–N MatCongTrinh`, `ToaNha 1–N MucLOD`, `ToaNha N–N DoanDuong`, `NutDuong 1–N DoanDuong`, `LoaiCay 1–N CayXanh`).
2. **Mức Logic (8 bảng chuẩn hóa):**
   - **3 bảng lớp đối tượng 3D chính (`GEOMETRY ...Z, 4326`):** `buildings`, `roads`, `trees`.
   - **1 bảng đa mức LOD:** `building_lod`.
   - **2 bảng Topology:** `building_faces` (SUDM 3D) và `road_nodes` (Arc-Node).
   - **1 bảng nối N–N & 1 bảng danh mục:** `building_road_access` (tòa nhà tiếp giáp đường) và `tree_species` (danh mục loài cây).
3. **Mức Vật lý (`database/schema_postgis.sql`):** Tạo bằng PostgreSQL + PostGIS 3.6 với **5 chỉ mục không gian R-Tree (`USING GIST`)** trên `buildings(geom)`, `building_faces(geom)`, `road_nodes(geom)`, `roads(geom)`, `trees(geom)`.

---

## 3. TẦNG 2 LOGIC (FASTAPI) — CÁC MODULE & PHÉP TOÁN KHÔNG GIAN

1. **Điều phối LOD (`backend_api/services/lod_service.py`):**
   - `GET /api/layers/buildings`: nhận `camera_distance_m`, tự động áp dụng **LOD switching** (Chương 5, Slide 22): giản lược hình học (`ST_SimplifyPreserveTopology`) ở LOD1, trả cấu trúc mái ở LOD2 và trả `active_model_url` (`.glb`) ở LOD3.
   - `GET /api/buildings/{building_id}/details`: truy vấn đa bảng trả thông tin công trình + `building_lod` + các mặt Topology SUDM (`building_faces`) + đường tiếp cận (`building_road_access`).
2. **Truy vấn thuộc tính & Buffer (`backend_api/services/query_service.py`):**
   - Thực thi lọc đa điều kiện (`building_type`, `min_levels`, `road_class`, `min_width`, `health_status`).
   - `GET /api/buffer`: Sử dụng **`ST_DWithin(geom::geography, ..., radius_m)`** (tận dụng chỉ mục R-Tree/GiST) kết hợp **`ST_Buffer`** trên PostGIS (tính theo mét địa lý chuẩn Chương 8) để tìm cây xanh và tòa nhà lân cận.
3. **Mô phỏng 3D (`backend_api/services/simulation_service.py`):**
   - **Mô phỏng ngập lụt (`GET /api/simulate/flood` — theo Case 2 Chương 6):** Áp dụng mô hình **Snapshot** theo `water_level_m`, truy vấn đối chiếu cao độ Z (`ground_elev_m`, `elev_m`, `ST_Z(geom)`) phân loại `an_toan` / `ngap_nhe` / `ngap_sau` (nhận diện tuyến đường ngập $\ge 30\text{ cm}$).
   - **Mô phỏng bóng đổ (`GET /api/simulate/shadow` — theo Case 1 Chương 6):** Sử dụng chiều cao khối LOD1–LOD2 tính góc cao mặt trời (*altitude*), góc phương vị (*azimuth*) và chiều dài bóng $L = H / \tan(\alpha)$ theo giờ `06:00–18:00`.

---

## 4. KẾT QUẢ THỰC NGHIỆM & KIỂM THỬ THỰC TẾ TRÊN NEON POSTGIS 3.6

- **Kết quả nạp dữ liệu Tầng 3 (`database/init_db.py`):**
  - `buildings`: **8** công trình (`13,661.35 m²`, gồm 2 công trình LOD3) | `building_lod`: **17** | `building_faces` (Topology SUDM): **48** mặt
  - `road_nodes` (Topology Arc-Node): **10** nút | `roads`: **5** tuyến (`952.58 m`) | `building_road_access` (N–N): **29** liên kết
  - `tree_species`: **9** loài | `trees`: **18** cây xanh (12 tốt, 2 trung bình, 3 cần cắt tỉa, 1 yếu)
- **Kết quả kiểm thử API Tầng 2 (`http://127.0.0.1:8000/docs`):**
  - `GET /api/health` $\to$ `200 OK` (`PostGIS 3.6 USE_GEOS=1 USE_PROJ=1 USE_STATS=1`)
  - `GET /api/buffer?building_id=BLD_001&radius_m=50` $\to$ tìm thấy **12 cây xanh** và **5 tòa nhà** trong bán kính 50 m.
  - `GET /api/simulate/flood?water_level_m=1.0` $\to$ ngập **4/8 tòa nhà**, **3/5 đoạn đường**, **9/18 cây xanh**.
  - `GET /api/simulate/shadow?hour=15.5` $\to$ góc cao nắng `49.44°`, hướng bóng `52.5°`, bóng đổ Tòa nhà E (`21.0 m`) dài **`17.97 m`**.
  - Bộ unit test `tests/test_api_tv2.py`: **7/7 test case PASS (`OK`)**.
