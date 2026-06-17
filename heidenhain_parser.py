import re
from typing import List, Dict, Any, Optional

class HeidenhainParser:
    def __init__(self):
        self.cycle_def_re = re.compile(
            r'^\s*CYCL\s+DEF\s+(?P<number>\d+)\s+(?P<name>\w+)',
            re.IGNORECASE
        )
        self.q_param_re = re.compile(
            r'Q(?P<number>\d+)\s*=\s*(?P<value>[+-]?\d*\.?\d+)'
        )
        self.plane_re = re.compile(
            r'^\s*PLANE\s+(?P<type>\w+)',
            re.IGNORECASE
        )
        self.plane_param_re = re.compile(
            r'(?P<param>SPA|SPB|SPC|TURN|SEQ)\s*(?P<sign>[+-]?)(?P<value>\d*\.?\d*)(?:F(?P<feed>\d+))?',
            re.IGNORECASE
        )

    def _join_lines(self, lines: List[str]) -> List[str]:
        """Объединяет строки, разбитые символом ~ в конце."""
        joined = []
        buffer = ""
        for line in lines:
            stripped = line.strip()
            if stripped == "":
                continue
            if stripped.endswith('~'):
                buffer += stripped[:-1] + " "
            else:
                buffer += stripped
                joined.append(buffer.strip())
                buffer = ""
        if buffer:
            joined.append(buffer.strip())
        return joined

    def _strip_line_numbers(self, lines: List[str]) -> List[str]:
        """Удаляет номера строк в начале (цифры, возможно с точкой, и пробелы)."""
        cleaned = []
        for line in lines:
            # Удаляем начальные цифры и пробелы/точки
            stripped = re.sub(r'^\s*\d+\s*', '', line)
            cleaned.append(stripped)
        return cleaned

    def parse_file(self, filepath: str) -> List[Dict[str, Any]]:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        return self.parse_program(content)

    def parse_program(self, text: str) -> List[Dict[str, Any]]:
        lines = text.splitlines()
        lines = self._join_lines(lines)
        lines = self._strip_line_numbers(lines)  # удаляем номера строк
        blocks = []
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if not line:
                i += 1
                continue
            # Проверяем на начало цикла
            if self.cycle_def_re.match(line):
                block = self._parse_cycle_block(lines, i)
                if block:
                    blocks.append(block)
                    i += block.get("_lines_consumed", 1)
                else:
                    i += 1
            # Проверяем на PLANE
            elif self.plane_re.match(line):
                block = self._parse_plane_line(line)
                blocks.append(block)
                i += 1
            else:
                blocks.append({"type": "other", "code": line})
                i += 1
        return blocks

    def _parse_cycle_block(self, lines: List[str], start_idx: int) -> Optional[Dict[str, Any]]:
        """Парсит блок цикла, начиная со строки CYCL DEF."""
        line = lines[start_idx].strip()
        match = self.cycle_def_re.match(line)
        if not match:
            return None

        number = int(match.group("number"))
        name = match.group("name")

        params = {}
        consumed = 1
        # Ищем параметры в текущей строке (после названия цикла)
        rest_of_line = line[match.end():]
        self._extract_q_params(rest_of_line, params)

        # Затем ищем параметры в следующих строках, пока они начинаются с Q
        for j in range(start_idx + 1, len(lines)):
            next_line = lines[j].strip()
            # Если строка не пустая и содержит Q-параметры - это параметр
            if self._extract_q_params(next_line, params):
                consumed += 1
            else:
                # Если строка не содержит Q-параметров, цикл закончился
                break

        return {
            "type": "cycle",
            "number": number,
            "name": name,
            "params": params,
            "original": line,  # строка с CYCL DEF
            "_lines_consumed": consumed
        }

    def _extract_q_params(self, text: str, params_dict: Dict[str, float]) -> bool:
        """Извлекает все Q-параметры из строки текста и добавляет в словарь."""
        found = False
        for m in self.q_param_re.finditer(text):
            q_num = int(m.group("number"))
            value = float(m.group("value"))
            params_dict[f"Q{q_num}"] = value
            found = True
        return found

    def _parse_plane_line(self, line: str) -> Dict[str, Any]:
        """Парсит строку PLANE, извлекая параметры."""
        line = line.strip()
        match = self.plane_re.match(line)
        plane_type = match.group("type") if match else "UNKNOWN"
        params = {}
        # Ищем параметры во всей строке
        for m in self.plane_param_re.finditer(line):
            param = m.group("param").upper()
            sign = m.group("sign")
            value_str = m.group("value")
            feed = m.group("feed")
            if param == "TURN" and feed:
                # TURN F3000
                value = float(feed)
            else:
                if value_str:
                    value = float(sign + value_str) if sign else float(value_str)
                else:
                    value = 0.0
            params[param] = value
        return {
            "type": "plane",
            "command": f"PLANE {plane_type}",
            "params": params,
            "original": line,  # строка с CYCL DEF
        }
parser = HeidenhainParser()
blocks = parser.parse_file("test_heidenhain.h")
for block in blocks:
    print(block)