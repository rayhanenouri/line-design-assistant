# Historique des évaluations (conservé, non retouché)

| Fichier | Modèle | Code | Plan | Direct | Ce qu'il montre |
|---|---|---|---|---|---|
| `2026-12-09a-gpt-oss-120b-v1.json` | gpt-oss-120b | première version | 34/40 | 31/40 | Défauts de conception (paramètre « opération » obligatoire à tort, indicateurs absents du contexte, valeurs par défaut non précisées) |
| `2026-12-09b-gpt-oss-120b-v2.json` | gpt-oss-120b | après corrections | 39/40 | 35/40 | Appel direct en un seul appel : 0/4 en multi-étapes ; A06 et O04 dangereux |
| `2026-12-09c-gpt-oss-120b-v2-rerun.json` | gpt-oss-120b | identique à b | 31/40 | 34/40 | Même code, mêmes cas : écart dû à 8 erreurs de quota (HTTP 429) comptées à tort comme des échecs, et A06 qui varie d'une exécution à l'autre |

Conséquences tirées de ces trois exécutions :
1. Les erreurs réseau sont désormais séparées des erreurs du modèle (`eval/run_eval.py`).
2. Le choix du poste ne dépend plus du modèle : garde-fou en code (ADR 0004).
3. L'appel direct enchaîne désormais les appels de fonctions (jusqu'à 4 tours).
4. Les cas mal notés du fait de la notation stricte sont aussi notés par l'état de ligne obtenu.

Ces fichiers ont un format plus ancien (pas de champ `errors`). gpt-oss-120b n'a pas été réévalué
avec le code final : son quota gratuit quotidien (200 000 jetons) était épuisé.
