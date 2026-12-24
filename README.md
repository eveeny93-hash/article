# Исследование алгоритмов классификации защищённого трафика TLS/QUIC для задач интеллектуальной блокировки на уровне серверного прокси

Репозиторий содержит код эксперимента, исходные экспорты потоков CESNET и проверяемые результаты статьи.

## Таблицы результатов

Проверяемые CSV:

| Файл | Содержание |
| --- | --- |
| `table_1.csv` | качество классификации |
| `table_2.csv` | выигрыш по средней и фактической доле |
| `table_3.csv` | недельный перенос W-2021-40 → W-2021-41 |

Эти таблицы собираются скриптом `experiments/build_submission_tables.py` из:

- `results/run_cesnet-quic22/` — основной прогон QUIC на 100 000 потоков
- `results/run_cesnet-tls22/` — TLS на 200 000 потоков
- `results/run_cesnet-tls22-100k/` — повторный TLS-прогон на 100 000 потоков
- `results/run_cesnet-quic22-S-1m/` — QUIC на 1 000 000 потоков
- `results/weekly_holdout/weekly_holdout.csv` — недельный перенос
- `per_seed/` — отдельные seed

## Исходные данные

В репозитории лежат parquet-экспорты, на которых выполнен пересчёт:

- `data/cesnet-quic22_xs_n100000_seed42.parquet`
- `data/cesnet-quic22_s_n1000000_seed42.parquet`
- `data/cesnet-tls22_xs_n200000_seed42_perdate.parquet`
- `data/cesnet-tls22_xs_n100000_seed42.parquet`

Полные HDF5-наборы DataZoo не публикуются из-за объёма. Их можно получить по `DATASET_SETUP.md`.

Повторный экспорт CESNET-TLS22 на 100 000 потоков сохранён в `data/cesnet-tls22_xs_n100000_seed42.parquet`. Сопоставление с исходными TLS-значениями 14,9% и 15,4% записано в `results/tls_100k_original_comparison.csv`. Эти исходные проценты точно не воспроизвелись.

## Установка

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-lock.txt
```

## Воспроизводимый пересчёт

```powershell
.\.venv\Scripts\python.exe experiments\independent_gain_recalc.py --data data/cesnet-quic22_s_n1000000_seed42.parquet --results results/independent_quic_s1m --out results/independent_quic_s1m/recalc
.\.venv\Scripts\python.exe experiments\tls_counter_audit.py
.\.venv\Scripts\python.exe experiments\build_submission_tables.py --out .
.\.venv\Scripts\python.exe -m pytest -q
```

Полный пересчёт таблиц и рисунков:

```powershell
.\.venv\Scripts\python.exe run_all.py --mode revise
```

## Ограничения

- Метки CESNET описывают сервисы, а не каналы управления конкретной машины.
- TLS-доля переданного по смешанным счётчикам является сценарной оценкой, а не измерением полезного объёма.
- Результаты не подтверждают готовность промышленной блокировки.
