########################################
# jetQuick.py - быстрая проверка только что снятого профиля
#
#     python3 jetQuick.py "30 mm.txt"
#     python3 jetQuick.py "30 mm.txt" нет      без окна с графиком, только текст
#
# Говорит: целые ли края, прошли ли за центр, сколько миллиметров струи захвачено.
# Пользуется функциями из jetProcessing.py, он должен лежать рядом.
########################################

import sys

import numpy as np

from jetProcessing import loadProfile, edgeStatus

MM_PER_STEP = 0.036    # из методички; точная калибровка - в jetProcessing.py
K = 0.045              # Па на отсчёт, примерно

if len(sys.argv) < 2:
    sys.exit('Как запускать: python3 jetQuick.py "30 mm.txt"')

filename = sys.argv[1]
steps, adc, bad = loadProfile(filename)
leftClean, rightClean, left, right, n = edgeStatus(adc)
xmm = steps * MM_PER_STEP

base = left if leftClean else (right if rightClean else min(left, right))
p = K * (adc - base)
smooth = np.convolve(p, np.ones(3) / 3, mode="same")
peak = smooth.max()
above = np.where(smooth > peak / 2)[0]

print("Файл: %s" % filename)
print("Точек: %d, ширина прохода %.0f мм, сбойных отсчётов выкинуто: %d" % (len(adc), xmm[-1] - xmm[0], bad))
print("Максимум примерно %.0f Па (%.1f м/с)" % (peak, np.sqrt(2 * max(peak, 0) / 1.2)))
print("Левый край: %s (медиана %.0f)" % ("чистый" if leftClean else "ОБРЕЗАН", left))
print("Правый край: %s (медиана %.0f, выше левого на %.0f Па)"
      % ("чистый" if rightClean else "ОБРЕЗАН", right, K * (right - left)))

if above[0] == 0 or above[-1] == len(p) - 1:
    print("ВНИМАНИЕ: с одной стороны не дошли даже до полувысоты, центр будет найден плохо.")
else:
    xc = (xmm[above[0]] + xmm[above[-1]]) / 2
    print("Центр струи примерно на %.1f мм от начала. За центр с каждой стороны: %.1f мм и %.1f мм"
          % (xc, xc - xmm[0], xmm[-1] - xc))

if leftClean and rightClean:
    print("ИТОГ: профиль целый, можно идти дальше.")
elif leftClean or rightClean:
    print("ИТОГ: целая только одна половинка. Если ход позволяет, сдвиньте старт и переснимите;"
          " если нет, снимите вторую половинку отдельным проходом (файлы «NN mm L» и «NN mm R»).")
else:
    print("ИТОГ: оба края обрезаны, профиль не годится. Начните дальше от струи или снимите две половинки.")

if not (len(sys.argv) > 2 and sys.argv[2] == "нет"):
    import matplotlib.pyplot as plt
    plt.plot(xmm, p, "o-", ms=3)
    plt.axhline(0, color="gray", lw=0.8)
    plt.xlabel("Положение трубки от начала, мм")
    plt.ylabel("Давление, Па (примерно)")
    plt.title(filename)
    plt.grid()
    plt.show()
