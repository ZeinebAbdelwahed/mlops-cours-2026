"""Extension scale-to-zero : le dashboard montre la veille, sans casser sa mise en page."""

import json
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "monitoring" / "dashboards" / "scoring-overview.json"


def _panels() -> list[dict]:
    return json.loads(DASH.read_text(encoding="utf-8"))["panels"]


def test_panneau_pods_par_environnement():
    panel = next(p for p in _panels() if "scale-to-zero" in p.get("title", ""))
    exprs = " ".join(t["expr"] for t in panel["targets"])
    assert "scoring-staging" in exprs
    assert "kube_deployment_status_replicas_available" in exprs
    assert "kube_deployment_spec_replicas" in exprs


def test_aucun_panneau_ne_se_chevauche():
    cells = set()
    for p in _panels():
        g = p["gridPos"]
        for x in range(g["x"], g["x"] + g["w"]):
            for y in range(g["y"], g["y"] + g["h"]):
                assert (x, y) not in cells, f"chevauchement : {p.get('title')}"
                cells.add((x, y))


def test_ids_uniques():
    ids = [p["id"] for p in _panels()]
    assert len(ids) == len(set(ids))
