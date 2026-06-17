# clean_dataset.py – очистка JSONL-датасета от шума
import json
import re

INPUT_FILE = "mixed_instructions.jsonl"
OUTPUT_FILE = "mixed_clean.jsonl"

# Ключевые слова Heidenhain, которые нужно привести к верхнему регистру
KEYWORDS = [
    'CYCL', 'DEF', 'PLANE', 'SPATIAL', 'TABLE', 'ROT',
    'CALL', 'TOOL', 'L', 'FMAX', 'R0', 'RL', 'RR',
    'M3', 'M8', 'M9', 'M5', 'M30', 'M0', 'M1'
]

def normalize_heidenhain_text(text: str) -> str:
    """Очистка и нормализация текста Heidenhain блока."""
    # Удаляем строки, содержащие "; random comment"
    lines = text.split('\n')
    cleaned_lines = []
    for line in lines:
        if '; random comment' in line.lower():
            continue
        # Убираем лишние пробелы внутри строки (двойные пробелы, пробелы в начале/конце)
        line = ' '.join(line.split())
        cleaned_lines.append(line)
    # Убираем пустые строки
    cleaned_lines = [l for l in cleaned_lines if l.strip()]
    # Нормализуем регистр ключевых слов
    def replace_case(match):
        word = match.group(0)
        return word.upper() if word.upper() in KEYWORDS else word

    # Регулярка для слов
    text = ' '.join(cleaned_lines)
    # Используем re.sub с word boundaries для ключевых слов
    for kw in KEYWORDS:
        # Игнорируем регистр, заменяем на верхний
        text = re.sub(r'\b' + re.escape(kw) + r'\b', kw, text, flags=re.IGNORECASE)
    return text

def main():
    cleaned_entries = []
    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            # Очищаем поле instruction (source)
            if 'instruction' in entry:
                entry['instruction'] = normalize_heidenhain_text(entry['instruction'])
            # output не трогаем – он уже чистый
            if entry['instruction'].strip() and entry['output'].strip():
                cleaned_entries.append(entry)

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        for entry in cleaned_entries:
            f.write(json.dumps(entry, ensure_ascii=False) + '\n')

    print(f"Очищено примеров: {len(cleaned_entries)} (из {len(open(INPUT_FILE).readlines())})")
    print(f"Результат сохранён в {OUTPUT_FILE}")

if __name__ == "__main__":
    main()