# FastAPI Inventory Management API (`fastapi-practice`)

基於 Python 與 FastAPI 開發的簡易商品庫存管理 RESTful API 練習專案，支援 JSON 本地資料持久化、Pydantic 資料驗證、多條件篩選與庫存總覽統計。

## 技術棧
- **語言**：Python 3
- **框架**：FastAPI + Uvicorn
- **資料驗證**：Pydantic (`BaseModel`, `Field`)
- **資料儲存**：JSON (`inventory.json`)

## 快速啟動

```bash
# 1. 啟動虛擬環境 (Windows PowerShell)
.\venv\Scripts\Activate.ps1

# 2. 安裝相依套件
pip install -r requirements.txt

# 3. 啟動開發伺服器
uvicorn main:app --reload
```

啟動後前往 `http://127.0.0.1:8000/docs` 即可使用 Swagger UI 互動式測試所有 API。

## 已完成 API 路由清單

| 方法 | 路徑 | 功能說明 | 狀態碼 |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | 伺服器健康檢查與歡迎訊息 | `200` |
| `GET` | `/products` | 取得全部商品，支援價格上限與庫存篩選 | `200` |
| `GET` | `/products/summary` | 取得全店商品種類數、庫存總件數與總價值統計 | `200` |
| `GET` | `/products/{product_name}` | 依商品名稱查詢單一商品明細（不分大小寫） | `200` / `404` |
| `GET` | `/quote` | 計算指定商品與購買數量的報價總金額 | `200` / `400` / `404` |
| `POST` | `/products` | 新增商品並寫入 `inventory.json`（含欄位與重複檢查） | `201` / `400` / `422` |