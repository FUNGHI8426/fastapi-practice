from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ProductSortBy(StrEnum):
    id = "id"
    price = "price"
    stock = "stock"


class SortOrder(StrEnum):
    asc = "asc"
    desc = "desc"


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: int = Field(gt=0)
    stock: int = Field(default=1, ge=0)
    description: str | None = Field(default=None, max_length=255)


class ProductUpdate(BaseModel):
    price: int = Field(gt=0)
    stock: int = Field(ge=0)
    description: str | None = Field(default=None, max_length=255)


class ProductPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    price: int | None = Field(default=None, gt=0)
    stock: int | None = Field(default=None, ge=0)
    description: str | None = Field(default=None, max_length=255)


class ProductResponse(BaseModel):
    id: int
    name: str
    price: int
    stock: int
    description: str | None = None

    model_config = ConfigDict(from_attributes=True)


# 保留規格書舊名稱別名，避免測試檔呼叫端點名稱不一致
ProductOut = ProductResponse


class PaginatedProductResponse(BaseModel):
    total: int
    page: int
    size: int
    total_pages: int
    items: list[ProductResponse]


class OrderCreate(BaseModel):
    product_name: str = Field(min_length=1, max_length=100)
    qty: int = Field(gt=0)


# 保留原本拼法，防止舊程式呼叫出錯
OrderCreat = OrderCreate


class OrderResponse(BaseModel):
    id: int
    product_name: str
    unit_price: int
    qty: int
    total_price: int
    status: str
    created_at: datetime
    user_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class CursorOrderResponse(BaseModel):
    items: list[OrderResponse]
    next_cursor: int | None
    has_more: bool


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6)


class UserResponse(BaseModel):
    id: int
    username: str
    role: str

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


# 保留規格書名稱別名，維持與既有 router 匯入相容
TokenResponse = Token


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class MessageResponse(BaseModel):
    message: str
