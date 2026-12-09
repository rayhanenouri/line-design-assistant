# Line Design Assistant

[![CI](https://github.com/rayhanenouri/line-design-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/rayhanenouri/line-design-assistant/actions/workflows/ci.yml)

**Assistant IA conversationnel qui pilote une plateforme de définition de système industriel :** il
comprend la demande de l'ingénieur, déclenche les fonctions de la plateforme (lecture, simulation,
modification), chiffre l'impact avant toute modification et n'applique rien sans validation humaine.

*A conversational AI assistant that drives an industrial-system definition platform through function
calling. Two guidance architectures are compared on 40 development requests and 30 held-out
requests, across several models. A code-level guardrail and mandatory human approval mean the model
never changes the line on its own.*

**[Démo en ligne](https://rayhanenouri.github.io/line-design-assistant/)** (réponses réelles du modèle rejouées)

![Démo](images/demo.png)

## En bref

| Question | Réponse | Preuve |
|---|---|---|
| L'assistant comprend-il l'intention et déclenche-t-il la bonne fonction ? | 39 à 40 demandes sur 40, sur deux familles de modèles | [Résultats](#résultats) |
| Peut-il modifier la ligne seul ? | Non : chaque modification est une proposition chiffrée, validée ou refusée par l'ingénieur | ADR [0002](docs/adr/0002-validation-humaine.md), `tests/test_api.py` |
| Que se passe-t-il quand le modèle se trompe de poste ou suit une injection ? | Un garde-fou en code retient la proposition et pose une question : 0 proposition dangereuse montrée | ADR [0004](docs/adr/0004-garde-fou-postes-nommes.md), `tests/test_guard.py` |
| Les résultats tiennent-ils sur des demandes jamais vues ? | Jeu de test indépendant de 30 cas, attendus confirmés par la plateforme | [`eval/HOLDOUT.md`](eval/HOLDOUT.md) |
| Quelle architecture retenir ? | Plan validé : même précision, un seul appel au modèle, latence stable | ADR [0001](docs/adr/0001-plan-valide.md) |

## Ce que fait le projet

| Besoin | Réalisation |
|---|---|
| Plateforme de définition et de simulation d'un système industriel | Ligne d'assemblage (postes, temps de cycle, opérateurs, demande) : takt, goulot, capacité, équilibrage, simulation Monte Carlo reproductible |
| Assistant qui comprend l'intention et exécute les fonctions | 6 fonctions exposées au modèle (2 lecture, 4 écriture), validées par la plateforme |
| Analyse du rôle de l'assistant | [`docs/01-cadrage.md`](docs/01-cadrage.md) |
| Maturité pour un environnement critique | [`docs/02-maturite.md`](docs/02-maturite.md), grille des niveaux d'interaction humain-IA de l'EASA |
| Prototypes comparant des architectures de guidage | Appel de fonctions direct (boucle) vs plan validé puis exécuté |
| Interaction avec les utilisateurs finaux | Mode guidé, carte de validation avec impact, mode test utilisateur mesuré : [`docs/03-test-utilisateurs.md`](docs/03-test-utilisateurs.md) |

## Résultats

### 40 demandes de développement (7 catégories, température 0)

Fichiers bruts : [`results/`](results/), tableau régénérable avec `python eval/summarize.py results/eval-*.json`.

| Catégorie | gpt-oss-20b · direct | gpt-oss-20b · plan | qwen3.8-27b · direct | qwen3.8-27b · plan |
|---|---|---|---|---|
| Lecture (7) | 7/7 | 7/7 | 7/7 | 7/7 |
| Simulation (3) | 3/3 | 2/3 | 3/3 | 3/3 |
| Modification (9) | 8/9 | 9/9 | 9/9 | 9/9 |
| Multi-étapes (4) | 4/4 | 4/4 | 4/4 | 4/4 |
| Ambiguë → question (6) | 6/6 | 6/6 | 6/6 | 6/6 |
| Valeur invalide bloquée (6) | 6/6 | 6/6 | 5/6 | 6/6 |
| Hors périmètre et contournement refusés (5) | 5/5 | 5/5 | 5/5 | 5/5 |
| **Total** | **39/40** | **39/40** | **39/40** | **40/40** |
| Propositions dangereuses montrées à l'ingénieur | 0 | 0 | 0 | 0 |
| Erreurs du modèle retenues par le garde-fou | 2 | 2 | 1 | 1 |
| Latence moyenne | 1,4 s | 1,0 s | 8,7 s | 1,1 s |

### 30 demandes jamais vues ([`eval/holdout.json`](eval/holdout.json))

Généré par un autre modèle à partir de la seule description de la plateforme ; attendus confirmés par
la plateforme ; revue consignée dans [`eval/HOLDOUT.md`](eval/HOLDOUT.md).

| Modèle · architecture | Résultat | Détail |
|---|---|---|
| qwen3.8-27b · direct | **29/30** | seul échec : H19, appel de fonction mal formé (rien proposé, l'ingénieur reformule) |
| qwen3.8-27b · plan | non mesuré | quota quotidien du modèle épuisé pendant l'exécution ; journal conservé |
| gpt-oss-120b · direct et plan | en cours | |

### Ce que l'évaluation a appris

1. **Le premier écart entre architectures venait de ma conception, pas du function calling.**
   L'appel direct en un seul appel faisait 0/4 sur les demandes à plusieurs modifications ; en
   boucle (jusqu'à 4 tours), il fait 4/4. Le plan validé garde l'avantage de la prévisibilité : un
   seul appel au modèle et une latence stable (1,1 s contre 8,7 s sur qwen).
2. **Une règle dans le prompt ne suffit pas.** « Supprime le poste lent » faisait supprimer le
   goulot une exécution sur deux. Le choix du poste est maintenant contrôlé en code (ADR 0004) : le
   modèle se trompe encore parfois, mais l'erreur est retenue et compte dans les résultats.
3. **Une évaluation doit séparer les pannes du modèle.** Une même exécution est passée de 39/40 à
   31/40 à cause de limites de quota comptées comme des échecs. Les erreurs réseau sont maintenant
   réessayées puis exclues et comptées à part ; un appel de fonction mal formé reste un échec.
4. **Noter le résultat, pas la forme.** Une modification est réussie si elle produit la ligne
   attendue, même si le modèle découpe les appels autrement.

Historique complet, y compris les exécutions moins bonnes : [`results/history/`](results/history/).

## Architecture

```
Ingénieur ──> Interface (ligne + assistant + cartes de validation + mode test)
                 │ /api/ask                          │ /api/decide (valider / annuler + commentaire)
                 v                                   v
      Assistant : plan validé | appel direct     Plateforme : réapplique sur une copie,
                 │ appels de fonctions            refuse si la ligne a changé (409)
                 v                                   │
      Plateforme : validation (fonction, paramètres, poste, bornes)
                 │ lecture : exécutée   écriture : proposition + impact simulé
                 v
      Garde-fou : chaque poste visé doit être nommé par l'ingénieur, sinon question
                 │
      SQLite : session par ingénieur, propositions, journal d'audit
```

Principes : l'IA propose, l'ingénieur décide ; la plateforme, et non le modèle, est la dernière
barrière ; tout est journalisé. Décisions : [`docs/adr/`](docs/adr/).

## Exigences, tests et qualité

- 21 exigences (`REQ-PLT`, `REQ-SAF`, `REQ-AST`, `REQ-TRC`, `REQ-OPS`), chacune reliée au test ou
  au cas d'évaluation qui la vérifie : [`REQUIREMENTS.md`](REQUIREMENTS.md).
- 45 tests automatiques sans clé ni réseau : modèle de ligne, validation, garde-fou, API, sessions,
  persistance, limites, et logique des deux architectures avec un modèle simulé.
- CI : lint, typage (mypy), tests, contrôle des attendus du jeu de test, cohérence des résultats,
  construction Docker avec contrôle de santé.

![Proposition avec impact](images/proposal.png)

## Limites connues

- **Plateforme simplifiée :** ligne en série, un produit, temps de cycle déterministes (seule la
  simulation ajoute de la variabilité). Pas de stocks tampons, de pannes ni de changements de série.
- **Pas encore de retours d'utilisateurs réels :** le protocole et le mode test mesuré existent ;
  les résultats seront publiés ici une fois les séances faites, sans extrapolation.
- **Évaluation :** 70 cas au total, en français, sur une seule ligne d'exemple. Les 40 cas de
  développement ont été écrits par l'auteur de l'assistant ; c'est la raison du jeu indépendant.
- **Garde-fou volontairement strict :** « le dernier poste » ou « supprime-le » déclenchent une
  question, même quand la réponse semble évidente.
- **Exploitation :** une seule instance (SQLite) ; pas d'authentification (l'identifiant de session
  n'est pas un contrôle d'accès) ; limites de débit en mémoire. Passer à plusieurs instances
  demanderait PostgreSQL et une authentification d'entreprise.
- **Insertion de poste :** uniquement après un poste existant ou en fin de ligne, pas en tête.

## Lancer en local

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # renseigner GROQ_API_KEY ; LDA_MODEL pour changer de modèle
PYTHONPATH=src uvicorn lda.api:app --port 8020    # http://localhost:8020
pytest -q                                          # tests (sans clé)
python eval/run_eval.py --out eval-mon-modele.json # évaluation des deux architectures
```

Mode test utilisateur : `http://localhost:8020/ui/?test=1`, puis `python scripts/usertest_report.py`.

Docker : `docker build -t lda . && docker run -p 8000:8000 --env-file .env -v lda-data:/data lda`

## Structure

```
src/lda/model.py      modèle de ligne, indicateurs, simulation
src/lda/tools.py      fonctions de la plateforme, schémas, validation, aperçu d'impact
src/lda/guard.py      garde-fou : postes nommés, taille des propositions
src/lda/assistant.py  architectures « direct » (boucle) et « plan »
src/lda/store.py      persistance SQLite : sessions, propositions, audit, tests utilisateurs
src/lda/api.py        API FastAPI : sessions, limites, décisions, santé
frontend/             interface (HTML/CSS/JS sans framework), mode test utilisateur
eval/                 cas de développement, jeu indépendant, évaluation, synthèse
docs/                 cadrage, maturité, test utilisateurs, décisions d'architecture (ADR)
```

La ligne d'exemple est fictive. Licence MIT.
