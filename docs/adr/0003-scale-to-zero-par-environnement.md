# ADR-0003 — Réserver la mise en veille au staging et au cloud, garder la prod à au moins 1 pod

- **Statut :** accepté
- **Date :** 2026-12-31
- **Auteur(s) :** @ZeinebAbdelwahed
- **Relu par :** @Mohamed-Setti (relecture dans la PR de l'extension)
- **Périmètre :** extension ext/scale-to-zero
- **Liens :** issue de déclaration (repo du cours, groupe G4), ADR-0002, `docs/extension-scale-to-zero.md`, `reports/scale-to-zero/`

## Contexte

Knative (sous KServe) peut descendre un service à 0 pod sans trafic, puis le relancer à la première requête : on libère la RAM et le CPU, mais cette requête attend le démarrage. Le template du cours met déjà le staging à `minReplicas: 0` (économie de RAM), et un test du Lab 6 (`tests/test_k8s.py`) impose `minReplicas >= 1` en prod. L'objectif de latence du socle est un P95 sous 200 ms (alerte `ScoringHighLatency`). Contraintes : poste de 11 Go pour WSL, où chaque pod compte ; une API publique (Cloud Run) que le jury appelle depuis un téléphone. Il fallait chiffrer le démarrage à froid avant de décider.

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Veille partout, prod comprise (`minReplicas: 0`) | plus grande économie de ressources | première requête de 5,6 s (médiane) à 9,4 s (P95) en prod, 28 à 47 fois l’objectif de 200 ms ; casse le test du socle `minReplicas >= 1` |
| Prod en veille, mais dernier pod gardé 15 min (`scale-to-zero-pod-retention-period`) | démarrages à froid rares en journée | même attente à chaque reprise ; incompatible avec le test du socle et avec le rendu de secours de `tests/test_k8s.py` |
| Veille au staging et sur Cloud Run, prod à au moins 1 pod | aucun client de prod ne subit le démarrage à froid ; le staging et la démo cloud ne consomment rien sans trafic | la prod garde un pod allumé en permanence |
| Aucune veille (statu quo d'avant le template) | latence toujours basse | un pod de staging et une instance cloud payés pour rien |

## Décision

Nous gardons **la prod à au moins 1 pod** et réservons la mise en veille au **staging** (`minReplicas: 0`, `maxReplicas: 1`) et à **Cloud Run** (`min-instances 0`). Le chiffre qui tranche : sur 20 essais en staging (`scripts/cold_start.py`, `reports/scale-to-zero/kserve_staging.json`), la première requête après la veille met **5,6 s en médiane et 9,4 s au P95**, contre **97 ms** à chaud. Sur Cloud Run, les vrais réveils prennent 2,3 à 9,5 s. La règle du Lab 6 est donc justifiée par la mesure. L'image durcie du Lab 8 ne raccourcit pas le démarrage (4,9 s contre 4,3 s en médiane sur le banc, différence dans le bruit) : on la garde pour la sécurité, pas pour la latence.

## Conséquences

- **Positives :** le staging libère son pod (environ 85 Mio mesurés pour le conteneur de l'API, 256 Mio de réservation) dès environ 2 min sans trafic ; la démo cloud ne coûte rien entre deux visites ; les clients de prod ne voient jamais d'attente. Le monitoring ne confond plus veille et panne : `ScoringNoReplicaAvailable` n'alerte que si Knative demande des pods qu'il n'obtient pas, et le canary fait attendre (WAIT) une révision endormie au lieu de l'annuler.
- **Négatives / dette acceptée :** un pod de prod tourne en permanence ; la première requête du jury sur Cloud Run peut attendre jusqu'à environ 10 s (à passer en `min-instances 1` pendant la soutenance) ; le démarrage à froid n'est pas visible dans les métriques de l'API, qui ne voit la requête qu'une fois démarrée, seul `scripts/cold_start.py` le mesure. On rouvrira la décision si le démarrage de l'API descend sous l'objectif de latence (imports et chargement du modèle, qui pèsent environ 3 s sur 4), ou si le trafic de prod devient nul la nuit et que la RAM devient le facteur limitant.
- **Vérification :** `tests/test_scale_to_zero.py` (prod `minReplicas >= 1`, staging à 0, alerte), `tests/test_monitoring.py::test_canary_asleep_waits_never_fails`, `tests/test_dashboard_scale_to_zero.py` ; panneau Grafana « Pods prêts par environnement » ; nouvelle mesure avec `scripts/cold_start.py` à chaque changement d'image.
