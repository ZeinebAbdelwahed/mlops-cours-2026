"""Extension scale-to-zero : politique de mise en veille par environnement (voir l'ADR),
vérifiée sur le rendu Kustomize, et alerte « aucun pod » qui ne confond pas une veille
voulue avec une panne."""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
RETENTION = "autoscaling.knative.dev/scale-to-zero-pod-retention-period"


def render(env: str) -> dict:
    """L'InferenceService de l'overlay, tel qu'Argo CD l'appliquera."""
    folder = ROOT / "k8s" / "overlays" / env
    if shutil.which("kustomize"):
        cmd = ["kustomize", "build", str(folder)]
    elif shutil.which("kubectl"):
        cmd = ["kubectl", "kustomize", str(folder)]
    else:
        pytest.skip("ni kustomize ni kubectl sur ce poste")
    out = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout
    docs = [d for d in yaml.safe_load_all(out) if d]
    return next(d for d in docs if d["kind"] == "InferenceService")


def test_prod_garde_toujours_un_pod():
    """Décision de l'ADR : démarrage à froid mesuré ~5 s, objectif de latence 200 ms."""
    isvc = render("prod")
    assert isvc["spec"]["predictor"]["minReplicas"] >= 1
    assert RETENTION not in isvc["metadata"].get("annotations", {})


def test_staging_se_met_en_veille():
    """Staging : 0 pod sans trafic (économie de RAM), un seul pod au plus."""
    isvc = render("staging")
    assert isvc["spec"]["predictor"]["minReplicas"] == 0
    assert isvc["spec"]["predictor"]["maxReplicas"] == 1


def _alert(name: str) -> dict:
    doc = yaml.safe_load((ROOT / "monitoring" / "scoring-alerts.yaml").read_text())
    for group in doc["spec"]["groups"]:
        for rule in group["rules"]:
            if rule.get("alert") == name:
                return rule
    raise AssertionError(f"alerte {name} introuvable")


def test_alerte_aucun_pod_ignore_la_veille_voulue():
    rule = _alert("ScoringNoReplicaAvailable")
    # Ne sonne que si Kubernetes VOULAIT des pods (spec > 0) et qu'aucun n'est prêt
    assert "kube_deployment_spec_replicas" in rule["expr"]
    assert "kube_deployment_status_replicas_available" in rule["expr"]
    assert rule["for"] == "2m"
    assert rule["labels"]["severity"] == "critical"
