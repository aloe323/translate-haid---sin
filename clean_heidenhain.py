# clean_heidenhain.py (обновлённый)
import os
import re

# Список ключевых слов, которые нужно ОСТАВИТЬ
KEEP_KEYWORDS = [
    'BEGIN PGM', 'END PGM',
    'CYCL DEF', 'CYCL CALL',
    'PLANE', 'L ',
    'TOOL CALL', 'M6', 'M3', 'M8', 'M9', 'M5', 'M30', 'M1', 'M0'
]

BAD_M_CODES = ['M91', 'M126', 'M127', 'M128', 'M129', 'M110', 'M111', 'M500', 'M510', 'M137', 'M50', 'M46', 'M126',
               'M129']

BAD_MOVES = [
    r'L\s+Z\+0\s+R0\s+FMAX\s+M91',
    r'L\s+X\+800\s+Y\+0\s+R0\s+FMAX\s+M91',
    r'L\s+X\+800\s+Y\+0\s+R0\s+FMAX',
    r'L\s+X\+0\s+Y\+0\s+R0\s+FMAX',
    r'L\s+Z\+0\s+R0\s+FMAX',
    r'L\s+X\+800\s+Y\+0\s+R0\s+FMAX\s+M91',
]

def is_bad_line(line: str, debug=False) -> tuple:
    """Возвращает (True, причина) если строку нужно удалить, иначе (False, None)"""
    stripped = line.strip()
    if not stripped:
        return True, "пустая строка"
    if stripped.startswith(';') or stripped.startswith('*') or stripped.startswith(('=(')):
        return True, "комментарий"

    has_keep = any(kw in line for kw in KEEP_KEYWORDS)
    if not has_keep:
        # разрешим строки с L-перемещением
        if re.search(r'\bL\b', line) and not any(bad in line for bad in BAD_M_CODES):
            pass
        else:
            return True, "нет ключевого слова для сохранения"

    for bad in BAD_M_CODES:
        if bad in line:
            return True, f"запрещённый M-код: {bad}"

    for pattern in BAD_MOVES:
        if re.search(pattern, line, re.IGNORECASE):
            return True, f"отвод инструмента: {pattern}"

    return False, None

def clean_heidenhain_file(input_path: str, output_path: str, verbose=False):
    print(f"\nОбработка: {input_path}")
    with open(input_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    original_count = len(lines)
    cleaned = []
    removed_count = 0
    for idx, line in enumerate(lines, 1):
        # Удаляем пробелы, затем номер кадра (N123) в начале строки
        line_clean = line.strip()
        line_clean = re.sub(r'^\d+\s+', '', line_clean)
        if not line_clean:
            removed_count += 1
            if verbose:
                print(f"  Удалена строка {idx}: {line.strip()[:80]} (пустая после удаления номера кадра)")
            continue

        bad, reason = is_bad_line(line_clean, debug=verbose)
        if bad:
            removed_count += 1
            if verbose:
                print(f"  Удалена строка {idx}: {line.strip()[:80]} ({reason})")
        else:
            cleaned.append(line_clean + '\n')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(''.join(cleaned))

    print(f"  Исходно строк: {original_count}, удалено: {removed_count}, осталось: {len(cleaned)}")
    print(f"  Сохранено в: {output_path}")

def main():
    input_dir = "hh_prog"
    output_dir = "up_izm"
    os.makedirs(output_dir, exist_ok=True)
    print(f"Сканируем папку {input_dir}...")
    files = [f for f in os.listdir(input_dir) if f.endswith('.h')]
    print(f"Найдено {len(files)} файлов .h")
    for filename in files:
        input_path = os.path.join(input_dir, filename)
        output_path = os.path.join(output_dir, filename)
        clean_heidenhain_file(input_path, output_path, verbose=False)
    print("\nГотово.")

if __name__ == "__main__":
    main()