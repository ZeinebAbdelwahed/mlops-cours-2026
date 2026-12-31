# Journal de bord du binôme

<!--
Mode d'emploi (à garder en tête du fichier) :
- Une entrée par séance (et par session de travail importante hors séance), la plus récente en bas.
- 3 à 5 lignes : qui a piloté, ce qui a été fait, ce qui a bloqué ou ce qui a été appris,
  la prochaine étape. Pas de roman : c'est un outil de pilotage, pas un rapport.
- Titre d'entrée au format exact « ## S<n> — AAAA-MM-JJ — <sujet> » (date réelle) :
  le pré-contrôle de rendu (make check-m10) compte les entrées datées.
- Liez les PR, issues et ADR (#12, docs/adr/0003-...). Les problèmes non résolus restent
  visibles : c'est précisément ce qui aide l'enseignant à vous débloquer.
-->

**Binôme :** @ZeinebAbdelwahed (Zeineb Abdelwahed), @Mohamed-Setti — option B, deux repos coordonnés
**Repo :** https://github.com/ZeinebAbdelwahed/mlops-cours-2026 (repo de référence, déploiement cloud) · https://github.com/Mohamed-Setti/mlops-cours-2026
**Dataset :** german-credit (fil rouge)
**Extensions :** @ZeinebAbdelwahed → ext/scale-to-zero (issue de déclaration sur le repo du cours, groupe G4) · @Mohamed-Setti → non déclarée à ce jour

## S1 — 2026-10-12 — Lab 0 : setup

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** cluster kind, stockage S3 SeaweedFS et serveur MLflow en place ; test de bout en bout de MLflow (smoke test) commité avec mes notes.
- **Bloqué / appris :** sous WSL, chaque redémarrage efface les port-forwards : il faut les relancer avant d'utiliser MLflow ou S3.
- **Prochaine étape :** Lab 1, versionner les données et instrumenter l'entraînement.

## S2 — 2026-10-12 — Lab 1 : versioning des données et des modèles

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** pipeline DVC complet `download → prepare → train → evaluate`, entraînement instrumenté dans MLflow, instructions de reproduction dans le README.
- **Bloqué / appris :** le seuil de décision se règle sur la matrice de coûts (5 contre 1), pas à 0,5 : décision formalisée dans `docs/adr/0001-seuil-de-decision-par-cout-metier.md`.
- **Prochaine étape :** orchestrer l'entraînement avec Kubeflow Pipelines.

## S3 — 2026-10-26 — Lab 2 : Kubeflow Pipelines

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** premières étapes du pipeline Kubeflow ; travail, datasets et modèles sauvegardés dans le repo.
- **Bloqué / appris :** Kubeflow est lourd pour un poste de 16 Go : il faut fermer les autres services pendant les runs.
- **Prochaine étape :** finir le pipeline KFP et la variante Airflow.

## S4 — 2026-11-02 — Lab 2 : pipeline KFP et variante Airflow

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** pipeline KFP `scoring-pipeline` et DAG Airflow `scoring_dag` ; `make check-m2` 18/18.
- **Bloqué / appris :** Airflow tourne à part en Docker Compose ; KFP reste la brique branchée au socle (artefacts tracés, déclenchement par événement).
- **Prochaine étape :** ajouter les gates de validation (Lab 3).

## S5 — 2026-11-03 — Lab 3 : gates de validation

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** retries, ressources et timeouts dans le pipeline ; pipeline de test du gate sur données corrompues ; détection de drift (KS, chi2, PSI) ; `make check-m3` 20/20.
- **Bloqué / appris :** les PR des Labs 2 et 3 sont à fusionner dans l'ordre, sinon les branches suivantes divergent.
- **Prochaine étape :** packaging de l'API (Lab 4).

## S6 — 2026-11-10 — Lab 4 : packaging et Lab 5 : début du serving

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** export ONNX, API FastAPI, image Docker optimisée, scans Trivy et ModelScan ; `make check-m4` 16/16. Début du Lab 5 (KServe, autoscaling, canary).
- **Bloqué / appris :** branche `lab/m4-packaging` recréée depuis `lab/m3-validation` car les PR précédentes n'étaient pas fusionnées ; Elasticsearch (autre projet) arrêté pour libérer de la RAM WSL.
- **Prochaine étape :** terminer le serving KServe et le test de charge.

## S7 — 2026-11-16 — Lab 6 : CI/CD/CT

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** GitHub Actions (tests, build, push GHCR), déploiement GitOps par Argo CD, ré-entraînement déclenché par le drift ; `make check-m6` 18/18.
- **Bloqué / appris :** le cours devient un projet individuel : je fusionne mes PR moi-même. Un changement de prod passe par un commit, jamais par `kubectl patch` (Argo CD l'annulerait).
- **Prochaine étape :** monitoring en production (Lab 7).

## S8 — 2026-12-21 — Lab 7 : monitoring et démo de drift

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** Prometheus, Grafana, Loki, alertes et job Evidently (PR #9) ; démo de drift : PSI de `credit_amount` à 0,54, alerte `ScoringDataDrift` déclenchée, webhook de ré-entraînement reçu.
- **Bloqué / appris :** le `workflow-controller` de Kubeflow est tué par manque de mémoire (OOM) pendant le ré-entraînement : la v16 reste « pending », le champion reste la v15. Une URL de webhook doublée dans le Secret donnait des 404.
- **Prochaine étape :** analyse du canary.

## S9 — 2026-12-24 — Lab 7 : canary, promotion et rollback

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** canary de l'image 2.1.12 à 10 % puis 50 % (6 garde-fous au vert), promotion ; image défectueuse 2.0.0 détectée par le garde-fou « observabilité » puis rollback (PR #10 à #12). RAM de WSL portée à 11 Go.
- **Bloqué / appris :** un canary avec la même image ne crée pas de nouvelle révision ; `make check-m7` à 14/15 car le check du dashboard lance `test` dans une image Grafana sans shell (fichier présent, vérifié via le sidecar).
- **Prochaine étape :** audit de gouvernance (Lab 8).

## S10 — 2026-12-24 — Lab 8 : audit de gouvernance

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** image durcie DHI (failles HIGH de 65 à 21), ModelScan, Fairlearn, SHAP, Model Card, RBAC `scoring-sa`, External Secrets, rapport AI Act ; `make check-m8` 29/29 (PR #13).
- **Bloqué / appris :** les trois attributs sensibles sont sous la règle des 4/5 ; aucune atténuation testée n'est satisfaisante, décision documentée dans la Model Card. Le script d'installation d'ESO n'avait pas le droit d'exécution (lancé avec `bash`).
- **Prochaine étape :** choisir l'extension et préparer le déploiement cloud.

## S11 — 2026-12-25 — Incident : réseau du cluster bloqué après redémarrage

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** diagnostic d'un modèle impossible à télécharger : MLflow répondait, mais renvoyait 500 car il ne joignait plus S3. Un pod de test (`curl`) ne joignait rien, ni par le DNS, ni par l'IP du service, ni par l'IP du pod.
- **Bloqué / appris :** redémarrer kindnet, kube-proxy et CoreDNS ne suffisait pas ; `docker restart` des 3 nœuds puis 3 min d'attente a rétabli le réseau (test S3 : 403). Comparaison avec des camarades : même `test.csv` (même md5), donc mêmes métriques.
- **Prochaine étape :** déploiement cloud et extension.

## S12 — 2026-12-31 — Déploiement Cloud Run et extension scale-to-zero

- **Pilote / copilote :** @ZeinebAbdelwahed (seule)
- **Fait :** API publique sur Cloud Run (`/health`, `/predict`, `/docs`, `/metadata` v15), README à jour (PR #14), ADR 0001 et 0002 ; extension scale-to-zero déclarée (issue G4), démarrage à froid mesuré (KServe staging : environ 5 s à froid contre 97 ms à chaud).
- **Bloqué / appris :** le projet GCP doit être lié au compte de facturation qui porte les crédits jusqu'en 2027. Un test du Lab 6 impose au moins 1 pod en prod : la veille reste au staging et au cloud. Grafana redémarrait en boucle : `OOMKilled` en chargeant le panneau Loki.
- **Prochaine étape :** finir les mesures, écrire l'ADR-0003, ouvrir la PR `ext/scale-to-zero`.
- **Organisation :** l'enseignant revient au travail en binôme : @Mohamed-Setti (option B, son propre repo). Les PR fusionnées jusqu'ici (#9 à #14) n'ont pas été relues par un partenaire ; à partir de la PR de l'extension, il relit mes PR et mes ADR.
