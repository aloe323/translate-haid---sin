# translate_qwen.py – перевод Heidenhain -> Sinumerik (для Qwen2.5-1.5B + LoRA)
import torch
import argparse
import os
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from heidenhain_parser import HeidenhainParser   # предполагается, что этот модуль существует

def parse_args():
    p = argparse.ArgumentParser(description="Перевод Heidenhain NC-кода в Sinumerik")
    p.add_argument("input", help="Путь к входному .h файлу")
    p.add_argument("-m", "--model", default="models/qwen_1.5b_final",
                   help="Папка с обученным LoRA-адаптером (по умолчанию: models/qwen_1.5b_final)")
    p.add_argument("-o", "--output", help="Выходной файл (по умолчанию: имя_входного_файла_sin.txt)")
    return p.parse_args()

def load_model_and_tokenizer(adapter_path: str):
    # Преобразуем в абсолютный путь
    adapter_path = os.path.abspath(adapter_path)
    if not os.path.isdir(adapter_path):
        raise FileNotFoundError(f"Папка адаптера не найдена: {adapter_path}")

    base_model_name = "Qwen/Qwen2.5-1.5B-Instruct"
    print(f"Загружаем токенизатор из {base_model_name}...")
    tokenizer = AutoTokenizer.from_pretrained(
        base_model_name,
        trust_remote_code=True,
    )
    # Устанавливаем pad_token, как в обучении
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    print("Загружаем базовую модель (FP16)...")
    base_model = AutoModelForCausalLM.from_pretrained(
        base_model_name,
        torch_dtype=torch.float16,
        device_map="auto",
        trust_remote_code=True,
    )
    print(f"Подключаем LoRA-адаптер из {adapter_path}...")
    model = PeftModel.from_pretrained(
        base_model,
        adapter_path,
        is_trainable=False,
        local_files_only=True,   # только локальные файлы (убедитесь, что адаптер сохранён)
    )
    model.eval()
    return model, tokenizer

def translate_block(model, tokenizer, heidenhain_code: str) -> str:
    # Формат сообщений – в точности как при обучении (SFTTrainer использовал apply_chat_template)
    user_content = f"Translate this Heidenhain block:\n{heidenhain_code}\nSinumerik block:"
    messages = [
        {
            "role": "system",
            "content": "You are a precise CNC translator from Heidenhain to Sinumerik. Only output the Sinumerik code, without any additional text."
        },
        {"role": "user", "content": user_content},
        # assistant ответ будет сгенерирован, поэтому его не добавляем
    ]
    # add_generation_prompt=True добавит "<|im_start|>assistant\n"
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(text, return_tensors="pt").to(model.device)

    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=64,
            temperature=0.0,           # детерминированный вывод
            do_sample=False,
            repetition_penalty=1.2,
            pad_token_id=tokenizer.pad_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )
    # Извлекаем только сгенерированную часть (после входного промпта)
    response = tokenizer.decode(outputs[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
    return response.strip()

def main():
    args = parse_args()

    if not os.path.isfile(args.input):
        print(f"ОШИБКА: входной файл не найден: {args.input}")
        return

    if args.output is None:
        base = os.path.splitext(args.input)[0]
        args.output = base + "_sin.txt"

    print(f"Вход: {args.input}")
    print(f"Модель (адаптер): {args.model}")
    print(f"Выход: {args.output}")

    # Загрузка модели
    model, tokenizer = load_model_and_tokenizer(args.model)

    # Парсинг Heidenhain-файла
    print(f"Парсим {args.input}...")
    parser = HeidenhainParser()
    blocks = parser.parse_file(args.input)
    print(f"Найдено блоков: {len(blocks)}")

    translated = []
    for i, blk in enumerate(blocks, 1):
        # Извлекаем оригинальный текст блока (в зависимости от типа)
        if blk['type'] == 'cycle':
            original = blk.get('original') or f"CYCL DEF {blk['number']} {blk['name']} ~\n" + \
                       '\n'.join(f"{k}={v:+g}" for k, v in blk['params'].items())
        elif blk['type'] == 'plane':
            original = blk.get('original') or f"PLANE {blk['command']} " + \
                       ' '.join(f"{k}{v:+g}" for k, v in blk['params'].items())
        else:
            original = blk.get('code', '')

        if not original:
            continue

        print(f"\nБлок {i}:")
        print(f"  [Heidenhain] {original[:100]}...")
        result = translate_block(model, tokenizer, original)
        print(f"  [Sinumerik] {result}")
        translated.append(result)

    # Запись результата
    with open(args.output, 'w', encoding='utf-8') as f:
        f.write('\n'.join(translated))
    print(f"\nПеревод сохранён в {args.output}")

if __name__ == "__main__":
    main()
r'''
C:\Users\Energy\AppData\Local\Programs\Python\Python312\python.exe translate_qwen.py up_for_test/120.h -m models/qwen_1.5b_final\checkpoint-12600 -o up_for_test/120_sin.txt
'''
# python translate_qwen.py up_for_test/1.h -m models/qwen_1.5b_final\checkpoint-200 -o up_for_test/1_sin.txt