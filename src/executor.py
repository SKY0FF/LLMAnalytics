import pandas as pd
import pathlib

# Определяем базовую директорию проекта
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

    # 1. Применяем фильтры
    if filters.get("section"):
        df = df[df["section"] == filters["section"]]
    if filters.get("shift"):
        df = df[df["shift"].isin(filters["shift"])]

    # 2. Фильтр по конкретной дате (НОВОЕ)
    exact_date = parsed_query.get("exact_date")
    if exact_date:
        # Приводим дату в df к строке и сравниваем
        df["date_str"] = df["date"].astype(str)
        df = df[df["date_str"] == exact_date]
    else:
        # 3. Иначе берем последние N смен (если это не запрос только про простои)
        if "downtime" in metrics and len(metrics) == 1:
            pass # Для простоев берем всю базу
        else:
            period_shifts = parsed_query.get("period_shifts", 5)
            unique_shifts = df[['date', 'shift']].drop_duplicates().sort_values(by=['date', 'shift'])
            last_shifts = unique_shifts.tail(period_shifts)
            df = pd.merge(df, last_shifts, on=['date', 'shift'])

    # 4. Умная сортировка
    if "downtime" in metrics and "plan" not in metrics:
        df = df.sort_values(by="downtime_min", ascending=False)
        df = df[df["downtime_min"] > 0]
    elif "plan" in metrics:
        df = df.sort_values(by="deviation")
    elif "defect_share" in metrics:
        df = df.sort_values(by="defect_share", ascending=False)

    # 5. Топ-N
    if filters.get("top_n"):
        df = df.head(filters["top_n"])

    # 6. Данные для графика
    chart_data = df.groupby(['date', 'shift']).agg(
        plan=("plan", "sum"),
        output=("output", "sum")
    ).reset_index()

    # Удаляем временную колонку date_str, если она есть
    if "date_str" in df.columns:
        df = df.drop(columns=["date_str"])

    return {
        "table": df,
        "chart": chart_data
    }


if __name__ == "__main__":
    # Тестируем связку: Парсер -> Исполнитель
    from parser import parse_user_query

    test_query = "Покажи, где выпуск сильно отстаёт от плана и какой там процент брака за последние 5 смен"
    print(f"Запрос: {test_query}")

    # Шаг 1: Парсим
    parsed = parse_user_query(test_query)
    print("\n1. Распаршено:", parsed)

    # Шаг 2: Исполняем
    result = execute_query(parsed)
    print("\n2. Таблица с результатами:")
    print(result["table"][['date', 'shift', 'section', 'plan', 'output', 'deviation', 'defect_share']].head())

    print("\n3. Данные для графика:")
    print(result["chart"].head())

    # Тестируем графики
    from charts import create_shift_chart, create_hourly_chart

    # 1. График по сменам
    fig1 = create_shift_chart(result["chart"])
    if fig1:
        fig1.show()  # Откроет график в браузере

    # 2. График по часам
    hourly_data = load_data()[1]  # Загружаем витрину по часам
    # Берем только последние 24 часа для наглядности
    fig2 = create_hourly_chart(hourly_data.tail(24))
    if fig2:
        fig2.show()