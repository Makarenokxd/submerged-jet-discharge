# submerged-jet-discharge

Лабораторная работа «Расход затопленной струи», общеинженерная подготовка, МФТИ.
Выполнили: Тлеспаев Э.Е., Ведянин М.В., Губейдуллин Д.Р.
Методичка: [get-labs, лр1](https://github.com/lalina0404-hub/get-labs/tree/main/get-labs).

## Результат

- Расход растёт с расстоянием от сопла: Q = (0,064 ± 0,023)·x + (7,2 ± 1,0) г/с, x в мм, 0…70 мм.
- У сопла 7,9 ± 0,5 г/с, оценка по отверстию ρ·V·πd²/4 — 5,8 г/с.
- Скорость на оси падает с 25,8 до 21,0 м/с, струя расширяется с 17 до 31 мм.

## Что где лежит

| Путь | Что там |
| --- | --- |
| [`jet/report/`](jet/report) | отчёт (`jet-report.odt` и `.pdf`), презентация (`jet-presentation.odp` и `.pdf`), черновик речи, 3D-модель установки |
| [`jet/data/`](jet/data) | профили `NN mm.txt`; `NN mm 2.txt` — вторые проходы, в результат не идут |
| [`jet/data/calibration/`](jet/data/calibration) | записи калибровки давления; `series-1` — первая серия |
| [`jet/scripts/`](jet/scripts) | измерение и обработка |
| [`jet/plots/`](jet/plots) | графики и итоговые числа `final-results.txt` |
| [`jet/docs/`](jet/docs) | команды на малинке и разбор скриптов |
| [`jet/example-data/`](jet/example-data) | пример данных из стартового набора |

## Как повторить обработку

```bash
cd jet/scripts
python3 jetResults.py       # числа и графики презентации (jet/plots/final-*)
python3 jetProcessing.py    # калибровки, профили и расход (остальные графики)
```

Своя калибровка давления противоречива (47 Па дали меньше отсчётов, чем 44 Па), поэтому
k = 0,0452 Па на отсчёт взят из методички. Ноль берётся по краям каждого профиля.

## На паре (Raspberry Pi)

Все команды по порядку пары, с калибровкой и отправкой данных, — в [jet/docs/pi-commands.md](jet/docs/pi-commands.md). Коротко:

```bash
raspi-gpio set 9 a0; raspi-gpio set 10 a0; raspi-gpio set 11 a0
python3 jetLive.py
python3 jetMover.py
python3 jetMeasure.py "00 Pa" 50 0
python3 jetMeasure.py "30 mm" 50
python3 jetQuick.py "30 mm.txt"
```
