from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: int = Field(gt=0)
    stock: int = Field(default=1, ge=0)


class ProductUpdate(BaseModel):
    price: int = Field(gt=0)
    stock: int = Field(ge=0)


class ProductResponse(BaseModel):
    id: int
    name: str
    price: int
    stock: int

    model_config = ConfigDict(from_attributes=True)


class OrderCreate(BaseModel):
    product_name: str = Field(min_length=1, max_length=100)
    qty: int = Field(gt=0)


# 保留原拼字別名，防止舊程式引用時報錯
OrderCreat = OrderCreate


class OrderResponse(BaseModel):
    id: int
    product_name: str
    unit_price: int
    qty: int
    total_price: int
    created_at: datetime
    user_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6)


class UserResponse(BaseModel):
    id: int
    username: str
    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
