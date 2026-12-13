import numpy as np
import pandas as pd
from datetime import date, timedelta
import os
import pathlib

# Создаем папку data, если ее нет
BASE_DIR = pathlib.Path(__file__).parent.parent
data_dir = BASE_DIR / "data"
data_dir.mkdir(parents=True, exist_ok=True)

rng = np.random.default_rng(52)     # сид случайной генерации

# ___конфиг___
DAYS = 7                    # неделя данных
SHIFTS = [1, 2, 3]          # 3 смены в сутки
HOURS_PER_SHIFT = 8
SECTIONS = {"А": ["S-101", "S-102", "S-103"],
            "Б": ["S-201", "S-202", "S-203"]}
PLAN_PER_HOUR = 100         # плановый выпуск на станок в час

rows = []
start = date(2026, 12, 7)   # понедельник

# генерируем данные
for d in range(DAYS):
    cur_date = start + timedelta(days=d)
    for shift in SHIFTS:
        for section, machines in SECTIONS.items():
            for machine in machines:
                for h in range(HOURS_PER_SHIFT):
                    plan = PLAN_PER_HOUR
                    # базовый выпуск: 95-105% плана
                    output = int(plan * rng.uniform(0.95, 1.05))
                    defect = int(output * rng.uniform(0.02, 0.05))
                    downtime = 0
                    reason = ""
                    rows.append([cur_date, shift, h, section, machine,
                                 plan, output, defect, downtime, reason])

df = pd.DataFrame(rows, columns=[
    "date", "shift", "hour", "section", "machine",
    "plan", "output", "defect", "downtime_min", "downtime_reason"
])

def apply_scenario(df, mask, output_factor=None, defect_share=None,
                   downtime_min=None, reason=None):
    """Точечно портим строки под маской."""
    idx = df[mask].index
    if output_factor is not None:
        df.loc[idx, "output"] = (df.loc[idx, "output"] * output_factor).astype(int)
    if defect_share is not None:
        df.loc[idx, "defect"] = (df.loc[idx, "output"] * defect_share).astype(int)
    if downtime_min is not None:
        df.loc[idx, "downtime_min"] = downtime_min
        df.loc[idx, "downtime_reason"] = reason or ""
    return df


# ___Сценарий 1: простой S-102 в смене 3, 45 мин, падение выпуска ~22%, брак 14-18%__
# Берём конкретный день (например, 4-й) и смену 3
mask = (
    (df["date"] == start + timedelta(days=6)) &
    (df["shift"] == 3) &
    (df["machine"] == "S-102")
)
# Простой — в один конкретный час (например, hour == 4), 45 мин
df.loc[mask & (df["hour"] == 4), "downtime_min"] = 45
df.loc[mask & (df["hour"] == 4), "downtime_reason"] = "сбой подачи материала"
# Падение выпуска на 22% по всему станку в эту смену
df = apply_scenario(df, mask, output_factor=0.78)
# Брак 14-18% на линии А (все станки участка А в эту смену)
mask_a = (df["date"] == start + timedelta(days=6)) & (df["shift"] == 3) & (df["section"] == "А")
df = apply_scenario(df, mask_a, defect_share=0.16)


# --- Сценарий 2: смена 2, участок А — отставание −28%, брак 16% ---
mask = (df["date"] == start + timedelta(days=5)) & (df["shift"] == 2) & (df["section"] == "А")
df = apply_scenario(df, mask, output_factor=0.72, defect_share=0.16)


# --- Сценарий 3: смена 4 (это 1-я смена след. дня), участок Б — −23%, брак 13% ---
# Внимание: у нас 3 смены. "Смена 4" из ТЗ трактуем как 1-ю смену следующего дня.
mask = (df["date"] == start + timedelta(days=6)) & (df["shift"] == 1) & (df["section"] == "Б")
df = apply_scenario(df, mask, output_factor=0.77, defect_share=0.13)


# --- Сценарий 4: несколько простоев > 30 мин с причинами (для уточняющего вопроса) ---
# Добавим 2-3 штуки в разные смены
extra_downtimes = [
    (start + timedelta(days=1), 2, "S-201", 40, "переналадка"),
    (start + timedelta(days=4), 3, "S-103", 55, "остановка конвейера"),
    (start + timedelta(days=5), 1, "S-202", 35, "отсутствие материала"),
]
for dt, sh, mach, mins, rsn in extra_downtimes:
    m = (df["date"] == dt) & (df["shift"] == sh) & (df["machine"] == mach) & (df["hour"] == 0)
    df.loc[m, "downtime_min"] = mins
    df.loc[m, "downtime_reason"] = rsn

# Витрина 1: по смене × участку
shift_section = df.groupby(["date", "shift", "section"]).agg(
    plan=("plan", "sum"),
    output=("output", "sum"),
    defect=("defect", "sum"),
    downtime_min=("downtime_min", "sum"),
).reset_index()
shift_section["defect_share"] = shift_section["defect"] / (shift_section["output"] + shift_section["defect"])
shift_section["deviation"] = (shift_section["output"] - shift_section["plan"]) / shift_section["plan"]

# Витрина 2: по часам (для графика выпуска с зоной плана и маркерами простоев)
hourly = df.groupby(["date", "shift", "hour"]).agg(
    plan=("plan", "sum"),
    output=("output", "sum"),
    defect=("defect", "sum"),
    downtime_min=("downtime_min", "sum"),
).reset_index()

import pathlib
data_dir = pathlib.Path(__file__).parent.parent / "data"
data_dir.mkdir(parents=True, exist_ok=True)

df.to_parquet(data_dir / "fact_hourly.parquet", index=False)
shift_section.to_parquet(data_dir / "mart_shift_section.parquet", index=False)
hourly.to_parquet(data_dir / "mart_hourly.parquet", index=False)

# --- ПРОВЕРКИ ---
print("\n=== СМЕНА 2, УЧАСТОК А (должно быть ~-28%, брак 16%) ===")
# Фильтруем через обычные условия, а не query
check_date = start + timedelta(days=2)
check_1 = shift_section[(shift_section["date"] == check_date) &
                        (shift_section["shift"] == 2) &
                        (shift_section["section"] == "А")]
print(check_1[['date', 'shift', 'section', 'plan', 'output', 'deviation', 'defect_share']])

print("\n=== СМЕНА 3, СТАНОК S-102 (должен быть простой 45 мин) ===")
check_date_2 = start + timedelta(days=3)
check_2 = df[(df["date"] == check_date_2) &
             (df["shift"] == 3) &
             (df["machine"] == "S-102") &
             (df["downtime_min"] > 0)]
print(check_2[['date', 'shift', 'machine', 'downtime_min', 'downtime_reason']])