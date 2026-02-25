import base64
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

from dotenv import load_dotenv
from openai import OpenAI

from app.prompts import ANALYZE_PROMPT, CARD_PROMPT
from app.schemas import AnalyzeResult, ProductCard
from app.exporters import write_csv

load_dotenv()


# ---------------------------
# Helpers
# ---------------------------

def safe_json_loads(text: str) -> dict:
    """
    Надёжный JSON-парсер: если модель обернула JSON в текст, пытаемся вырезать JSON-объект.
    """
    text = (text or "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass

    l = text.find("{")
    r = text.rfind("}")
    if l != -1 and r != -1 and r > l:
        return json.loads(text[l:r + 1])

    raise ValueError("Model output is not valid JSON")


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


def copy_to_uploads(src_path: str, base_dir: Path) -> str:
    """
    Копирует выбранное пользователем фото в uploads/ проекта.
    """
    uploads_dir = base_dir / "uploads"
    uploads_dir.mkdir(exist_ok=True)

    src = Path(src_path).expanduser()
    if not src.exists():
        raise FileNotFoundError(f"Файл не найден: {src}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst_name = f"{timestamp}_{src.name}"
    dst = uploads_dir / dst_name

    shutil.copy2(src, dst)
    print(f"\nФайл скопирован в проект:\n  {dst}\n")
    return str(dst)


def pick_image_file_via_dialog() -> Optional[str]:
    """
    Открывает окно выбора файла (Explorer).
    Возвращает путь или None, если отменили.
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()  # скрыть главное окно
        root.attributes("-topmost", True)

        path = filedialog.askopenfilename(
            title="Выберите фото запчасти",
            filetypes=[("Images", "*.jpg *.jpeg *.png"), ("All files", "*.*")]
        )
        root.destroy()

        if not path:
            return None
        return path
    except Exception as e:
        raise RuntimeError(f"Не удалось открыть окно выбора файла (tkinter). Ошибка: {e}")


def prompt_multiline_text() -> Optional[str]:
    """
    Многострочный ввод текста: вставляй строки, заверши пустой строкой.
    """
    print("\nВставь текст от поставщика (можно несколько строк).")
    print("Заверши ввод пустой строкой (нажми Enter на пустой строке).")
    lines = []
    while True:
        line = input()
        if line.strip() == "":
            break
        lines.append(line)
    text = "\n".join(lines).strip()
    return text or None


def prompt_user_inputs(base_dir: Path) -> Tuple[Optional[str], Optional[str]]:
    """
    Спрашивает режим ввода: текст/фото/оба.
    Фото выбирается через окно и копируется в uploads/.
    """
    print("\nВыбери режим ввода:")
    print("1) Только текст")
    print("2) Только фото (выбор через окно)")
    print("3) Фото + текст")
    choice = input("Вариант (1/2/3): ").strip()

    image_path: Optional[str] = None
    supplier_text: Optional[str] = None

    if choice in ("2", "3"):
        print("\nОткроется окно выбора файла. Выбери jpg/png.")
        picked = pick_image_file_via_dialog()
        if not picked:
            print("Выбор файла отменён.")
            image_path = None
        else:
            image_path = copy_to_uploads(picked, base_dir)

    if choice in ("1", "3"):
        supplier_text = prompt_multiline_text()

    if not image_path and not supplier_text:
        raise ValueError("Нужно указать хотя бы текст или фото.")

    return image_path, supplier_text


# ---------------------------
# OpenAI calls
# ---------------------------

def analyze_input(client: OpenAI, image_path: Optional[str], supplier_text: Optional[str]) -> AnalyzeResult:
    content = []

    if supplier_text:
        content.append({"type": "text", "text": supplier_text})

    if image_path:
        content.append({"type": "text", "text": "На фото автозапчасть. Определи её и извлеки атрибуты."})
        content.append({"type": "image_url", "image_url": {"url": file_to_data_url(image_path)}})

    resp = client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[
            {"role": "system", "content": ANALYZE_PROMPT},
            {"role": "user", "content": content}
        ],
        temperature=0
    )

    raw = resp.choices[0].message.content
    data = safe_json_loads(raw)

    # fallback, чтобы не падало, если модель вернула null
    if not data.get("detected_item_type"):
        data["detected_item_type"] = "unknown_part"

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


# ---------------------------
# Main
# ---------------------------

def main():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Нет OPENAI_API_KEY в окружении. Проверь .env")

    client = OpenAI(api_key=api_key)

    # Корень проекта: .../partsgen_mvp_assistant
    base_dir = Path(__file__).resolve().parent.parent

    # 1) ввод пользователя (фото выбираем через окно)
    image_path, supplier_text = prompt_user_inputs(base_dir)

    # 2) анализ + карточка
    analysis = analyze_input(client, image_path=image_path, supplier_text=supplier_text)
    card = build_card(client, analysis)

    print("\n=== ANALYSIS ===")
    print(analysis.model_dump_json(ensure_ascii=False, indent=2))

    print("\n=== PRODUCT CARD ===")
    print(card.model_dump_json(ensure_ascii=False, indent=2))

    # 3) экспорт
    card_dict = card.model_dump()

    # Проставим images: если фото было — сохраним путь в uploads/
    if image_path:
        card_dict["images"] = [{"source": "local", "path": image_path}]
    else:
        card_dict["images"] = []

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