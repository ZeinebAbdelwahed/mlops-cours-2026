# Scoring de crédit — binôme Zeineb Abdelwahed & Mohamed Setti

Une API qui estime le risque de défaut d'une demande de crédit (German Credit) et décide d'accorder ou de refuser, au seuil qui minimise le coût métier, avec tout le cycle MLOps autour : données versionnées, pipeline, validation, packaging, serving, CI/CD/CT, monitoring et gouvernance.

## Organisation du binôme

- **Option B, deux repos coordonnés**, même `dataset.yaml` (german-credit), revue croisée des PR.
- @ZeinebAbdelwahed : https://github.com/ZeinebAbdelwahed/mlops-cours-2026 (repo de référence du déploiement cloud).
- @Mohamed-Setti : https://github.com/Mohamed-Setti/mlops-cours-2026

## Projet en ligne

- **URL publique (HTTPS)** : https://scoring-api-692005028194.europe-west1.run.app
- **Essayer une prédiction** : https://scoring-api-692005028194.europe-west1.run.app/docs (route `POST /predict`, « Try it out »)
- **Fournisseur** : Google Cloud, service **Cloud Run**, région `europe-west1` (Belgique), projet `mlops-scoring-zeineb`
- **Ce qui est servi** : l'image `scoring-api:2.1.12` construite par la CI (Lab 6), qui embarque le modèle ONNX du champion (`scoring-model` v15, visible sur `/metadata`)
- **Coût** : `min-instances 0` (l'API s'éteint sans trafic, premier appel plus lent), `max-instances 1` ; couvert par les crédits éducation Google Cloud

### Procédure

```bash
PROJECT=mlops-scoring-zeineb
REGION=europe-west1
SRC=ghcr.io/zeinebabdelwahed/mlops-cours-2026/scoring-api:2.1.12
DST=$REGION-docker.pkg.dev/$PROJECT/scoring/scoring-api:2.1.12

gcloud config set project $PROJECT
gcloud services enable run.googleapis.com artifactregistry.googleapis.com
gcloud artifacts repositories create scoring --repository-format=docker --location=$REGION
gcloud auth configure-docker $REGION-docker.pkg.dev --quiet
docker pull $SRC && docker tag $SRC $DST && docker push $DST
gcloud run deploy scoring-api --image $DST --region $REGION --port 8000 \
  --allow-unauthenticated --min-instances 0 --max-instances 1 --memory 1Gi --cpu 1
```

Cloud Run ne lit pas directement GHCR : l'image est recopiée dans Artifact Registry avant le déploiement.

## Démarrage rapide

```bash
git clone git@github.com:ZeinebAbdelwahed/mlops-cours-2026.git && cd mlops-cours-2026
cp .env.example .env && make up && make pf
uv sync && dvc repro && dvc push
kubectl apply -f k8s/argocd-app.yaml          # Argo CD déploie staging et prod (GitOps)
curl -s -X POST https://scoring-api-692005028194.europe-west1.run.app/predict -H "Content-Type: application/json" \
  -d "$(uv run python packaging/sample_request.py)"
```

`make check-m0` à `make check-m8` vérifient chaque brique ; `make check-m10` vérifie le rendu.

## Cas d'usage

Une banque reçoit des demandes de crédit et doit décider vite et de façon traçable. Refuser un bon client fait perdre une marge ; accorder un crédit à un mauvais payeur coûte environ cinq fois plus. Le modèle donne une probabilité de défaut, et la décision se prend au seuil qui minimise ce coût, pas au seuil de 0,5 ([ADR-0001](docs/adr/0001-seuil-de-decision-par-cout-metier.md)).

## Données

- **German Credit** (UCI, Hofmann 1994) : 1 000 demandes, 20 variables (durée, montant, objet, historique, épargne, emploi, âge, logement…), cible `good` / `bad` (30 % de `bad`).
- Téléchargées par `src/download.py`, versionnées par **DVC** (remote S3), découpées 800 / 200 de façon stratifiée et reproductible (md5 de `test.csv` identique d'un poste à l'autre).
- Le contrat de données est dans `dataset.yaml` : aucun nom de colonne n'est écrit en dur dans le code.
- Limites connues (période 1973-1975, sur-échantillonnage des mauvais payeurs, erreurs de codage) : [dataset card](docs/dataset-card.md).

## Architecture

```mermaid
flowchart LR
  A[UCI] -->|dvc repro| B[(DVC + S3)]
  B --> C[Pipeline KFP<br/>3 gates de validation]
  C --> D[(MLflow<br/>registry @champion)]
  D -->|ONNX + Docker| E[Image GHCR]
  E -->|CI GitHub Actions + Argo CD| F[KServe staging / prod<br/>canary]
  E -->|Artifact Registry| G[Cloud Run<br/>URL publique]
  F --> H[Prometheus · Grafana · Loki<br/>drift Evidently]
  H -->|webhook CT| C
```

Décisions : [ADR-0001](docs/adr/0001-seuil-de-decision-par-cout-metier.md) (seuil par coût métier), [ADR-0002](docs/adr/0002-deploiement-cloud-run.md) (Cloud Run), [ADR-0003](docs/adr/0003-scale-to-zero-par-environnement.md) (mise en veille par environnement). Index : [docs/adr](docs/adr/README.md).

## Modèle et résultats

- Régression logistique (`C=0.1`, `class_weight=balanced`), servie en ONNX ; champion `scoring-model@champion` v15.
- Seuil de décision **0,318** ; métrique primaire : **coût métier** (5 × faux négatifs + 1 × faux positifs), ROC AUC ≈ 0,81 sur le jeu de test.
- Équité, explicabilité, limites et usages prévus : [model card](model-card/model-card.md).

## Extensions

| Extension | Auteur | PR | Détail |
|---|---|---|---|
| Scale-to-zero maîtrisé ★★ | @ZeinebAbdelwahed | [#15](https://github.com/ZeinebAbdelwahed/mlops-cours-2026/pull/15) | [page du rapport](docs/extension-scale-to-zero.md), [ADR-0003](docs/adr/0003-scale-to-zero-par-environnement.md) |
| à déclarer | @Mohamed-Setti | — | — |

## Équipe

- Zeineb Abdelwahed — [@ZeinebAbdelwahed](https://github.com/ZeinebAbdelwahed)
- Mohamed Setti — [@Mohamed-Setti](https://github.com/Mohamed-Setti)

## Démo

- Essayer l'API : https://scoring-api-692005028194.europe-west1.run.app/docs (« Try it out » sur `/predict`). La première requête peut prendre quelques secondes : le service se met en veille sans trafic.
- Vidéo de démo (3 min) : lien à ajouter.

## Livrables

- Rapport : [docs/rapport.pdf](docs/rapport.pdf)
- Poster : [docs/poster.pdf](docs/poster.pdf)
- Journal de bord : [docs/journal.md](docs/journal.md)
- Énoncés des labs du cours : [labs/](labs/)
