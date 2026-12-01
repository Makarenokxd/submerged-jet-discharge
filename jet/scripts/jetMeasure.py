import os
import sys
import time

import numpy as np

import jetFunctions as j

STEPS_BETWEEN = 28   # шагов между точками: 28 шагов = 1 мм
SAMPLES = 10         # отсчётов в одной точке
SAMPLE_PAUSE = 0.05  # пауза между отсчётами, с
SETTLE_PAUSE = 0.2   # пауза после сдвига трубки, с
BAD_ADC = 500000     # отсчёт больше этого — сбой АЦП


def readPoint(samples):
    values = []
    for k in range(samples):
        values.append(j.getAdc())
        time.sleep(SAMPLE_PAUSE)
    values = np.array(values)
    good = values[values < BAD_ADC]
    if len(good) == 0:
        return float(np.median(values)), len(values)
    return float(np.median(good)), len(values) - len(good)


def saveProfile(filename, name, rows, stepsBetween, samples, duration):
    with open(filename, "w") as f:
        f.write("# jet lab, %s, %s\n" % (name, time.strftime("%Y-%m-%d %H:%M:%S")))
        f.write("# points %d, steps between %d, samples per point %d, duration %d s\n"
                % (len(rows), stepsBetween, samples, round(duration)))
        f.write("# step adc\n")
        np.savetxt(f, np.array(rows), fmt=["%d", "%.1f"])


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

rows = []
moved = 0
badTotal = 0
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

        if stepsBetween > 0 and i < count - 1:
            j.stepForward(stepsBetween)
            moved += stepsBetween
            time.sleep(SETTLE_PAUSE)

    finished = True

except KeyboardInterrupt:
    print("\nОстановлено вручную (Ctrl+C).")

finally:
    if moved > 0:
        print("Возвращаю трубку на %d шагов назад..." % moved)
        j.stepBackward(moved)
    j.deinitSpiAdc()
    j.deinitStepMotorGpio()

duration = time.time() - start

if len(rows) > 0:
    if not finished:
        filename = name + " partial.txt"
    saveProfile(filename, name, rows, stepsBetween, samples, duration)
    print("\nСохранено: %s (%d точек, %.0f с)" % (filename, len(rows), duration))
    if badTotal > 0:
        print("Сбойных отсчётов АЦП: %d. Медиана их не испугалась, но если их много, проверьте провода." % badTotal)
    if stepsBetween == 0:
        values = np.array([r[1] for r in rows])
        print("Среднее %.1f, разброс (std) %.1f отсчёта" % (values.mean(), values.std()))
    else:
        print("Проверьте профиль: python3 jetQuick.py \"%s\"" % filename)
