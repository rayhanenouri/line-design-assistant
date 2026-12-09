# ADR 0001 : plan validé puis exécuté, plutôt qu'appel de fonction direct

**Statut :** accepté · **Date :** 2026-12

## Contexte
L'assistant doit déclencher les fonctions de la plateforme. Deux architectures ont été prototypées
sur les mêmes fonctions et évaluées sur les mêmes 40 demandes (`docs/02-maturite.md`).

- **Appel direct :** un appel au modèle avec le function calling natif ; chaque appel d'écriture
  devient une proposition.
- **Plan validé :** le modèle renvoie un plan JSON (intention, question éventuelle, étapes) ; chaque
  étape est validée par la plateforme sur une copie de la ligne, dans l'ordre, puis l'ensemble est
  proposé avec son impact.

## Décision
Plan validé.

## Raisons
- Scénarios multi-étapes : 4/4 contre 0/4.
- L'intention est explicite (champ `intent`), donc testable et journalisable.
- Chaque étape est validée dans l'état laissé par la précédente : une suite d'actions incohérente
  est rejetée avant d'être montrée.

## Conséquences
- Environ 0,7 s de latence en plus en moyenne.
- Une étape d'analyse JSON en plus : une réponse illisible produit « aucune action », jamais une
  action partielle.
- L'appel direct reste disponible dans l'interface pour comparaison.
