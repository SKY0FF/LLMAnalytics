import pandas as pd
import pathlib

# определение базовой директории проекта
BASE_DIR = pathlib.Path(__file__).parent.parent
data_dir = BASE_DIR / "data"


def load_data():
    """Загружает витрины данных."""
    shift_section = pd.read_parquet(data_dir / "mart_shift_section.parquet")
    hourly = pd.read_parquet(data_dir / "mart_hourly.parquet")
    return shift_section, hourly

def execute_query(parsed_query: dict) -> dict:
    shift_section, hourly = load_data()
    df = shift_section.copy()
    filters = parsed_query.get("filters", {})
    metrics = parsed_query.get("metrics", [])

    # применение фильтров
    if filters.get("section"):
        df = df[df["section"] == filters["section"]]
    if filters.get("shift"):
        df = df[df["shift"].isin(filters["shift"])]

    # фильтр по конкретной дате
    exact_date = parsed_query.get("exact_date")
    if exact_date:
        # дату в df к строке и сравнение
        df = df[df["date"].astype(str) == exact_date]
    else:
        # иначе берем последние N смен (если это не запрос только про простои)
        if "downtime" in metrics and len(metrics) == 1:
            pass # для простоев берем всю базу
        else:
            period_shifts = parsed_query.get("period_shifts", 5)
            unique_shifts = df[['date', 'shift']].drop_duplicates().sort_values(by=['date', 'shift'])
            last_shifts = unique_shifts.tail(period_shifts)
            df = pd.merge(df, last_shifts, on=['date', 'shift'])

    # умная сортировка
    if "downtime" in metrics and "plan" not in metrics:
        df = df.sort_values(by="downtime_min", ascending=False)
        df = df[df["downtime_min"] > 0]
    elif "plan" in metrics:
        df = df.sort_values(by="deviation")
    elif "defect_share" in metrics:
        df = df.sort_values(by="defect_share", ascending=False)

    # топ-N
    if filters.get("top_n"):
        df = df.head(filters["top_n"])

    # данные для графика
    chart_data = df.groupby(['date', 'shift']).agg(
        plan=("plan", "sum"),
        output=("output", "sum")
    ).reset_index()

    return {
        "table": df,
        "chart": chart_data
    }


if __name__ == "__main__":
    # тест парсер - исполнитель
    from parser import parse_user_query

    test_query = "Покажи, где выпуск сильно отстаёт от плана и какой там процент брака за последние 5 смен"
    print(f"Запрос: {test_query}")

    # парсинг
    parsed = parse_user_query(test_query)
    print("\n1. Распаршено:", parsed)

    # исполнение
    result = execute_query(parsed)
    print("\n2. Таблица с результатами:")
    print(result["table"][['date', 'shift', 'section', 'plan', 'output', 'deviation', 'defect_share']].head())

    print("\n3. Данные для графика:")
    print(result["chart"].head())

    # тест графиков
    from charts import create_shift_chart, create_hourly_chart

    # график по сменам
    fig1 = create_shift_chart(result["chart"])
    if fig1:
        fig1.show()

    # график по часам
    hourly_data = load_data()[1]  # загрузка витрины по часам
    # 24 часа
    fig2 = create_hourly_chart(hourly_data.tail(24))
    if fig2:
        fig2.show()