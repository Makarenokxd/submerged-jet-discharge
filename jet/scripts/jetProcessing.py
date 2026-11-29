########################################
# jetProcessing.py - вся обработка лабораторной «Расход затопленной струи»
#
#     python3 jetProcessing.py                  данные из ../data, графики в ../plots
#     python3 jetProcessing.py ПАПКА_С_ДАННЫМИ   например, пример данных из стартового набора
#
# Что ждёт в папке с данными:
#   calibration/00 Pa.txt, calibration/45 Pa.txt ...  калибровка давления (имя = давление по манометру)
#   calibration/steps.txt                             калибровка шага: строки «шагов миллиметров»
#   00 mm.txt ... 70 mm.txt                           профили сечений
#   70 mm L.txt + 70 mm R.txt                         то же сечение двумя проходами (если не влезло)
#
# Что делает (пункты методички):
#   п1.4  k [Па/отсчёт] и метры на шаг, графики pressure-calibration.png, distance-calibration.png
#   п1.5  скорость по Бернулли, центрирование, velocity.png
#   п1.6  расход по каждой половинке, velocity-outgo.png, outgo-distance.png, results.txt
########################################

import glob
import os
import re
import sys

import numpy as np
import matplotlib.pyplot as plt

# ---------- настройки ----------
RHO = 1.2              # плотность воздуха, кг/м3
BAD_ADC = 500000       # отсчёты больше этого - сбой АЦП, выкидываем
EDGE_N = 5             # сколько крайних точек считаем «краем» профиля
MIN_THRESHOLD = 3.0    # меньше 3 Па датчик от шума не отличает
DEFAULT_STEPS = [(500, 18.0)]   # калибровка шага из методички, если своей нет

# Ручные поправки центра, мм: {расстояние: поправка}. Пусто = только автоматика.
# Пример: {30: 0.5} сдвинет центр профиля 30 мм ещё на 0,5 мм.
MANUAL_SHIFT_MM = {}


# =====================================================================
#   Чтение файлов
# =====================================================================

def loadProfile(filename):
    """Два столбца «шаг, отсчёт». Строки с # np.loadtxt пропускает сам. Сбойные отсчёты выкидываем."""
    data = np.loadtxt(filename, ndmin=2)
    steps, adc = data[:, 0], data[:, 1]
    good = adc < BAD_ADC
    return steps[good], adc[good], int(np.sum(~good))


# =====================================================================
#   Края профиля: чистые или обрезанные
# =====================================================================

def edgeStatus(adc):
    """
    Край «чистый», если трубка там стояла вне струи. Проверяем два признака
    на 5 крайних точках, оба в долях высоты профиля (высота = максимум минус минимум):
      1) уровень: медиана края выше самого низкого уровня профиля меньше чем на 1/10 высоты;
      2) ровность: от первой до пятой точки края отсчёт меняется меньше чем на 1/20 высоты.
    У обрезанного края не выполняется хотя бы одно: он или ещё высоко, или ещё спускается.
    Числа подобраны по примеру данных: у чистых краёв уровень до 0,055 и наклон до 0,007,
    у обрезанных уровень от 0,14 и наклон от 0,2. Правый край из-за медленного датчика
    бывает выше левого на 10-25 Па, но он ровный, поэтому остаётся «чистым».
    """
    n = min(EDGE_N, len(adc) // 4)
    left, right = np.median(adc[:n]), np.median(adc[-n:])
    smooth = np.convolve(adc, np.ones(3) / 3, mode="valid")
    low, high = min(left, right, smooth.min()), smooth.max()
    height = high - low

    def clean(edge, level):
        trend = np.polyfit(np.arange(n), edge, 1)[0] * (n - 1)   # изменение от 1-й до n-й точки
        return (level - low) < 0.10 * height and abs(trend) < 0.05 * height

    leftClean = clean(adc[:n], left)
    rightClean = clean(adc[-n:], right)
    return leftClean, rightClean, left, right, n


# =====================================================================
#   п1.4  Калибровки
# =====================================================================

def pressureCalibration(dataPath, plotsPath):
    files = glob.glob(os.path.join(dataPath, "calibration", "*Pa.txt"))
    pressures, means = [], []
    for f in files:
        m = re.search(r"([\d.]+)\s*Pa", os.path.basename(f))
        if not m:
            continue
        steps, adc, bad = loadProfile(f)
        pressures.append(float(m.group(1)))
        means.append(adc.mean())
    order = np.argsort(pressures)
    pressures, means = np.array(pressures)[order], np.array(means)[order]
    if len(pressures) < 2:
        sys.exit("Нужно хотя бы два файла калибровки давления в calibration/ (например, 00 Pa.txt и 45 Pa.txt)")

    # прямая P = k*N + b: первым аргументом то, ИЗ чего пересчитываем (отсчёты), вторым - ВО что (паскали)
    k, b = np.polyfit(means, pressures, 1)

    plt.figure(figsize=(7, 5))
    fitX = np.linspace(means.min() - 100, means.max() + 100, 100)
    plt.plot(means, pressures, "o", label="Измерения (среднее файла)")
    plt.plot(fitX, np.polyval([k, b], fitX), label="P = %.4f·N %+.0f [Па]" % (k, b))
    plt.xlabel("Отсчёты АЦП")
    plt.ylabel("Давление, Па")
    plt.title("Калибровка датчика давления")
    decorate()
    plt.savefig(os.path.join(plotsPath, "pressure-calibration.png"), dpi=200)
    plt.close()

    print("Калибровка давления:")
    for p, n in zip(pressures, means):
        print("    %6.1f Па  <->  среднее %.1f" % (p, n))
    print("    k = %.4f Па/отсчёт (то есть %.1f отсчёта на паскаль)" % (k, 1 / k))
    if len(pressures) > 2:
        residual = pressures - np.polyval([k, b], means)
        print("    отклонения точек от прямой, Па:", np.round(residual, 1))
    return k


def distanceCalibration(dataPath, plotsPath):
    stepsFile = os.path.join(dataPath, "calibration", "steps.txt")
    if os.path.exists(stepsFile):
        pairs = np.loadtxt(stepsFile, ndmin=2)
        source = "steps.txt"
    else:
        pairs = np.array(DEFAULT_STEPS, dtype=float)
        source = "значение из методички (своего steps.txt нет!)"
    n, mm = pairs[:, 0], pairs[:, 1]

    # прямая через ноль L = a*N: 0 шагов - это 0 мм.
    # Метод наименьших квадратов для такой прямой даёт a = сумма(N*L) / сумма(N*N);
    # для одной пары это просто L / N.
    a = np.sum(n * mm) / np.sum(n * n)            # мм на шаг
    metersPerStep = a / 1000

    plt.figure(figsize=(7, 5))
    fitX = np.linspace(0, n.max() * 1.1, 100)
    plt.plot(np.r_[0, n], np.r_[0, mm], "o", label="Измерения")
    plt.plot(fitX, a * fitX, label="L = %.4f·N [мм]" % a)
    plt.xlabel("Шаги двигателя")
    plt.ylabel("Перемещение трубки, мм")
    plt.title("Калибровка перемещения")
    decorate()
    plt.savefig(os.path.join(plotsPath, "distance-calibration.png"), dpi=200)
    plt.close()

    print("Калибровка перемещения (%s):" % source)
    print("    1 шаг = %.4f мм = %.2e м, 1 мм = %.1f шага" % (a, metersPerStep, 1 / a))
    return metersPerStep


# =====================================================================
#   п1.5  Скорость
# =====================================================================

def calculateVelocity(filename, k, metersPerStep):
    """Файл профиля -> координаты x (м), скорости u (м/с) и сведения о профиле."""
    steps, adc, bad = loadProfile(filename)
    leftClean, rightClean, left, right, n = edgeStatus(adc)
    idx = np.arange(len(adc))

    # ноль давления ЭТОГО профиля
    if leftClean and rightClean:
        # прямая через середины краёв: точка n/2 со значением left, точка len-n/2 со значением right
        zero = np.interp(idx, [n / 2, len(adc) - n / 2], [left, right])
        zeroInfo = "прямая между краями"
        edgeDev = np.r_[adc[:n] - left, adc[-n:] - right]
    elif leftClean:
        zero = np.full(len(adc), left)
        zeroInfo = "по левому краю"
        edgeDev = adc[:n] - left
    elif rightClean:
        zero = np.full(len(adc), right)
        zeroInfo = "по правому краю"
        edgeDev = adc[-n:] - right
    else:
        zero = np.full(len(adc), min(left, right))
        zeroInfo = "ОБА КРАЯ ОБРЕЗАНЫ, ноль ненадёжен"
        edgeDev = np.array([0.0])

    p = k * (adc - zero)                                     # давление, Па

    # порог: три «шума края», но не меньше 3 Па; всё ниже считаем нулём,
    # иначе корень из отрицательного даст nan
    threshold = max(MIN_THRESHOLD, 3 * k * np.std(edgeDev))
    p[p < threshold] = 0

    u = np.sqrt(2 * p / RHO)                                 # Бернулли: p = rho*u^2/2
    x = steps * metersPerStep
    info = {"left": leftClean, "right": rightClean, "zero": zeroInfo,
            "threshold": threshold, "bad": bad, "points": len(adc)}
    return x, u, info


def findCenter(x, u, info):
    """
    Центр по полувысоте: середина между первой и последней точкой, где скорость
    выше половины максимума. Скорость сначала сглаживаем по 3 точкам, чтобы одиночный
    выброс не сбил поиск. Для целого профиля считаем ещё «центр масс» sum(x*u)/sum(u).
    """
    smooth = np.convolve(u, np.ones(3) / 3, mode="same")
    above = np.where(smooth > smooth.max() / 2)[0]
    first, last = above[0], above[-1]
    halfOk = first > 0 and last < len(u) - 1     # с обеих сторон дошли ниже полувысоты
    xHalf = (x[first] + x[last]) / 2
    xMass = np.sum(x * u) / np.sum(u) if (info["left"] and info["right"]) else None

    if halfOk:
        return xHalf, xMass, "по полувысоте"
    # не дошли за центр до полувысоты: берём максимум сглаженного профиля, это хуже
    return x[np.argmax(smooth)], xMass, "ПО МАКСИМУМУ (за центр прошли мало)"


# =====================================================================
#   п1.6  Расход
# =====================================================================

def trapezoid(f, x):
    """Площадь под графиком методом трапеций: сумма (f_i + f_i+1)/2 * (x_i+1 - x_i)."""
    return np.sum((f[1:] + f[:-1]) / 2 * np.diff(x))


def halfOutgoes(x, u, xCenter):
    """
    Расход по левой и правой половинке отдельно.
    Подынтегральная функция rho * 2*pi * r * u, где r = |x - xCenter| - расстояние до оси.
    Каждая половинка - это интеграл от оси до края, то есть своя оценка всего расхода.
    """
    r = np.abs(x - xCenter)
    f = RHO * 2 * np.pi * r * u
    leftPart = x <= xCenter
    rightPart = x >= xCenter
    qLeft = trapezoid(f[leftPart], x[leftPart])
    qRight = trapezoid(f[rightPart], x[rightPart])
    return qLeft, qRight


# =====================================================================
#   Оформление графиков
# =====================================================================

def decorate():
    plt.grid(which="major")
    plt.grid(which="minor", linestyle="--", alpha=0.4)
    plt.minorticks_on()
    plt.legend()
    plt.tight_layout()


def findSections(dataPath):
    """Ищем файлы «NN mm.txt» и пары «NN mm L.txt» + «NN mm R.txt». Возвращаем {расстояние: [файлы]}."""
    sections = {}
    for f in glob.glob(os.path.join(dataPath, "*mm*.txt")):
        m = re.match(r"^(\d+)\s*mm(\s*[LR])?\.txt$", os.path.basename(f))
        if m:
            sections.setdefault(int(m.group(1)), []).append(f)
    return dict(sorted(sections.items()))


# =====================================================================
#   Главная часть
# =====================================================================

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    dataPath = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "data")
    plotsPath = sys.argv[2] if len(sys.argv) > 2 else os.path.join(here, "..", "plots")
    os.makedirs(plotsPath, exist_ok=True)

    k = pressureCalibration(dataPath, plotsPath)
    metersPerStep = distanceCalibration(dataPath, plotsPath)
    sections = findSections(dataPath)
    if not sections:
        sys.exit("В %s нет файлов вида «30 mm.txt»" % dataPath)

    colors = plt.cm.viridis(np.linspace(0, 0.9, len(sections)))
    results = []
    curves = []     # (расстояние, цвет, [(x мм, u)]) для двух графиков скоростей

    print("\nСечения:")
    for (d, files), color in zip(sections.items(), colors):
        pieces, qList, notes = [], [], []
        for f in sorted(files):
            x, u, info = calculateVelocity(f, k, metersPerStep)
            xCenter, xMass, how = findCenter(x, u, info)
            xCenter += MANUAL_SHIFT_MM.get(d, 0) / 1000
            qLeft, qRight = halfOutgoes(x, u, xCenter)

            # берём только те половинки, у которых внешний край чистый
            used = []
            if info["left"]:
                qList.append(qLeft)
                used.append("левая %.2f" % (qLeft * 1000))
            if info["right"]:
                qList.append(qRight)
                used.append("правая %.2f" % (qRight * 1000))

            pieces.append(((x - xCenter) * 1000, u))
            note = "%s: точек %d, сбоев %d, ноль %s, порог %.1f Па, центр %s, половинки г/с: %s" % (
                os.path.basename(f), info["points"], info["bad"], info["zero"],
                info["threshold"], how, ", ".join(used) if used else "НЕТ ЦЕЛЫХ")
            if xMass is not None:
                note += ", центр масс отличается на %.1f мм" % ((xMass - xCenter) * 1000)
            notes.append(note)

        umax = max(p[1].max() for p in pieces)
        if qList:
            q = np.mean(qList)
            spread = (max(qList) - min(qList)) / 2
        else:
            q, spread = np.nan, np.nan
        results.append((d, q, spread, len(qList), umax))
        curves.append((d, color, pieces, q))
        print("  %2d мм: Q = %.2f г/с (половинок %d, разброс ±%.2f), Umax = %.1f м/с"
              % (d, q * 1000, len(qList), spread * 1000, umax))
        for note in notes:
            print("         " + note)

    # ---------- velocity.png и velocity-outgo.png ----------
    for withOutgo in (False, True):
        plt.figure(figsize=(9, 6))
        for d, color, pieces, q in curves:
            for i, (xmm, u) in enumerate(pieces):
                if withOutgo:
                    label = "Q (%02d мм) = %.2f [г/с]" % (d, q * 1000)
                else:
                    label = "%d мм" % d
                plt.plot(xmm, u, color=color, label=label if i == 0 else None)
        plt.xlabel("Расстояние от оси струи, мм")
        plt.ylabel("Скорость воздуха, м/с")
        plt.title("Профили скорости в сечениях струи")
        decorate()
        name = "velocity-outgo.png" if withOutgo else "velocity.png"
        plt.savefig(os.path.join(plotsPath, name), dpi=200)
        plt.close()

    # ---------- outgo-distance.png ----------
    res = np.array([(d, q, s) for d, q, s, nq, um in results if not np.isnan(q)])
    dist, qg, sg = res[:, 0], res[:, 1] * 1000, res[:, 2] * 1000
    plt.figure(figsize=(7, 5))
    plt.errorbar(dist, qg, yerr=sg, fmt="o", capsize=4,
                 label="Измерения (усы: разница половинок)")
    if len(dist) >= 2:
        a, b = np.polyfit(dist, qg, 1)
        fitX = np.linspace(0, dist.max(), 100)
        plt.plot(fitX, a * fitX + b, "--", label="Q = %.3f·x %+.2f [г/с]" % (a, b))
    plt.xlabel("Расстояние от сопла, мм")
    plt.ylabel("Массовый расход, г/с")
    plt.title("Расход струи от расстояния до сопла")
    decorate()
    plt.savefig(os.path.join(plotsPath, "outgo-distance.png"), dpi=200)
    plt.close()

    # ---------- results.txt ----------
    with open(os.path.join(plotsPath, "results.txt"), "w") as f:
        f.write("k = %.5f Па/отсчёт, 1 шаг = %.3e м\n" % (k, metersPerStep))
        f.write("Оценка у сопла rho*V*pi*d^2/4 при V = Umax(0 мм), d = 15 мм: %.2f г/с\n"
                % (RHO * results[0][4] * np.pi * 0.015 ** 2 / 4 * 1000))
        f.write("расстояние_мм  Q_г/с  разброс_г/с  половинок  Umax_м/с\n")
        for d, q, s, nq, um in results:
            f.write("%12d  %5.2f  %11.2f  %9d  %8.1f\n" % (d, q * 1000, s * 1000, nq, um))
    print("\nГрафики и results.txt сохранены в", os.path.abspath(plotsPath))


if __name__ == "__main__":
    main()
