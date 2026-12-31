"""Extension scale-to-zero : graphique des démarrages à froid et à chaud.

Lit les résultats de scripts/cold_start.py (reports/scale-to-zero/*.json) et écrit
reports/scale-to-zero/cold_start.png. Usage (racine du repo) :
    uv run python scripts/plot_cold_start.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DIR = Path("reports/scale-to-zero")
RUNS = {
    "kserve_staging": "KServe staging\nimage 2.1.14",
    "bench_slim": "Banc : image normale\n1.0.0 slim",
    "bench_distroless": "Banc : image durcie\n1.0.0 distroless",
    "cloudrun": "Cloud Run\nimage 2.1.12",
}
data = {}
for name, label in RUNS.items():
    r = json.loads((DIR / f"{name}.json").read_text())
    data[f"{label} ({len(r['cold_s'])})"] = (r["cold_s"], r["summary"]["warm"]["p50_ms"] / 1000)
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
fig, ax = plt.subplots(figsize=(10, 5.6), dpi=150)
rng = np.random.default_rng(0)
for i, (cold, warm) in enumerate(data.values()):
    xs = i + rng.uniform(-0.12, 0.12, len(cold))
    woke = [c >= 1.0 for c in cold]  # < 1 s : l'instance ne dormait pas (Cloud Run)
    ax.scatter(
        [x for x, w in zip(xs, woke, strict=True) if w],
        [c for c, w in zip(cold, woke, strict=True) if w],
        s=46,
        color=BLUE,
        edgecolor="white",
        linewidth=1.2,
        zorder=3,
        label="démarrage à froid (1 point = 1 essai)" if i == 0 else None,
    )
    if not all(woke):
        ax.scatter(
            [x for x, w in zip(xs, woke, strict=True) if not w],
            [c for c, w in zip(cold, woke, strict=True) if not w],
            s=46,
            facecolor="white",
            edgecolor=BLUE,
            linewidth=1.5,
            zorder=3,
            label="essai sans vraie veille (exclu de la médiane)",
        )
    med = float(np.median([c for c, w in zip(cold, woke, strict=True) if w]))
    ax.plot(
        [i - 0.26, i + 0.26],
        [med, med],
        color=INK,
        lw=2,
        zorder=4,
        label="médiane à froid" if i == 0 else None,
    )
    ax.text(i + 0.30, med, f"{med:.1f} s", va="center", fontsize=10, color=INK)
    ax.scatter(
        [i],
        [warm],
        marker="D",
        s=46,
        color=ORANGE,
        edgecolor="white",
        linewidth=1.2,
        zorder=3,
        label="médiane à chaud" if i == 0 else None,
    )
    ax.text(i + 0.30, warm, f"{warm * 1000:.0f} ms", va="center", fontsize=10, color=MUTED)
ax.axhline(0.2, color=MUTED, lw=1, ls=(0, (4, 3)), zorder=1)
ax.text(-0.45, 0.215, "objectif de latence : 200 ms", va="bottom", fontsize=9, color=MUTED)
ax.annotate(
    "46 s : pic de charge du nœud\n(Grafana ouvert à ce moment)",
    xy=(2.05, 46.19),
    xytext=(0.55, 30),
    fontsize=9,
    color=MUTED,
    arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8),
)
ax.annotate(
    "Cloud Run n'avait pas\nencore éteint l'instance",
    xy=(2.93, 0.27),
    xytext=(2.25, 0.55),
    fontsize=9,
    color=MUTED,
    arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8),
)
ax.set_yscale("log")
ax.set_yticks([0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50])
ax.set_yticklabels(["0,1", "0,2", "0,5", "1", "2", "5", "10", "20", "50"])
ax.set_ylim(0.06, 70)
ax.set_xlim(-0.5, 4.05)
ax.set_xticks(range(len(data)))
ax.set_xticklabels(list(data), fontsize=10)
ax.set_ylabel("temps de réponse de /predict (s, échelle log)", color=MUTED)
ax.grid(axis="y", color=GRID, lw=0.8)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#bbbbbb")
ax.tick_params(colors=MUTED)
ax.set_title(
    "La première requête après la veille attend 4 à 8 s, contre 0,1 à 0,2 s à chaud",
    loc="left",
    fontsize=13,
    color=INK,
    pad=14,
    fontweight="bold",
)
ax.legend(loc="upper right", frameon=False, fontsize=9.5, bbox_to_anchor=(1.0, 1.0))
fig.tight_layout()
fig.savefig(DIR / "cold_start.png", facecolor="white")
print(f"-> {DIR / 'cold_start.png'}")
