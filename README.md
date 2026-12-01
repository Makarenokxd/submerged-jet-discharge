# submerged-jet-discharge

Лабораторная работа «Расход затопленной струи», Общеинженерная подготовка, МФТИ.
Методичка: [get-labs, лр1](https://github.com/lalina0404-hub/get-labs/tree/main/get-labs).

## Структура

```
jet/
├── scripts/        скрипты (jetFunctions, jetMover, jetCheck из стартового набора + наши)
├── data/           наши данные: 00 mm.txt ... 70 mm.txt
│   └── calibration/   00 Pa.txt, NN Pa.txt, steps.txt («шагов миллиметров» по строке)
├── plots/          графики и results.txt от jetProcessing.py
├── report/         отчёт и презентация
├── docs/           разбор скриптов по строчкам, команды на малинке, поправка на иглу
└── example-data/   пример данных из стартового набора
```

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

## Обработка

```bash
cd jet/scripts
python3 jetProcessing.py
python3 jetProcessing.py ../example-data /tmp/example-plots
```
