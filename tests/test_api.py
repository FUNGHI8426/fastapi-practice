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


# ==================== 商品與分頁測試（5 個） ====================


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
    """(8) 驗證商品標準分頁（total / total_pages / items 切片順序）與 422 邊界阻擋"""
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

    # 超出 size 上限 (le=100) 與非法頁碼 (ge=1) 應由 FastAPI 自動回傳 422
    assert client.get("/products/?size=500").status_code == 422
    assert client.get("/products/?page=0").status_code == 422


def test_product_pagination_with_filter(client):
    """(9) 驗證條件篩選時，total 與 total_pages 必須依據篩選後筆數計算"""
    headers = register_and_login(client, "admin01")
    for i in range(1, 6):
        client.post(
            "/products/",
            json={"name": f"item_{i}", "price": i * 100, "stock": 10},
            headers=headers,
        )

    # 價格 <= 300 共有 3 筆，每頁 2 筆 -> 共 2 頁，第 2 頁應只剩 item_3
    res = client.get("/products/?max_price=300&page=2&size=2")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 3
    assert data["total_pages"] == 2
    assert len(data["items"]) == 1
    assert data["items"][0]["name"] == "item_3"


# ==================== 訂單與資料隔離測試（4 個） ====================


def test_create_order_unauthorized(client):
    """(10) 未帶 Token 下單回傳 401"""
    res = client.post(
        "/orders",
        json={"product_name": "MacBook Pro", "qty": 1},
    )
    assert res.status_code == 401


def test_create_order_success_and_stock_deducted(client):
    """(11) 登入帶 Token 下單成功回傳 201，且商品庫存確實扣除"""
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
    """(12) 下單數量超過庫存回傳 400，且庫存維持不變"""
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
    """(13) 會員 A 下單後，會員 B 查詢個人訂單（GET /orders）看不到會員 A 的資料"""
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