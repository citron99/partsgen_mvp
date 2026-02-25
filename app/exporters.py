import csv
import json
from typing import Dict, Any, List

CSV_FIELDS = [
    "sku", "title", "brand", "oem_numbers", "category_path", "tags",
    "price", "currency", "stock_qty",
    "short_description", "description_html",
    "attributes", "compatibility", "images",
    "confidence", "needs_review", "missing_questions"
]

def to_csv_row(product: Dict[str, Any]) -> Dict[str, Any]:
    # Списки/объекты кладём JSON-строкой — это самый совместимый подход
    def j(x):
        return json.dumps(x, ensure_ascii=False)

    row = dict(product)
    row["oem_numbers"] = j(row.get("oem_numbers", []))
    row["category_path"] = j(row.get("category_path", []))
    row["tags"] = j(row.get("tags", []))
    row["attributes"] = j(row.get("attributes", []))
    row["compatibility"] = j(row.get("compatibility", []))
    row["images"] = j(row.get("images", []))
    row["missing_questions"] = j(row.get("missing_questions", []))
    return row

def write_csv(products: List[Dict[str, Any]], path: str):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for p in products:
            writer.writerow(to_csv_row(p))