# Комплект для рецензента

Архив содержит исправленную статью, ответ на замечания, исходные экспорты потоков и материалы для независимой проверки таблиц.

## Статья и ответ

- `ARTICLE_FINAL.docx`, `ARTICLE_FINAL.pdf` — исправленная рукопись
- `REVIEWER_RESPONSE.docx` — ответ на три замечания рецензента

## Исходные данные, на которых выполнен пересчёт

Эти parquet-файлы получены из CESNET DataZoo и использованы в статье:

- `data/cesnet-quic22_xs_n100000_seed42.parquet`
- `data/cesnet-quic22_s_n1000000_seed42.parquet`
- `data/cesnet-tls22_xs_n200000_seed42_perdate.parquet`

Рядом лежат `*_manifest.json` с параметрами экспорта и контрольными суммами.

Полные HDF5-наборы DataZoo в архив не включены: их объём составляет десятки гигабайт. Их можно получить через CESNET DataZoo, как описано в `DATASET_SETUP.md`.

Экспорт CESNET-TLS22 на 100 000 потоков, на котором строились таблицы исходной статьи, отсутствует. Поэтому исходные TLS-значения 14,9% и 15,4% независимо не воспроизводятся.

## Как проверить замечания

1. Экономический выигрыш QUIC google-www на 1 000 000 потоков:

```powershell
python experiments/independent_gain_recalc.py --data data/cesnet-quic22_s_n1000000_seed42.parquet --results results/independent_quic_s1m --out results/independent_quic_s1m/recalc
```

2. Счётчики TLS и доля переданного:

```powershell
python experiments/tls_counter_audit.py
```

3. Таблицы статьи:

- `table_1.csv` — качество классификации, таблица 3 рукописи
- `table_2.csv` — выигрыш, таблица 6 рукописи
- `table_3.csv` — недельный перенос, таблица 10 рукописи
- `per_seed/`
- `results/run_cesnet-quic22/` — основной прогон на 100 000 потоков
- `results/weekly_holdout/`

Контрольные суммы файлов комплекта приведены в `SHA256SUMS.txt`.
