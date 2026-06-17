import re
from typing import List, Dict, Any, Optional

class SinumerikParser:
    def __init__(self):
        # Удаление номера кадра (N...) в начале строки
        self.strip_n_re = re.compile(r'^\s*N\d+\s+', re.IGNORECASE)

        # Распознавание цикла после удаления номера кадра
        self.cycle_call_re = re.compile(
            r'^(?P<name>CYCLE\d+)\s*\((?P<params>[^)]*)\)',
            re.IGNORECASE
        )
        # Команды поворота
        self.rotate_re = re.compile(
            r'^(?P<cmd>ROT|TRANS|AROT)\s*(?P<params>.*)$',
            re.IGNORECASE
        )
        self.param_split_re = re.compile(r'\s*,\s*')

    def _strip_n(self, line: str) -> str:
        """Удаляет номер кадра (N...) в начале строки, если есть."""
        return self.strip_n_re.sub('', line)

    def parse_file(self, filepath: str) -> List[Dict[str, Any]]:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        return self.parse_program(content)

    def parse_program(self, text: str) -> List[Dict[str, Any]]:
        lines = text.splitlines()
        blocks = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            # Удаляем номер кадра для анализа
            stripped = self._strip_n(line)
            if not stripped:
                # если после удаления осталась пустая строка, пропускаем
                continue

            # Проверка на вызов цикла
            cycle_match = self.cycle_call_re.match(stripped)
            if cycle_match:
                name = cycle_match.group("name")
                params_str = cycle_match.group("params")
                params = self._parse_cycle_params(params_str)
                blocks.append({
                    "type": "cycle",
                    "name": name.upper(),
                    "params": params,
                    "original": line
                })
                continue

            # Проверка на команду поворота
            rot_match = self.rotate_re.match(stripped)
            if rot_match:
                cmd = rot_match.group("cmd").upper()
                params_str = rot_match.group("params").strip()
                blocks.append({
                    "type": "rotate",
                    "command": cmd,
                    "params": params_str if params_str else None,
                    "original": line
                })
                continue

            # Остальное
            blocks.append({
                "type": "other",
                "code": line
            })
        return blocks

    def _parse_cycle_params(self, params_str: str) -> List[str]:
        if not params_str:
            return []
        if ';' in params_str:
            params_str = params_str.split(';')[0]
        parts = self.param_split_re.split(params_str.strip())
        parts = [p.strip() for p in parts if p.strip() != '']
        return parts

parser = SinumerikParser()
blocks = parser.parse_file("sample.mpf")
for block in blocks:
    print(block)