import glob
import os
import re
import sys

import numpy as np
import matplotlib.pyplot as plt

RHO = 1.2                      # плотность воздуха, кг/м3
BAD_ADC = 500000               # отсчёт больше этого — сбой АЦП
EDGE_N = 5                     # сколько крайних точек считать краем профиля
MIN_THRESHOLD = 3.0            # ниже этого давления — шум, Па
DEFAULT_STEPS = [(500, 18.0)]  # шаг из методички, если нет steps.txt
NOZZLE_D_MM = 15.0             # диаметр среза сопла, мм

PRESSURE_CALIBRATION = "profile"  # "profile" — по профилю 00 mm, "files" — по calibration/*Pa.txt
P_NOZZLE = 530.0                  # давление у сопла в режиме 1, Па (таблица методички)
R_CORE_MM = 6.5                   # радиус ядра у сопла для калибровки по профилю, мм
J_TOLERANCE = 0.25                # J отличается от соседних сечений больше — сечение сомнительное
NEEDLE_OFFSET_MM = 3.0            # трубка ниже оси струи, мм (docs/Поправка на иглу.md); 0 — без поправки
NEEDLE_EXCEPT_MM = {0: 0.0}       # сечения с другим смещением, мм: на 0 мм трубка шла через ось

MANUAL_SHIFT_MM = {}  # ручные поправки центра, мм: {расстояние: поправка}


def loadProfile(filename):
    data = np.loadtxt(filename, ndmin=2)
    steps, adc = data[:, 0], data[:, 1]
    good = adc < BAD_ADC
    return steps[good], adc[good], int(np.sum(~good))


def edgeStatus(adc):
    n = min(EDGE_N, len(adc) // 4)
    left, right = np.median(adc[:n]), np.median(adc[-n:])
    smooth = np.convolve(adc, np.ones(3) / 3, mode="valid")
    low, high = min(left, right, smooth.min()), smooth.max()
    height = high - low

    def clean(edge, level):
        trend = np.polyfit(np.arange(n), edge, 1)[0] * (n - 1)
        return (level - low) < 0.10 * height and abs(trend) < 0.05 * height

    leftClean = clean(adc[:n], left)
    rightClean = clean(adc[-n:], right)
    return leftClean, rightClean, left, right, n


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

    a = np.sum(n * mm) / np.sum(n * n)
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


def profileCalibration(dataPath, plotsPath, metersPerStep):
    steps, adc, bad = loadProfile(os.path.join(dataPath, "00 mm.txt"))
    leftClean, rightClean, left, right, n = edgeStatus(adc)
    counts = adc - np.interp(np.arange(len(adc)), [n / 2, len(adc) - n / 2], [left, right])
    x = steps * metersPerStep * 1000
    smooth = np.convolve(counts, np.ones(3) / 3, mode="same")
    above = np.where(smooth > smooth.max() / 2)[0]
    r = np.abs(x - (x[above[0]] + x[above[-1]]) / 2)
    core = r <= R_CORE_MM
    # среднее по площади ядра: вес точки — её радиус
    nCore = np.sum(counts[core] * r[core]) / np.sum(r[core])
    k = P_NOZZLE / nCore

    plt.figure(figsize=(7, 5))
    fitX = np.linspace(0, nCore * 1.1, 100)
    plt.plot([0, nCore], [0, P_NOZZLE], "o", label="Края профиля 00 мм и ядро у сопла")
    plt.plot(fitX, k * fitX, label="P = %.4f·N [Па]" % k)
    plt.xlabel("Отсчёты АЦП над нулём (ноль — края профиля)")
    plt.ylabel("Давление, Па")
    plt.title("Калибровка датчика давления по профилю 00 мм")
    decorate()
    plt.savefig(os.path.join(plotsPath, "pressure-calibration.png"), dpi=200)
    plt.close()

    print("Калибровка давления по профилю 00 мм (края чистые: %s):" % (leftClean and rightClean))
    print("    ядро r <= %.1f мм: %.0f отсчётов над краями <-> %.0f Па" % (R_CORE_MM, nCore, P_NOZZLE))
    print("    k = %.4f Па/отсчёт (то есть %.1f отсчёта на паскаль)" % (k, 1 / k))
    return k


def calculateVelocity(filename, k, metersPerStep):
    steps, adc, bad = loadProfile(filename)
    leftClean, rightClean, left, right, n = edgeStatus(adc)
    idx = np.arange(len(adc))

    if leftClean and rightClean:
        # ноль: прямая через середины краёв — точку n/2 со значением left
        # и точку len(adc) - n/2 со значением right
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

    p = k * (adc - zero)

    threshold = max(MIN_THRESHOLD, 3 * k * np.std(edgeDev))
    p[p < threshold] = 0

    u = np.sqrt(2 * p / RHO)
    x = steps * metersPerStep
    info = {"left": leftClean, "right": rightClean, "zero": zeroInfo,
            "threshold": threshold, "bad": bad, "points": len(adc)}
    return x, u, info


def findCenter(x, u, info):
    smooth = np.convolve(u, np.ones(3) / 3, mode="same")
    above = np.where(smooth > smooth.max() / 2)[0]
    first, last = above[0], above[-1]
    halfOk = first > 0 and last < len(u) - 1
    xHalf = (x[first] + x[last]) / 2
    xMass = np.sum(x * u) / np.sum(u) if (info["left"] and info["right"]) else None

    if halfOk:
        return xHalf, xMass, "по полувысоте"
    return x[np.argmax(smooth)], xMass, "ПО МАКСИМУМУ (за центр прошли мало)"


def trapezoid(f, x):
    return np.sum((f[1:] + f[:-1]) / 2 * np.diff(x))


def halfOutgoes(x, u, xCenter):
    r = np.abs(x - xCenter)
    f = RHO * 2 * np.pi * r * u
    leftPart = x <= xCenter
    rightPart = x >= xCenter
    qLeft = trapezoid(f[leftPart], x[leftPart])
    qRight = trapezoid(f[rightPart], x[rightPart])
    return qLeft, qRight


def halfMomentum(x, u, xCenter):
    r = np.abs(x - xCenter)
    f = RHO * 2 * np.pi * r * u ** 2
    leftPart = x <= xCenter
    rightPart = x >= xCenter
    return trapezoid(f[leftPart], x[leftPart]), trapezoid(f[rightPart], x[rightPart])


def halfWidth(x, u):
    smooth = np.convolve(u, np.ones(3) / 3, mode="same")
    level = smooth.max() / 2
    above = np.where(smooth > level)[0]
    first, last = above[0], above[-1]
    if first == 0 or last == len(u) - 1:
        return np.nan
    left = np.interp(level, [smooth[first - 1], smooth[first]], [x[first - 1], x[first]])
    right = np.interp(level, [smooth[last + 1], smooth[last]], [x[last + 1], x[last]])
    return right - left


def needleCorrection(uCenter, h):
    # проход ниже оси на h не видит поток через круг радиуса h вокруг оси
    return RHO * uCenter * np.pi * h ** 2, RHO * uCenter ** 2 * np.pi * h ** 2


def needleBounds(r, first):
    # струя не сужается: хорда уже, чем у первого сечения, только если трубка ниже оси
    rHalf2 = (first["w"] / 2) ** 2 + first["h"] ** 2
    low = np.sqrt(max(rHalf2 - (r["w"] / 2) ** 2, 0))
    # импульс сохраняется: если всю недостачу J списать на иглу, смещение не больше этого
    high = np.sqrt(max(first["jc"] - r["j"], 0) / (RHO * np.pi * r["uc"] ** 2))
    return low, high


def needleCheck(results, flags, plotsPath):
    first = results[0]
    w0 = first["w"] * 1000
    print("\nСмещение трубки ниже оси (обоснование — docs/Поправка на иглу.md):")
    if w0 >= NOZZLE_D_MM:
        print("  %2d мм: ширина профиля %.1f мм не меньше диаметра сопла %.0f мм — трубка шла через ось"
              % (first["d"], w0, NOZZLE_D_MM))
    else:
        print("  %2d мм: ширина профиля %.1f мм меньше диаметра сопла %.0f мм — трубка ниже оси на %.1f мм уже здесь"
              % (first["d"], w0, NOZZLE_D_MM, np.sqrt(NOZZLE_D_MM ** 2 - w0 ** 2) / 2))
    for r in results:
        r["hLow"], r["hHigh"] = needleBounds(r, first)
        if r is not first:
            print("  %2d мм: ширина %.1f мм, h от %.1f мм (по ширине) до %.1f мм (по импульсу), в обработке %.1f мм"
                  % (r["d"], r["w"] * 1000, r["hLow"] * 1000, r["hHigh"] * 1000, r["h"] * 1000))

    ds = np.array([r["d"] for r in results])
    low = np.array([r["hLow"] for r in results]) * 1000
    high = np.array([r["hHigh"] for r in results]) * 1000
    bad = np.array([bool(w) for w in flags])
    plt.figure(figsize=(7, 5))
    plt.axhspan(NEEDLE_OFFSET_MM - 1, NEEDLE_OFFSET_MM + 1, color="tab:green", alpha=0.15,
                label="Принято h = %.0f ± 1 мм" % NEEDLE_OFFSET_MM)
    plt.vlines(ds[~bad], low[~bad], high[~bad], color="tab:blue", lw=6, alpha=0.6,
               label="Возможное h: снизу — по ширине, сверху — по импульсу")
    if bad.any():
        plt.vlines(ds[bad], low[bad], high[bad], color="tab:red", lw=6, alpha=0.4, label="Сомнительные сечения")
    plt.plot(ds, [r["h"] * 1000 for r in results], "^", color="tab:green", label="h в обработке")
    plt.ylim(-0.3, np.nanmax(np.r_[high, NEEDLE_OFFSET_MM + 1]) + 4)
    plt.xlabel("Расстояние от сопла, мм")
    plt.ylabel("Смещение трубки ниже оси h, мм")
    plt.title("Насколько трубка шла ниже оси струи")
    decorate()
    plt.savefig(os.path.join(plotsPath, "needle-offset.png"), dpi=200)
    plt.close()


def decorate():
    plt.grid(which="major")
    plt.grid(which="minor", linestyle="--", alpha=0.4)
    plt.minorticks_on()
    plt.legend()
    plt.tight_layout()


def findSections(dataPath):
    sections = {}
    for f in glob.glob(os.path.join(dataPath, "*mm*.txt")):
        m = re.match(r"^(\d+)\s*mm(\s*[LR])?\.txt$", os.path.basename(f))
        if m:
            sections.setdefault(int(m.group(1)), []).append(f)
    return dict(sorted(sections.items()))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    dataPath = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "data")
    plotsPath = sys.argv[2] if len(sys.argv) > 2 else os.path.join(here, "..", "plots")
    os.makedirs(plotsPath, exist_ok=True)

    metersPerStep = distanceCalibration(dataPath, plotsPath)
    if PRESSURE_CALIBRATION == "profile":
        k = profileCalibration(dataPath, plotsPath, metersPerStep)
    else:
        k = pressureCalibration(dataPath, plotsPath)
    sections = findSections(dataPath)
    if not sections:
        sys.exit("В %s нет файлов вида «30 mm.txt»" % dataPath)

    colors = plt.cm.viridis(np.linspace(0, 0.9, len(sections)))
    results = []
    curves = []

    print("\nСечения:")
    for (d, files), color in zip(sections.items(), colors):
        pieces, qList, jList, ucList, widths, notes = [], [], [], [], [], []
        for f in sorted(files):
            x, u, info = calculateVelocity(f, k, metersPerStep)
            xCenter, xMass, how = findCenter(x, u, info)
            xCenter += MANUAL_SHIFT_MM.get(d, 0) / 1000
            qLeft, qRight = halfOutgoes(x, u, xCenter)
            jLeft, jRight = halfMomentum(x, u, xCenter)
            ucList.append(np.interp(xCenter, x, np.convolve(u, np.ones(3) / 3, mode="same")))
            widths.append(halfWidth(x, u))

            used = []
            if info["left"]:
                qList.append(qLeft)
                jList.append(jLeft)
                used.append("левая %.2f" % (qLeft * 1000))
            if info["right"]:
                qList.append(qRight)
                jList.append(jRight)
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
        j = np.mean(jList) if jList else np.nan
        uc = np.mean(ucList)
        h = NEEDLE_EXCEPT_MM.get(d, NEEDLE_OFFSET_MM) / 1000
        dq, dj = needleCorrection(uc, h)
        dqLow, _ = needleCorrection(uc, max(h - 0.001, 0))
        dqHigh, _ = needleCorrection(uc, h + 0.001)
        results.append(dict(d=d, q=q, spread=spread, halves=len(qList), umax=umax, j=j, uc=uc,
                            w=np.nanmean(widths), h=h, qc=q + dq, jc=j + dj, qLow=q + dqLow, qHigh=q + dqHigh))
        curves.append((d, color, pieces, q))
        print("  %2d мм: Q = %.2f г/с (половинок %d, разброс ±%.2f), Umax = %.1f м/с, J = %.0f мН"
              % (d, q * 1000, len(qList), spread * 1000, umax, j * 1000))
        if NEEDLE_OFFSET_MM > 0:
            print("         с поправкой на иглу h = %.1f мм (u в середине прохода %.1f м/с): Q = %.2f г/с"
                  " (при h ± 1 мм %.2f..%.2f), J = %.0f мН"
                  % (h * 1000, uc, (q + dq) * 1000, (q + dqLow) * 1000, (q + dqHigh) * 1000, (j + dj) * 1000))
        for note in notes:
            print("         " + note)

    js = [r["j"] for r in results]
    flags = []
    for i, r in enumerate(results):
        near = [js[t] for t in (i - 1, i + 1) if 0 <= t < len(js) and not np.isnan(js[t])]
        why = ""
        if near and abs(r["j"] / np.median(near) - 1) > J_TOLERANCE:
            why = "J отличается от соседних на %+.0f %%" % (100 * (r["j"] / np.median(near) - 1))
            print("  %2d мм: сомнительное сечение, %s" % (r["d"], why))
        flags.append(why)

    if NEEDLE_OFFSET_MM > 0:
        needleCheck(results, flags, plotsPath)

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

    res = np.array([(r["d"], r["q"] * 1000, r["spread"] * 1000, bool(w)) for r, w in zip(results, flags)
                    if not np.isnan(r["q"])])
    good, doubtful = res[res[:, 3] == 0], res[res[:, 3] == 1]
    plt.figure(figsize=(7, 5))
    plt.errorbar(good[:, 0], good[:, 1], yerr=good[:, 2], fmt="o", capsize=4,
                 label="Измерения (усы: разница половинок)")
    if len(doubtful):
        plt.errorbar(doubtful[:, 0], doubtful[:, 1], yerr=doubtful[:, 2], fmt="o", mfc="none",
                     color="tab:red", capsize=4, label="Сомнительные сечения (не в прямой)")
    fitX = np.linspace(0, res[:, 0].max(), 100)
    if len(good) >= 2:
        a, b = np.polyfit(good[:, 0], good[:, 1], 1)
        plt.plot(fitX, a * fitX + b, "--", label="Q = %.3f·x %+.2f [г/с]" % (a, b))
    if NEEDLE_OFFSET_MM > 0:
        qc = np.array([(r["d"], r["qc"] * 1000, (r["qc"] - r["qLow"]) * 1000, (r["qHigh"] - r["qc"]) * 1000)
                       for r, w in zip(results, flags) if not w and not np.isnan(r["qc"])])
        plt.errorbar(qc[:, 0], qc[:, 1], yerr=qc[:, 2:].T, fmt="^", color="tab:green", capsize=3,
                     label="С поправкой на иглу h = %.0f мм (усы: h ± 1 мм)" % NEEDLE_OFFSET_MM)
        if len(qc) >= 2:
            a2, b2 = np.polyfit(qc[:, 0], qc[:, 1], 1)
            plt.plot(fitX, a2 * fitX + b2, ":", color="tab:green",
                     label="Q = %.3f·x %+.2f [г/с], с поправкой" % (a2, b2))
    plt.xlabel("Расстояние от сопла, мм")
    plt.ylabel("Массовый расход, г/с")
    plt.title("Расход струи от расстояния до сопла")
    decorate()
    plt.savefig(os.path.join(plotsPath, "outgo-distance.png"), dpi=200)
    plt.close()

    dj = np.array([(r["d"], r["j"] * 1000, bool(w)) for r, w in zip(results, flags)])
    plt.figure(figsize=(7, 5))
    plt.plot(dj[dj[:, 2] == 0, 0], dj[dj[:, 2] == 0, 1], "o", label="Поток импульса J")
    if (dj[:, 2] == 1).any():
        plt.plot(dj[dj[:, 2] == 1, 0], dj[dj[:, 2] == 1, 1], "o", mfc="none", color="tab:red",
                 label="Сомнительные сечения")
    plt.axhline(dj[0, 1], linestyle="--", color="gray", label="J у сопла")
    if NEEDLE_OFFSET_MM > 0:
        jc = np.array([(r["d"], r["jc"] * 1000) for r, w in zip(results, flags) if not w])
        plt.plot(jc[:, 0], jc[:, 1], "^", color="tab:green",
                 label="С поправкой на иглу h = %.0f мм" % NEEDLE_OFFSET_MM)
    plt.xlabel("Расстояние от сопла, мм")
    plt.ylabel("Поток импульса, мН")
    plt.title("Поток импульса струи от расстояния до сопла")
    decorate()
    plt.savefig(os.path.join(plotsPath, "momentum-distance.png"), dpi=200)
    plt.close()

    source = ("по профилю 00 мм, %.0f Па у сопла" % P_NOZZLE if PRESSURE_CALIBRATION == "profile"
              else "по файлам калибровки")
    with open(os.path.join(plotsPath, "results.txt"), "w", encoding="utf-8") as f:
        f.write("k = %.5f Па/отсчёт (%s), 1 шаг = %.3e м\n" % (k, source, metersPerStep))
        f.write("Оценка у сопла rho*V*pi*d^2/4 при V = Umax(0 мм), d = %.0f мм: %.2f г/с\n"
                % (NOZZLE_D_MM, RHO * results[0]["umax"] * np.pi * (NOZZLE_D_MM / 1000) ** 2 / 4 * 1000))
        f.write("Поправка на иглу: трубка ниже оси на h (столбец h_мм), dQ = rho*u*pi*h^2, dJ = rho*u^2*pi*h^2, "
                "u — скорость в середине прохода; h_от..до — границы по ширине профиля и по импульсу "
                "(docs/Поправка на иглу.md)\n")
        f.write("расстояние_мм  Q_г/с  разброс_г/с  половинок  Umax_м/с  J_мН  ширина_мм  h_мм  h_от..до_мм  "
                "Q_игла_г/с  Q_при_h±1мм  J_игла_мН  сомнения\n")
        for r, why in zip(results, flags):
            f.write("%12d  %5.2f  %11.2f  %9d  %8.1f  %4.0f  %9.1f  %4.1f  %4.1f..%4.1f  %10.2f  %5.2f..%5.2f  %9.0f  %s\n"
                    % (r["d"], r["q"] * 1000, r["spread"] * 1000, r["halves"], r["umax"], r["j"] * 1000,
                       r["w"] * 1000, r["h"] * 1000, r.get("hLow", np.nan) * 1000, r.get("hHigh", np.nan) * 1000,
                       r["qc"] * 1000, r["qLow"] * 1000, r["qHigh"] * 1000, r["jc"] * 1000, why or "-"))
    print("\nГрафики и results.txt сохранены в", os.path.abspath(plotsPath))


if __name__ == "__main__":
    main()
