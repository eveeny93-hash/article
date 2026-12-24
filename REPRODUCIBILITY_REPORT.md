# Отчёт о воспроизводимости

## Среда

- Windows, Python из `.venv`
- Зависимости закреплены в `requirements-lock.txt`
- Данные описаны в `DATASET_SETUP.md`

## Что воспроизводится из текущих файлов

- QUIC XS 100 000: `results/run_cesnet-quic22/`, вероятности сохранены, независимый пересчёт в `results/independent_quic_100k/`
- TLS 200 000: `results/run_cesnet-tls22/`, независимый пересчёт в `results/independent_tls_200k/`
- TLS 100 000: `results/run_cesnet-tls22-100k/`, независимый пересчёт в `results/independent_tls_100k/`
- QUIC S 1 000 000: исходный CSV в `results/run_cesnet-quic22-S-1m/`, повтор с вероятностями в `results/independent_quic_s1m/`
- Недельный перенос: `results/weekly_holdout/`
- Таблицы: `table_1.csv`, `table_2.csv`, `table_3.csv`
- Чувствительность по фактической доле: `cost_sensitivity_realized.csv`
- Рисунки 300 dpi: `figures/`
- Отдельные seed: `per_seed/`

Повтор S-1m с теми же seed воспроизвёл PR-AUC с точностью лучше 1e-5 и стоимость pass-all точно. Независимый пересчёт совпал с realized-столбцами исходного S-1m CSV.

## Команды

```powershell
.\.venv\Scripts\python.exe run_all.py --mode revise
.\.venv\Scripts\python.exe experiments\generate_final_documents.py
.\.venv\Scripts\python.exe -m pytest -q
```

`run_all.py --mode revise` пересчитывает таблицы из уже имеющихся данных и результатов. Полное повторное обучение запускается через `--mode train` и требует локальных DataZoo-файлов.

## Что не воспроизводится

- Исходный архивный TLS-прогон на 100 000 потоков не сохранился. Повторный экспорт и новый прогон есть, но исходные TLS-значения 14,9 / 15,4 / 24,2 / 12,4 точно не воспроизвелись. Сопоставление: `results/tls_100k_original_comparison.csv`.
- Исходные табличные значения статьи 1,9 / 3,7 / 22,7 / 22,4 относятся к архивному QUIC-прогону, который не совпадает с текущим воспроизводимым QUIC-прогоном 100 000 потоков.
- Исходный недельный перенос 33,2 / 28,4 / 20,5 / 14,7% и PR-AUC 0,916: повторный расчёт дал другие числа, они сохранены и использованы в статье.
- Полезный объём TLS: ACK и полный payload недоступны.

## Проверенные входы

Контрольные суммы parquet считаются в `run_all.py --mode revise` и записываются в `reproducibility_report.json`.
