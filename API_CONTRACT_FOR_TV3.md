# Tài liệu API (Tầng 2 Logic) gửi cho Thành viên 3 (WebGIS xoay 3D)

## 1. Cách TV3 chạy API trên máy (hoặc kết nối)
- **Cách A (Chạy tại máy TV3):** Clone repo về, xin TV2 file `.env` bỏ vào thư mục gốc `gis3d_project/`, nhấp đúp `run_api.bat` $\rightarrow$ Base URL là `http://127.0.0.1:8000`.
- **Cách B (Dùng link online nếu deploy / LAN):** Đổi `API_BASE` trong JS sang link Render hoặc IP của TV2 (`http://<IP>:8000`).
- **Tài liệu tương tác (Swagger UI):** Mở `http://127.0.0.1:8000/docs` để bấm thử trực tiếp từng API.

---

## 2. Danh sách API chính để TV3 tích hợp

| Mục đích trên Giao diện 3D | Method & Endpoint | Tham số chính |
|---|---|---|
| Kiểm tra DB sống | `GET /api/health` | Không |
| Lấy Nhà 3D & **tự đổi LOD** | `GET /api/layers/buildings` | `camera_distance_m`, `lod` (1/2/3), `building_type`, `min_levels`, `search` |
| Xem chi tiết + **Topology SUDM + Đường tiếp cận** | `GET /api/buildings/{building_id}/details` | `building_id` (VD: `BLD_001`) |
| Lấy Đường 3D (kèm nút Arc-Node) | `GET /api/layers/roads` | `road_class`, `min_width`, `search` |
| Lấy Cây xanh 3D | `GET /api/layers/trees` | `health_status`, `common_name`, `min_height`, `search` |
| **Truy vấn Buffer (PostGIS `ST_DWithin`)** | `GET /api/buffer` | `radius_m`, và 1 trong 3: `building_id` / `road_id` / (`lon`, `lat`) |
| **Mô phỏng ngập 3D** | `GET /api/simulate/flood` | `water_level_m` (VD: `1.0`) |
| **Mô phỏng bóng đổ theo giờ** | `GET /api/simulate/shadow` | `hour` (`6.0` đến `18.0`, VD: `15.5`) |
| Thống kê nhanh | `GET /api/stats` | Không |

---

## 3. Code JavaScript mẫu cho TV3 copy vào WebGIS 3D

```javascript
const API_BASE = "http://127.0.0.1:8000";

// 1. Tải lớp Nhà theo khoảng cách camera (LOD1 / LOD2 / LOD3)
async function loadBuildings(cameraDistanceMeters) {
  const res = await fetch(`${API_BASE}/api/layers/buildings?camera_distance_m=${cameraDistanceMeters}`);
  const geojson = await res.json();
  // geojson.features[i].properties.active_lod -> 1, 2 hoặc 3
  // Nếu active_lod === 3 -> nạp file .glb từ properties.active_model_url
  return geojson;
}

// 2. Lấy chi tiết tòa nhà khi click (Popup + Topology SUDM + Đường tiếp cận)
async function loadBuildingDetail(buildingId) {
  const res = await fetch(`${API_BASE}/api/buildings/${buildingId}/details`);
  return await res.json();
}

// 3. Truy vấn Buffer 50m quanh tòa nhà
async function runBuffer(buildingId, radiusM = 50) {
  const res = await fetch(`${API_BASE}/api/buffer?building_id=${buildingId}&radius_m=${radiusM}`);
  const data = await res.json();
  // data.buffer_polygon -> vẽ vòng đệm; data.trees -> highlight cây trong vùng đệm
  return data;
}

// 4. Mô phỏng ngập 3D & Bóng đổ
async function runFloodSim(waterLevelM) {
  return await (await fetch(`${API_BASE}/api/simulate/flood?water_level_m=${waterLevelM}`)).json();
}
async function runShadowSim(hour) {
  return await (await fetch(`${API_BASE}/api/simulate/shadow?hour=${hour}`)).json();
}
```
