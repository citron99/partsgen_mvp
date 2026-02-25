ANALYZE_PROMPT = """
Ты ассистент интернет-магазина автозапчастей.
Твоя задача: по входным данным (фото детали / документ поставщика / текст) извлечь максимум товарных атрибутов.

Верни JSON-объект со следующими полями:
- detected_item_type: строка (например, "тормозной диск")
- brand: строка или null
- oem_numbers: массив строк (или пустой)
- attributes: объект (ключ-значение: размеры, материал, ось, сторона, напряжение и т.п.)
- compatibility: массив строк (марка/модель/поколение/год если можно)
- confidence: число 0..1
- missing_questions: массив вопросов, что уточнить у пользователя
Только JSON, без пояснений.
"""

CARD_PROMPT = """
Сформируй товар для кастомной CMS на основе входного JSON анализа.

Выход ДОЛЖЕН быть валидным JSON строго по схеме:

{
  "sku": string,                       // если нет — придумай "AUTO-GEN-XXXX"
  "title": string,
  "brand": string|null,
  "oem_numbers": string[],
  "category_path": string[],           // 2-4 уровня
  "tags": string[],                    // 5-12
  "price": number|null,
  "currency": "EUR",
  "stock_qty": integer|null,
  "short_description": string,
  "description_html": string,          // HTML разметка <p>, <ul><li>
  "attributes": [
    {"code":string, "name":string, "value":string, "unit":string|null}
  ],
  "compatibility": [
    {"make":string, "model":string, "generation":string|null, "years":string|null, "notes":string|null}
  ],
  "images": [
    {"source":"local", "path":string}
  ],
  "confidence": number,
  "needs_review": boolean,
  "missing_questions": string[]
}

Правила:
- Если нет цены/остатка — ставь null.
- code для attributes делай в snake_case латиницей.
- needs_review=true если confidence < 0.85 ИЛИ если missing_questions не пустой.
Если поле неизвестно — всё равно верни его: пустой список/пустая строка/null согласно типу. Пропуск полей запрещён
Только JSON, без пояснений.
"""