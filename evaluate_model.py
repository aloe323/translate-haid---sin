# evaluate_improved.py – оценка качества Qwen2.5‑1.5B + LoRA и график потерь с метриками
import torch
import json
import os
import glob
import matplotlib.pyplot as plt
from datasets import load_dataset
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import PeftModel
import evaluate
from tqdm import tqdm

# ========== Настройки (измените под свою конфигурацию) ==========
BASE_MODEL_NAME = "Qwen/Qwen2.5-1.5B-Instruct"   # базовая модель 1.5B
ADAPTER_PATH = "models/qwen_1.5b_final/checkpoint-23400"         # папка с сохранённым LoRA-адаптером
DATASET_PATH = "mixed_clean.jsonl"               # очищенный датасет
OUTPUT_PLOT = "training_loss_metrics-23400.png"        # файл для графика

TEST_SIZE = 0.1                                  # 10% от полного датасета для теста
MAX_EVAL_SAMPLES = 200                           # ограничение для скорости
MAX_NEW_TOKENS = 64                              # длина генерируемого Sinumerik-кода
# ================================================================

# 0. Проверка доступности GPU
print("=" * 50)
print("Проверка аппаратного ускорения:")
if torch.cuda.is_available():
    print(f"  ✅ CUDA доступна. Количество GPU: {torch.cuda.device_count()}")
    print(f"  Имя текущего устройства: {torch.cuda.get_device_name(0)}")
    device = torch.device("cuda")
else:
    print("  ❌ CUDA НЕ доступна. Будет использован CPU (очень медленно).")
    device = torch.device("cpu")
print(f"  Основное устройство для вычислений: {device}")
print("=" * 50)

# 1. Загрузка модели с адаптером
print("\n[1/6] Загрузка токенизатора и базовой модели...")
tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL_NAME, trust_remote_code=True)
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token
print("  Токенизатор загружен.")

print("  Загрузка базовой модели (возможно, потребуется время)...")
base_model = AutoModelForCausalLM.from_pretrained(
    BASE_MODEL_NAME,
    dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
    device_map="auto",
    trust_remote_code=True,
)
print("  Базовая модель загружена.")

print(f"  Загрузка LoRA-адаптера из {ADAPTER_PATH}...")
model = PeftModel.from_pretrained(base_model, ADAPTER_PATH)
model.eval()
print("  Адаптер применён, модель переведена в режим оценки.")

# 2. Подготовка тестовых данных
print(f"\n[2/6] Загрузка датасета {DATASET_PATH}...")
dataset = load_dataset("json", data_files=DATASET_PATH, split="train")
print(f"  Исходный размер датасета: {len(dataset)} примеров.")
dataset = dataset.filter(lambda x: x['instruction'].strip() and x['output'].strip())
print(f"  После очистки пустых строк: {len(dataset)} примеров.")

print(f"  Разделение на train/test (test_size={TEST_SIZE})...")
dataset = dataset.train_test_split(test_size=TEST_SIZE, seed=42)
test_dataset = dataset["test"]
print(f"  Тестовых примеров: {len(test_dataset)}. Используем до {MAX_EVAL_SAMPLES}.")
test_dataset = test_dataset.select(range(min(len(test_dataset), MAX_EVAL_SAMPLES)))
print(f"  Реальный размер тестовой выборки для оценки: {len(test_dataset)} примеров.")

# 3. Функция перевода
def translate(instruction: str) -> str:
    user_content = f"Translate this Heidenhain block:\n{instruction}\nSinumerik block:"
    messages = [
        {
            "role": "system",
            "content": "You are a precise CNC translator from Heidenhain to Sinumerik. Only output the Sinumerik code, without any additional text."
        },
        {"role": "user", "content": user_content}
    ]
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(text, return_tensors="pt").to(model.device)
    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=MAX_NEW_TOKENS,
            temperature=0.0,
            do_sample=False,
            repetition_penalty=1.2,
            eos_token_id=tokenizer.eos_token_id,
            pad_token_id=tokenizer.pad_token_id,
        )
    response = tokenizer.decode(outputs[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
    return response.strip()

# 4. Вычисление метрик
print("\n[3/6] Загрузка метрик BLEU и Exact Match...")
bleu_metric = evaluate.load("bleu")
exact_match_metric = evaluate.load("exact_match")

predictions = []
references = []

print(f"[4/6] Генерация переводов для {len(test_dataset)} примеров (это займёт время)...")
for idx, example in enumerate(tqdm(test_dataset, desc="Инференс")):
    if idx % 50 == 0 and idx > 0:
        print(f"    Обработано {idx} примеров из {len(test_dataset)}")
    pred = translate(example["instruction"])
    ref = example["output"]
    predictions.append(pred)
    references.append(ref)

print("\n[5/6] Вычисление итоговых метрик...")
bleu_score = bleu_metric.compute(predictions=predictions, references=[[r] for r in references])
em_score = exact_match_metric.compute(predictions=predictions, references=references)

print(f"\n--- РЕЗУЛЬТАТЫ ОЦЕНКИ ---")
print(f"BLEU: {bleu_score['bleu']:.4f}")
print(f"Exact Match: {em_score['exact_match']:.4f}")
print("----------------------------")

# 5. График потерь из логов обучения
print(f"\n[6/6] Построение графика потерь...")
state_files = glob.glob(os.path.join(ADAPTER_PATH, "checkpoint-*", "trainer_state.json"))
if not state_files:
    state_files = glob.glob(os.path.join(ADAPTER_PATH, "trainer_state.json"))
if not state_files:
    print("Не найдены файлы trainer_state.json для графика потерь.")
    # Всё равно показываем метрики на пустом графике
    plt.figure(figsize=(8, 5))
    plt.text(0.5, 0.5, f"BLEU = {bleu_score['bleu']:.4f}\nExact Match = {em_score['exact_match']:.4f}",
             transform=plt.gca().transAxes, fontsize=12, verticalalignment='center', horizontalalignment='center')
    plt.axis('off')
    plt.savefig(OUTPUT_PLOT)
    print(f"График (только метрики) сохранён в {OUTPUT_PLOT}")
    plt.show()
else:
    state_files.sort()
    latest = state_files[-1]
    print(f"  Загрузка логов обучения из {latest}...")
    with open(latest, 'r') as f:
        log_history = json.load(f)["log_history"]

    steps, train_loss, eval_steps, eval_loss = [], [], [], []
    for entry in log_history:
        if "loss" in entry and "step" in entry:
            steps.append(entry["step"])
            train_loss.append(entry["loss"])
        if "eval_loss" in entry and "step" in entry:
            eval_steps.append(entry["step"])
            eval_loss.append(entry["eval_loss"])
    print(f"  Извлечено {len(train_loss)} записей train_loss и {len(eval_loss)} записей eval_loss.")

    plt.figure(figsize=(8, 5))
    if train_loss:
        plt.plot(steps[:len(train_loss)], train_loss, label="Train Loss", marker="o", markersize=3)
    if eval_loss:
        plt.plot(eval_steps, eval_loss, label="Eval Loss", marker="s", markersize=4)
    plt.xlabel("Steps")
    plt.ylabel("Loss")
    plt.title("Training and Evaluation Loss (Qwen2.5‑1.5B + LoRA)")

    metric_text = f"BLEU = {bleu_score['bleu']:.4f}\nExact Match = {em_score['exact_match']:.4f}"
    plt.gca().text(0.95, 0.95, metric_text,
                   transform=plt.gca().transAxes,
                   fontsize=10,
                   verticalalignment='top',
                   horizontalalignment='right',
                   bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))

    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(OUTPUT_PLOT)
    print(f"График потерь с метриками сохранён в {OUTPUT_PLOT}")
    plt.show()

print("\n✅ Оценка завершена.")