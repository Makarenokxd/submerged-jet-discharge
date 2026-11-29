########################################
# jetLive.py - давление «вживую», пока двигаете трубку
#
#     python3 jetLive.py          ноль = первые 2 секунды после запуска
#     python3 jetLive.py 208140   ноль задан числом (например, из калибровки)
#
# Зачем:
#   1) проверить, что АЦП читает не нули (должно быть около 209 000)
#   2) найти ось струи по высоте: шевелим кончик трубки вверх-вниз и ищем максимум
#      (трубка на этой установке заваливается вниз и проходит мимо оси)
#   3) найти край струи: где давление перестало отличаться от нуля
#
# Ноль снимайте, когда трубка вне струи или воздуходувка выключена.
# Выход: Ctrl+C. jetMover.py в это время должен быть закрыт или запущен в другом окне
# (АЦП и двигатель на разных выводах, друг другу не мешают).
########################################

import sys
import time

import numpy as np

import jetFunctions as j

K = 0.045        # паскалей на один отсчёт (примерно, из калибровки примера). Свою k подставите после п1.4
RHO = 1.2        # плотность воздуха, кг/м3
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
        adc = readMedian(5)               # 5 отсчётов = четверть секунды, обновление 4 раза в секунду
        p = K * (adc - zero)              # давление в паскалях относительно нуля
        v = np.sqrt(2 * p / RHO) if p > 0 else 0.0
        best = max(best, p)
        bar = "#" * int(max(p, 0) / 10)   # одна решётка = 10 Па
        print("\rотсчёт %8.0f | %6.1f Па | %5.1f м/с | максимум %6.1f Па | %-60s"
              % (adc, p, v, best, bar[:60]), end="", flush=True)

except KeyboardInterrupt:
    print("\nВыход.")

finally:
    j.deinitSpiAdc()
