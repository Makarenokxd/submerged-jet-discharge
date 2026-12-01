import sys
import time

import numpy as np

import jetFunctions as j

K = 0.045  # Па на отсчёт, примерно
RHO = 1.2  # плотность воздуха, кг/м3
BAD_ADC = 500000


def readMedian(n):
    values = []
    for i in range(n):
        values.append(j.getAdc())
        time.sleep(0.05)
    values = np.array(values)
    good = values[values < BAD_ADC]
    return float(np.median(good if len(good) else values))


try:
    j.initSpiAdc()

    if len(sys.argv) > 1:
        zero = float(sys.argv[1])
        print("Ноль задан: %.0f" % zero)
    else:
        print("Снимаю ноль 2 секунды, трубка должна быть вне струи...")
        zero = readMedian(40)
        print("Ноль: %.0f" % zero)

    if zero < 1000:
        print("Отсчёты почти нулевые: выводы не настроены под SPI или нет провода. Запустите jetCheck.py")

    best = 0.0
    while True:
        adc = readMedian(5)
        p = K * (adc - zero)
        v = np.sqrt(2 * p / RHO) if p > 0 else 0.0
        best = max(best, p)
        bar = "#" * int(max(p, 0) / 10)
        print("\rотсчёт %8.0f | %6.1f Па | %5.1f м/с | максимум %6.1f Па | %-60s"
              % (adc, p, v, best, bar[:60]), end="", flush=True)

except KeyboardInterrupt:
    print("\nВыход.")

finally:
    j.deinitSpiAdc()
