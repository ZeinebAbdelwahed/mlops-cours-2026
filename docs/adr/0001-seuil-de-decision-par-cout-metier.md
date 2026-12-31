# ADR-0001 — Fixer le seuil de décision par le coût métier plutôt qu'à 0,5

- **Statut :** accepté
- **Date :** 2026-12-31 (décision prise au Lab 1, formalisée ici)
- **Auteur(s) :** @ZeinebAbdelwahed
- **Relu par :** @Mohamed-Setti (relecture dans la PR de l'extension)
- **Périmètre :** socle (Lab 1)
- **Liens :** run MLflow `04fd65dec3354254a270d6aba293bbb4` (champion v15), `dataset.yaml` (`metrics.cost_matrix`), `model-card/model-card.md`

## Contexte

Le modèle prédit P(`credit_risk` = `bad`). Il faut transformer cette probabilité en décision : accorder ou refuser. Les deux erreurs n'ont pas le même prix pour la banque : la matrice de coûts de `dataset.yaml` compte 5 pour un mauvais payeur accepté (faux négatif) et 1 pour un bon payeur refusé (faux positif). Le seuil choisi fixe directement le taux de refus, le coût métier et l'équité mesurée au Lab 8 ; il est servi par l'API et lu par tous les audits.

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Seuil par défaut 0,5 (`predict()`) | aucun réglage, convention connue | suppose que les deux erreurs coûtent pareil ; laisse passer trop de mauvais payeurs |
| Seuil qui maximise l'accuracy | métrique simple à expliquer | même défaut : ignore la matrice de coûts (le Lab 8 montre qu'optimiser l'accuracy fait plus que doubler le coût) |
| Seuil qui minimise le coût métier | aligné sur l'objectif de la banque, chiffré et traçable | dépend d'une matrice de coûts qui est une hypothèse métier ; seuil à recalculer à chaque modèle |

## Décision

Nous refusons une demande quand P(bad) ≥ **0,3182**, le seuil qui minimise le coût métier (5 × FN + 1 × FP), calculé par l'entraînement du Lab 1 et loggé comme paramètre `decision_threshold` du run MLflow. Sur le jeu de test (200 demandes), le champion v15 obtient un coût de **105**, contre 140 pour « tout refuser » et 300 pour « tout accepter » (tableau généré dans la Model Card, section 4).

## Conséquences

- **Positives :** le seuil traduit la règle métier « un mauvais payeur coûte 5 fois plus cher » ; il voyage avec le modèle (run MLflow → `metadata.json` → `/metadata` de l'API), donc l'API, les audits d'équité et la Model Card utilisent tous le même.
- **Négatives / dette acceptée :** le modèle refuse beaucoup (58 % des demandes de test, 46 % des bons payeurs refusés à tort) ; la matrice 5/1 est une hypothèse, pas une mesure du préjudice pour les demandeurs. On rouvrira la décision si la banque révise sa matrice de coûts ou si la gate d'équité impose une autre contrainte.
- **Vérification :** `/metadata` de l'API affiche `threshold: 0.3182` ; `governance/fairness_analysis.py` relit le seuil du run du champion ; le coût est recalculé à chaque nouveau champion par le pipeline (étape `evaluate`).
