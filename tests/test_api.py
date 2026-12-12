def register_and_login(client, username: str, password: str = "secret123") -> dict:
    """輔助函式（不以 test_ 開頭）：註冊帳號並登入取得 Bearer Token 標頭"""
    client.post("/auth/register", json={"username": username, "password": password})
    login_res = client.post(
        "/auth/login",
        data={"username": username, "password": password},
    )
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ==================== 認證測試（4 個） ====================


def test_register_success(client):
    """(1) 註冊成功回傳 201，且回傳內容不含密碼欄位"""
    res = client.post(
        "/auth/register",
        json={"username": "trader01", "password": "secret123"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["username"] == "trader01"
    assert "hashed_password" not in data
    assert "password" not in data


def test_register_duplicate(client):
    """(2) 重複帳號註冊回傳 400"""
    payload = {"username": "trader01", "password": "secret123"}
    first = client.post("/auth/register", json=payload)
    assert first.status_code == 201

    second = client.post("/auth/register", json=payload)
    assert second.status_code == 400


def test_login_wrong_password(client):
    """(3) 錯誤密碼登入回傳 401"""
    client.post(
        "/auth/register",
        json={"username": "trader01", "password": "secret123"},
    )
    res = client.post(
        "/auth/login",
        data={"username": "trader01", "password": "wrong_password"},
    )
    assert res.status_code == 401


def test_me_unauthorized(client):
    """(4) 未帶 Token 查詢 /auth/me 回傳 401"""
    res = client.get("/auth/me")
    assert res.status_code == 401


# ==================== 商品、分頁、搜尋與排序測試（10 個） ====================


def test_create_product_success(client):
    """(5) 新增商品成功回傳 201（product_repo 會將名稱轉小寫儲存）"""
    headers = register_and_login(client, "admin01")
    res = client.post(
        "/products/",
        json={"name": "MacBook Pro", "price": 50000, "stock": 10},
        headers=headers,
    )
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "macbook pro"
    assert data["price"] == 50000
    assert data["stock"] == 10


def test_create_product_negative_price(client):
    """(6) 新增負數價格被 Pydantic 擋下回傳 422"""
    headers = register_and_login(client, "admin01")
    res = client.post(
        "/products/",
        json={"name": "Invalid Item", "price": -100, "stock": 5},
        headers=headers,
    )
    assert res.status_code == 422


def test_get_nonexistent_product(client):
    """(7) 查詢不存在的商品名稱回傳 404"""
    res = client.get("/products/nonexistent_product")
    assert res.status_code == 404


def test_product_pagination(client):
    """(8) 驗證商品標準分頁（total / total_pages / items 與切片）與 422 邊界防護"""
    headers = register_and_login(client, "admin01")
    for i in range(1, 6):
        create_res = client.post(
            "/products/",
            json={"name": f"item_{i}", "price": i * 100, "stock": 10},
            headers=headers,
        )
        assert create_res.status_code == 201

    res = client.get("/products/?page=2&size=2")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 5
    assert data["page"] == 2
    assert data["size"] == 2
    assert data["total_pages"] == 3
    assert len(data["items"]) == 2
    assert [item["name"] for item in data["items"]] == ["item_3", "item_4"]

    # 超出 size 上限 (le=100) 與非法頁碼 (ge=1) 皆由 FastAPI 自動回傳 422
    assert client.get("/products/?size=500").status_code == 422
    assert client.get("/products/?page=0").status_code == 422


def test_product_pagination_page2_size5_boundary(client):
    """(9) 驗證 page=2&size=5 分頁邊界：共 8 筆時第 2 頁回傳 3 筆"""
    headers = register_and_login(client, "admin01")
    for i in range(1, 9):
        res = client.post(
            "/products/",
            json={"name": f"prod_{i:02d}", "price": i * 100, "stock": 10},
            headers=headers,
        )
        assert res.status_code == 201

    res = client.get("/products/?page=2&size=5")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 8
    assert data["page"] == 2
    assert data["size"] == 5
    assert data["total_pages"] == 2
    assert len(data["items"]) == 3
    assert [item["name"] for item in data["items"]] == [
        "prod_06",
        "prod_07",
        "prod_08",
    ]


def test_product_pagination_with_filter(client):
    """(10) 驗證有條件篩選時，total 與 total_pages 必須依篩選後的總數計算"""
    headers = register_and_login(client, "admin01")
    for i in range(1, 6):
        client.post(
            "/products/",
            json={"name": f"item_{i}", "price": i * 100, "stock": 10},
            headers=headers,
        )

    # 價格 <= 300 共有 3 筆，每頁 2 筆 -> 共 2 頁，第 2 頁只有 item_3
    res = client.get("/products/?max_price=300&page=2&size=2")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 3
    assert data["total_pages"] == 2
    assert len(data["items"]) == 1
    assert data["items"][0]["name"] == "item_3"


def test_product_search_and_sort(client):
    """(11) 驗證不分大小寫搜尋（search）與白名單雙向排序（sort_by + order）"""
    headers = register_and_login(client, "admin01")
    sample_products = [
        {"name": "MacBook Pro", "price": 50000, "stock": 5},
        {"name": "iPad Pro", "price": 30000, "stock": 8},
        {"name": "AirPods Pro", "price": 7000, "stock": 20},
        {"name": "iPhone 17", "price": 35000, "stock": 12},
    ]
    for prod in sample_products:
        res = client.post("/products/", json=prod, headers=headers)
        assert res.status_code == 201

    # 搜尋含 pro 的商品並依價格由高到低排序（排除 iPhone 17）
    res_desc = client.get("/products/?search=pro&sort_by=price&order=desc")
    assert res_desc.status_code == 200
    data_desc = res_desc.json()
    assert data_desc["total"] == 3
    assert [item["name"] for item in data_desc["items"]] == [
        "macbook pro",
        "ipad pro",
        "airpods pro",
    ]
    assert [item["price"] for item in data_desc["items"]] == [50000, 30000, 7000]

    # 驗證 sort_by=price&order=asc 升冪排序
    res_price_asc = client.get("/products/?search=pro&sort_by=price&order=asc")
    assert res_price_asc.status_code == 200
    assert [item["price"] for item in res_price_asc.json()["items"]] == [
        7000,
        30000,
        50000,
    ]

    # 大寫關鍵字 search=PRO 仍可命中，並依庫存由小到大排序
    res_asc = client.get("/products/?search=PRO&sort_by=stock&order=asc")
    assert res_asc.status_code == 200
    assert [item["stock"] for item in res_asc.json()["items"]] == [5, 8, 20]


def test_product_invalid_sort_rejected(client):
    """(12) 傳入非白名單排序欄位（如 password）或方向時回傳 422"""
    res_col = client.get("/products/?sort_by=password")
    assert res_col.status_code == 422

    res_dir = client.get("/products/?order=random_dir")
    assert res_dir.status_code == 422


def test_product_price_range_and_zero_min_price(client):
    """(13) 驗證 min_price=0 不會被當成 falsy 忽略，且價格區間過濾正常"""
    headers = register_and_login(client, "admin01")
    for name, price in [("item_a", 100), ("item_b", 500), ("item_c", 1000)]:
        client.post(
            "/products/",
            json={"name": name, "price": price, "stock": 5},
            headers=headers,
        )

    res = client.get("/products/?min_price=0&max_price=500")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2
    assert [item["name"] for item in data["items"]] == ["item_a", "item_b"]


def test_product_combined_filters_intersection(client):
    """(14) 同時帶 search、min_price 與 max_price，確認只回傳三條件交集資料"""
    headers = register_and_login(client, "admin01")
    catalog = [
        {"name": "Pro Cable", "price": 500, "stock": 10},
        {"name": "Pro Keyboard", "price": 3000, "stock": 10},
        {"name": "Pro Monitor", "price": 15000, "stock": 10},
        {"name": "Basic Keyboard", "price": 2500, "stock": 10},
    ]
    for item in catalog:
        assert client.post("/products/", json=item, headers=headers).status_code == 201

    # 交集條件：名稱含 pro 且 1000 <= price <= 5000 -> 只應命中 Pro Keyboard
    res = client.get("/products/?search=pro&min_price=1000&max_price=5000")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["name"] == "pro keyboard"

    # 帶 min_price=0 搭配 search=pro 與 max_price=4000 -> 命中 Pro Cable 與 Pro Keyboard
    res_zero = client.get(
        "/products/?search=pro&min_price=0&max_price=4000&sort_by=price&order=asc"
    )
    assert res_zero.status_code == 200
    data_zero = res_zero.json()
    assert data_zero["total"] == 2
    assert [item["name"] for item in data_zero["items"]] == [
        "pro cable",
        "pro keyboard",
    ]


# ==================== 訂單與資料隔離測試（5 個） ====================


def test_create_order_unauthorized(client):
    """(15) 未帶 Token 下單回傳 401"""
    res = client.post(
        "/orders",
        json={"product_name": "MacBook Pro", "qty": 1},
    )
    assert res.status_code == 401


def test_create_order_success_and_stock_deducted(client):
    """(16) 登入帶 Token 下單成功回傳 201，且商品庫存確實扣除"""
    headers = register_and_login(client, "buyer01")
    client.post(
        "/products/",
        json={"name": "iPhone 17", "price": 30000, "stock": 10},
        headers=headers,
    )

    order_res = client.post(
        "/orders",
        json={"product_name": "iPhone 17", "qty": 3},
        headers=headers,
    )
    assert order_res.status_code == 201

    check_prod = client.get("/products/iPhone 17")
    assert check_prod.status_code == 200
    assert check_prod.json()["stock"] == 7


def test_create_order_exceed_stock(client):
    """(17) 下單數量超過庫存回傳 400，且庫存維持不變"""
    headers = register_and_login(client, "buyer01")
    client.post(
        "/products/",
        json={"name": "AirPods", "price": 5000, "stock": 5},
        headers=headers,
    )

    order_res = client.post(
        "/orders",
        json={"product_name": "AirPods", "qty": 99},
        headers=headers,
    )
    assert order_res.status_code == 400

    check_prod = client.get("/products/AirPods")
    assert check_prod.status_code == 200
    assert check_prod.json()["stock"] == 5


def test_order_isolation_between_users(client):
    """(18) 會員 A 下單後，會員 B 查詢個人訂單（GET /orders）看不到會員 A 的資料"""
    headers_a = register_and_login(client, "user_a")
    client.post(
        "/products/",
        json={"name": "Switch 2", "price": 12000, "stock": 10},
        headers=headers_a,
    )
    order_a = client.post(
        "/orders",
        json={"product_name": "Switch 2", "qty": 2},
        headers=headers_a,
    )
    assert order_a.status_code == 201

    headers_b = register_and_login(client, "user_b")
    orders_b = client.get("/orders", headers=headers_b)
    assert orders_b.status_code == 200
    assert orders_b.json() == []


def test_orders_cursor_pagination_and_filter(client):
    """(19) 驗證 /orders/me 的 Cursor 分頁、見底邊界、金額篩選與資料隔離"""
    headers = register_and_login(client, "cursor_buyer")
    prod_res = client.post(
        "/products/",
        json={"name": "CursorTestItem", "price": 100, "stock": 20},
        headers=headers,
    )
    assert prod_res.status_code == 201

    for qty in [1, 2, 5]:  # total_price 分別為 100, 200, 500
        res = client.post(
            "/orders",
            json={"product_name": "CursorTestItem", "qty": qty},
            headers=headers,
        )
        assert res.status_code == 201

    # 第一頁：不帶 cursor，limit=2（應回傳最新 2 筆，has_more=True）
    page1 = client.get("/orders/me?limit=2", headers=headers)
    assert page1.status_code == 200
    data1 = page1.json()
    assert len(data1["items"]) == 2
    assert data1["has_more"] is True
    assert data1["next_cursor"] == data1["items"][-1]["id"]
    assert data1["items"][0]["id"] > data1["items"][1]["id"]

    # 第二頁（最後一頁）：帶入 next_cursor（應回傳剩餘 1 筆，不重複且見底）
    cursor = data1["next_cursor"]
    page2 = client.get(f"/orders/me?limit=2&cursor={cursor}", headers=headers)
    assert page2.status_code == 200
    data2 = page2.json()
    assert len(data2["items"]) == 1
    assert data2["items"][0]["id"] < cursor
    assert data2["has_more"] is False
    assert data2["next_cursor"] is None

    # 金額篩選：min_amount=300（應只剩 500 元那筆）
    filtered = client.get("/orders/me?min_amount=300", headers=headers)
    assert filtered.status_code == 200
    filtered_data = filtered.json()
    assert len(filtered_data["items"]) == 1
    assert filtered_data["items"][0]["total_price"] == 500
    assert filtered_data["has_more"] is False
    assert filtered_data["next_cursor"] is None

    # 邊界參數驗證與跨帳號隔離
    assert client.get("/orders/me?limit=51", headers=headers).status_code == 422
    other_headers = register_and_login(client, "other_buyer")
    other_res = client.get("/orders/me", headers=other_headers)
    assert other_res.status_code == 200
    assert other_res.json() == {"items": [], "next_cursor": None, "has_more": False}
