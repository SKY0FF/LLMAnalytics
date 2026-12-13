import numpy as np
import pandas as pd
from datetime import date, timedelta
import os
import pathlib


def generate_data():
    """Генерирует данные и сохраняет их в папку data."""
    # Определяем базовую директорию (корень проекта)
    BASE_DIR = pathlib.Path(__file__).parent.parent
    data_dir = BASE_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(52)

    DAYS = 7
    SHIFTS = [1, 2, 3]
    HOURS_PER_SHIFT = 8
    SECTIONS = {"А": ["S-101", "S-102", "S-103"], "Б": ["S-201", "S-202", "S-203"]}
    PLAN_PER_HOUR = 100

    rows = []
    start = date(2026, 12, 7)

    for d in range(DAYS):
        cur_date = start + timedelta(days=d)
        for shift in SHIFTS:
            for section, machines in SECTIONS.items():
                for machine in machines:
                    for h in range(HOURS_PER_SHIFT):
                        plan = PLAN_PER_HOUR
                        output = int(plan * rng.uniform(0.95, 1.05))
                        defect = int(output * rng.uniform(0.02, 0.05))
                        rows.append([cur_date, shift, h, section, machine, plan, output, defect, 0, ""])

    df = pd.DataFrame(rows, columns=["date", "shift", "hour", "section", "machine", "plan", "output", "defect",
                                     "downtime_min", "downtime_reason"])

    def apply_scenario(df, mask, output_factor=None, defect_share=None):
        idx = df[mask].index
        if output_factor is not None:
            df.loc[idx, "output"] = (df.loc[idx, "output"] * output_factor).astype(int)
        if defect_share is not None:
            df.loc[idx, "defect"] = (df.loc[idx, "output"] * defect_share).astype(int)
        return df

    # Сценарий 1
    mask = (df["date"] == start + timedelta(days=6)) & (df["shift"] == 3) & (df["machine"] == "S-102")
    df.loc[mask & (df["hour"] == 4), "downtime_min"] = 45
    df.loc[mask & (df["hour"] == 4), "downtime_reason"] = "сбой подачи материала"
    df = apply_scenario(df, mask, output_factor=0.78)
    mask_a = (df["date"] == start + timedelta(days=6)) & (df["shift"] == 3) & (df["section"] == "А")
    df = apply_scenario(df, mask_a, defect_share=0.16)

    # Сценарий 2
    mask = (df["date"] == start + timedelta(days=5)) & (df["shift"] == 2) & (df["section"] == "А")
    df = apply_scenario(df, mask, output_factor=0.72, defect_share=0.16)

    # Сценарий 3
    mask = (df["date"] == start + timedelta(days=6)) & (df["shift"] == 1) & (df["section"] == "Б")
    df = apply_scenario(df, mask, output_factor=0.77, defect_share=0.13)

    # Сценарий 4
    extra_downtimes = [
        (start + timedelta(days=1), 2, "S-201", 40, "переналадка"),
        (start + timedelta(days=4), 3, "S-103", 55, "остановка конвейера"),
        (start + timedelta(days=5), 1, "S-202", 35, "отсутствие материала")
    ]
    for dt, sh, mach, mins, rsn in extra_downtimes:
        m = (df["date"] == dt) & (df["shift"] == sh) & (df["machine"] == mach) & (df["hour"] == 0)
        df.loc[m, "downtime_min"] = mins
        df.loc[m, "downtime_reason"] = rsn

    # Витрина 1
    shift_section = df.groupby(["date", "shift", "section"]).agg(
        plan=("plan", "sum"), output=("output", "sum"),
        defect=("defect", "sum"), downtime_min=("downtime_min", "sum")
    ).reset_index()
    shift_section["defect_share"] = shift_section["defect"] / (shift_section["output"] + shift_section["defect"])
    shift_section["deviation"] = (shift_section["output"] - shift_section["plan"]) / shift_section["plan"]

    # Витрина 2
    hourly = df.groupby(["date", "shift", "hour"]).agg(
        plan=("plan", "sum"), output=("output", "sum"),
        defect=("defect", "sum"), downtime_min=("downtime_min", "sum")
    ).reset_index()

    # Сохраняем
    df.to_parquet(data_dir / "fact_hourly.parquet", index=False)
    shift_section.to_parquet(data_dir / "mart_shift_section.parquet", index=False)
    hourly.to_parquet(data_dir / "mart_hourly.parquet", index=False)

    return True