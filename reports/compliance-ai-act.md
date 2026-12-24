# Rapport de conformité — AI Act et RGPD — `scoring-model` v15

Binôme : projet individuel (Zeineb Abdelwahed, le cours est passé en projet individuel) · Date : 24 décembre 2026 · Système : API FastAPI `scoring-api:2.1.12` servie par l'InferenceService KServe `scoring-model` (namespace `scoring`, cluster kind local, déployée par Argo CD) ; staging dans le namespace `scoring-staging`.

## 1. Classification du risque

- **Usage actuel (pédagogique)** : aucune obligation au titre de l'AI Act. Le système n'est ni mis sur le marché ni mis en service : il tourne sur un cluster local, sur des données publiques de 1973-1975, et ne prend aucune décision sur des personnes réelles.
- **Usage réel visé (décider de vrais crédits)** : **système d'IA à haut risque**. L'annexe III, point 5 b), du règlement (UE) 2024/1689 vise les systèmes destinés à évaluer la solvabilité des personnes physiques ou à établir leur score de crédit, à l'exception de la détection de fraude financière. Notre modèle est exactement de ce type.
- **Échéances à la date du rapport (24/12/2026)** :
  - interdictions (art. 5) applicables depuis le 2 février 2025, modèles d'IA à usage général depuis le 2 août 2025, transparence (art. 50) depuis le 2 août 2026 ;
  - le règlement « Digital Omnibus » (UE) 2026/1744 (publié au JO le 24 juillet 2026, en vigueur le 27 juillet 2026) a reporté les obligations des systèmes à haut risque de l'annexe III, dont le scoring de crédit, au **2 décembre 2027** (2 août 2028 pour l'annexe I).
- **Textes déjà applicables, indépendamment du report** :
  - **RGPD art. 22** (depuis 2018) : une décision fondée exclusivement sur un traitement automatisé et produisant des effets juridiques, comme un refus de crédit, exige une intervention humaine, le droit d'exprimer son point de vue et de contester. La CJUE a jugé que le calcul d'un score sur lequel le prêteur s'appuie de manière déterminante est une telle décision (C-634/21, *SCHUFA*, 7 décembre 2023), et que l'explication de la « logique sous-jacente » doit être compréhensible par la personne (C-203/22, 27 février 2025) ;
  - **directive (UE) 2023/2225** sur le crédit aux consommateurs, applicable depuis le 20 novembre 2026 : droit à une intervention humaine en cas d'évaluation automatisée de la solvabilité.

## 2. Checklist AI Act

| Obligation (système à haut risque) | Comment le projet y répond | Preuve |
|---|---|---|
| Gestion des risques (art. 9) | Risques identifiés et mesurés : disparités par groupe sensible, proxies, vulnérabilités de l'image, désérialisation de modèles, dérive des données. Atténuations testées et chiffrées ; décision documentée (aucune atténuation déployée, raisons explicites). Garde-fous de déploiement : gate de validation (ROC AUC ≥ 0,70), canary avec 6 garde-fous et rollback. | `reports/fairness_baseline.txt`, `reports/fairness_mitigated.txt`, Model Card sections 7 et 9, `reports/canary-analysis.md` (Lab 7) |
| Données et gouvernance des données (art. 10) | Source, licence, période et citation déclarées dans `dataset.yaml` ; données versionnées par DVC ; attributs sensibles déclarés ; biais et limites documentés (données de 1973-1975, groupes trop petits, `personal_status` mal codé selon Grömping 2019). | `dataset.yaml`, `dvc.lock`, Model Card sections 5 et 6 |
| Documentation technique (art. 11) | Model Card en 11 sections (Mitchell et al., 2019) alimentée par les rapports générés ; traçabilité run MLflow → version du Registry → ONNX (sha256) → image (digest). | `model-card/model-card.md`, `packaging/model/metadata.json` |
| Journalisation (art. 12) | Entraînements tracés dans MLflow (paramètres, métriques, artefacts) ; en production, métriques Prometheus par révision (requêtes, latence, scores, décisions) et journaux de l'API collectés par Loki ; historique des déploiements dans Git. | MLflow, `monitoring/` (Lab 7), historique Git et Argo CD |
| Transparence (art. 13) | Usage prévu, usages interdits, performances globales et par groupe, limites et mises en garde rédigés pour l'utilisateur ; motifs de chaque décision produits en clair par SHAP. | Model Card sections 2, 4 et 9, `reports/explanations_local.md`, `reports/shap_*.png` |
| Contrôle humain (art. 14) | **Partiel** : la Model Card interdit la décision automatique et le modèle n'est conçu que comme aide ; les explications locales donnent à l'analyste de quoi comprendre et contester le score. Aucun circuit de validation humaine n'est implémenté (pas d'interface analyste, pas de contestation). | Model Card sections 2 et 9 ; écart n° 1 (section 4) |
| Exactitude, robustesse, cybersécurité (art. 15) | Exactitude déclarée (ROC AUC 0,803, rappel 0,867, coût 105 contre 140 pour « tout refuser ») ; robustesse : monitoring de dérive (PSI) et alertes, canary avec rollback ; cybersécurité : image durcie sans shell ni root (HIGH 65 → 21, 0 CRITICAL), modèle servi en ONNX (aucun code au chargement), ModelScan en CI, RBAC minimal, secrets synchronisés par ESO. | `reports/trivy_*.txt`, `reports/modelscan_*`, `k8s/rbac-scoring.yaml`, `k8s/mlflow-creds-source.yaml`, Model Card sections 4 et 10 |

## 3. Preuves produites

| Fichier | Ce qu'il prouve |
|---|---|
| `reports/trivy_full.txt`, `reports/trivy_critical.txt` | Vulnérabilités de l'image du Lab 4 : 304 au total, 65 HIGH (12 corrigeables), 0 CRITICAL. |
| `reports/trivy_distroless.txt` | Vulnérabilités de l'image durcie DHI : 21 HIGH (1 corrigeable), 0 CRITICAL, soit −68 % de HIGH. |
| `packaging/Dockerfile.distroless` (+ `.dockerignore`) | Image sans shell, sans gestionnaire de paquets, utilisateur non-root 65532, liste blanche des fichiers copiés (aucun secret, aucun pickle). |
| `reports/modelscan_pickle.txt`, `reports/modelscan_pickle.json`, `reports/modelscan_onnx.txt` | Le pickle piégé est détecté (CRITICAL, `posix.system`, code 1) ; l'ONNX servi ne contient pas de code (ignoré, code 3). |
| `reports/fairness_baseline.txt`, `.json` | Disparités par groupe au seuil de décision réel (0,3182) : taux de refus avec IC 95 %, TPR, FPR, règle des 4/5, equalized odds. |
| `reports/fairness_mitigated.txt`, `.json` | Comparaison chiffrée de trois atténuations et test de proxy (AUC 0,71 à 0,78). |
| `reports/shap_importance.json`, `reports/shap_summary_bar.png`, `reports/shap_beeswarm.png` | Variables les plus influentes et rang des attributs sensibles (`personal_status` 6e sur 20). |
| `reports/explanations_local.md`, `reports/shap_waterfall_*.png` | Motifs rédigés en clair pour trois décisions types, et test de bascule par attribut sensible (le cas limite bascule sur 4 changements d'attribut sensible). |
| `model-card/model-card.md` | Documentation complète du modèle : usage, limites, métriques, analyse, sécurité, cadre réglementaire. |
| `k8s/rbac-scoring.yaml`, `k8s/overlays/prod/kustomization.yaml` | Identité minimale de l'API (`scoring-sa`, aucun jeton monté, lecture d'un seul Secret), appliquée en prod par GitOps. |
| `k8s/mlflow-creds-source.yaml` | Identifiants S3 synchronisés depuis un coffre (simulé) par External Secrets Operator ; aucune valeur secrète versionnée. |

## 4. Écarts identifiés

**Ce qui ne peut pas être prouvé automatiquement** :

1. **Contrôle humain effectif** : aucune procédure, aucune interface ni formation des analystes ; rien ne garantit qu'un humain puisse s'écarter du score et qu'un demandeur puisse contester.
2. **Gouvernance** : pas de comité d'éthique ou de validation (projet individuel) ; la décision « pas d'atténuation déployée » n'a été validée par personne d'autre que l'auteure.
3. **Conservation** : la documentation technique doit être conservée 10 ans (art. 18) ; ici elle n'existe que dans un dépôt Git de cours. Les journaux de production sont gardés 72 h dans Loki, bien en dessous des 6 mois minimum exigés des déployeurs (art. 26).
4. **Analyses d'impact** : ni AIPD (RGPD art. 35), ni analyse d'impact sur les droits fondamentaux (AI Act art. 27).
5. **Formalités** : pas de système de gestion de la qualité (art. 17), pas d'évaluation de conformité, de marquage CE ni d'enregistrement dans la base de données de l'UE (art. 49).

**Limites mesurées** :

- **Équité** : les trois attributs sensibles sont sous la règle des 4/5 (ratio d'acceptation 0,70 pour l'âge, 0,61 pour le statut personnel et pour travailleur étranger) ; les bons payeurs `female div/dep/mar` sont refusés à tort à 59 % contre 39 % pour `male single` ; un dossier limite bascule si l'on change un seul attribut sensible. Aucune atténuation testée n'est satisfaisante.
- **Données** : 1 000 demandes de 1973-1975, non représentatives d'une clientèle actuelle ; groupes trop petits pour conclure (6, 9 et 12 personnes) ; `personal_status` mal codé.
- **Traçabilité** : `reports/metrics.json` décrit le dernier entraînement local DVC et non le champion v15 entraîné par le pipeline ; la Model Card recalcule les métriques sur le champion, mais la CI devrait les régénérer à chaque promotion.

## 5. Recommandations

Pour passer à un usage réel à haut risque (avant le 2 décembre 2027 au plus tard) :

1. **Données et modèle** : ré-entraîner sur des données récentes et représentatives, avec des attributs sensibles fiables ; retirer `personal_status` et `foreign_worker` des entrées après un nouveau test de proxy ; ré-auditer l'équité à chaque nouveau champion (étape bloquante en CI).
2. **Contrôle humain** : interface analyste qui montre le score et les motifs, possibilité de s'écarter du score avec justification tracée, procédure de contestation pour le demandeur (RGPD art. 22, directive 2023/2225).
3. **Analyses d'impact** : AIPD (RGPD art. 35) et analyse d'impact sur les droits fondamentaux (AI Act art. 27, obligatoire pour les déployeurs d'un système de scoring de crédit).
4. **Gouvernance et formalités** : comité risques / conformité / éthique qui valide le choix de la contrainte d'équité ; système de gestion de la qualité ; évaluation de conformité ; enregistrement dans la base de l'UE ; audit annuel.
5. **Journaux et conservation** : conserver les journaux de décision au moins 6 mois (idéalement la durée de vie du crédit) et la documentation 10 ans, dans un stockage durable.
6. **Chaîne logicielle** : signer le digest de l'image (Cosign) ; faire échouer la CI sur toute CVE CRITICAL corrigeable (`trivy image --exit-code 1 --ignore-unfixed --severity CRITICAL`) et sur ModelScan code 1 ou 2 ; générer la Model Card dans la CI à chaque nouveau champion.

## Sources

- Règlement (UE) 2024/1689 (AI Act), notamment art. 9 à 15, 17, 18, 26, 27, 49, 50 et annexe III point 5 b) : https://eur-lex.europa.eu/eli/reg/2024/1689/oj
- Règlement (UE) 2026/1744 « Digital Omnibus on AI » (report des obligations haut risque) : fiche du Parlement européen, https://www.europarl.europa.eu/legislative-train/spotlight-JD26/file-digital-omnibus-on-ai ; synthèse Cooley, https://cdp.cooley.com/digital-ai-omnibus-delays-key-deadlines-introduces-new-rules/
- Règlement (UE) 2016/679 (RGPD), art. 15, 22 et 35 : https://eur-lex.europa.eu/eli/reg/2016/679/oj
- Directive (UE) 2023/2225 relative aux contrats de crédit aux consommateurs : https://eur-lex.europa.eu/eli/dir/2023/2225/oj
- CJUE, 7 décembre 2023, *SCHUFA Holding (Scoring)*, C-634/21 : https://curia.europa.eu/juris/liste.jsf?num=C-634/21
- CJUE, 27 février 2025, *Dun & Bradstreet Austria*, C-203/22 : https://curia.europa.eu/juris/liste.jsf?num=C-203/22
- Mitchell et al., *Model Cards for Model Reporting*, FAT* 2019 : https://arxiv.org/abs/1810.03993
- Hofmann, H. (1994). *Statlog (German Credit Data)*, UCI Machine Learning Repository : https://doi.org/10.24432/C5NC77 ; Grömping, U. (2019), *South German Credit Data: Correcting a Widely Used Data Set* (UCI 522) : https://archive.ics.uci.edu/dataset/522/south+german+credit
