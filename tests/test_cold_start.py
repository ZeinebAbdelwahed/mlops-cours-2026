"""Extension scale-to-zero : tests du calcul des statistiques de démarrage à froid."""

import importlib.util
import math
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "cold_start.py"
spec = importlib.util.spec_from_file_location("cold_start", SCRIPT)
cold_start = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cold_start)


def test_percentile_interpolation():
    xs = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert cold_start.percentile(xs, 50) == 3.0
    assert cold_start.percentile(xs, 0) == 1.0
    assert cold_start.percentile(xs, 100) == 5.0
    assert math.isclose(cold_start.percentile(xs, 95), 4.8)


def test_percentile_order_does_not_matter():
    assert cold_start.percentile([5.0, 1.0, 3.0], 50) == 3.0


def test_percentile_empty_is_nan():
    assert math.isnan(cold_start.percentile([], 50))


def test_summarize_in_milliseconds_and_ratio():
    s = cold_start.summarize(cold=[4.0, 6.0], warm=[0.005, 0.005, 0.005])
    assert s["cold"]["p50_ms"] == 5000.0
    assert s["warm"]["p50_ms"] == 5.0
    assert s["cold_over_warm_p50"] == 1000.0
    assert s["cold"]["n"] == 2 and s["warm"]["n"] == 3


def test_breakdown_from_pod_timestamps():
    pod = {
        "metadata": {"creationTimestamp": "2026-12-31T18:00:00Z"},
        "status": {
            "conditions": [
                {
                    "type": "PodScheduled",
                    "status": "True",
                    "lastTransitionTime": "2026-12-31T18:00:00Z",
                },
                {"type": "Ready", "status": "True", "lastTransitionTime": "2026-12-31T18:00:05Z"},
            ],
            "containerStatuses": [
                {
                    "name": "queue-proxy",
                    "state": {"running": {"startedAt": "2026-12-31T18:00:01Z"}},
                },
                {
                    "name": "kserve-container",
                    "state": {"running": {"startedAt": "2026-12-31T18:00:02Z"}},
                },
            ],
        },
    }
    assert cold_start.breakdown(pod) == {
        "scheduled_s": 0.0,
        "container_started_s": 2.0,
        "ready_s": 5.0,
    }


def test_breakdown_ready_not_yet_true_is_none():
    """Knative peut servir la requête avant que Kubernetes ne marque le pod prêt."""
    pod = {
        "metadata": {"creationTimestamp": "2026-12-31T18:00:00Z"},
        "status": {
            "conditions": [
                {"type": "Ready", "status": "False", "lastTransitionTime": "2026-12-31T18:00:00Z"}
            ],
            "containerStatuses": [],
        },
    }
    assert cold_start.breakdown(pod)["ready_s"] is None
