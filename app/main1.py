import base64
import json
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

from app.prompts import ANALYZE_PROMPT, CARD_PROMPT
from app.schemas import AnalyzeResult, ProductCard
from app.exporters import write_csv

load_dotenv()


def file_to_data_url(path: str) -> str:
    p = Path(path)
    ext = p.suffix.lower()
    if ext in [".jpg", ".jpeg"]:
        mime = "image/jpeg"
    elif ext == ".png":
        mime = "image/png"
    else:
        raise ValueError(f"Unsupported image type: {ext}. Use .jpg/.jpeg/.png")

    b64 = base64.b64encode(p.read_bytes()).decode("utf-8")
    return f"data:{mime};base64,{b64}"


def safe_json_loads(text: str) -> dict:
    """
    На случай если модель обернула JSON в текст.
    Пытаемся вытащить первый валидный JSON-объект из ответа.
    """
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass

    # Попробуем вырезать от первой { до последней }
    l = text.find("{")
    r = text.rfind("}")
    if l != -1 and r != -1 and r > l:
        candidate = text[l:r + 1]
        return json.loads(candidate)

    raise ValueError("Model output is not valid JSON")


def analyze_input(client: OpenAI, image_path: str | None, supplier_text: str | None) -> AnalyzeResult:
    content = []

    if supplier_text:
        content.append({"type": "text", "text": supplier_text})

    if image_path:
        content.append({"type": "text", "text": "На фото автозапчасть. Определи её и извлеки атрибуты."})
        content.append({"type": "image_url", "image_url": {"url": file_to_data_url(image_path)}})

    resp = client.chat.completions.create(
        model="gpt-4.1-mini",  # если хочешь мощнее — поменяем, но этот обычно доступен
        messages=[
            {"role": "system", "content": ANALYZE_PROMPT},
            {"role": "user", "content": content}
        ],
        temperature=0
    )

    raw = resp.choices[0].message.content
    data = safe_json_loads(raw)
    return AnalyzeResult(**data)


def build_card(client: OpenAI, analysis: AnalyzeResult) -> ProductCard:
    resp = client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[
            {"role": "system", "content": CARD_PROMPT},
            {"role": "user", "content": analysis.model_dump_json(ensure_ascii=False)}
        ],
        temperature=0
    )

    raw = resp.choices[0].message.content
    data = safe_json_loads(raw)
    return ProductCard(**data)


def main():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Нет OPENAI_API_KEY в окружении. Проверь .env")

    client = OpenAI(api_key=api_key)

    base_dir = Path(__file__).resolve().parent.parent
    image_path = base_dir / "samples" / "photo.jpg"  # .jpg/.png

    supplier_text = "Поставщик: Bosch. Диск тормозной передний. Диаметр 280 мм. OEM 1234-ABCD."

    print("FILE EXISTS:", str(image_path), "->", image_path.exists())
    if not image_path.exists():
        raise FileNotFoundError(f"Файл не найден: {image_path}")

    analysis = analyze_input(client, image_path=str(image_path), supplier_text=supplier_text)
    card = build_card(client, analysis)

    print("\n=== ANALYSIS ===")
    print(analysis.model_dump_json(ensure_ascii=False, indent=2))

    print("\n=== PRODUCT CARD ===")
    print(card.model_dump_json(ensure_ascii=False, indent=2))

    # Экспорт
    card_dict = card.model_dump()
    card_dict["images"] = [{"source": "local", "path": str(image_path)}]

    out_dir = base_dir / "out"
    out_dir.mkdir(exist_ok=True)

    (out_dir / "product_card.json").write_text(
        json.dumps(card_dict, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    write_csv([card_dict], str(out_dir / "products.csv"))

    print("\nSaved:")
    print(" -", str(out_dir / "product_card.json"))
    print(" -", str(out_dir / "products.csv"))


if __name__ == "__main__":
    main()