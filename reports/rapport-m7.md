# Rapport — Lab 7 : monitoring du modèle de scoring

Projet individuel (Zeineb Abdelwahed) · Fork : `ZeinebAbdelwahed/mlops-cours-2026` · Dataset : `german-credit` ·
Prod à la fin du lab : `ghcr.io/zeinebabdelwahed/mlops-cours-2026/scoring-api:2.1.12` (modèle v15, seuil 0,3182),
révision Knative `scoring-model-predictor-00010`.

## 1. Architecture déployée

```
                       trafic (monitoring/traffic.py, 20 req/s)
                                     │  Host: scoring-model-predictor.scoring.example.com
                                     ▼
 Argo CD ──applique──►  KServe / Knative  (namespace scoring : révisions 0000N, PREV/LATEST pendant un canary)
 (Git = vérité)          API FastAPI instrumentée :  /predict  /metrics  + journal JSON (stdout)
     ▲                        │ /metrics (port 8000)              │ stdout (kserve-container)
     │                        ▼                                   ▼
     │          PodMonitor scoring-api (15 s,           Alloy (API Kubernetes) ──push──► Loki (72 h)
     │          labels revision + isvc)                                                   │
     │                        ▼                                                           │ lecture LogQL
     │                   Prometheus ◄──scrape── Pushgateway ◄──push── CronJob scoring-drift (15 min)
     │                   │  règles scoring.rules (8)                    Evidently : PSI par variable,
     │                   │  alertes scoring.alerts (6)                  référence = train.csv (DVC, S3),
     │                   ▼                                              courant = demandes lues dans Loki,
     │              Alertmanager ──AlertmanagerConfig scoring-slack──►  rapport HTML sur s3://monitoring/
     │                   route team=ml-platform → slack-ml / slack-ml-critical (URL dans le Secret slack-webhook)
     │                   ▼
     │              webhook.site (en prod : Slack #ml-alerts)
     │
     │   Grafana (sources Prometheus + Loki, dashboard scoring-overview chargé depuis une ConfigMap)
     │
     └── commits gitops(prod) ◄── monitoring/canary_analysis.py (--apply --push) ◄── requêtes PromQL par révision
         commit ct: / canary   ◄── webhook CT du Lab 6 (localhost:8095) ◄── calc_drift.py (CT_WEBHOOK_URL) ──► KFP ct-pipeline
```

Qui pousse, qui tire : Prometheus **tire** les métriques de l'API (PodMonitor) et du Pushgateway ; le job de drift,
éphémère, **pousse** vers le Pushgateway ; Alloy **tire** les logs par l'API Kubernetes et les **pousse** vers Loki ;
Alertmanager **pousse** vers le webhook ; Argo CD **tire** Git ; le script d'analyse du canary ne touche jamais le
cluster : il **pousse** un commit, et Argo CD l'applique.

## 2. Instrumentation et dashboard

Métriques exposées par l'API (`/metrics`, `prometheus-client` 0.24.1) :

| Métrique | Type | Labels | Question à laquelle elle répond |
|---|---|---|---|
| `http_requests_total` | counter | `handler`, `method`, `code` | combien de requêtes, combien en erreur (5xx, 422) ? |
| `ml_predictions_total` | counter | `model`, `version`, `outcome` | combien d'acceptations (0) et de refus (1) ? taux de refus |
| `ml_predictions_by_group_total` | counter | `attribute`, `group`, `outcome` | le taux de refus diffère-t-il par âge (<25 / >=25), situation familiale, travailleur étranger ? |
| `ml_prediction_score` | histogram | — | la distribution des probabilités de défaut se déplace-t-elle ? |
| `ml_inference_latency_seconds` | histogram | — | combien de temps prend l'inférence (P95/P99) ? |
| `ml_model_info` | gauge (= 1) | `model_version`, `api_version`, `threshold` | quel modèle et quel seuil cette révision sert-elle ? |

Le PodMonitor ajoute `revision` et `isvc` à toutes les séries : c'est ce qui permet de comparer un canary à la stable.
Chaque prédiction est aussi écrite en JSON (`"event":"prediction"`, variables, probabilité, décision) : Loki la
conserve 72 h, et le job de drift relit ces vraies demandes.

Test local (20 requêtes de 20 demandes) : 400 décisions (220 acceptées, 180 refusées), 1 ms par requête,
`ml_model_info{model_version="15", threshold="0.3182"}`. Tests : 13/13 pour `test_monitoring.py`, 50/50 au total.

Dashboard `scoring-overview` (18 panneaux, 5 rangées, versionné dans `monitoring/dashboards/`). Pas de captures jointes :
lectures relevées sur le dashboard et dans Prometheus.

| Panneau | Trafic normal (21/12, ~12:00-12:50) | Pendant le drift (21/12, ~12:52-13:20) |
|---|---|---|
| RPS /predict | 19,2 req/s, une seule révision (00007) | ~20 req/s |
| Taux de refus | **~58 %** (référence de ce modèle v15) | **~67 %** (+9 points) |
| Latence P95 | ~5 ms | ~5 ms |
| Score médian | 40,3 % | en hausse (population jugée plus risquée) |
| Refus par groupe | `age <25` plus refusé que `>=25` ; `foreign_worker = no` nettement moins refusé que `yes` | hausse portée par les demandeurs plus jeunes |
| PSI (rangée Drift) | max 0,132 (`credit_amount`), 0/20 en dérive | `age` 1,497 et `credit_amount` 0,539, 2/20 en dérive |
| Logs (Loki) | prédictions JSON en continu | idem, avec les âges et montants déformés |

Le taux de refus de référence est de 58 % et non de 63 % comme dans l'énoncé : le modèle servi est la v15,
ré-entraînée au Lab 6 sur des données déjà dérivées (×1,5 sur la durée, le montant et l'âge).


`make check-m7` : 14/15. Le seul échec (« Dashboard scoring-overview chargé ») vient du script : il lance `test -f /tmp/dashboards/scoring-overview.json` dans le conteneur `grafana`, dont l'image (Grafana 13.2.3) ne contient ni `sh` ni `test` (`executable file not found in $PATH`). Le fichier est bien présent (`kubectl exec … -c grafana-sc-dashboard -- ls /tmp/dashboards` : `scoring-overview.json`, 22 650 octets), et l'API Grafana renvoie le dashboard (`/api/search?query=scoring`).

## 3. Alertes

| Alerte | Condition (PromQL) | Sévérité | Runbook |
|---|---|---|---|
| ScoringHighLatency | `scoring:latency_p95:5m{namespace="scoring"} > 0.2` pendant 5 min | warning | `monitoring/runbooks.md#scoringhighlatency` |
| ScoringErrorBudgetBurn | `ratio_rate1h > 14.4×0.005 and ratio_rate5m > 14.4×0.005` ou `ratio_rate6h > 6×0.005 and ratio_rate30m > 6×0.005`, pendant 2 min | critical | `monitoring/runbooks.md#scoringerrorbudgetburn` |
| ScoringDataDrift | `(ml_drift_detected{model="scoring-model"} == 1) * on (model) group_left () ml_drift_share` pendant 5 min (label `ct_trigger="true"`) | warning | `monitoring/runbooks.md#scoringdatadrift` |
| ScoringPositiveRateShift | `abs(positive_rate:ratio_rate5m - positive_rate:ratio_rate6h) > 0.10 and predict_requests:rate5m > 0.1` pendant 5 min | warning | `monitoring/runbooks.md#scoringpositiverateshift` |
| ScoringNoReplicaAvailable | `(sum(kube_deployment_status_replicas_available{namespace="scoring", deployment=~"scoring-model-predictor-.*"}) or vector(0)) < 1` pendant 2 min | critical | `monitoring/runbooks.md#scoringnoreplicaavailable` |
| ScoringDriftJobStale | `time() - max(push_time_seconds{job="scoring-drift"}) > 2700` pendant 5 min | warning | `monitoring/runbooks.md#scoringdriftjobstale` |

Les 8 règles d'enregistrement (`scoring.rules`) précalculent le RPS, le taux d'erreur sur 5 min, 30 min, 1 h et 6 h,
la latence P95 et le taux de refus sur 5 min et 6 h. Routage : AlertmanagerConfig `scoring-slack`, matcher
`team=ml-platform` vers `slack-ml`, et `severity=critical` vers `slack-ml-critical`. Test de la chaîne (8.3) :
alertes `ScoringTestSlack` puis `ScoringTestSlack2` reçues sur webhook.site (`[FIRING] …`, canal `#ml-alerts`,
résumé, description et runbook). Un premier essai a échoué en 404 parce que l'URL du Secret avait été collée en
double : les logs d'Alertmanager (`Notify for alerts failed … 404`) ont donné la cause immédiatement.

**Pourquoi une alerte de burn rate plutôt qu'un seuil brut ?** Le SLO est de 99,5 % de requêtes réussies sur 30 jours,
soit un budget de 0,5 % d'erreurs. Un seuil brut (« plus de 1 % d'erreurs ») réveille l'astreinte pour un pic d'une
minute qui ne menace pas le SLO, et ne voit pas une fuite lente à 0,6 % qui l'épuise en silence. Le burn rate mesure
la vitesse de consommation du budget : à 14,4×, on consomme 2 % du budget mensuel en une heure, ce qui mérite une page.
La double fenêtre (1 h pour la gravité, 5 min pour l'actualité) évite de rester en alerte une heure après la fin de
l'incident. Pendant le lab, une seule erreur 502 sur ~10 700 requêtes (pic de mémoire au redémarrage de KFP) n'a rien
déclenché, ce qui est le comportement voulu.

## 4. Démo drift → alerte → ré-entraînement

Scénario : une campagne attire des demandeurs plus jeunes qui empruntent plus (`age ×0,6`, `credit_amount ×2,5`),
trafic dérivé à 20 req/s pendant 20 min. Le 21/12/2026, heures de Tunis (UTC+1).

| Horodatage | Événement |
|---|---|
| ~12:52 | début du trafic dérivé ; le taux de refus passe de ~58 % à ~67 % en une minute |
| 12:59:47 | job de drift `manual-run-2` : `age` PSI **1,497**, `credit_amount` **0,539** (seuil 0,25), les 18 autres < 0,07 ; **2/20 variables en dérive (part 0,10)** ; `ml_drift_detected` = 1, ScoringDataDrift en `pending` (×2) |
| ~13:04:47 | ScoringDataDrift **firing** pour `age` et `credit_amount` (`activeAt` 11:59:47 UTC + 5 min), routée vers `slack-ml` |
| 13:07:28 | webhook CT : `calc_drift.py` relancé sur le poste (`age` 1,368, `credit_amount` 0,467) → `HTTP 202 {"status":"triggered"}`, run KFP **`ebf2f5eb-587b-4c1c-ae14-4f55c4680d7b`** |
| 13:07 → 13:55 | pipeline `ct-pipeline` : 7 composants exécutés jusqu'à l'enregistrement de la **version 16** dans MLflow ; la gate n'a jamais été évaluée (v16 restée `promotion: pending`) |

**ScoringPositiveRateShift ne s'est pas déclenchée** : +9 points d'écart, sous le seuil de 10. Le drift sur les
entrées était massif (PSI de l'âge à 1,5), son effet sur les décisions restait modéré pour ce modèle. Les deux
surveillances sont complémentaires : on ne peut pas se fier au seul taux de refus.

**Le ré-entraînement n'est pas allé au bout, faute de mémoire.** WSL dispose de 7,6 Go pour kind, KServe, Argo CD,
KFP, MLflow, Prometheus, Grafana et Loki (l'énoncé demande au moins 10 Go). Pendant le run : moins de 650 Mo
disponibles, `workflow-controller` d'Argo Workflows redémarré 6 fois (plus de gate lancée, run bloqué en `Running`),
port-forwards KFP et MLflow tombés, webhook CT qui a abandonné le suivi (`MaxRetryError … localhost:8080`). Le canary
de l'étape 10 a donc été fait, comme le prévoit l'énoncé, avec une nouvelle image de staging (2.1.12, même modèle v15).
Leçon : il manque une alerte sur la santé du pipeline de ré-entraînement lui-même (run trop long, contrôleur en
redémarrage), symétrique de ScoringDriftJobStale.

## 5. Analyse du canary

**Canary sain (24/12, image 2.1.12 contre 2.1.10, même modèle v15)** : stable `scoring-model-predictor-00007`,
canary `scoring-model-predictor-00008`, fenêtre 5 min, trafic normal à 20 req/s.

| Garde-fou | Palier 10 % | Palier 50 % |
|---|---|---|
| observabilité | PASS (up=1) | PASS (up=1) |
| volume | PASS : stable 5 348 / canary 606 | PASS : stable 3 407 / canary 2 650 |
| erreurs | PASS : 5xx 0,00 % / 0,00 % (max 1 %) | PASS : 0,00 % / 0,00 % |
| latence | PASS : P95 4,8 ms / 4,8 ms (max 30 ms) | PASS : 4,8 ms / 4,8 ms |
| scores | PASS : PSI 0,019 (max 0,25) | PASS : PSI 0,013 |
| décisions | PASS : 57,8 % vs 58,5 % (−0,7 point, max ±10) | PASS : 57,6 % vs 60,0 % (−2,4 points) |
| **Décision** | **CONTINUE** → `gitops canary 50` | **PROMOTE** → `gitops promote` |

Commande appliquée : `uv run python monitoring/canary_analysis.py --apply --push` (deux fois). Trace dans Git :

```
441dac8  gitops(prod): canary 10% 2.1.12
2b52a2c  gitops(prod): canary 50% 2.1.12      ← décidé par le script
387c33e  gitops(prod): promote 100% 2.1.12    ← décidé par le script
```

**Canary défectueux (10.3, image 2.0.0 du Lab 5, sans `/metrics`)** : stable `…-00008`, canary `…-00009`. La révision
répondait aux prédictions (`READY True`), mais :

| Garde-fou | Statut | Détail |
|---|---|---|
| observabilité | FAIL | canary non scrapé (up=0) : /metrics absent ou en erreur |
| volume | WAIT | stable 5 557 / canary 0 requêtes /predict |
| erreurs, latence, scores, décisions | WAIT | pas de données côté canary |

Décision **ROLLBACK**, appliquée par le script (`2bab31f gitops(prod): rollback 0% 2.0.0`, code retour 1, utilisable
dans une CI), puis redéploiement de la version de staging à 100 % (`007c1be gitops(prod): canary 100% 2.1.12`).

État final :

```
NAME            READY   PREV   LATEST   LATESTREADYREVISION
scoring-model   True           100      scoring-model-predictor-00010
prod : 2.1.12, model_version 15 · staging : 2.1.12, model_version 15
```

Constat pendant le lab : un « canary » sans changement d'image ne crée pas de nouvelle révision. Le 21/12, un
`gitops deploy --canary 10` sur l'image déjà servie a fait repasser 90 % du trafic sur l'ancienne révision 00006
(2.1.8, sans métriques) ; il a fallu promouvoir aussitôt. Le garde-fou « observabilité » existe pour ce cas.

## 6. Améliorations à prévoir

- **Ré-entraînement fermé en boucle** : le service de ré-entraînement dans le cluster, appelé directement par
  Alertmanager (récepteur `webhookConfigs`, label `ct_trigger="true"`), pour qu'un silence suspende aussi le
  ré-entraînement ; plus de dépendance aux port-forwards du poste.
- **Surveiller le pipeline de ré-entraînement** : alerte sur un run KFP plus long que N minutes ou un
  `workflow-controller` qui redémarre ; ici le run est resté 45 min en `Running` sans que rien ne le signale.
- **Labels réels retardés** : l'issue d'un crédit n'est connue que des mois après. Joindre les remboursements aux
  prédictions journalisées (par identifiant de demande) pour suivre la vraie performance (AUC, coût métier) et pas
  seulement le drift des entrées.
- **Fenêtres et seuils adaptés** : référence du taux de refus à J−7 (`offset 1w`) en production au lieu de 6 h ;
  seuil de ScoringPositiveRateShift à revoir (+9 points sont passés inaperçus) ; paliers de canary tenus des heures
  sur le vrai trafic, et non 3 minutes.
- **Équité suivie par alerte** : une alerte sur l'écart de taux de refus entre groupes sensibles (âge, travailleur
  étranger), déjà mesuré par `ml_predictions_by_group_total` mais seulement affiché (Lab 8).
- **Dashboards et routage par équipe** : vue SLO pour l'astreinte, vue modèle et équité pour les data scientists,
  routes Alertmanager distinctes.
- **Persistance et rétention** : Grafana et Loki ont un stockage éphémère ; volumes persistants, sauvegarde, et
  rétention des journaux de prédictions (données personnelles, 72 h ici) validée avec le DPO.
- **Dimensionnement** : au moins 12 Go pour WSL ou un cluster séparé pour la plateforme d'observabilité, et des
  `requests/limits` sur les composants critiques (Alertmanager, workflow-controller) pour qu'ils ne soient pas les
  premiers à tomber.
