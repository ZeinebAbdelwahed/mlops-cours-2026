# Extension scale-to-zero ★★ — @ZeinebAbdelwahed

**En une phrase :** l'API se met en veille sans trafic (0 pod) et se réveille à la première requête ; j'ai mesuré ce que coûte ce réveil, cherché ce qui le compose, comparé KServe et Cloud Run, et adapté le monitoring du socle pour qu'une veille ne passe pas pour une panne.

Branche `ext/scale-to-zero` · décision : [ADR-0003](adr/0003-scale-to-zero-par-environnement.md) · données : `reports/scale-to-zero/`

## Le problème

Une API de scoring n'est pas appelée en continu : la nuit, le week-end, ou entre deux démos, son pod consomme de la RAM pour rien. Knative sait descendre à 0 pod et relancer le service à la demande, mais la requête qui réveille le service attend le démarrage. La question de l'extension : **combien de temps, d'où vient ce temps, et où accepter de le payer ?**

## Ce qui a été fait

| Brique | Rôle | Intégration au socle |
|---|---|---|
| `scripts/cold_start.py` | attend que l'API soit à 0 pod (ou une inactivité fixe sur Cloud Run), chronomètre la première requête puis 5 requêtes chaudes ; P50/P95 ; décompose le réveil (pod placé, conteneur lancé) | passe par la passerelle Kourier, comme un vrai client |
| Banc `scripts/bench/isvc-bench.yaml` | deux InferenceServices identiques sauf l'image (normale contre durcie du Lab 8) | réglages de veille du socle, hors Argo CD, supprimés après mesure |
| Alerte `ScoringNoReplicaAvailable` | n'alerte plus quand 0 pod est **voulu** (Knative en demande 0), seulement quand des pods demandés ne sont pas prêts | `monitoring/scoring-alerts.yaml` (Lab 7) |
| Canary | une révision endormie (pas de cible Prometheus, 0 requête) fait attendre (WAIT), jamais annuler | `monitoring/canary_analysis.py` (Lab 7) |
| Panneau Grafana « Pods prêts par environnement » | pods prêts et pods demandés, prod et staging | dashboard versionné (Lab 7) |
| Tests | 6 tests du script, 3 de politique et d'alerte, 1 du canary, 3 du dashboard | tournent dans la CI (Lab 6) |

## Résultats

![Démarrage à froid et à chaud](../reports/scale-to-zero/cold_start.png)

| Mesure | Essais | Froid P50 | Froid P95 | Chaud P50 |
|---|---|---|---|---|
| KServe staging, image 2.1.14 | 20 | 5,6 s | 9,4 s | 97 ms |
| Banc : image normale 1.0.0 | 10 | 4,3 s | 7,6 s | 91 ms |
| Banc : image durcie 1.0.0 | 10 | 4,9 s | 28,8 s (un pic à 46 s) | 97 ms |
| Cloud Run, image 2.1.12 | 3 vrais réveils sur 5 | 7,9 s | — | 208 ms |

Lecture :

- **Le réveil coûte 50 à 60 fois une requête chaude** sur KServe, et casse l'objectif de latence de 200 ms.
- **Il ne vient presque pas de Kubernetes** : le pod est placé immédiatement et le conteneur démarre en environ 1 s (image déjà en cache sur le nœud). Les 3 à 4 s restantes sont le démarrage de l'application : Python, onnxruntime, chargement du modèle, première réponse à la sonde de santé. L'API 2.1.14, plus instrumentée, démarre environ 1,3 s plus lentement que la 1.0.0.
- **L'image durcie ne change rien au réveil** (médiane 4,9 s contre 4,3 s, dans le bruit) : une image plus petite ne compte que si elle doit être téléchargée.
- **Le P95 dépend de la charge du nœud** : les pics (12,5 s en staging, 46 s sur le banc) tombent quand Grafana chargeait son tableau de bord, au moment où il manquait de mémoire.
- **Cloud Run ne garantit pas le moment de la veille** : après 15 min sans trafic, 2 essais sur 5 ont trouvé l'instance encore allumée (0,2 à 0,3 s). Knative, lui, s'éteint au délai réglé (environ 2 min ici).

## Compromis et décision

Gagner un pod contre faire attendre un client 5 à 10 s : **acceptable en staging et pour la démo cloud, pas en prod**. La prod garde au moins 1 pod, ce qu'imposait déjà le test du Lab 6, désormais justifié par la mesure (ADR-0003). Pour la soutenance, Cloud Run peut passer à `min-instances 1` afin que le jury n'attende pas.

## Limites

- Le réveil n'apparaît pas dans les métriques de l'API (elle ne voit la requête qu'une fois démarrée) : seule la mesure de bout en bout le révèle. Les métriques de l'activator Knative le montreraient dans Prometheus.
- Mesures sur un poste de développement, via un port-forward : les temps « chauds » (environ 97 ms) sont plus élevés que dans le cluster (environ 5 ms au Lab 7).
- Pistes non réalisées : réduire le démarrage de l'API (imports paresseux, modèle chargé plus tôt) et mesurer l'effet d'une image non présente en cache.

## Reproduire

```bash
uv run python packaging/sample_request.py > /tmp/request.json
nohup kubectl port-forward -n kourier-system svc/kourier 8081:80 > /tmp/pf-kourier.log 2>&1 &
uv run python scripts/cold_start.py --runs 20 --namespace scoring-staging \
  --url http://localhost:8081 --host scoring-model-predictor.scoring-staging.example.com \
  --out reports/scale-to-zero/kserve_staging.json
uv run python scripts/plot_cold_start.py
```
