import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

BASE_URL = "http://127.0.0.1:8000"
USERNAME = "stress_user"
PASSWORD = "stress_password123"
PRODUCT_NAME = "mac"  # （API 會轉小寫查詢）
QTY_PER_ORDER = 1
CONCURRENCY = 10


def check_server() -> None:
    resp = requests.get(f"{BASE_URL}/", timeout=5)
    resp.raise_for_status()


def get_access_token() -> str:
    # auth.py 使用 OAuth2PasswordRequestForm，必須用 data= 傳 form-urlencoded
    resp = requests.post(
        f"{BASE_URL}/auth/login",
        data={"username": USERNAME, "password": PASSWORD},
        timeout=10,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"登入失敗 ({resp.status_code})：{resp.text}")
    return resp.json()["access_token"]


def send_order(idx: int, token: str, barrier: threading.Barrier) -> dict:
    try:
        # 10 條執行緒到齊後再同一瞬間發送請求
        barrier.wait()
    except threading.BrokenBarrierError as exc:
        return {
            "idx": idx,
            "status_code": "BARRIER_ERR",
            "elapsed_ms": 0.0,
            "message": str(exc),
        }

    start = time.perf_counter()
    try:
        resp = requests.post(
            f"{BASE_URL}/orders",
            headers={"Authorization": f"Bearer {token}"},
            json={"product_name": PRODUCT_NAME, "qty": QTY_PER_ORDER},
            timeout=30,
        )
        elapsed_ms = (time.perf_counter() - start) * 1000

        if resp.status_code == 201:
            data = resp.json()
            msg = f"下單成功（order_id={data['id']}）"
        else:
            try:
                msg = str(resp.json().get("detail", resp.text))
            except ValueError:
                msg = resp.text

        return {
            "idx": idx,
            "status_code": resp.status_code,
            "elapsed_ms": elapsed_ms,
            "message": msg,
        }
    except requests.RequestException as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000
        return {
            "idx": idx,
            "status_code": "REQ_ERR",
            "elapsed_ms": elapsed_ms,
            "message": str(exc),
        }


def main() -> None:
    check_server()
    token = get_access_token()

    # 加上 timeout 避免任一執行緒提早失敗時，其餘執行緒永久卡死
    barrier = threading.Barrier(CONCURRENCY, timeout=15)
    batch_start = time.perf_counter()

    with ThreadPoolExecutor(max_workers=CONCURRENCY) as executor:
        futures = [
            executor.submit(send_order, i, token, barrier) for i in range(CONCURRENCY)
        ]
        results = [f.result() for f in as_completed(futures)]

    total_ms = (time.perf_counter() - batch_start) * 1000

    print("=== 各請求結果（依完成順序）===")
    for r in results:
        print(
            f"[Thread-{r['idx']:02d}] status={r['status_code']} "
            f"elapsed={r['elapsed_ms']:.1f}ms msg={r['message']}"
        )

    status_counter = Counter(r["status_code"] for r in results)
    msg_counter = Counter(
        r["message"] if r["status_code"] != 201 else "下單成功 (201)" for r in results
    )
    success_count = status_counter.get(201, 0)
    fail_count = len(results) - success_count

    print("\n=== 壓測統計 ===")
    print(f"總請求數：{len(results)}｜總耗時：{total_ms:.1f}ms")
    print(f"成功 (201)：{success_count} 筆｜失敗：{fail_count} 筆")
    print(f"狀態碼分布：{dict(status_counter)}")
    print(f"訊息分布：{dict(msg_counter)}")


if __name__ == "__main__":
    main()
