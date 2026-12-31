# ADR-0002 — Déployer l'API publique sur Google Cloud Run

- **Statut :** accepté
- **Date :** 2026-12-31
- **Auteur(s) :** @ZeinebAbdelwahed
- **Relu par :** @Mohamed-Setti (relecture dans la PR de l'extension)
- **Périmètre :** socle (déploiement cloud du mini-projet)
- **Liens :** PR #14 (section « Déploiement cloud » du README), ADR-0003

## Contexte

Le mini-projet exige une URL publique en HTTPS chez un fournisseur cloud : `/health`, `/predict`, `/docs` essayable depuis un téléphone (QR code du poster) et `/metadata` qui affiche la version du champion. L'URL doit rester en ligne jusqu'à la publication des notes. Contraintes : budget nul (crédits éducation uniquement), aucun secret dans Git, et une image déjà construite par la CI (Lab 6) qui embarque le modèle ONNX du champion.

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Google Cloud Run | conteneur → URL HTTPS en une commande ; mise à zéro sans trafic (`min-instances 0`) ; 2 millions de requêtes gratuites par mois ; crédits éducation de 50 $ valables jusqu'au 14/12/2027 | ne lit pas GHCR directement : l'image doit être recopiée dans Artifact Registry ; pas de KServe ni de canary |
| Azure Container Apps (Azure for Students) | 100 $ de crédit, sans carte bancaire | nouveau compte à ouvrir et à valider ; outillage que je n'avais pas encore installé |
| Cluster managé (GKE) avec KServe | reproduit le socle du Lab 5 (canary, autoscaling) | coût bien plus élevé, qui consommerait vite les crédits ; plus long à opérer |
| Ne rien déployer (démo sur le cluster local) | aucun coût | critère « déploiement cloud » perdu (3 points) ; pas de QR code utilisable par le jury |

## Décision

Nous servons l'image `scoring-api:2.1.12` (champion v15) sur **Cloud Run**, région `europe-west1`, projet `mlops-scoring-zeineb`, avec `--min-instances 0 --max-instances 1 --memory 1Gi`. Le projet est lié au compte de facturation éducation `01543A-…` (crédits jusqu'en décembre 2027), et non à l'ancien compte, qui expire fin janvier 2027, avant la publication des notes. Vérifié le 31/12/2026 : `/health` répond `ok`, `/predict` 200, `/metadata` affiche `model_version: 15` et l'empreinte ONNX du Lab 4.

## Conséquences

- **Positives :** coût quasi nul (instances éteintes sans trafic, plafond d'une instance) ; HTTPS et `/docs` fournis sans configuration ; le modèle servi est traçable (run MLflow, sha256 ONNX).
- **Négatives / dette acceptée :** la première requête après une période sans trafic subit un démarrage à froid de plusieurs secondes (mesuré dans l'ADR-0003) ; le déploiement est manuel (procédure du README), pas déclenché par la CI ; aucune stratégie canary dans le cloud. On rouvrira la décision si le jury doit attendre trop longtemps (passer à `min-instances 1` pendant la soutenance) ou pour automatiser le déploiement dans la CI.
- **Vérification :** `curl …/health` et `…/metadata` avant chaque rendu ; `scripts/cold_start.py --mode sleep` mesure le démarrage à froid ; alerte de budget à créer dans la console de facturation.
