import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import RefreshToken, User


def register_and_login(client, username: str, password: str = "secret123") -> dict:
    """輔助函式（不以 test_ 開頭）：註冊一般會員並登入取得 Bearer Token 標頭"""
    client.post("/auth/register", json={"username": username, "password": password})
    login_res = client.post(
        "/auth/login",
        data={"username": username, "password": password},
    )
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def register_admin_and_login(
    client, db, username: str = "admin01", password: str = "secret123"
) -> dict:
    """輔助函式：註冊帳號後透過測試 DB Session 將角色設為 admin，再登入取得 Token"""
    reg_res = client.post(
        "/auth/register",
        json={"username": username, "password": password},
    )
    assert reg_res.status_code == 201

    user = db.scalars(select(User).where(User.username == username)).first()
    assert user is not None
    user.role = "admin"
    db.commit()

    login_res = client.post(
        "/auth/login",
        data={"username": username, "password": password},
    )
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ==================== 認證測試（4 支） ====================


def test_register_success(client):
    """(1) 註冊成功回傳 201，預設角色為 user 且回傳內容不含密碼欄位"""
    res = client.post(
        "/auth/register",
        json={"username": "trader01", "password": "secret123"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["username"] == "trader01"
    assert data["role"] == "user"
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


# ==================== 商品、分頁、搜尋與排序測試（10 支） ====================


def test_create_product_success(client, db):
    """(5) 管理員新增商品成功回傳 201（product_repo 會將名稱轉小寫儲存）"""
    headers = register_admin_and_login(client, db, "admin01")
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


def test_create_product_negative_price(client, db):
    """(6) 管理員新增負數價格被 Pydantic 攔下回傳 422"""
    headers = register_admin_and_login(client, db, "admin01")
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


def test_product_pagination(client, db):
    """(8) 驗證商品標準分頁（total / total_pages / items 與切片）及 422 邊界防護"""
    headers = register_admin_and_login(client, db, "admin01")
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

    assert client.get("/products/?size=500").status_code == 422
    assert client.get("/products/?page=0").status_code == 422


def test_product_pagination_page2_size5_boundary(client, db):
    """(9) 驗證 page=2&size=5 分頁邊界：共 8 筆時第 2 頁回傳 3 筆"""
    headers = register_admin_and_login(client, db, "admin01")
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


def test_product_pagination_with_filter(client, db):
    """(10) 驗證帶條件篩選時，total 與 total_pages 必須依篩選後的總數計算"""
    headers = register_admin_and_login(client, db, "admin01")
    for i in range(1, 6):
        client.post(
            "/products/",
            json={"name": f"item_{i}", "price": i * 100, "stock": 10},
            headers=headers,
        )

    res = client.get("/products/?max_price=300&page=2&size=2")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 3
    assert data["total_pages"] == 2
    assert len(data["items"]) == 1
    assert data["items"][0]["name"] == "item_3"


def test_product_search_and_sort(client, db):
    """(11) 驗證不分大小寫模糊比對（search）與動態欄位排序（sort_by + order）"""
    headers = register_admin_and_login(client, db, "admin01")
    sample_products = [
        {"name": "MacBook Pro", "price": 50000, "stock": 5},
        {"name": "iPad Pro", "price": 30000, "stock": 8},
        {"name": "AirPods Pro", "price": 7000, "stock": 20},
        {"name": "iPhone 17", "price": 35000, "stock": 12},
    ]
    for prod in sample_products:
        res = client.post("/products/", json=prod, headers=headers)
        assert res.status_code == 201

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

    res_price_asc = client.get("/products/?search=pro&sort_by=price&order=asc")
    assert res_price_asc.status_code == 200
    assert [item["price"] for item in res_price_asc.json()["items"]] == [
        7000,
        30000,
        50000,
    ]

    res_asc = client.get("/products/?search=PRO&sort_by=stock&order=asc")
    assert res_asc.status_code == 200
    assert [item["stock"] for item in res_asc.json()["items"]] == [5, 8, 20]


def test_product_invalid_sort_rejected(client):
    """(12) 傳入非白名單排序欄位（如 password）或方向時回傳 422"""
    res_col = client.get("/products/?sort_by=password")
    assert res_col.status_code == 422

    res_dir = client.get("/products/?order=random_dir")
    assert res_dir.status_code == 422


def test_product_price_range_and_zero_min_price(client, db):
    """(13) 驗證 min_price=0 不會被當成 falsy 忽略，且價格區間過濾正常"""
    headers = register_admin_and_login(client, db, "admin01")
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


def test_product_combined_filters_intersection(client, db):
    """(14) 同時帶 search、min_price 與 max_price，確認只回傳全條件交集資料"""
    headers = register_admin_and_login(client, db, "admin01")
    catalog = [
        {"name": "Pro Cable", "price": 500, "stock": 10},
        {"name": "Pro Keyboard", "price": 3000, "stock": 10},
        {"name": "Pro Monitor", "price": 15000, "stock": 10},
        {"name": "Basic Keyboard", "price": 2500, "stock": 10},
    ]
    for item in catalog:
        assert client.post("/products/", json=item, headers=headers).status_code == 201

    res = client.get("/products/?search=pro&min_price=1000&max_price=5000")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["name"] == "pro keyboard"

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


# ==================== 訂單與資料隔離測試（5 支） ====================


def test_create_order_unauthorized(client):
    """(15) 未帶 Token 下單回傳 401"""
    res = client.post(
        "/orders",
        json={"product_name": "MacBook Pro", "qty": 1},
    )
    assert res.status_code == 401


def test_create_order_success_and_stock_deducted(client, db):
    """(16) 登入帶 Token 下單成功回傳 201，且商品庫存確實扣減"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    client.post(
        "/products/",
        json={"name": "iPhone 17", "price": 30000, "stock": 10},
        headers=admin_headers,
    )

    buyer_headers = register_and_login(client, "buyer01")
    order_res = client.post(
        "/orders",
        json={"product_name": "iPhone 17", "qty": 3},
        headers=buyer_headers,
    )
    assert order_res.status_code == 201
    assert order_res.json()["status"] == "pending"

    check_prod = client.get("/products/iPhone 17")
    assert check_prod.status_code == 200
    assert check_prod.json()["stock"] == 7


def test_create_order_exceed_stock(client, db):
    """(17) 下單數量超過庫存回傳 400，且庫存絲毫不變"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    client.post(
        "/products/",
        json={"name": "AirPods", "price": 5000, "stock": 5},
        headers=admin_headers,
    )

    buyer_headers = register_and_login(client, "buyer01")
    order_res = client.post(
        "/orders",
        json={"product_name": "AirPods", "qty": 99},
        headers=buyer_headers,
    )
    assert order_res.status_code == 400

    check_prod = client.get("/products/AirPods")
    assert check_prod.status_code == 200
    assert check_prod.json()["stock"] == 5


def test_order_isolation_between_users(client, db):
    """(18) 會員 A 下單後，會員 B 查詢個人訂單（GET /orders）看不到會員 A 的資料"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    client.post(
        "/products/",
        json={"name": "Switch 2", "price": 12000, "stock": 10},
        headers=admin_headers,
    )

    headers_a = register_and_login(client, "user_a")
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


def test_orders_cursor_pagination_and_filter(client, db):
    """(19) 驗證 /orders/me 的 Cursor 分頁、倒序排列、金額篩選與跨帳號隔離"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    prod_res = client.post(
        "/products/",
        json={"name": "CursorTestItem", "price": 100, "stock": 20},
        headers=admin_headers,
    )
    assert prod_res.status_code == 201

    headers = register_and_login(client, "cursor_buyer")
    for qty in [1, 2, 5]:
        res = client.post(
            "/orders",
            json={"product_name": "CursorTestItem", "qty": qty},
            headers=headers,
        )
        assert res.status_code == 201

    page1 = client.get("/orders/me?limit=2", headers=headers)
    assert page1.status_code == 200
    data1 = page1.json()
    assert len(data1["items"]) == 2
    assert data1["has_more"] is True
    assert data1["next_cursor"] == data1["items"][-1]["id"]
    assert data1["items"][0]["id"] > data1["items"][1]["id"]

    cursor = data1["next_cursor"]
    page2 = client.get(f"/orders/me?limit=2&cursor={cursor}", headers=headers)
    assert page2.status_code == 200
    data2 = page2.json()
    assert len(data2["items"]) == 1
    assert data2["items"][0]["id"] < cursor
    assert data2["has_more"] is False
    assert data2["next_cursor"] is None

    filtered = client.get("/orders/me?min_amount=300", headers=headers)
    assert filtered.status_code == 200
    filtered_data = filtered.json()
    assert len(filtered_data["items"]) == 1
    assert filtered_data["items"][0]["total_price"] == 500
    assert filtered_data["has_more"] is False
    assert filtered_data["next_cursor"] is None

    assert client.get("/orders/me?limit=51", headers=headers).status_code == 422
    other_headers = register_and_login(client, "other_buyer")
    other_res = client.get("/orders/me", headers=other_headers)
    assert other_res.status_code == 200
    assert other_res.json() == {"items": [], "next_cursor": None, "has_more": False}


# ==================== RBAC 角色權限隔離與防提權測試（5 支） ====================


def test_admin_endpoints_require_authentication(client):
    """(20) 未帶 Token 呼叫所有 Admin 專屬端點皆回傳 401 Unauthorized"""
    assert (
        client.post(
            "/products/",
            json={"name": "GPU", "price": 40000, "stock": 3},
        ).status_code
        == 401
    )
    assert client.patch("/products/1", json={"price": 38000}).status_code == 401
    assert client.delete("/products/1").status_code == 401
    assert client.get("/admin/orders").status_code == 401


def test_regular_user_forbidden_on_admin_endpoints(client, db):
    """(21) 一般會員（role='user'）呼叫所有 Admin 端點皆遭 403 Forbidden 攔截"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    created = client.post(
        "/products/",
        json={"name": "RTX 5090", "price": 70000, "stock": 2},
        headers=admin_headers,
    )
    assert created.status_code == 201
    product_id = created.json()["id"]

    user_headers = register_and_login(client, "normal_user")
    assert (
        client.post(
            "/products/",
            json={"name": "Unauthorized Item", "price": 1000, "stock": 1},
            headers=user_headers,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/products/{product_id}",
            json={"price": 1},
            headers=user_headers,
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/products/{product_id}",
            headers=user_headers,
        ).status_code
        == 403
    )
    assert client.get("/admin/orders", headers=user_headers).status_code == 403


def test_admin_can_create_patch_and_delete_product(client, db):
    """(22) 管理員（role='admin'）可完整執行 POST / PATCH / DELETE 商品操作"""
    admin_headers = register_admin_and_login(client, db, "admin01")

    # 1. 新增商品 -> 201
    create_res = client.post(
        "/products/",
        json={"name": "Mechanical Keyboard", "price": 3500, "stock": 15},
        headers=admin_headers,
    )
    assert create_res.status_code == 201
    product_id = create_res.json()["id"]

    # 2. 部分更新商品 -> 200
    patch_res = client.patch(
        f"/products/{product_id}",
        json={"price": 3200, "stock": 12},
        headers=admin_headers,
    )
    assert patch_res.status_code == 200
    patched_data = patch_res.json()
    assert patched_data["price"] == 3200
    assert patched_data["stock"] == 12
    assert patched_data["name"] == "mechanical keyboard"

    # 3. 刪除商品 -> 200，刪除後查詢應為 404
    delete_res = client.delete(f"/products/{product_id}", headers=admin_headers)
    assert delete_res.status_code == 200
    assert client.get("/products/mechanical keyboard").status_code == 404


def test_admin_orders_overview_returns_all_users_orders(client, db):
    """(23) GET /admin/orders 僅管理員可存取並檢視跨會員全站訂單"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    client.post(
        "/products/",
        json={"name": "Monitor", "price": 8000, "stock": 10},
        headers=admin_headers,
    )

    user1_headers = register_and_login(client, "member_one")
    user2_headers = register_and_login(client, "member_two")

    assert (
        client.post(
            "/orders",
            json={"product_name": "Monitor", "qty": 1},
            headers=user1_headers,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/orders",
            json={"product_name": "Monitor", "qty": 2},
            headers=user2_headers,
        ).status_code
        == 201
    )

    # 一般會員不可呼叫
    assert client.get("/admin/orders", headers=user1_headers).status_code == 403

    # 管理員可看全部 2 筆訂單
    overview_res = client.get("/admin/orders", headers=admin_headers)
    assert overview_res.status_code == 200
    orders = overview_res.json()
    assert len(orders) == 2
    assert orders[0]["id"] > orders[1]["id"]
    assert {o["qty"] for o in orders} == {1, 2}


def test_register_privilege_escalation_prevented(client):
    """(24) 前端註冊時即使偷塞 role='admin'，建立的帳號依然強制為 'user'"""
    res = client.post(
        "/auth/register",
        json={
            "username": "hacker01",
            "password": "secret123",
            "role": "admin",
        },
    )
    assert res.status_code == 201
    assert res.json()["role"] == "user"

    login_res = client.post(
        "/auth/login",
        data={"username": "hacker01", "password": "secret123"},
    )
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_res = client.get("/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["role"] == "user"

    # 嘗試打管理員端點仍會收到 403
    forbidden_res = client.post(
        "/products/",
        json={"name": "Hacked Product", "price": 1, "stock": 1},
        headers=headers,
    )
    assert forbidden_res.status_code == 403


# ============ Day 39：BOLA / IDOR 越權防護與取消訂單測試（4 支） ============


def test_get_order_detail_bola_protection(client, db):
    """(25) 單筆訂單查詢：本人與 Admin 回 200，他人偷查回 403，不存在優先回 404"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    client.post(
        "/products/",
        json={"name": "OLED TV", "price": 45000, "stock": 5},
        headers=admin_headers,
    )

    headers_a = register_and_login(client, "owner_a")
    headers_b = register_and_login(client, "attacker_b")

    create_res = client.post(
        "/orders",
        json={"product_name": "OLED TV", "qty": 1},
        headers=headers_a,
    )
    assert create_res.status_code == 201
    order_id = create_res.json()["id"]

    # 1. 訂單本人查詢 -> 200
    owner_res = client.get(f"/orders/{order_id}", headers=headers_a)
    assert owner_res.status_code == 200
    assert owner_res.json()["id"] == order_id
    assert owner_res.json()["product_name"] == "oled tv"

    # 2. 其他一般會員越權查詢 -> 403
    attacker_res = client.get(f"/orders/{order_id}", headers=headers_b)
    assert attacker_res.status_code == 403

    # 3. Admin 查詢任意會員訂單 -> 200
    admin_res = client.get(f"/orders/{order_id}", headers=admin_headers)
    assert admin_res.status_code == 200
    assert admin_res.json()["id"] == order_id

    # 4. 不存在的訂單 ID 優先回 404（先查存在，再查權限）
    not_found_res = client.get("/orders/99999", headers=headers_b)
    assert not_found_res.status_code == 404


def test_cancel_order_by_owner_restores_stock(client, db):
    """(26) 會員本人取消 pending 訂單成功，狀態變為 cancelled 且商品庫存精準回補"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    client.post(
        "/products/",
        json={"name": "PS5 Pro", "price": 24000, "stock": 10},
        headers=admin_headers,
    )

    headers_a = register_and_login(client, "buyer_a")
    order_res = client.post(
        "/orders",
        json={"product_name": "PS5 Pro", "qty": 4},
        headers=headers_a,
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]
    assert client.get("/products/PS5 Pro").json()["stock"] == 6

    cancel_res = client.post(f"/orders/{order_id}/cancel", headers=headers_a)
    assert cancel_res.status_code == 200
    data = cancel_res.json()
    assert data["status"] == "cancelled"

    # 庫存應從 6 加回 4 -> 10
    assert client.get("/products/PS5 Pro").json()["stock"] == 10


def test_cancel_order_bola_and_admin_override(client, db):
    """(27) 會員 B 越權取消回 403 且庫存不變，Admin 介入取消則回補庫存"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    client.post(
        "/products/",
        json={"name": "Steam Deck", "price": 18000, "stock": 8},
        headers=admin_headers,
    )

    headers_a = register_and_login(client, "user_a")
    headers_b = register_and_login(client, "user_b")

    order_res = client.post(
        "/orders",
        json={"product_name": "Steam Deck", "qty": 3},
        headers=headers_a,
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]
    assert client.get("/products/Steam Deck").json()["stock"] == 5

    # 會員 B 越權取消 -> 403，庫存維持 5
    forbidden_res = client.post(f"/orders/{order_id}/cancel", headers=headers_b)
    assert forbidden_res.status_code == 403
    assert client.get("/products/Steam Deck").json()["stock"] == 5

    # Admin 介入取消 -> 200，庫存回補為 8
    admin_cancel_res = client.post(
        f"/orders/{order_id}/cancel",
        headers=admin_headers,
    )
    assert admin_cancel_res.status_code == 200
    assert admin_cancel_res.json()["status"] == "cancelled"
    assert client.get("/products/Steam Deck").json()["stock"] == 8


def test_cancel_already_cancelled_order_rejected(client, db):
    """(28) 已取消的訂單不可重複取消（回 400），防止庫存重複加回"""
    admin_headers = register_admin_and_login(client, db, "admin01")
    client.post(
        "/products/",
        json={"name": "Headset", "price": 3000, "stock": 10},
        headers=admin_headers,
    )

    headers_a = register_and_login(client, "buyer_a")
    order_res = client.post(
        "/orders",
        json={"product_name": "Headset", "qty": 2},
        headers=headers_a,
    )
    order_id = order_res.json()["id"]

    first_cancel = client.post(f"/orders/{order_id}/cancel", headers=headers_a)
    assert first_cancel.status_code == 200
    assert client.get("/products/Headset").json()["stock"] == 10

    second_cancel = client.post(f"/orders/{order_id}/cancel", headers=headers_a)
    assert second_cancel.status_code == 400
    assert client.get("/products/Headset").json()["stock"] == 10


# ============ Day 40：雙令牌登入發卡與雜湊落庫測試（2 支） ============


def test_login_issues_access_and_refresh_token(client, db):
    """(29) 登入成功回傳雙令牌，DB 只存未撤銷的 SHA-256 雜湊"""
    reg_res = client.post(
        "/auth/register",
        json={"username": "token_user", "password": "secret123"},
    )
    assert reg_res.status_code == 201

    login_res = client.post(
        "/auth/login",
        data={"username": "token_user", "password": "secret123"},
    )
    assert login_res.status_code == 200
    data = login_res.json()
    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str) and len(data["access_token"]) > 0
    assert isinstance(data["refresh_token"], str) and len(data["refresh_token"]) > 0

    user = db.scalars(select(User).where(User.username == "token_user")).first()
    assert user is not None

    stored_tokens = db.scalars(select(RefreshToken)).all()
    assert len(stored_tokens) == 1

    saved = stored_tokens[0]
    assert saved.user_id == user.id
    assert saved.is_revoked is False
    assert saved.token_hash != data["refresh_token"]
    expected_hash = hashlib.sha256(data["refresh_token"].encode("utf-8")).hexdigest()
    assert saved.token_hash == expected_hash
    assert len(saved.token_hash) == 64

    # SQLite 讀回 DateTime(timezone=True) 會遺失 tzinfo；PostgreSQL 則保留 UTC aware
    expires_at = saved.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    now_utc = datetime.now(UTC)
    assert (
        now_utc + timedelta(days=6)
        < expires_at
        <= now_utc + timedelta(days=7, minutes=1)
    )


def test_login_wrong_password_does_not_create_refresh_token(client, db):
    """(30) 密碼錯誤登入失敗時，不可在 refresh_tokens 寫入任何紀錄"""
    reg_res = client.post(
        "/auth/register",
        json={"username": "safe_user", "password": "secret123"},
    )
    assert reg_res.status_code == 201

    login_res = client.post(
        "/auth/login",
        data={"username": "safe_user", "password": "wrong_password"},
    )
    assert login_res.status_code == 401
    assert db.scalars(select(RefreshToken)).all() == []


# ============ Day 41：Refresh Token 輪替、重放、過期與登出測試（5 支） ============


def test_refresh_token_rotation_success(client, db):
    """(31) 正常換發回傳新雙令牌、新 access_token 可用，舊卡作廢且新卡有效"""
    client.post(
        "/auth/register",
        json={"username": "rotate_user", "password": "secret123"},
    )
    login_res = client.post(
        "/auth/login",
        data={"username": "rotate_user", "password": "secret123"},
    )
    assert login_res.status_code == 200
    old_data = login_res.json()

    refresh_res = client.post(
        "/auth/refresh",
        json={"refresh_token": old_data["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    new_data = refresh_res.json()
    assert new_data["token_type"] == "bearer"
    assert new_data["access_token"] != old_data["access_token"]
    assert new_data["refresh_token"] != old_data["refresh_token"]

    me_res = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {new_data['access_token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "rotate_user"

    db.expire_all()
    old_hash = hashlib.sha256(old_data["refresh_token"].encode("utf-8")).hexdigest()
    new_hash = hashlib.sha256(new_data["refresh_token"].encode("utf-8")).hexdigest()
    old_record = db.scalars(
        select(RefreshToken).where(RefreshToken.token_hash == old_hash)
    ).first()
    new_record = db.scalars(
        select(RefreshToken).where(RefreshToken.token_hash == new_hash)
    ).first()

    assert old_record is not None and old_record.is_revoked is True
    assert new_record is not None and new_record.is_revoked is False


def test_refresh_token_replay_rejected(client):
    """(32) 重放攻擊測試：拿已輪替過的舊 refresh_token 再換發必回 401"""
    client.post(
        "/auth/register",
        json={"username": "replay_user", "password": "secret123"},
    )
    login_res = client.post(
        "/auth/login",
        data={"username": "replay_user", "password": "secret123"},
    )
    old_refresh = login_res.json()["refresh_token"]

    first_refresh = client.post(
        "/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert first_refresh.status_code == 200
    new_refresh = first_refresh.json()["refresh_token"]

    # 舊卡重放必須被擋
    replay_res = client.post(
        "/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert replay_res.status_code == 401

    # 確認目前基本輪替規格下，新卡仍可正常換發
    next_res = client.post(
        "/auth/refresh",
        json={"refresh_token": new_refresh},
    )
    assert next_res.status_code == 200


def test_refresh_token_expired_rejected(client, db):
    """(33) 過期測試：DB expires_at 改為過去時間後呼叫 /auth/refresh 必回 401"""
    client.post(
        "/auth/register",
        json={"username": "expired_user", "password": "secret123"},
    )
    login_res = client.post(
        "/auth/login",
        data={"username": "expired_user", "password": "secret123"},
    )
    raw_refresh = login_res.json()["refresh_token"]
    token_hash = hashlib.sha256(raw_refresh.encode("utf-8")).hexdigest()

    record = db.scalars(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).first()
    assert record is not None
    record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()

    res = client.post("/auth/refresh", json={"refresh_token": raw_refresh})
    assert res.status_code == 401


def test_logout_revokes_refresh_token(client, db):
    """(34) 登出測試：呼叫 /auth/logout 後舊卡標記撤銷，再換發必回 401"""
    client.post(
        "/auth/register",
        json={"username": "logout_user", "password": "secret123"},
    )
    login_res = client.post(
        "/auth/login",
        data={"username": "logout_user", "password": "secret123"},
    )
    raw_refresh = login_res.json()["refresh_token"]

    logout_res = client.post("/auth/logout", json={"refresh_token": raw_refresh})
    assert logout_res.status_code == 200
    assert logout_res.json() == {"message": "Logged out successfully"}

    db.expire_all()
    token_hash = hashlib.sha256(raw_refresh.encode("utf-8")).hexdigest()
    record = db.scalars(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).first()
    assert record is not None and record.is_revoked is True

    refresh_res = client.post("/auth/refresh", json={"refresh_token": raw_refresh})
    assert refresh_res.status_code == 401


def test_refresh_unknown_and_logout_idempotent(client):
    """(35) 不存在的 Token 換發回 401，登出則平滑冪等回傳 200"""
    refresh_res = client.post(
        "/auth/refresh",
        json={"refresh_token": "totally_invalid_token"},
    )
    assert refresh_res.status_code == 401

    logout_res = client.post(
        "/auth/logout",
        json={"refresh_token": "totally_invalid_token"},
    )
    assert logout_res.status_code == 200
    assert logout_res.json() == {"message": "Logged out successfully"}
