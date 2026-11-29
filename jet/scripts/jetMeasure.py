########################################
# jetMeasure.py - снять профиль струи или точку калибровки
#
# Профиль сечения (трубка едет поперёк струи):
#     python3 jetMeasure.py "30 mm" 50
#         имя файла    -> 30 mm.txt
#         50 точек через 28 шагов (1 мм)
#
# Калибровка (трубка стоит на месте):
#     python3 jetMeasure.py "00 Pa" 50 0
#         третье число - шагов между точками, 0 = не двигаться
#
# Необязательное четвёртое число - сколько отсчётов АЦП читать в точке (по умолчанию 10).
#
# Перед запуском:
#   1) выводы под SPI: raspi-gpio set 9 a0, raspi-gpio set 10 a0, raspi-gpio set 11 a0
#   2) трубка стоит в начальной точке (за краем струи), jetMover.py закрыт
########################################

import os
import sys
import time

import numpy as np

import jetFunctions as j

# ---------- параметры по умолчанию ----------
STEPS_BETWEEN = 28     # шагов между точками: 500 шагов = 18 мм, значит 28 шагов = 1 мм
SAMPLES = 10           # отсчётов АЦП в одной точке
SAMPLE_PAUSE = 0.05    # пауза между отсчётами, с: АЦП обновляется 10 раз в секунду
SETTLE_PAUSE = 0.2     # пауза после сдвига трубки, с: датчик успевает «отпустить» давление
BAD_ADC = 500000       # отсчёт больше этого = сбой АЦП (нормальные около 209 000)


def readPoint(samples):
    """Прочитать samples отсчётов и вернуть медиану (середину отсортированного списка)."""
    values = []
    for k in range(samples):
        values.append(j.getAdc())
        time.sleep(SAMPLE_PAUSE)
    values = np.array(values)
    good = values[values < BAD_ADC]          # выкидываем сбойные числа
    if len(good) == 0:                        # все отсчёты сбойные: так почти не бывает
        return float(np.median(values)), len(values)
    return float(np.median(good)), len(values) - len(good)


def saveProfile(filename, name, rows, stepsBetween, samples, duration):
    """Сохранить два столбца «шаг, отсчёт» с заголовком, как в примере данных."""
    with open(filename, "w") as f:
        f.write("# jet lab, %s, %s\n" % (name, time.strftime("%Y-%m-%d %H:%M:%S")))
        f.write("# points %d, steps between %d, samples per point %d, duration %d s\n"
                % (len(rows), stepsBetween, samples, round(duration)))
        f.write("# step adc\n")
        np.savetxt(f, np.array(rows), fmt=["%d", "%.1f"])


# ---------- разбираем команду ----------
if len(sys.argv) < 3:
    print('Как запускать: python3 jetMeasure.py "30 mm" 50 [шагов между точками] [отсчётов в точке]')
    sys.exit(1)

name = sys.argv[1]
count = int(sys.argv[2])
stepsBetween = int(sys.argv[3]) if len(sys.argv) > 3 else STEPS_BETWEEN
samples = int(sys.argv[4]) if len(sys.argv) > 4 else SAMPLES
filename = name + ".txt"

if os.path.exists(filename):
    print("Файл «%s» уже есть. Чтобы не затереть данные, дайте другое имя или удалите старый файл." % filename)
    sys.exit(1)

print("Файл: %s | точек: %d | шагов между точками: %d (%.1f мм) | отсчётов в точке: %d"
      % (filename, count, stepsBetween, stepsBetween * 0.036, samples))
print("Ожидаемое время: около %d с. Не трогайте установку и не стойте перед соплом.\n"
      % round(count * (samples * SAMPLE_PAUSE + (stepsBetween * 0.01 + SETTLE_PAUSE if stepsBetween else 0))))

# ---------- измерение ----------
rows = []          # сюда складываем пары (шаг, медиана)
moved = 0          # сколько шагов трубка уже прошла вперёд: нужно, чтобы вернуть её назад
badTotal = 0       # сколько сбойных отсчётов встретилось
finished = False
start = time.time()

try:
    j.initSpiAdc()
    j.initStepMotorGpio()

    for i in range(count):
        value, bad = readPoint(samples)
        badTotal += bad
        rows.append((moved, value))
        print("точка %3d из %d   шаг %5d   отсчёт %9.1f" % (i + 1, count, moved, value))

        # после последней точки двигать не нужно
        if stepsBetween > 0 and i < count - 1:
            j.stepForward(stepsBetween)
            moved += stepsBetween
            time.sleep(SETTLE_PAUSE)

    finished = True

except KeyboardInterrupt:
    print("\nОстановлено вручную (Ctrl+C).")

finally:
    # трубку возвращаем в начальную точку в любом случае: и после успеха, и после ошибки
    if moved > 0:
        print("Возвращаю трубку на %d шагов назад..." % moved)
        j.stepBackward(moved)
    j.deinitSpiAdc()
    j.deinitStepMotorGpio()

duration = time.time() - start

# ---------- сохранение ----------
if len(rows) > 0:
    if not finished:
        filename = name + " partial.txt"     # неполный профиль сохраняем отдельно, чтобы не перепутать
    saveProfile(filename, name, rows, stepsBetween, samples, duration)
    print("\nСохранено: %s (%d точек, %.0f с)" % (filename, len(rows), duration))
    if badTotal > 0:
        print("Сбойных отсчётов АЦП: %d. Медиана их не испугалась, но если их много, проверьте провода." % badTotal)
    if stepsBetween == 0:
        values = np.array([r[1] for r in rows])
        print("Среднее %.1f, разброс (std) %.1f отсчёта" % (values.mean(), values.std()))
    else:
        print("Проверьте профиль: python3 jetQuick.py \"%s\"" % filename)
