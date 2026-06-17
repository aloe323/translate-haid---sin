# synthetic_generator_noisy.py (исправленная версия, нумерация 1..9)
import json
import csv
import random
import re
from typing import Dict, List, Tuple

# ========== Конфигурация ==========
NUM_SAMPLES_PER_CYCLE = 500      # было 200
NUM_PLANE_SAMPLES = 500          # было 300
NUM_MOVE_SAMPLES = 3000          # было 2000
NUM_TOOL_CALL_SAMPLES = 400      # было 200
NUM_CYCL_CALL_SAMPLES = 400      # было 200
NUM_MCODE_SAMPLES = 400          # было 200
NUM_COMBINED_SAMPLES = 2000      # было 1000
SHOULD_COMBINE = True

# ========== Диапазоны параметров ==========
PARAM_RANGES = {
    'Q200': (0, 10), 'Q201': (-100, 0), 'Q202': (0, 20),
    'Q203': (-10, 50), 'Q204': (0, 200), 'Q206': (50, 500),
    'Q208': (100, 1000), 'Q210': (0, 5), 'Q211': (0, 5),
    'Q212': (0, 10), 'Q213': (0, 5), 'Q335': (10, 200),
    'Q239': (0.5, 10), 'Q351': (-1, 1), 'Q343': (0, 1),
    'Q344': (1, 50), 'Q355': (1, 3), 'Q253': (100, 1000),
    'Q207': (50, 500), 'Q512': (50, 500), 'Q214': (0, 4),
    'Q336': (0, 360), 'SPA': (-180, 180), 'SPB': (-180, 180),
    'SPC': (-180, 180), 'TURN': (1000, 10000), 'SEQ': (-1, 1),
    'Q395': (0, 1),
}

# ========== Маппинг названий циклов ==========
CYCLE_NAME_BY_ID = {
    '1': 'CYCLE81',
    '2': 'CYCLE81',
    '3': 'CYCLE82',   # бывший 2a
    '4': 'CYCLE83',
    '5': 'CYCLE85',
    '6': 'CYCLE84',
    '7': 'CYCLE70',
    '8': 'CYCLE86',
    '9': 'CYCLE800'
}

def random_value(param_name: str):
    lo, hi = PARAM_RANGES.get(param_name, (0, 10))
    if param_name in ('Q351', 'SEQ'):
        return random.choice([-1, 1])
    if param_name in ('Q200', 'Q201', 'Q202', 'Q203', 'Q204', 'Q206',
                      'Q208', 'Q210', 'Q211', 'Q212', 'Q213', 'Q335',
                      'Q343', 'Q344', 'Q355', 'Q253', 'Q207', 'Q512',
                      'Q214', 'Q336', 'Q395', 'TURN'):
        return random.randint(lo, hi)
    return round(random.uniform(lo, hi), 3)

# ========== Шум ==========
def add_noise(text: str) -> str:
    lines = text.split('\n')
    noisy = []
    for line in lines:
        if random.random() < 0.1:
            noisy.append('')
        words = line.split()
        new_words = []
        for w in words:
            if w.upper() in ('CYCL', 'DEF', 'PLANE', 'L', 'CALL', 'RESET', 'STAY',
                             'SPATIAL', 'TABLE', 'ROT', 'TOOL', 'M3', 'M8', 'M9',
                             'M5', 'M30', 'M0', 'M1'):
                if random.random() < 0.3:
                    w = w.upper() if random.random() < 0.5 else w.lower()
            new_words.append(w)
        new_line = ' '.join(new_words)
        if random.random() < 0.2:
            new_line = '  '.join(new_line.split())
        noisy.append(new_line)
        if random.random() < 0.15:
            noisy.append(f"; random comment {random.randint(1,1000)}")
    if random.random() < 0.1:
        noisy.append('')
    return '\n'.join(noisy)

# ========== Heidenhain-форматирование ==========
def format_heidenhain_cycle(cycle_name: str, params: Dict[str, float]) -> str:
    lines = [f"CYCL DEF {cycle_name} ~"]
    for p, v in sorted(params.items()):
        lines.append(f"{p}={v:+g} ;{p} ~")
    lines[-1] = lines[-1].rstrip(' ~')
    return '\n'.join(lines)

def format_heidenhain_plane(params: Dict[str, float]) -> str:
    parts = []
    for k, v in params.items():
        if k == 'TURN':
            parts.append(f"TURN F{v}")
        else:
            parts.append(f"{k}{v:+g}")
    return f"PLANE SPATIAL " + " ".join(parts) + " TABLE ROT"

# ========== Маппинг параметров ==========
CYCLE_PARAM_ORDER = {
    'CYCLE81': ['RTP', 'RFP', 'SDIS', 'DP', 'DPR', 'F'],
    'CYCLE82': ['RTP', 'RFP', 'SDIS', 'DP', 'DPR', 'DTB', 'F'],
    'CYCLE83': ['RTP', 'RFP', 'SDIS', 'DP', 'DPR', 'FDEP', 'FDPR', 'DAM', 'DTB', 'DTS', 'FRF', 'VARI', '_AXN', '_MDEP', '_VRT', '_DTD', '_DIS1'],
    'CYCLE85': ['RTP', 'RFP', 'SDIS', 'DP', 'DPR', 'FFR', 'RFR', 'DTB'],
    'CYCLE84': ['RTP', 'RFP', 'SDIS', 'DP', 'DPR', 'DTB', 'PIT', 'SDR', 'SDAC', 'ENC', 'FLT', '_ITP', '_TYP', '_SD', '_VARI', '_DAM', '_RT', '_RT1', '_RT2'],
    'CYCLE86': ['RTP', 'RFP', 'SDIS', 'DP', 'DPR', 'DTB', 'DIR', '_PA', '_PO', '_DLL', '_FFR', '_RFR'],
    'CYCLE70': ['_TYP', '_RAD', '_PIT', '_DEP', 'DIR', '_DAM', '_VRT', '_F', '_FALD', '_FAL', '_STAT', '_VAR', '_POS', '_PA', '_PO', '_AP', '_RPO', '_RPAP', '_RPS', '_DPOS', '_WZ', '_DM', '_DS', '_DML', '_DZ', '_NR', '_BL', '_INC', '_WMP', '_WZP', '_AP1', '_RPO1', '_RPAP1', '_RPS1', '_DPOS1'],
    'CYCLE800': ['_MODE', '_X', '_Y', '_Z', '_R', '_TYP', '_PAR', '_NEXT', '_DZ', '_DST', '_V', '_PR'],
}

MAPPING_RULES = {
    '1': {
        'heidenhain_to_sinumerik': {'Q200': 'SDIS', 'Q201': 'DP', 'Q206': 'F', 'Q203': 'RFP', 'Q204': 'RTP'},
        'defaults': {'RTP': 0, 'DPR': 0}
    },
    '2': {  # CYCLE81 без выдержки
        'heidenhain_to_sinumerik': {'Q200': 'SDIS', 'Q201': 'DP', 'Q206': 'F', 'Q203': 'RFP', 'Q204': 'RTP'},
        'defaults': {'RTP': 0, 'DPR': 0}
    },
    '3': {  # CYCLE82 (бывший 2a)
        'heidenhain_to_sinumerik': {'Q200': 'SDIS', 'Q201': 'DP', 'Q206': 'F', 'Q203': 'RFP', 'Q204': 'RTP', 'Q211': 'DTB'},
        'defaults': {'RTP': 0, 'DPR': 0}
    },
    '4': {
        'heidenhain_to_sinumerik': {'Q200': 'SDIS', 'Q201': 'DP', 'Q203': 'RFP', 'Q204': 'RTP', 'Q206': 'F', 'Q202': 'FDEP', 'Q212': 'DAM', 'Q213': 'VARI', 'Q205': '_MDEP', 'Q211': 'DTB', 'Q210': 'DTS', 'Q208': 'FRF'},
        'defaults': {'FDPR': 0, '_AXN': 0, '_VRT': 0, '_DTD': 0, '_DIS1': 0}
    },
    '5': {
        'heidenhain_to_sinumerik': {'Q200': 'SDIS', 'Q201': 'DP', 'Q203': 'RFP', 'Q204': 'RTP', 'Q206': 'FFR', 'Q208': 'RFR', 'Q211': 'DTB'},
        'defaults': {'DPR': 0}
    },
    '6': {
        'heidenhain_to_sinumerik': {'Q200': 'SDIS', 'Q201': 'DP', 'Q203': 'RFP', 'Q204': 'RTP', 'Q211': 'DTB'},
        'defaults': {'DPR': 0, 'PIT': 1.5, 'SDR': 0, 'SDAC': 0, 'ENC': 0, 'FLT': 0, '_ITP': 0, '_TYP': 0, '_SD': 0, '_VARI': 0, '_DAM': 0, '_RT': 0, '_RT1': 0, '_RT2': 0}
    },
    '7': {
        'heidenhain_to_sinumerik': {'Q335': '_RAD', 'Q239': '_PIT', 'Q201': '_DEP', 'Q351': 'DIR', 'Q207': '_F', 'Q253': '_FALD', 'Q200': '_RPS', 'Q203': '_RPAP', 'Q204': '_RPO', 'Q355': '_NR'},
        'defaults': {'_TYP': 0, '_DAM': 0, '_VRT': 0, '_FAL': 0, '_STAT': 0, '_VAR': 0, '_POS': 0, '_PA': 0, '_PO': 0, '_AP': 0, '_DPOS': 0, '_WZ': 0, '_DM': 0, '_DS': 0, '_DML': 0, '_DZ': 0, '_BL': 0, '_INC': 0, '_WMP': 0, '_WZP': 0, '_AP1': 0, '_RPO1': 0, '_RPAP1': 0, '_RPS1': 0, '_DPOS1': 0}
    },
    '8': {
        'heidenhain_to_sinumerik': {'Q200': 'SDIS', 'Q201': 'DP', 'Q203': 'RFP', 'Q204': 'RTP', 'Q206': '_FFR', 'Q208': '_RFR', 'Q211': 'DTB', 'Q214': 'DIR', 'Q336': '_PO'},
        'defaults': {'DPR': 0, '_PA': 0, '_DLL': 0}
    },
    '9': {
        'heidenhain_to_sinumerik': {'SPA': '_X', 'SPB': '_Y', 'SPC': '_Z', 'TURN': '_V', 'SEQ': '_TYP'},
        'defaults': {'_MODE': 1, '_R': 0, '_PAR': 0, '_NEXT': 0, '_DZ': 0, '_DST': 0, '_PR': 0}
    },
}

def map_heidenhain_to_sinumerik_params(cycle_id: str, generated_params: Dict) -> List:
    rules = MAPPING_RULES.get(cycle_id)
    if not rules:
        return []
    hei_to_sin = rules['heidenhain_to_sinumerik']
    defaults = rules.get('defaults', {})
    sinum_name = CYCLE_NAME_BY_ID.get(cycle_id, 'CYCLE81')
    order = CYCLE_PARAM_ORDER.get(sinum_name, [])
    param_values = []
    for sin_param in order:
        matched = False
        for hei_param, sin_p in hei_to_sin.items():
            if sin_p == sin_param:
                value = generated_params.get(hei_param, 0)
                if sin_param == 'DIR' and hei_param == 'Q351':
                    value = 2 if value == 1 else 3
                elif sin_param == '_TYP' and hei_param == 'SEQ':
                    value = 0 if value == -1 else 1
                elif sin_param in ('_NR', 'VARI'):
                    value = int(value)
                param_values.append(value)
                matched = True
                break
        if not matched:
            param_values.append(defaults.get(sin_param, 0))
    return param_values

def generate_cycle_pair(entry: Dict) -> Tuple[str, str]:
    cycle_id = str(entry['id'])
    heidenhain_cycle = entry['heidenhain_cycle']
    sinumerik_cycle = entry['sinumerik_cycle']
    params_list = entry['parameters']
    generated = {}
    for p in params_list:
        hei_param = p['heidenhain_param']
        if hei_param is not None:
            generated[hei_param] = random_value(hei_param)
    # Убрана логика замены 2 на 2a
    name_part = heidenhain_cycle.split(' ', 2)[-1]
    base = format_heidenhain_cycle(name_part, generated)
    sinum_params = map_heidenhain_to_sinumerik_params(cycle_id, generated)
    target = f"{sinumerik_cycle}" + '(' + ', '.join(str(v) for v in sinum_params) + ')'
    return add_noise(base), target

def generate_plane_pair(entry: Dict) -> Tuple[str, str]:
    params_list = entry['parameters']
    generated = {}
    for p in params_list:
        hei_param = p['heidenhain_param']
        if hei_param is not None:
            generated[hei_param] = random_value(hei_param)
    base = format_heidenhain_plane(generated)
    sinum_params = map_heidenhain_to_sinumerik_params('9', generated)  # теперь plane id=9
    target = f"CYCLE800(" + ', '.join(str(v) for v in sinum_params) + ')'
    return add_noise(base), target

# ========== Генератор перемещений ==========
def generate_move_pair() -> Tuple[str, str]:
    x = random.randint(-200, 200)
    y = random.randint(-200, 200)
    z = random.randint(-100, 100)
    rapid = random.choice([True, False])
    if rapid:
        hei = f"L X{x:+d} Y{y:+d} Z{z:+d} R0 FMAX"
        sin = f"G0 X{x} Y{y} Z{z}"
    else:
        feed = random.choice([100, 200, 500, 1000, 1500])
        hei = f"L X{x:+d} Y{y:+d} Z{z:+d} F{feed}"
        sin = f"G1 X{x} Y{y} Z{z} F{feed}"
    if random.random() < 0.2:
        corr = random.choice(['RL', 'RR'])
        hei = hei.replace('R0', corr)
        sin = sin.replace('G0', 'G41' if corr == 'RL' else 'G42')
    return add_noise(hei), sin

# ========== Генератор вызова инструмента ==========
def generate_tool_call_pair() -> Tuple[str, str]:
    tool_num = random.randint(1, 10)
    speed = random.choice([500, 800, 1000, 1200, 1500, 2000])
    dia = round(random.uniform(3, 20), 1)
    hei = f"TOOL CALL {tool_num} Z S{speed} DR-{dia}"
    sin = f'T="{tool_num:02d}" D1 M6'
    return add_noise(hei), sin

# ========== Генератор CYCL CALL ==========
def generate_cycl_call_pair() -> Tuple[str, str]:
    return add_noise("CYCL CALL"), "CYCL CALL"

# ========== Генератор M-кодов ==========
M_CODES = ['M3', 'M8', 'M9', 'M5', 'M30']
def generate_mcode_pair() -> Tuple[str, str]:
    m = random.choice(M_CODES)
    return add_noise(m), m

# ========== Комбинированные программы ==========
def generate_combined_sample(pairs_pool: List[Tuple[str, str, str]], num_blocks: int) -> Tuple[str, str]:
    sample = random.sample(pairs_pool, num_blocks)
    src = '\n'.join(p[0] for p in sample)
    tgt = '\n'.join(p[1] for p in sample)
    return add_noise(src), tgt

# ========== Основная функция ==========
def main():
    with open('cycle_mapping.json', encoding='utf-8') as f:
        mapping = json.load(f)

    all_pairs = []

    # 1. Циклы (id от 1 до 8, исключая 9 - PLANE)
    for entry in mapping:
        if str(entry['id']) in ('1','2','3','4','5','6','7','8'):
            for _ in range(NUM_SAMPLES_PER_CYCLE):
                src, tgt = generate_cycle_pair(entry)
                all_pairs.append((src, tgt, 'cycle'))

    # 2. PLANE (id=9)
    plane_entry = next(e for e in mapping if e['id'] == 9)
    for _ in range(NUM_PLANE_SAMPLES):
        src, tgt = generate_plane_pair(plane_entry)
        all_pairs.append((src, tgt, 'plane'))

    # 3. Линейные перемещения
    for _ in range(NUM_MOVE_SAMPLES):
        src, tgt = generate_move_pair()
        all_pairs.append((src, tgt, 'move'))

    # 4. TOOL CALL
    for _ in range(NUM_TOOL_CALL_SAMPLES):
        src, tgt = generate_tool_call_pair()
        all_pairs.append((src, tgt, 'tool'))

    # 5. CYCL CALL
    for _ in range(NUM_CYCL_CALL_SAMPLES):
        src, tgt = generate_cycl_call_pair()
        all_pairs.append((src, tgt, 'cyc_call'))

    # 6. M-коды
    for _ in range(NUM_MCODE_SAMPLES):
        src, tgt = generate_mcode_pair()
        all_pairs.append((src, tgt, 'mcode'))

    # 7. Комбинированные программы
    if SHOULD_COMBINE:
        for _ in range(NUM_COMBINED_SAMPLES):
            num = random.randint(2, 5)
            src, tgt = generate_combined_sample(all_pairs, num)
            all_pairs.append((src, tgt, 'combined'))

    random.shuffle(all_pairs)
    with open('synthetic_noisy.csv', 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['source', 'target', 'type'])
        writer.writerows(all_pairs)

    print(f"Создано {len(all_pairs)} пар в synthetic_noisy.csv")

if __name__ == '__main__':
    main()