import pathlib
import pandas as pd

# определение базовой директории проекта
BASE_DIR = pathlib.Path(__file__).parent.parent
data_dir = BASE_DIR / "data"


def load_data():
    """Загружает витрины и почасовые факты."""
    shift_section = pd.read_parquet(data_dir / "mart_shift_section.parquet")
    hourly = pd.read_parquet(data_dir / "mart_hourly.parquet")
    fact_hourly = pd.read_parquet(data_dir / "fact_hourly.parquet")
    return shift_section, hourly, fact_hourly


def _add_rates(df: pd.DataFrame) -> pd.DataFrame:
    """Добавляет долю брака и отклонение от плана без падения при нулях."""
    out = df.copy()
    # расчет доли брака и отклонения с защитой от деления на ноль
    denom = out["output"] + out["defect"]
    out["defect_share"] = out["defect"].where(denom > 0, 0) / denom.where(denom > 0, 1)
    out["deviation"] = (out["output"] - out["plan"]) / out["plan"].where(out["plan"] != 0, 1)
    return out


def execute_query(parsed_query: dict) -> dict:
    # пустой результат для возврата при ошибке или отсутствии данных
    empty_res = {"table": pd.DataFrame(), "chart": pd.DataFrame()}
    try:
        shift_section, _, fact_hourly = load_data()
        filters = parsed_query.get("filters") or {}
        metrics = parsed_query.get("metrics") or ["plan", "defect_share"]
        group_by = parsed_query.get("group_by") or "section"

        # выбор источника данных в зависимости от уровня детализации
        use_machine_level = bool(filters.get("machine")) or (group_by == "machine")

        if use_machine_level:
            # группировка почасовых фактов по смене, участку и станку
            df = (
                fact_hourly.groupby(["date", "shift", "section", "machine"], as_index=False)
                .agg(
                    plan=("plan", "sum"),
                    output=("output", "sum"),
                    defect=("defect", "sum"),
                    downtime_min=("downtime_min", "sum"),
                )
            )
            df = _add_rates(df)
        else:
            df = shift_section.copy()

        # применение фильтров
        if filters.get("section"):
            df = df[df["section"] == filters["section"]]
        if filters.get("machine") and "machine" in df.columns:
            df = df[df["machine"] == filters["machine"]]
        if filters.get("shift"):
            df = df[df["shift"].isin(filters["shift"])]

        # фильтр по конкретной дате
        exact_date = parsed_query.get("exact_date")
        if exact_date:
            # приведение даты в df к строке и сравнение
            df = df[df["date"].astype(str) == str(exact_date)]
        else:
            # выбор последних N смен если это не запрос только про простои
            is_only_downtime = ("downtime" in metrics and len(metrics) == 1) or bool(
                filters.get("only_downtimes_gt_30")
            )
            if not is_only_downtime:
                period_shifts = parsed_query.get("period_shifts") or 5
                unique_shifts = (
                    df[["date", "shift"]]
                    .drop_duplicates()
                    .sort_values(by=["date", "shift"])
                )
                last_shifts = unique_shifts.tail(period_shifts)
                df = pd.merge(df, last_shifts, on=["date", "shift"])

        # фильтр простоев > 30 минут
        if filters.get("only_downtimes_gt_30"):
            df = df[df["downtime_min"] > 30]

        # агрегация по сменам если запрошен group_by == "shift"
        if group_by == "shift" and not use_machine_level:
            df = (
                df.groupby(["date", "shift"], as_index=False)
                .agg(
                    plan=("plan", "sum"),
                    output=("output", "sum"),
                    defect=("defect", "sum"),
                    downtime_min=("downtime_min", "sum"),
                )
            )
            df = _add_rates(df)

        if df.empty:
            return empty_res

        # умная сортировка
        if "downtime" in metrics and "plan" not in metrics:
            df = df[df["downtime_min"] > 0].sort_values(by="downtime_min", ascending=False)
        elif "plan" in metrics:
            df = df.sort_values(by="deviation", ascending=True)
        elif "defect_share" in metrics:
            df = df.sort_values(by="defect_share", ascending=False)

        if df.empty:
            return empty_res

        # топ-N
        if filters.get("top_n"):
            df = df.head(int(filters["top_n"]))

        # данные для графика
        chart_data = (
            df.groupby(["date", "shift"], as_index=False)
            .agg(plan=("plan", "sum"), output=("output", "sum"))
        )

        return {"table": df.reset_index(drop=True), "chart": chart_data}
    except Exception as e:
        print(f"Ошибка выполнения запроса: {e}")
        return empty_res