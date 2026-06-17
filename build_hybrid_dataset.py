import csv
import re
from pathlib import Path
from typing import List, Tuple, Dict, Any

# Импортируем ваши парсеры (они должны возвращать блоки с уже извлечёнными параметрами)
from heidenhain_parser import HeidenhainParser
from sinumerik_parser import SinumerikParser

# ================= Маппинг Heidenhain -> Sinumerik =================
# Для каждого типа цикла задан стандартный порядок параметров, используемый в Sinumerik.
# Порядок важен: кортеж (Q-имя, позиция в целевом списке). Если параметра нет, позиция 0.
# Для CYCLE81 (CYCL DEF 200) : RTP, RFP, SDIS, DP, DPR, F
CYCL200_ORDER = [
    ('Q204', 'RTP'), ('Q203', 'RFP'), ('Q200', 'SDIS'), ('Q201', 'DP'),
    (None, 'DPR', 0),  # DPR всегда 0, если не задан (в Heidenhain нет аналога)
    ('Q206', 'F'),
]
# CYCLE82 (CYCL DEF 201)
CYCL201_ORDER = [
    ('Q204', 'RTP'), ('Q203', 'RFP'), ('Q200', 'SDIS'), ('Q201', 'DP'),
    (None, 'DPR', 0),
    ('Q211', 'DTB'), ('Q206', 'F'),
]
# CYCLE83 (CYCL DEF 203)
CYCL203_ORDER = [
    ('Q204', 'RTP'), ('Q203', 'RFP'), ('Q200', 'SDIS'), ('Q201', 'DP'),
    (None, 'DPR', 0),
    ('Q202', 'FDEP'), ('Q212', 'DAM'), ('Q211', 'DTB'), ('Q210', 'DTS'),
    ('Q208', 'FRF'), ('Q213', 'VARI'),
]
# CYCLE84 (CYCL DEF 205)
CYCL205_ORDER = [
    ('Q204', 'RTP'), ('Q203', 'RFP'), ('Q200', 'SDIS'), ('Q201', 'DP'),
    (None, 'DPR', 0),
    ('Q211', 'DTB'),
]
# CYCLE85 (CYCL DEF 204)
CYCL204_ORDER = [
    ('Q204', 'RTP'), ('Q203', 'RFP'), ('Q200', 'SDIS'), ('Q201', 'DP'),
    (None, 'DPR', 0),
    ('Q206', 'FFR'), ('Q208', 'RFR'), ('Q211', 'DTB'),
]
# CYCLE86 (CYCL DEF 207)
CYCL207_ORDER = [
    ('Q204', 'RTP'), ('Q203', 'RFP'), ('Q200', 'SDIS'), ('Q201', 'DP'),
    (None, 'DPR', 0),
    ('Q206', '_FFR'), ('Q208', '_RFR'), ('Q211', 'DTB'),
    ('Q214', 'DIR'), ('Q336', '_PO'),
]
# CYCLE70 (CYCL DEF 206)  – непростой, берём фиксированный порядок из документации
CYCL206_ORDER = [
    ('Q204', 'RTP'), ('Q203', 'RFP'), ('Q200', 'SDIS'), ('Q201', 'DP'),
    (None, 'DPR', 0),
    ('Q335', '_RAD'), ('Q239', '_PIT'), ('Q351', 'DIR'),
    ('Q207', '_F'), ('Q253', '_FALD'), ('Q355', '_NR'),
]
# PLANE SPATIAL -> CYCLE800
PLANE_TO_CYCLE800 = [
    ('SPA', '_X'), ('SPB', '_Y'), ('SPC', '_Z'),
    ('TURN', '_V'), ('SEQ', '_TYP'),
]

CYCLE_ORDER_MAP = {
    'CYCL DEF 200': CYCL200_ORDER,
    'CYCL DEF 201': CYCL201_ORDER,
    'CYCL DEF 203': CYCL203_ORDER,
    'CYCL DEF 204': CYCL204_ORDER,
    'CYCL DEF 205': CYCL205_ORDER,
    'CYCL DEF 206': CYCL206_ORDER,
    'CYCL DEF 207': CYCL207_ORDER,
}

def extract_q_values(source: str) -> Dict[str, str]:
    """Извлекает Q-параметры и их значения из строки Heidenhain."""
    q_map = {}
    for match in re.finditer(r'Q(\d+)\s*=\s*([+-]\d+(?:\.\d+)?)', source):
        q_map[f'Q{match.group(1)}'] = match.group(2)
    return q_map

def build_cycle_target(cycle_def: str, q_values: Dict[str, str]) -> str:
    """Формирует строку Sinumerik-цикла с правильным порядком параметров."""
    order = CYCLE_ORDER_MAP.get(cycle_def)
    if not order:
        return None
    params = []
    for entry in order:
        if isinstance(entry, tuple):
            if entry[0] is None:  # фиксированное значение
                params.append(str(entry[2]))
            else:
                val = q_values.get(entry[0], '0')
                # для целых параметров убираем "+" и лишние ведущие нули
                if val.startswith('+'):
                    val = val[1:]
                elif val.startswith('-'):
                    val = val[0] + val[1:].lstrip('0') or '0'
                params.append(val)
        else:
            params.append('0')  # запасной
    # Удаляем trailing zeros? Оставим как есть.
    # Для CYCLE81/82 конечные неиспользуемые параметры можно опустить, но для простоты оставим.
    # Обрезаем хвостовые нули, если нужно (опционально)
    while params and params[-1] == '0':
        params.pop()
    cycle_name = {
        'CYCL DEF 200': 'CYCLE81', 'CYCL DEF 201': 'CYCLE82',
        'CYCL DEF 203': 'CYCLE83', 'CYCL DEF 204': 'CYCLE85',
        'CYCL DEF 205': 'CYCLE84', 'CYCL DEF 206': 'CYCLE70',
        'CYCL DEF 207': 'CYCLE86',
    }[cycle_def]
    return f"{cycle_name}({', '.join(params)})"

def build_plane_target(source: str) -> str:
    """Переводит PLANE SPATIAL в CYCLE800."""
    vals = {}
    for key in ('SPA', 'SPB', 'SPC', 'TURN', 'SEQ'):
        m = re.search(fr'{key}([+-]\d+(?:\.\d+)?)', source)
        if m:
            vals[key] = m.group(1)
    if not vals:
        return None
    # CYCLE800(1, SPA, SPB, SPC, 0, SEQ, 0,0,0,0, TURN, 0)
    spa = vals.get('SPA', '0')
    spb = vals.get('SPB', '0')
    spc = vals.get('SPC', '0')
    turn = vals.get('TURN', '0')
    seq = vals.get('SEQ', '+1')
    seq_val = '1' if seq.startswith('+') else '0'  # 1 для SEQ+1, 0 для SEQ-1
    return f"CYCLE800(1, {spa}, {spb}, {spc}, 0, {seq_val}, 0, 0, 0, 0, {turn}, 0)"

def correct_target(source: str, target: str, block_type: str) -> str:
    """Проверяет и исправляет target на основе source и маппинга."""
    if block_type == 'cycle':
        # Определяем номер цикла
        m = re.search(r'CYCL\s+DEF\s+(\d{3})', source)
        if not m:
            return target  # не цикл
        cyl_def = f"CYCL DEF {m.group(1)}"
        q_vals = extract_q_values(source)
        new_target = build_cycle_target(cyl_def, q_vals)
        return new_target if new_target else target
    elif block_type == 'plane':
        new_target = build_plane_target(source)
        return new_target if new_target else target
    else:
        return target

def load_synthetic(csv_path: str) -> List[Tuple[str, str, str]]:
    pairs = []
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader)  # заголовок
        for row in reader:
            if len(row) < 3:
                continue
            source, target, typ = row[0], row[1], row[2]
            pairs.append((source, target, typ))
    return pairs

def process_real_pairs(folder: Path) -> List[Tuple[str, str, str]]:
    # ... ваш существующий код, но обязательно после извлечения target пропустите его через correct_target
    pass

def main():
    synthetic_csv = "synthetic_noisy.csv"
    real_folder = Path("up_izm")
    output_csv = "hybrid_dataset_corrected.csv"

    # Загружаем синтетику и сразу корректируем target
    print("Корректировка синтетического датасета...")
    synthetic_pairs_raw = load_synthetic(synthetic_csv)
    corrected_synthetic = []
    for src, tgt, typ in synthetic_pairs_raw:
        new_tgt = correct_target(src, tgt, typ)
        corrected_synthetic.append((src, new_tgt, typ))
    print(f"Исправлено {len(corrected_synthetic)} пар.")

    # Реальные данные (ваши функции)
    real_pairs_raw = []  # process_real_pairs(real_folder)
    corrected_real = [(src, correct_target(src, tgt, typ), typ) for src, tgt, typ in real_pairs_raw]

    all_pairs = corrected_synthetic + corrected_real

    with open(output_csv, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['source', 'target', 'type'])
        writer.writerows(all_pairs)
    print(f"\nИтоговый датасет сохранён в {output_csv}")

if __name__ == "__main__":
    main()