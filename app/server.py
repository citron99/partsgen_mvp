from typing import List, Optional, Literal, Dict, Any
from fastapi import FastAPI, HTTPException, UploadFile, File, Header
from pydantic import BaseModel, Field, field_validator, model_validator
import json
import csv
import io
import re

app = FastAPI(title="Custom CMS Import API", version="1.0.0")


# --------- Pydantic схемы (валидация контракта) ---------

SKU_RE = re.compile(r"^[A-Z0-9][A-Z0-9\-_]{2,64}$")

class AttributeItem(BaseModel):
    code: str = Field(..., min_length=2, max_length=64, description="snake_case latin")
    name: str = Field(..., min_length=1, max_length=128)
    value: str = Field(..., min_length=1, max_length=256)
    unit: Optional[str] = Field(default=None, max_length=16)

    @field_validator("code")
    @classmethod
    def validate_code(cls, v: str) -> str:
        # snake_case латиница/цифры/_
        if not re.fullmatch(r"[a-z0-9_]+", v):
            raise ValueError("attributes.code must be snake_case latin (a-z0-9_)")
        return v

class CompatibilityItem(BaseModel):
    make: str = Field(..., min_length=1, max_length=64)
    model: str = Field(..., min_length=1, max_length=64)
    generation: Optional[str] = Field(default=None, max_length=64)
    years: Optional[str] = Field(default=None, max_length=32)
    notes: Optional[str] = Field(default=None, max_length=256)

class ImageItem(BaseModel):
    source: Literal["local", "url"]
    path: str = Field(..., min_length=1, max_length=512)

class ProductImport(BaseModel):
    sku: str = Field(..., min_length=3, max_length=65)
    title: str = Field(..., min_length=3, max_length=160)
    brand: Optional[str] = Field(default=None, max_length=64)
    oem_numbers: List[str] = Field(default_factory=list, max_length=50)
    category_path: List[str] = Field(..., min_length=1, max_length=6)
    tags: List[str] = Field(default_factory=list, max_length=30)

    price: Optional[float] = None
    currency: Literal["EUR", "USD", "RUB"] = "EUR"
    stock_qty: Optional[int] = None

    short_description: str = Field(..., min_length=3, max_length=600)
    description_html: str = Field(..., min_length=3, max_length=20000)

    attributes: List[AttributeItem] = Field(default_factory=list)
    compatibility: List[CompatibilityItem] = Field(default_factory=list)
    images: List[ImageItem] = Field(default_factory=list)

    confidence: float = Field(..., ge=0.0, le=1.0)
    needs_review: bool
    missing_questions: List[str] = Field(default_factory=list)

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, v: str) -> str:
        v = v.strip().upper()
        if not SKU_RE.match(v):
            raise ValueError("sku must match pattern: ^[A-Z0-9][A-Z0-9\\-_]{2,64}$")
        return v

    @field_validator("category_path")
    @classmethod
    def validate_category_path(cls, v: List[str]) -> List[str]:
        cleaned = [x.strip() for x in v if x and x.strip()]
        if len(cleaned) < 1:
            raise ValueError("category_path must have at least 1 non-empty level")
        return cleaned

    @model_validator(mode="after")
    def validate_review_flag(self):
        # правило: needs_review=true если confidence < 0.85 или есть вопросы
        should = (self.confidence < 0.85) or (len(self.missing_questions) > 0)
        if self.needs_review != should:
            raise ValueError(
                f"needs_review must be {should} for confidence={self.confidence} and missing_questions={len(self.missing_questions)}"
            )
        return self


class ImportRequest(BaseModel):
    items: List[ProductImport] = Field(..., min_length=1, max_length=500)

class ImportResultItem(BaseModel):
    sku: str
    status: Literal["created", "updated", "rejected"]
    errors: List[str] = Field(default_factory=list)

class ImportResponse(BaseModel):
    created: int
    updated: int
    rejected: int
    results: List[ImportResultItem]


# --------- Условная БД (заглушка) ---------
# В реальном проекте заменишь на Postgres/ORM
FAKE_DB: Dict[str, Dict[str, Any]] = {}


def upsert_product(p: ProductImport) -> Literal["created", "updated"]:
    existed = p.sku in FAKE_DB
    FAKE_DB[p.sku] = p.model_dump()
    return "updated" if existed else "created"


def check_api_key(x_api_key: Optional[str]):
    # Заглушка авторизации
    if x_api_key is None or x_api_key != "dev-key":
        raise HTTPException(status_code=401, detail="Unauthorized (invalid X-API-Key)")


# --------- API-only: импорт JSON ---------

@app.post("/api/products/import", response_model=ImportResponse)
def import_products(payload: ImportRequest, x_api_key: Optional[str] = Header(default=None)):
    check_api_key(x_api_key)

    created = updated = rejected = 0
    results: List[ImportResultItem] = []

    for item in payload.items:
        try:
            status = upsert_product(item)
            if status == "created":
                created += 1
            else:
                updated += 1
            results.append(ImportResultItem(sku=item.sku, status=status))
        except Exception as e:
            rejected += 1
            results.append(ImportResultItem(sku=item.sku, status="rejected", errors=[str(e)]))

    return ImportResponse(
        created=created, updated=updated, rejected=rejected, results=results
    )


# --------- CSV-only: загрузка файла и парсинг ---------

CSV_FIELDS = [
    "sku", "title", "brand", "oem_numbers", "category_path", "tags",
    "price", "currency", "stock_qty",
    "short_description", "description_html",
    "attributes", "compatibility", "images",
    "confidence", "needs_review", "missing_questions"
]

def parse_json_cell(cell: str, default):
    cell = (cell or "").strip()
    if cell == "":
        return default
    return json.loads(cell)

@app.post("/api/products/import-csv", response_model=ImportResponse)
async def import_products_csv(file: UploadFile = File(...), x_api_key: Optional[str] = Header(default=None)):
    check_api_key(x_api_key)

    content = await file.read()
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))

    created = updated = rejected = 0
    results: List[ImportResultItem] = []

    for row in reader:
        try:
            # базовая проверка колонок
            for f in ["sku", "title", "category_path", "short_description", "description_html", "confidence", "needs_review"]:
                if f not in row:
                    raise ValueError(f"Missing column: {f}")

            obj = {
                "sku": row["sku"],
                "title": row["title"],
                "brand": row.get("brand") or None,
                "oem_numbers": parse_json_cell(row.get("oem_numbers", ""), []),
                "category_path": parse_json_cell(row.get("category_path", ""), []),
                "tags": parse_json_cell(row.get("tags", ""), []),
                "price": float(row["price"]) if (row.get("price") or "").strip() != "" else None,
                "currency": (row.get("currency") or "EUR").strip(),
                "stock_qty": int(row["stock_qty"]) if (row.get("stock_qty") or "").strip() != "" else None,
                "short_description": row["short_description"],
                "description_html": row["description_html"],
                "attributes": parse_json_cell(row.get("attributes", ""), []),
                "compatibility": parse_json_cell(row.get("compatibility", ""), []),
                "images": parse_json_cell(row.get("images", ""), []),
                "confidence": float(row["confidence"]),
                "needs_review": str(row["needs_review"]).strip().lower() in ["1", "true", "yes"],
                "missing_questions": parse_json_cell(row.get("missing_questions", ""), []),
            }

            product = ProductImport(**obj)  # <- ВАЖНО: здесь полноценная валидация
            status = upsert_product(product)
            if status == "created":
                created += 1
            else:
                updated += 1
            results.append(ImportResultItem(sku=product.sku, status=status))
        except Exception as e:
            rejected += 1
            sku = (row.get("sku") or "UNKNOWN").strip().upper()
            results.append(ImportResultItem(sku=sku, status="rejected", errors=[str(e)]))

    return ImportResponse(created=created, updated=updated, rejected=rejected, results=results)