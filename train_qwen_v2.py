# train_qwen_1.5b_final.py – финальное обучение Qwen 2.5‑1.5B + LoRA
import torch
from datasets import load_dataset
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    BitsAndBytesConfig,
    TrainingArguments,
)
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from trl import SFTTrainer, DataCollatorForCompletionOnlyLM

# ========== 1. Проверка GPU ==========
if not torch.cuda.is_available():
    raise RuntimeError("Требуется GPU")
device_id = torch.cuda.current_device()
gpu_name = torch.cuda.get_device_name(device_id)
total_mem_gb = torch.cuda.get_device_properties(device_id).total_memory / 1e9
print(f"GPU: {gpu_name} ({total_mem_gb:.1f} ГБ)")

# ========== 2. Конфигурация ==========
MODEL_NAME = "Qwen/Qwen2.5-1.5B-Instruct"
DATASET_PATH = "mixed_instructions.jsonl"        # создан из объединённого датасета
OUTPUT_DIR = "models/qwen_1.5b_final"
MAX_LENGTH = 512
BATCH_SIZE = 1
GRAD_ACCUM = 8
EPOCHS = 20
LEARNING_RATE = 3e-5
WARMUP_STEPS = 200
WEIGHT_DECAY = 0.05

# ========== 3. Загрузка датасета ==========
dataset = load_dataset("json", data_files=DATASET_PATH, split="train")
dataset = dataset.filter(lambda x: x['instruction'].strip() and x['output'].strip())
dataset = dataset.train_test_split(test_size=0.05, seed=42)
train_dataset = dataset["train"]
eval_dataset = dataset["test"]
print(f"Train: {len(train_dataset)}, Eval: {len(eval_dataset)}")

# ========== 4. Токенизатор ==========
tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, trust_remote_code=True)
tokenizer.pad_token = tokenizer.eos_token

# ========== 5. Модель с 4-битным квантованием ==========
bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_compute_dtype=torch.float16,
    bnb_4bit_use_double_quant=True,
)
model = AutoModelForCausalLM.from_pretrained(
    MODEL_NAME,
    quantization_config=bnb_config,
    device_map="auto",
    trust_remote_code=True,
)
model = prepare_model_for_kbit_training(model)

# Экономия памяти
if hasattr(model, "gradient_checkpointing_enable"):
    model.gradient_checkpointing_enable()
    print("Gradient checkpointing включён")

# ========== 6. LoRA ==========
lora_config = LoraConfig(
    r=8,
    lora_alpha=32,
    target_modules=["q_proj", "v_proj"],
    lora_dropout=0.05,
    bias="none",
    task_type="CAUSAL_LM",
)
model = get_peft_model(model, lora_config)
model.print_trainable_parameters()

# ========== 7. Форматирование (единый шаблон с инференсом) ==========
def format_instruction(example):
    user_content = f"Translate this Heidenhain block:\n{example['instruction']}\nSinumerik block:"
    messages = [
        {"role": "system", "content": "You are a precise CNC translator from Heidenhain to Sinumerik. Only output the Sinumerik code, without any additional text."},
        {"role": "user", "content": user_content},
        {"role": "assistant", "content": example['output']}
    ]
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    return {"text": text}

train_dataset = train_dataset.map(format_instruction)
eval_dataset = eval_dataset.map(format_instruction)

# ========== 8. Data collator ==========
response_template = "<|im_start|>assistant"
collator = DataCollatorForCompletionOnlyLM(response_template, tokenizer=tokenizer)

# ========== 9. Аргументы обучения (без ранней остановки) ==========
training_args = TrainingArguments(
    output_dir=OUTPUT_DIR,
    per_device_train_batch_size=BATCH_SIZE,
    gradient_accumulation_steps=GRAD_ACCUM,
    num_train_epochs=EPOCHS,
    learning_rate=LEARNING_RATE,
    weight_decay=WEIGHT_DECAY,
    fp16=True,
    save_total_limit=2,
    logging_steps=20,
    eval_strategy="steps",
    eval_steps=100,
    save_strategy="steps",
    save_steps=200,
    load_best_model_at_end=True,
    metric_for_best_model="eval_loss",
    greater_is_better=False,
    report_to="none",
    optim="adamw_8bit",
    lr_scheduler_type="cosine",
    warmup_steps=WARMUP_STEPS,
    max_grad_norm=1.0,                       # стабилизация градиентов
)

# ========== 10. Тренер ==========
trainer = SFTTrainer(
    model=model,
    args=training_args,
    train_dataset=train_dataset,
    eval_dataset=eval_dataset,
    tokenizer=tokenizer,
    data_collator=collator,
    max_seq_length=MAX_LENGTH,
    dataset_text_field="text",
)

# ========== 11. Обучение ==========
trainer.train()
trainer.save_model(OUTPUT_DIR)
tokenizer.save_pretrained(OUTPUT_DIR)
print(f"Модель сохранена в {OUTPUT_DIR}")