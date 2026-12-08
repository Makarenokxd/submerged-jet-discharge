"""Итоговая обработка лабы «Расход затопленной струи».

Берёт функции из jetProcessing.py и считает всё, что вошло в презентацию:
скорость на оси, ширину струи, расход по половинкам (только первый проход),
прямую МНК с погрешностями, вклад шума датчика, проверку расхода у сопла.

Запуск: python3 jetResults.py [папка с данными] [папка для графиков]
По умолчанию данные берутся из jet/data, графики пишутся в jet/plots.
"""
import glob
import os
import re
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import jetProcessing as jp

K = 0.0452                 # Па на отсчёт, из методички (своя калибровка не получилась)
M_PER_STEP = 0.036e-3      # 500 шагов = 18 мм
RHO = 1.2                  # кг/м3
NOZZLE_R = 7.5             # радиус сопла, мм
NOISE_RUNS = 300           # сколько раз добавляем шум для проверки
SECTIONS = range(0, 80, 10)

BG, TXT, SEC = "#FAFAF7", "#191919", "#666666"
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#9a9a9a"
RAMP = ["#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1757ac", "#0e3d7e"]
plt.rcParams.update({
    "font.size": 15, "axes.edgecolor": "#bbbbbb", "axes.labelcolor": TXT,
    "xtick.color": SEC, "ytick.color": SEC, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": "#e6e6e6",
    "legend.frameon": False, "figure.facecolor": BG, "axes.facecolor": BG,
    "savefig.facecolor": BG, "savefig.bbox": "tight", "lines.linewidth": 2,
})
DOT = dict(ms=8, markeredgecolor="white", markeredgewidth=1.5)


def profile(steps, adc):
    """Центрированный профиль и расход двух половинок из массивов шагов и отсчётов."""
    tmp = "_tmp_profile.txt"
    np.savetxt(tmp, np.c_[steps, adc])
    x, u, info = jp.calculateVelocity(tmp, K, M_PER_STEP)
    os.remove(tmp)
    xc, _, _ = jp.findCenter(x, u, info)
    ql, qr = jp.halfOutgoes(x, u, xc)
    return (x - xc) * 1000, u, ql * 1000, qr * 1000, info


def crossing_width(xm, u, level):
    """Ширина на уровне level с линейной интерполяцией между точками, мм."""
    above = u > level
    i0 = np.argmax(above)
    i1 = len(u) - 1 - np.argmax(above[::-1])
    xl = np.interp(level, [u[i0 - 1], u[i0]], [xm[i0 - 1], xm[i0]])
    xr = np.interp(level, [u[i1 + 1], u[i1]], [xm[i1 + 1], xm[i1]])
    return xr - xl


def radial_integral(xm, f, r_from=0.0, r_to=60.0):
    """Среднее по двум половинкам от интеграла 2πr·f dr, r в мм, ответ в СИ."""
    o = np.argsort(xm)
    total = 0
    for sign in (1, -1):
        rr = np.linspace(r_from, r_to, 3000)
        ff = np.interp(sign * rr, xm[o], f[o], left=0, right=0)
        total += jp.trapezoid(2 * np.pi * rr / 1000 * ff, rr / 1000)
    return total / 2


def analyse(path, rng):
    data = np.loadtxt(path, ndmin=2)
    steps, adc = data[:, 0], data[:, 1]
    good = adc < jp.BAD_ADC
    steps, adc = steps[good], adc[good]
    xm, u, ql, qr, info = profile(steps, adc)
    o = np.argsort(xm)
    n = 5
    edges = np.r_[adc[:n] - np.median(adc[:n]), adc[-n:] - np.median(adc[-n:])]
    sigma = np.std(edges, ddof=1)
    noisy = []
    for _ in range(NOISE_RUNS):
        _, _, a, b, _ = profile(steps, adc + rng.normal(0, sigma, len(adc)))
        noisy.append((a + b) / 2)
    uax = np.interp(0, xm[o], u[o])
    return dict(
        xm=xm, u=u, ql=ql, qr=qr, umax=u.max(), xmax=xm[np.argmax(u)], uax=uax,
        w20=crossing_width(xm, u, 0.2 * uax), fwhm=crossing_width(xm, u, 0.5 * u.max()),
        J=radial_integral(xm, RHO * u ** 2) * 1000, noiseP=sigma * K,
        noiseQ=np.std(noisy), threshold=info["threshold"],
    )


def mnk(x, y):
    (a, b), cov = np.polyfit(x, y, 1, cov=True)
    sa, sb = np.sqrt(np.diag(cov))
    return a, b, sa, sb


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    data = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "data")
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(here, "..", "plots")
    os.makedirs(out, exist_ok=True)
    rng = np.random.default_rng(1)

    first, repeat = {}, {}
    for f in sorted(glob.glob(os.path.join(data, "*mm*.txt"))):
        m = re.match(r"^(\d+) mm( 2)?\.txt$", os.path.basename(f))
        if not m:
            continue      # «partial» и прочее не берём
        (repeat if m.group(2) else first)[int(m.group(1))] = analyse(f, rng)

    X = np.array(sorted(first))
    Q = np.array([(first[d]["ql"] + first[d]["qr"]) / 2 for d in X])
    S = np.array([abs(first[d]["ql"] - first[d]["qr"]) / 2 for d in X])  # σ/√n при n = 2
    a, b, sa, sb = mnk(X, Q)
    keep = X != 40
    a40, b40, sa40, sb40 = mnk(X[keep], Q[keep])

    z = first[0]
    core = np.abs(z["xm"]) <= NOZZLE_R
    ucore = z["u"][core].mean()
    q_est = RHO * ucore * np.pi * (NOZZLE_R / 1000) ** 2 * 1000
    q_in = radial_integral(z["xm"], RHO * z["u"], 0, NOZZLE_R) * 1000
    q_all = radial_integral(z["xm"], RHO * z["u"]) * 1000
    shoulders = radial_integral(z["xm"], RHO * np.where(z["u"] < 5, z["u"], 0), NOZZLE_R) * 1000

    lines = [
        "k = %.4f Па/отсчёт (методичка), шаг %.3f мм" % (K, M_PER_STEP * 1000),
        "",
        "Первый проход. Q = среднее половинок ± погрешность среднего (n = 2)",
        "мм   Q, г/с        u на оси  u макс (где)    ширина 1/5  ширина 1/2  импульс, мН  порог, Па  шум, Па  шум в Q",
    ]
    for d, q, s in zip(X, Q, S):
        r = first[d]
        lines.append("%2d   %5.2f ± %4.2f   %5.2f     %5.2f (%+4.1f мм)  %5.1f       %5.1f       %6.1f       %4.1f       %4.2f     %4.2f"
                     % (d, q, s, r["uax"], r["umax"], r["xmax"], r["w20"], r["fwhm"], r["J"], r["threshold"], r["noiseP"], r["noiseQ"]))
    lines += ["", "Повторы (в прямую не входят)"]
    for d in sorted(repeat):
        r = repeat[d]
        lines.append("%2d   Q = %5.2f г/с, u на оси %5.2f м/с (%.2f от первого прохода)"
                     % (d, (r["ql"] + r["qr"]) / 2, r["uax"], r["uax"] / first[d]["uax"]))
    lines += [
        "",
        "МНК по первому проходу: Q = (%.4f ± %.4f)·x + (%.2f ± %.2f) г/с, x в мм" % (a, sa, b, sb),
        "без 40 мм:              Q = (%.4f ± %.4f)·x + (%.2f ± %.2f) г/с" % (a40, sa40, b40, sb40),
        "",
        "Сопло: средняя скорость ядра %.2f м/с, оценка ρ·V·πd²/4 = %.2f г/с" % (ucore, q_est),
        "       внутри r ≤ 7,5 мм %.2f г/с, всего %.2f г/с, плечи (u < 5 м/с снаружи) %.2f г/с, край %.2f г/с"
        % (q_in, q_all, shoulders, q_all - q_in - shoulders),
    ]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(out, "final-results.txt"), "w") as f:
        f.write(text + "\n")

    # профили скорости
    plt.figure(figsize=(9, 5.2))
    for color, d in zip(RAMP, X):
        plt.plot(first[d]["xm"], first[d]["u"], color=color, label="%d мм" % d)
    plt.xlim(-30, 30); plt.ylim(0, 31)
    plt.xlabel("Расстояние от оси струи, мм"); plt.ylabel("Скорость, м/с")
    plt.legend(title="от сопла", fontsize=12, title_fontsize=12, bbox_to_anchor=(1.18, 1), loc="upper right")
    plt.savefig(os.path.join(out, "final-profiles.png"), dpi=150); plt.close()

    # скорость на оси
    plt.figure(figsize=(9, 5.2))
    plt.plot(X, [first[d]["uax"] for d in X], "o-", color=BLUE, label="первый проход", **DOT)
    rd = sorted(repeat)
    plt.plot(rd, [repeat[d]["uax"] for d in rd], "o", color=ORANGE, label="повтор", **DOT)
    plt.xlabel("Расстояние от сопла, мм"); plt.ylabel("Скорость на оси, м/с")
    plt.ylim(0, 31); plt.xlim(-3, 73); plt.legend(loc="lower left")
    plt.savefig(os.path.join(out, "final-axis.png"), dpi=150); plt.close()

    # ширина
    plt.figure(figsize=(9, 5.2))
    plt.plot(X, [first[d]["w20"] for d in X], "o-", color=BLUE, **DOT)
    plt.xlabel("Расстояние от сопла, мм"); plt.ylabel("Ширина струи, мм")
    plt.ylim(0, 35); plt.xlim(-3, 73)
    plt.savefig(os.path.join(out, "final-width.png"), dpi=150); plt.close()

    # расход
    plt.figure(figsize=(9, 5.2))
    xx = np.linspace(0, 70, 50)
    plt.plot(xx, a * xx + b, color=ORANGE, label="прямая МНК", zorder=1)
    plt.errorbar(X[keep], Q[keep], yerr=S[keep], fmt="o", color=BLUE, capsize=5, label="первый проход", zorder=3, **DOT)
    plt.errorbar(X[~keep], Q[~keep], yerr=S[~keep], fmt="o", color=BLUE, capsize=5, ms=8,
                 markerfacecolor=BG, markeredgewidth=2, zorder=3)
    plt.annotate("40 мм, сомнительное", (40, Q[~keep][0]), xytext=(-60, -42),
                 textcoords="offset points", color=SEC, fontsize=13)
    plt.plot(rd, [(repeat[d]["ql"] + repeat[d]["qr"]) / 2 for d in rd], "s", color=GREY, ms=7, label="повтор", zorder=2)
    plt.xlabel("Расстояние от сопла, мм"); plt.ylabel("Расход, г/с")
    plt.ylim(0, 17); plt.xlim(-3, 73); plt.legend(loc="lower right")
    plt.savefig(os.path.join(out, "final-outgo.png"), dpi=150); plt.close()

    print("\nГрафики final-*.png и final-results.txt сохранены в", os.path.abspath(out))


if __name__ == "__main__":
    main()
