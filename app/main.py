from fastapi import FastAPI

from app import models
from app.database import engine
from app.routers import auth, orders, products

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="線上商店與高併發庫存 API")

app.include_router(auth.router)
app.include_router(products.router)
app.include_router(orders.router)


@app.get("/")
def health_check():
    return {"status": "ok", "message": "Router-Service-Repository 三層架構啟動成功"}
