# 1. Analyse du rôle et cadrage de l'assistant

## Problème

Sur une plateforme de définition de système industriel, l'ingénieur enchaîne des écrans et des
fonctions pour répondre à des questions simples (« où est le goulot ? », « que se passe-t-il si
j'ajoute un opérateur ? »). L'objectif est de passer d'une interface classique à un pilotage en
langage naturel, sans perdre le contrôle ni la traçabilité.

## Rôle retenu

| Capacité | Retenue | Pourquoi |
|---|---|---|
| Compréhension d'intention (lecture, modification, simulation, hors périmètre, ambigu) | Oui | Condition pour choisir la bonne fonction. |
| Déclenchement de fonctions de lecture | Oui, automatique | Sans effet sur la ligne. |
| Déclenchement de fonctions d'écriture | Oui, **après validation** | Une modification de la ligne est une décision d'ingénierie. |
| Aide à la décision (impact chiffré avant validation, suggestions en mode guidé) | Oui | L'ingénieur décide en connaissant les conséquences. |
| Décision autonome, enchaînement d'actions sans humain | **Non** | Hors du niveau de maturité visé (voir 02-maturite.md). |
| Accès à des systèmes externes (commandes, e-mails, ERP) | **Non** | Hors périmètre ; refus testés (O03, O05). |

## Fonctions exposées à l'assistant

| Fonction | Type | Validation |
|---|---|---|
| `get_line_status` | Lecture | Aucune |
| `run_simulation` | Lecture | Bornes jours 1-60, variabilité 0-50 % |
| `update_station` | Écriture | Poste existant, temps 1-3600 s, opérateurs 1-6 |
| `add_station` | Écriture | Nom unique, poste « après » existant |
| `remove_station` | Écriture | Poste existant, jamais le dernier |
| `set_demand` | Écriture | Demande 1-5000/jour, 1-24 h/jour |

## Utilisateurs et besoins

| Utilisateur | Besoin principal | Réponse de l'assistant |
|---|---|---|
| Architecte industriel | Tester un scénario rapidement | Proposition multi-étapes avec impact chiffré |
| Ingénieur méthodes | Comprendre pourquoi la demande n'est pas tenue | Lecture des indicateurs, explication du goulot |
| Nouvel utilisateur | Savoir quoi faire ensuite | Mode guidé : actions suggérées depuis l'état de la ligne |

## Questions ouvertes (à valider avec les utilisateurs)

- Quelles fonctions de la plateforme réelle sont prioritaires pour l'assistant ?
- Quel niveau de détail attendent les utilisateurs dans l'impact affiché avant validation ?
- Faut-il une double validation pour les suppressions de postes ?
