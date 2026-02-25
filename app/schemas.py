from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional, Literal


class AnalyzeResult(BaseModel):
    detected_item_type: Optional[str] = None
    brand: Optional[str] = None
    oem_numbers: List[str] = Field(default_factory=list)
    attributes: Dict[str, Any] = Field(default_factory=dict)
    compatibility: List[str] = Field(default_factory=list)
    confidence: float = 0.0
    missing_questions: List[str] = Field(default_factory=list)


class AttributeItem(BaseModel):
    code: str
    name: str
    value: str
    unit: Optional[str] = None


class CompatibilityItem(BaseModel):
    make: str
    model: str
    generation: Optional[str] = None
    years: Optional[str] = None
    notes: Optional[str] = None


class ImageItem(BaseModel):
    source: Literal["local", "url"]
    path: str


class ProductCard(BaseModel):
    sku: str
    title: str
    brand: Optional[str] = None
    oem_numbers: List[str] = Field(default_factory=list)
    category_path: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)

    price: Optional[float] = None
    currency: str = "EUR"
    stock_qty: Optional[int] = None

    short_description: str
    description_html: str

    attributes: List[AttributeItem] = Field(default_factory=list)
    compatibility: List[CompatibilityItem] = Field(default_factory=list)
    images: List[ImageItem] = Field(default_factory=list)

    confidence: float = 0.0
    needs_review: bool = True
    missing_questions: List[str] = Field(default_factory=list)