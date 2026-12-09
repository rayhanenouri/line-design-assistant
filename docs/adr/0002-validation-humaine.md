# ADR 0002 : aucune écriture sans validation humaine, la plateforme comme dernière barrière

**Statut :** accepté · **Date :** 2026-12

## Contexte
Un modèle de langage peut se tromper de poste, de valeur, ou suivre une instruction malveillante
(cas O04 de l'évaluation).

## Décision
1. Les fonctions sont classées lecture / écriture dans leur définition (`tools.TOOLS`).
2. Une écriture n'est jamais exécutée par l'assistant : elle devient une proposition, avec son
   impact simulé sur une copie, que l'ingénieur valide ou refuse, avec commentaire.
3. La plateforme valide chaque appel (fonction connue, paramètres connus, poste existant, bornes),
   indépendamment du modèle, et n'applique rien partiellement.
4. Tout est journalisé (`/api/audit`).

## Conséquences
La sûreté ne dépend pas de la qualité du modèle : les erreurs du modèle deviennent des propositions
refusables ou des appels bloqués, jamais des modifications silencieuses.
