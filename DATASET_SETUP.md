# Получение данных CESNET-TLS22 и CESNET-QUIC22

Исходные потоки берутся из официальной библиотеки CESNET DataZoo 0.2.0. В репозиторий сами HDF5/parquet наборы не входят: их нужно получить локально.

## Окружение

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
```

Если lock-файл недоступен:

```powershell
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
python -m pip install python-docx==1.1.2
```

## Локальные файлы, которые уже использовались в пересчёте

- `data/cesnet-quic22_xs_n100000_seed42.parquet`
- `data/cesnet-quic22_s_n1000000_seed42.parquet`
- `data/cesnet-tls22_xs_n200000_seed42_perdate.parquet`
- `data/cesnet-tls22_xs_n100000_seed42.parquet`
- каталоги DataZoo `data/CESNET-TLS22/XS`, `data/CESNET-QUIC22/XS`, `data/CESNET-QUIC22/S`

Повторный экспорт CESNET-TLS22 на 100 000 потоков получен командой ниже. У этого файла нет поля даты: TLS22 не содержит TIME_FIRST, а экспорт выполнен без `--per-date`. Сопоставление с исходными TLS-значениями 14,9% и 15,4% записано в `results/tls_100k_original_comparison.csv`.

## Повторный экспорт

```powershell
.\.venv\Scripts\python.exe prepare_cesnet.py --dataset CESNET-QUIC22 --size XS --samples 100000 --out data/cesnet-quic22_xs_n100000_seed42.parquet
.\.venv\Scripts\python.exe prepare_cesnet.py --dataset CESNET-QUIC22 --size S --samples 1000000 --out data/cesnet-quic22_s_n1000000_seed42.parquet
.\.venv\Scripts\python.exe prepare_cesnet.py --dataset CESNET-TLS22 --size XS --samples 200000 --per-date --out data/cesnet-tls22_xs_n200000_seed42_perdate.parquet
.\.venv\Scripts\python.exe prepare_cesnet.py --dataset CESNET-TLS22 --size XS --samples 100000 --seed 42 --out data/cesnet-tls22_xs_n100000_seed42.parquet
```

При первом запуске DataZoo скачивает выбранный размер набора. Нужны место на диске и сеть. Экспортёр сохраняет первые 30 пакетов PPI, метку `APP` и `flow_total_packets = PACKETS + PACKETS_REV`. Начиная с этой ревизии при наличии полей дополнительно сохраняются `flow_total_bytes` и `ppi_len`. Уже существующие parquet этими полями не обладают; текущий пересчёт это учитывает.

`flow_total_packets` — агрегатный счётчик пакетов, а не полезный объём. Для TLS последовательность PPI не содержит пакеты с нулевой полезной нагрузкой, включая типичные ACK, тогда как `PACKETS`/`PACKETS_REV` их учитывают. Для QUIC короткие потоки согласованы: длина PPI совпадает с суммой пакетных счётчиков.

## Запуск пересчёта без повторного обучения

```powershell
.\.venv\Scripts\python.exe run_all.py --mode revise
```

Полное повторное обучение:

```powershell
.\.venv\Scripts\python.exe run_all.py --mode train --dataset both --samples 100000
```

Синтетический режим `compare_models.py --synthetic` к статье не относится.
