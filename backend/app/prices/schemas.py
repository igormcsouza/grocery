from pydantic import BaseModel


class QuoteIn(BaseModel):
    name: str
    unit: str
    unit_price: int
    source_url: str
    market: str | None = None


class QuoteOut(BaseModel):
    product: str
    unit: str
    unit_price: int
    source: str
    date: str
