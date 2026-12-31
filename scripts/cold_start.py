"""Extension scale-to-zero : mesure du démarrage à froid de l'API de scoring.

Pour chaque essai :
  1. attendre que l'API soit en veille :
     - mode « kubectl » (KServe / Knative) : plus aucun pod de l'InferenceService ;
     - mode « sleep » (Cloud Run…) : une durée d'inactivité fixe (--idle-seconds) ;
  2. chronométrer la PREMIÈRE requête POST /predict (démarrage à froid) ;
  3. chronométrer --warm requêtes suivantes (API chaude).
Résultat : P50 / P95 à froid et à chaud, affichés et écrits en JSON (--out).

Exemples (racine du repo) :
    # KServe staging (déjà en scale-to-zero), via la passerelle Kourier
    uv run python scripts/cold_start.py --runs 20 --namespace scoring-staging \
        --host scoring-model-predictor.scoring-staging.example.com \
        --out reports/scale-to-zero/kserve_staging.json
    # Cloud Run : pas de pods visibles, on attend une inactivité fixe
    uv run python scripts/cold_start.py --runs 5 --mode sleep --idle-seconds 900 \
        --url https://scoring-api-692005028194.europe-west1.run.app \
        --out reports/scale-to-zero/cloudrun.json
"""

import argparse
import json
import math
import os
import subprocess
import time
import urllib.request
from pathlib import Path


def percentile(values: list[float], q: float) -> float:
    """Percentile par interpolation linéaire (même convention que numpy par défaut)."""
    if not values:
        return math.nan
    xs = sorted(values)
    pos = (len(xs) - 1) * q / 100
    lo, hi = math.floor(pos), math.ceil(pos)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def summarize(cold: list[float], warm: list[float]) -> dict:
    """Statistiques du rapport, en millisecondes."""

    def stats(xs: list[float]) -> dict:
        return {
            "n": len(xs),
            "p50_ms": round(percentile(xs, 50) * 1000, 1),
            "p95_ms": round(percentile(xs, 95) * 1000, 1),
            "max_ms": round(max(xs) * 1000, 1) if xs else math.nan,
        }

    s = {"cold": stats(cold), "warm": stats(warm)}
    warm_p50 = s["warm"]["p50_ms"]
    s["cold_over_warm_p50"] = round(s["cold"]["p50_ms"] / warm_p50, 1) if warm_p50 else None
    return s


def count_pods(namespace: str, isvc: str) -> int:
    """Pods de l'InferenceService encore présents (ceux en cours d'arrêt comptent)."""
    out = subprocess.run(
        [
            "kubectl",
            "get",
            "pods",
            "-n",
            namespace,
            "-l",
            f"serving.kserve.io/inferenceservice={isvc}",
            "--no-headers",
            "-o",
            "name",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return len([line for line in out.splitlines() if line.strip()])


def wait_for_zero(namespace: str, isvc: str, timeout: int) -> float:
    """Attend 0 pod ; renvoie le temps d'attente (s). Lève TimeoutError sinon."""
    start = time.monotonic()
    while count_pods(namespace, isvc) > 0:
        if time.monotonic() - start > timeout:
            raise TimeoutError(f"toujours des pods après {timeout} s")
        time.sleep(5)
    return time.monotonic() - start


def _ts(value: str) -> float:
    """Horodatage Kubernetes (RFC 3339, à la seconde) -> secondes epoch."""
    from datetime import datetime

    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def breakdown(pod: dict, container: str = "kserve-container") -> dict:
    """Où passe le démarrage à froid : secondes écoulées depuis la création du pod.

    scheduled = pod placé sur un nœud ; started = conteneur de l'API lancé ;
    ready = /health répond (pod prêt). Précision : la seconde (horodatages Kubernetes).
    """
    created = _ts(pod["metadata"]["creationTimestamp"])
    # Une condition n'est datée que si elle est vraie : Kubernetes sonde /health moins souvent
    # que Knative, qui envoie déjà la requête ; « Ready » peut donc être encore fausse ici.
    conds = {
        c["type"]: c.get("lastTransitionTime")
        for c in pod["status"].get("conditions", [])
        if c.get("status") == "True"
    }
    started = None
    for cs in pod["status"].get("containerStatuses", []):
        if cs["name"] == container and "running" in cs.get("state", {}):
            started = cs["state"]["running"]["startedAt"]

    def since(ts):
        return round(_ts(ts) - created, 1) if ts else None

    return {
        "scheduled_s": since(conds.get("PodScheduled")),
        "container_started_s": since(started),
        "ready_s": since(conds.get("Ready")),
    }


def newest_pod(namespace: str, isvc: str) -> dict | None:
    out = subprocess.run(
        [
            "kubectl",
            "get",
            "pods",
            "-n",
            namespace,
            "-l",
            f"serving.kserve.io/inferenceservice={isvc}",
            "-o",
            "json",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    items = json.loads(out)["items"]
    return max(items, key=lambda i: i["metadata"]["creationTimestamp"]) if items else None


def timed_request(url: str, host: str, payload: bytes, timeout: int) -> float:
    headers = {"Content-Type": "application/json"}
    if host:
        headers["Host"] = host
    req = urllib.request.Request(f"{url}/predict", data=payload, headers=headers, method="POST")
    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        resp.read()
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status}")
    return time.perf_counter() - start


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--url", default=os.getenv("SCORING_URL", ""))
    p.add_argument("--host", default=os.getenv("ISVC_HOST", ""), help="en-tête Host (Kourier)")
    p.add_argument("--mode", choices=["kubectl", "sleep"], default="kubectl")
    p.add_argument("--namespace", default="scoring")
    p.add_argument("--isvc", default="scoring-model")
    p.add_argument("--idle-seconds", type=int, default=900, help="mode sleep : attente par essai")
    p.add_argument("--zero-timeout", type=int, default=600, help="mode kubectl : attente max")
    p.add_argument("--runs", type=int, default=20)
    p.add_argument("--warm", type=int, default=5, help="requêtes chaudes après chaque réveil")
    p.add_argument("--payload", default="/tmp/request.json")
    p.add_argument("--label", default="", help="étiquette du rapport (ex. image 2.1.12)")
    p.add_argument("--out", default="")
    args = p.parse_args()
    args.url = (args.url or "http://localhost:8081").rstrip("/")

    payload = Path(args.payload).read_bytes()
    cold, warm, parts = [], [], []
    for i in range(1, args.runs + 1):
        if args.mode == "kubectl":
            waited = wait_for_zero(args.namespace, args.isvc, args.zero_timeout)
        else:
            time.sleep(args.idle_seconds)
            waited = float(args.idle_seconds)
        c = timed_request(args.url, args.host, payload, timeout=120)
        cold.append(c)
        w = [timed_request(args.url, args.host, payload, timeout=30) for _ in range(args.warm)]
        warm.extend(w)
        detail = ""
        if args.mode == "kubectl":
            pod = newest_pod(args.namespace, args.isvc)
            if pod:
                b = breakdown(pod)
                parts.append(b)
                detail = (
                    f" · placé {b['scheduled_s']} s, lancé {b['container_started_s']} s,"
                    f" prêt {b['ready_s']} s"
                )
        print(
            f"essai {i:2d}/{args.runs} : veille après {waited:5.0f} s · froid {c * 1000:7.0f} ms"
            f" · chaud {percentile(w, 50) * 1000:5.1f} ms{detail}",
            flush=True,
        )

    summary = summarize(cold, warm)
    if parts:
        summary["breakdown_median_s"] = {
            k: percentile([b[k] for b in parts if b[k] is not None], 50) for k in parts[0]
        }
    report = {
        "label": args.label,
        "mode": args.mode,
        "url": args.url,
        "namespace": args.namespace if args.mode == "kubectl" else None,
        "runs": args.runs,
        "summary": summary,
        "cold_s": [round(x, 4) for x in cold],
        "warm_s": [round(x, 4) for x in warm],
        "breakdown": parts,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        print(f"-> {args.out}")


if __name__ == "__main__":
    main()
