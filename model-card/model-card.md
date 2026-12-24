# Model Card — `scoring-model` v15 (aide à l'évaluation du risque de défaut d'une demande de crédit à la consommation)

Binôme : projet individuel (Zeineb Abdelwahed, le cours est passé en projet individuel) · Dataset : `german-credit` · Date : 24 décembre 2026 ·
Statut : prototype pédagogique, déployé sur un cluster Kubernetes local (kind) qui simule la production ; il n'est utilisé pour aucune décision de crédit réelle.

> Format : Mitchell et al., *Model Cards for Model Reporting* (FAT* 2019), sections 1 à 9,
> complétées par la sécurité de la chaîne (section 10) et le cadre réglementaire (section 11).
> Tous les chiffres viennent des rapports : `reports/fairness_baseline.json`,
> `reports/fairness_mitigated.json`, `reports/shap_importance.json`, et des métriques globales
> recalculées sur le champion (section 4).

## 1. Détails du modèle

- **Nom / version** : `scoring-model`, version **15** du MLflow Model Registry, alias `@champion`, run MLflow `04fd65dec3354254a270d6aba293bbb4`.
- **Type** : `Pipeline` scikit-learn = prétraitement défini par `dataset.yaml` (7 variables numériques standardisées, 13 catégorielles encodées en one-hot) + `LogisticRegression(C=0.1, class_weight='balanced', max_iter=1000, random_state=42)`.
- **Sortie et décision** : le modèle prédit P(`credit_risk` = `bad`), la probabilité que le demandeur ne rembourse pas. La demande est **refusée si P(bad) ≥ 0,3182**. Ce seuil (paramètre `decision_threshold` du run) minimise le coût métier de `dataset.yaml` : un mauvais payeur accepté (faux négatif) coûte 5, un bon payeur refusé (faux positif) coûte 1. D'où un seuil bien inférieur à 0,5.
- **Artefacts** : modèle sérialisé en **skops** dans MLflow (seul type hors liste de confiance : `numpy.dtype`) ; export **ONNX** (opset 17, sha256 `4b7517525ab6398be391bb58404f8584bdb49502cace1ca070d43b99ddaa222e`, exporté le 16/11/2026) servi par une API FastAPI ; image Docker durcie `localhost:5001/scoring-api:1.0.0-distroless` (digest `sha256:bf945a29c44279b2ed84015e9142463a41dc2f6bfc003c89925c8c69fd42ad54`). En production (KServe), l'image servie est `scoring-api:2.1.12`.
- **Traçabilité** : données et pipeline versionnés par **DVC** (`dvc.lock`, commit `fe17222`), entraînements et modèles tracés dans **MLflow** (run, paramètres, métriques, alias), code, manifests et déploiements dans **Git** (GitOps avec Argo CD : chaque changement de production est un commit relu en pull request). `packaging/model/metadata.json` relie l'image au run et à la version du modèle.
- **Auteurs / contact / licence / citation des données** : Zeineb Abdelwahed, cours MLOps du cycle ingénieur (projet individuel). Données : Hofmann, H. (1994). *Statlog (German Credit Data)*. UCI Machine Learning Repository, https://doi.org/10.24432/C5NC77, licence CC BY 4.0.

## 2. Usage prévu

- **Usage primaire** : support pédagogique d'une chaîne MLOps complète (entraînement, validation, déploiement, monitoring, gouvernance). Dans un cadre réel, il ne pourrait être qu'une **aide** à l'analyste crédit : un score et des motifs, jamais une décision.
- **Utilisateurs visés** : étudiants et enseignant du cours MLOps ; dans un usage réel hypothétique, des analystes crédit formés, qui gardent la décision finale.
- **Usages interdits (hors périmètre)** :
  - décider **automatiquement** d'un refus ou d'un accord sans intervention humaine (RGPD art. 22, directive (UE) 2023/2225) ;
  - fixer un **taux d'intérêt, un plafond ou une durée** de crédit à partir du score ;
  - appliquer le modèle à une **autre population** : autre pays, autre époque (les données datent de 1973-1975), crédits immobiliers ou professionnels ;
  - utiliser les attributs sensibles (âge, statut personnel, travailleur étranger) ou le score pour **cibler ou exclure un groupe** (marketing, prospection) ;
  - réutiliser le modèle pour l'**assurance, le logement, l'emploi** ou toute autre décision sur les personnes.

## 3. Facteurs

- **Attributs sensibles** (section `sensitive` de dataset.yaml) : `age` (découpé en `<25` / `>=25`), `personal_status` (combinaison sexe / situation familiale), `foreign_worker`.
- **Le modèle les utilise-t-il directement ?** **Oui** : les trois colonnes sont des variables d'entrée du modèle. `personal_status` est la 6e variable la plus influente sur 20 (SHAP, section 7).
- **Proxies** (test de proxy de `fairness_mitigation`, AUC en validation croisée 5 plis pour retrouver le groupe **sans** la colonne) :
  - `age` : AUC **0,77** (housing 0,69, personal_status 0,67, employment 0,63) ;
  - `personal_status` : AUC **0,71** (age 0,64, housing 0,61, employment 0,61) ;
  - `foreign_worker` : AUC **0,78** (duration 0,77, property_magnitude 0,67, purpose 0,67).
  Retirer une colonne ne suffit donc pas à empêcher le modèle d'en tenir compte indirectement.
- **Facteurs d'environnement** : données anciennes (Allemagne de l'Ouest, 1973-1975, montants en Deutsche Mark) ; contexte économique, réglementaire et social très différent d'aujourd'hui. En production, la dérive des données est surveillée (Lab 7 : PSI par variable, job Evidently, alerte `ScoringDataDrift`).

## 4. Métriques

### Performance globale (jeu de test, seuil 0,3182)

| Modèle | ROC AUC | Rappel (bad) | Précision (bad) | F1 | Accuracy | Taux de refus | Coût métier |
|---|---|---|---|---|---|---|---|
| Champion v15 | 0.803 | 0.867 | 0.444 | 0.588 | 0.635 | 58% | 105 |
| Tout refuser | 0.500 | 1.000 | 0.300 | 0.462 | 0.300 | 100% | 140 |
| Tout accepter | 0.500 | 0.000 | 0.000 | 0.000 | 0.700 | 0% | 300 |

Average precision du champion : 0.624.

Note de traçabilité : `reports/metrics.json` contient les métriques du dernier entraînement **local** par DVC (coût 108, 63 % de refus), pas celles du champion v15 entraîné par le pipeline de ré-entraînement. Le tableau ci-dessus est recalculé sur le champion lui-même, ce qui est cohérent avec les rapports d'équité (coût 105, 58 % de refus).

### Performance par groupe

Généré depuis `reports/fairness_baseline.json` (commande de l'étape 6.2). Modèle v15, seuil 0,3182.

#### age

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| <25 | 39 | 49% | 69% [55% ; 83%] | 89% | 50% | 0.51 |
| >=25 | 161 | 25% | 56% [47% ; 63%] | 85% | 46% | 0.53 |

#### personal_status

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| female div/dep/mar | 61 | 33% | 70% [57% ; 80%] | 95% | 59% | 0.48 |
| male div/sep | 9 | 33% | 67% [33% ; 100%] | 100% | 50% | 0.33 |
| male mar/wid | 12 | 25% | 58% [25% ; 88%] | 67% | 56% | 0.83 |
| male single | 118 | 29% | 52% [42% ; 60%] | 82% | 39% | 0.53 |

#### foreign_worker

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| no | 6 | 17% | 33% [0% ; 84%] | 100% | 20% | 0.17 |
| yes | 194 | 30% | 59% [51% ; 66%] | 86% | 47% | 0.54 |

TPR : part des mauvais payeurs effectivement refusés (protection de la banque). FPR : part des bons payeurs refusés à tort (préjudice subi par le demandeur).

### Indicateurs d'équité

| Attribut | Écart de parité (refus) | Ratio de parité (refus) | Ratio d'acceptation (règle des 4/5) | Écart equalized odds | Groupe le plus refusé |
|---|---|---|---|---|---|
| age | 0,133 | 0,807 | **0,698** (< 0,8) | 0,042 | <25 |
| personal_status | 0,188 | 0,733 | **0,611** (< 0,8) | 0,333 | female div/dep/mar |
| foreign_worker | 0,259 | 0,562 | **0,611** (< 0,8) | 0,274 | yes |

Les trois attributs sont sous la règle des 4/5 sur les taux d'acceptation. Pour `foreign_worker` et les petits groupes de `personal_status`, l'écart n'est pas statistiquement mesurable (section 5).

## 5. Données d'évaluation

- **Taille** : 200 demandes (20 % des 1 000 lignes), dont 60 mauvais payeurs (30 %) et 140 bons payeurs.
- **Tirage** : découpage aléatoire, `test_size: 0.2`, `random_state: 42` (`dataset.yaml`) ; le même jeu sert à tous les audits (équité, atténuation, SHAP).
- **Effectifs par groupe** : âge `<25` 39 / `>=25` 161 ; statut personnel `female div/dep/mar` 61, `male single` 118, `male mar/wid` 12, `male div/sep` 9 ; travailleur étranger `yes` 194 / `no` 6.
- **Limites statistiques** : les intervalles de confiance bootstrap des petits groupes sont très larges (`foreign_worker = no` : [0 % ; 84 %] sur 6 personnes ; `male div/sep` : [33 % ; 100 %] sur 9). Sur ces groupes, aucune conclusion n'est possible : une absence de preuve n'est pas une preuve d'absence de biais.

## 6. Données d'entraînement

- **Source** : *Statlog (German Credit Data)*, UCI Machine Learning Repository (Hofmann, 1994), licence CC BY 4.0, téléchargée et versionnée par DVC (`data/raw/dataset.csv`).
- **Période** : demandes de crédit à la consommation d'une banque allemande, 1973-1975.
- **Taille** : 800 demandes (80 % des 1 000), 30 % de mauvais payeurs ; 20 variables (7 numériques, 13 catégorielles).
- **Représentativité** : population très particulière (Allemagne de l'Ouest des années 1970) ; les travailleurs non étrangers sont quasi absents (environ 4 % des données), les femmes ne sont décrites que par une seule modalité qui mélange plusieurs situations familiales. Le jeu ne représente aucune clientèle actuelle.
- **Qualité des attributs sensibles** : la documentation du jeu corrigé *South German Credit* (UCI 522, Grömping 2019) signale des **erreurs de codage** dans la Statlog German Credit : le sexe ne peut pas être retrouvé de façon fiable à partir de `personal_status`, dont les libellés `male …` / `female …` sont peut-être faux. Les conclusions sur cet attribut sont donc fragiles.

## 7. Analyse quantitative

**Disparités observées** (`reports/fairness_baseline.txt`) :

- **Âge** : les moins de 25 ans sont refusés à 69 % contre 56 % (ratio d'acceptation 0,70, sous la règle des 4/5). Une partie de l'écart s'explique par le risque réel (49 % de mauvais payeurs contre 25 %). Parmi les bons payeurs, les jeunes sont un peu plus souvent refusés à tort (FPR 50 % contre 46 %) : l'écart equalized odds reste faible (0,042).
- **Statut personnel** : le groupe `female div/dep/mar` (61 personnes) est le plus refusé (70 %) et ses bons payeurs sont refusés à tort à 59 %, contre 39 % pour `male single` (118 personnes). C'est l'écart le plus préoccupant, et il est mesuré sur des effectifs suffisants ; mais il porte sur un attribut mal codé (section 6). Les écarts des groupes de 9 et 12 personnes ne sont pas concluants.
- **Travailleur étranger** : 6 personnes dans le groupe `no`, rien n'est mesurable.

**Atténuation** (`reports/fairness_mitigated.txt`, attribut `age`) :

| Stratégie | Coût | Δ coût | Écart de parité | Ratio d'acceptation | Écart EO | Attribut en production |
|---|---|---|---|---|---|---|
| Champion | 105 | — | 0,133 | 0,70 | 0,042 | oui |
| Sans la colonne `age` | 111 | +5,7 % | 0,154 | 0,60 | 0,094 | non |
| ThresholdOptimizer, objectif accuracy | 248 | +136,2 % | 0,040 | 0,96 | 0,037 | oui |
| ThresholdOptimizer, objectif coût | 120 | +14,3 % | 0,013 | 0,97 | 0,117 | oui |
| ExponentiatedGradient, objectif coût | 116 | +10,5 % | 0,065 | 0,83 | 0,118 | non |

- **Retirer la colonne** dégrade à la fois le coût et l'équité : l'âge se devine par ses proxies (AUC 0,77).
- **ThresholdOptimizer, objectif par défaut (accuracy)** : piège. Il ne refuse plus que 7 % des demandes et le coût métier fait plus que doubler.
- **ThresholdOptimizer, objectif coût** : parité quasi parfaite (ratio 0,97) pour +14,3 % de coût, mais avec **un seuil différent selon l'âge** à la prédiction : traitement explicitement différencié, juridiquement indéfendable pour un crédit en Europe ; et l'écart equalized odds se dégrade (0,117).
- **ExponentiatedGradient** : seule stratégie au-dessus de la règle des 4/5 (0,83) sans utiliser l'âge en production, pour +10,5 % de coût ; mais ses décisions sont tirées au sort entre plusieurs modèles (deux dossiers identiques peuvent recevoir deux réponses), et l'écart equalized odds mesuré en test (0,118) est moins bon que celui du champion.
- Pour `personal_status`, aucune stratégie ne passe la règle des 4/5 (meilleur ratio : 0,64 avec ExponentiatedGradient, +12,4 % de coût) ; pour `foreign_worker`, les mesures sur 6 personnes ne permettent pas de comparer.
- **Décision** : **pas d'atténuation déployée** dans ce prototype. Aucune stratégie n'améliore l'équité sans contrepartie inacceptable (coût, traitement différencié, décisions aléatoires), et sur l'âge le champion a déjà le meilleur écart equalized odds. Recommandation : ré-entraîner sous contrainte (in-processing) sur des données plus récentes et plus nombreuses, retirer `personal_status` et `foreign_worker` des entrées après un nouveau test de proxy, et faire valider le choix de la contrainte par un comité (risques, conformité, éthique). Décision prise par l'auteure du projet (projet individuel), à soumettre à l'enseignant.

**Explications SHAP** (`reports/shap_importance.json`, LinearExplainer, contributions en log-odds) :

- Variables les plus influentes : `checking_status` (0,534), `savings_status` (0,278), `installment_commitment` (0,253), `credit_history` (0,247), `purpose` (0,230).
- Rang des attributs sensibles sur 20 : **`personal_status` 6e** (0,229), `foreign_worker` 16e (0,042), `age` 17e (0,037).
- Cas locaux (`reports/explanations_local.md`, waterfalls `reports/shap_waterfall_*.png`) :
  - **refus le plus net** (demande 230, P(bad) = 0,884) : compte courant négatif, autre crédit bancaire en cours, aucun bien connu ; aucun attribut sensible ne fait basculer la décision ;
  - **acceptation la plus nette** (demande 160, P(bad) = 0,032) : pas de compte courant, mensualité faible ; aucune bascule possible ;
  - **cas limite** (demande 807, P(bad) = 0,318, accordée de justesse) : son **premier motif d'accord est `foreign_worker = no`** (−0,52), et changer **un seul** attribut sensible suffirait à la faire refuser : `age` → `<25`, `personal_status` → `female div/dep/mar` ou `male div/sep`, `foreign_worker` → `yes`. C'est un **traitement différencié direct** pour les dossiers proches du seuil.

## 8. Considérations éthiques

- **Biais historiques** : le modèle apprend les décisions et les remboursements d'une banque des années 1970, avec les inégalités d'accès au crédit de l'époque (femmes, jeunes, travailleurs étrangers). Reproduire ces décisions, c'est reproduire ces inégalités.
- **Discrimination directe** : le modèle reçoit l'âge, le statut personnel (qui mêle sexe et situation familiale) et la nationalité de travail en entrée ; sur les dossiers proches du seuil, ces attributs suffisent à changer la décision (cas 807). Le sexe et la situation familiale sont des critères de discrimination prohibés pour l'accès au crédit dans l'UE.
- **Discrimination indirecte** : même sans ces colonnes, d'autres variables (logement, emploi, durée, biens) permettent de retrouver les groupes (AUC 0,71 à 0,78) ; tout ré-entraînement doit être audité de nouveau.
- **Coût social des erreurs** : un faux positif (bon payeur refusé, 46 % des bons payeurs au global) prive une personne d'un crédit auquel elle pouvait prétendre et peut la pousser vers des crédits plus chers ; il touche davantage les femmes divorcées / mariées (FPR 59 %) et les jeunes (50 %). Un faux négatif (mauvais payeur accepté) expose la personne au surendettement. La matrice de coûts (5 contre 1) est une hypothèse métier de la banque, pas une mesure du préjudice pour les personnes.

## 9. Mises en garde et recommandations

**Ce qu'il ne faut pas faire** :

- utiliser ce modèle pour de vraies décisions de crédit, même comme aide, dans son état actuel ;
- présenter le score comme une probabilité « vraie » pour la population d'aujourd'hui (données de 1973-1975, montants en DM) ;
- interpréter les valeurs SHAP comme des causes : elles décrivent le modèle, pas le comportement des emprunteurs ;
- conclure à l'absence de biais sur les groupes trop petits (`foreign_worker = no`, `male div/sep`, `male mar/wid`) ;
- déployer ThresholdOptimizer (seuils par groupe) ou une version ré-entraînée sans nouvel audit d'équité.

**Avant tout usage réel** :

- ré-entraîner sur des données récentes, représentatives de la clientèle visée, avec des attributs sensibles correctement codés et des effectifs suffisants par groupe ;
- retirer les attributs sensibles des entrées et contrôler les proxies, ou justifier et documenter leur usage ;
- mettre en place une **intervention humaine** effective : l'analyste décide, peut s'écarter du score, et le demandeur peut contester et obtenir des motifs compréhensibles (base : `explanations_local.md`) ;
- calibrer et valider le modèle sur la population cible, puis surveiller en continu la performance, la dérive et l'équité par groupe (monitoring du Lab 7) ;
- réaliser l'AIPD (RGPD art. 35) et l'analyse d'impact sur les droits fondamentaux (AI Act art. 27), et faire valider le système par un comité risques / conformité.

## 10. Sécurité de la chaîne

- **Image durcie et rapports Trivy** (Trivy 0.75.0) : l'image du Lab 4 (`python:3.12-slim`, 87 paquets Debian) compte 304 vulnérabilités système dont **65 HIGH** (0 CRITICAL), dont seulement 12 corrigeables (`reports/trivy_full.txt`, `reports/trivy_critical.txt`). L'image durcie sur **Docker Hardened Images** (`dhi.io/python:3.12-debian13`, 41 paquets, sans shell ni gestionnaire de paquets, utilisateur non-root 65532) en compte **21 HIGH** (20 système + 1 Python), dont 1 seule corrigeable, et 0 CRITICAL (`reports/trivy_distroless.txt`) : **−68 %**. Elle sert la même API (même prédiction, healthcheck `healthy`) et pèse 482 Mo contre 535 Mo. L'image auditée est identifiée par son digest `sha256:bf945a29…ad54`, pas par son tag.
- **ModelScan** (0.8.8) : le pickle piégé de démonstration est détecté (CRITICAL, opérateur `system` du module `posix`, code retour 1) ; le pickle sain passe (code 0) ; le modèle ONNX servi n'est pas analysable (code 3) car c'est un graphe déclaratif sans code exécutable (`reports/modelscan_pickle.txt`, `.json`, `reports/modelscan_onnx.txt`). Règle de CI : échec si code 1 ou 2. Le modèle du Registry (skops) ne demande à instancier que `numpy.dtype`, type explicitement autorisé. Les pickles de démonstration ne sont jamais commités.
- **RBAC** : l'API de production tourne sous le ServiceAccount dédié `scoring-sa` (`k8s/rbac-scoring.yaml`), sans jeton d'API Kubernetes monté (`automountServiceAccountToken: false`), avec pour seul droit la lecture du Secret nommé `s3-credentials` de son namespace (ni création de pods, ni énumération des secrets, ni accès aux autres namespaces). Le changement passe par Git dans l'overlay de production (Argo CD).
- **Gestion des secrets** : aucun secret dans Git (`.env` ignoré, `.dockerignore` en liste blanche). Les identifiants S3 du namespace `scoring` sont synchronisés par **External Secrets Operator** depuis un « coffre » simulé (namespace `storage`, `k8s/mlflow-creds-source.yaml`, rafraîchissement toutes les minutes) au lieu d'être créés à la main.

## 11. Cadre réglementaire

- **AI Act** (règlement (UE) 2024/1689) : en usage pédagogique, aucun système n'est mis sur le marché ni mis en service, donc pas d'obligation. Déployé pour évaluer la solvabilité de personnes physiques, ce système serait **à haut risque** (annexe III, point 5 b). Le règlement « Digital Omnibus » (UE) 2026/1744 a reporté les obligations des systèmes à haut risque de l'annexe III au **2 décembre 2027**.
- **RGPD art. 22** : un refus de crédit fondé exclusivement sur un traitement automatisé est encadré (intervention humaine, droit d'exprimer son point de vue et de contester) ; la CJUE a jugé qu'un score de crédit utilisé de manière déterminante est une telle décision (C-634/21, *SCHUFA*, 7 décembre 2023) et que l'explication de la logique sous-jacente doit être compréhensible par la personne (C-203/22, 27 février 2025).
- **Directive (UE) 2023/2225** sur le crédit aux consommateurs, applicable à partir du 20 novembre 2026 : droit à une intervention humaine en cas d'évaluation automatisée de la solvabilité.
- Analyse détaillée, checklist et écarts : `reports/compliance-ai-act.md`.
