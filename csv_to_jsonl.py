# csv_to_jsonl.py
import json
import csv

INPUT_CSV = "hybrid_dataset_corrected.csv"
OUTPUT_JSONL = "mixed_instructions.jsonl"

INSTRUCTION_TEMPLATE = (
    "Translate the following Heidenhain NC code block to Sinumerik. "
    "Only output the Sinumerik code, without any additional text.\n"
    "Heidenhain block:\n{source}\nSinumerik block:"
)

with open(INPUT_CSV, encoding='utf-8') as f_in, \
     open(OUTPUT_JSONL, 'w', encoding='utf-8') as f_out:
    reader = csv.DictReader(f_in)
    for row in reader:
        source = row['source'].strip()
        target = row['target'].strip()
        if not source or not target:
            continue
        entry = {
            "instruction": INSTRUCTION_TEMPLATE.format(source=source),
            "input": "",
            "output": target,
        }
        f_out.write(json.dumps(entry, ensure_ascii=False) + '\n')

print(f"Готово: {OUTPUT_JSONL}")