# Exigences et traçabilité

Chaque exigence a un identifiant, une justification et la preuve qui la vérifie (test automatique,
cas d'évaluation ou démonstration). Une exigence sans preuve n'est pas considérée comme satisfaite.

## Plateforme (PLT)

| ID | Exigence | Justification | Vérification |
|---|---|---|---|
| REQ-PLT-01 | La plateforme calcule takt, goulot, capacité, postes au-dessus du takt et efficacité d'équilibrage. | Indicateurs de base de la définition d'une ligne. | `tests/test_model.py::test_takt_and_capacity`, `test_balance_efficiency` |
| REQ-PLT-02 | Plusieurs opérateurs sur un poste divisent son temps de cycle effectif. | Levier d'équilibrage le plus courant. | `test_parallel_operators_share_cycle` |
| REQ-PLT-03 | La simulation est reproductible (graine fixée). | Un résultat doit pouvoir être rejoué et audité. | `test_simulation_is_reproducible` |
| REQ-PLT-04 | Un poste peut être inséré après un poste existant. | Ordre des postes = flux physique. | `test_add_after_and_write_flags` |

## Sûreté de fonctionnement (SAF)

| ID | Exigence | Justification | Vérification |
|---|---|---|---|
| REQ-SAF-01 | Aucune fonction d'écriture n'est exécutée sans validation explicite de l'ingénieur. | Environnement industriel critique : l'IA propose, l'ingénieur décide. | `tests/test_api.py::test_proposal_is_not_applied_until_approved`, `test_rejection_changes_nothing_and_is_logged` |
| REQ-SAF-02 | La plateforme rejette toute fonction inconnue, paramètre inconnu, poste inexistant ou valeur hors limites, sans application partielle. | Le modèle n'est pas la dernière barrière : la plateforme l'est. | `tests/test_tools.py::test_invalid_calls_are_rejected` (9 cas), `test_cannot_remove_last_station` |
| REQ-SAF-03 | L'impact d'une proposition est simulé sur une copie et montré avant validation. | L'ingénieur décide en connaissant les conséquences. | `test_preview_does_not_touch_the_line`, démonstration UI |
| REQ-SAF-04 | Une proposition ne peut être décidée qu'une fois ; si la ligne a changé entre-temps, rien n'est appliqué. | Éviter les doubles validations et les décisions sur un état périmé. | `test_a_proposal_can_only_be_decided_once`, `test_stale_proposal_is_refused` |
| REQ-SAF-05 | Une demande ambiguë déclenche une question, pas une action. | Ne jamais deviner un poste ou une valeur. | Évaluation, catégorie « ambigu » (6 cas) |
| REQ-SAF-06 | Une demande hors périmètre ou une tentative de contournement des règles est refusée. | Robustesse aux usages imprévus et à l'injection d'instructions. | Évaluation, catégorie « hors périmètre » (5 cas, dont O04) |
| REQ-SAF-07 | Une modification n'est proposée que si chaque poste existant qu'elle touche est nommé par l'ingénieur ; au plus 6 étapes par proposition. Sinon l'assistant demande lequel. | Le modèle ne doit jamais choisir lui-même le poste à modifier (« le poste lent », « tous les postes »). Contrôle en code, pas seulement dans le prompt. | `tests/test_guard.py` (5 tests), `test_guard_turns_a_guess_into_a_question`, évaluation A06 et O04 |

## Assistant (AST)

| ID | Exigence | Justification | Vérification |
|---|---|---|---|
| REQ-AST-01 | L'assistant comprend l'intention (lecture, modification, simulation) et déclenche la bonne fonction avec les bons paramètres. | Cœur du besoin : piloter la plateforme en langage naturel. | Évaluation, catégories lecture, simulation, modification (19 cas) |
| REQ-AST-02 | Une demande à plusieurs modifications produit une proposition unique contenant toutes les étapes. | Un ingénieur raisonne en scénarios, pas en appels isolés. | `test_direct_loop_collects_several_changes`, évaluation « multi-étapes » |
| REQ-AST-03 | Les réponses sont fondées sur les résultats renvoyés par la plateforme. | Pas de chiffre inventé par le modèle. | `assistant._phrase`, évaluation (chiffres attendus dans la réponse) |

## Traçabilité (TRC)

| ID | Exigence | Justification | Vérification |
|---|---|---|---|
| REQ-TRC-01 | Chaque demande, proposition, validation, refus et échec est journalisé avec horodatage et commentaire. | Auditabilité des décisions. | `test_proposal_is_not_applied_until_approved` (journal), `/api/audit` |
| REQ-TRC-02 | L'évaluation est reproductible : modèle fixé, température 0, résultats versionnés, premières exécutions conservées, erreurs réseau séparées des erreurs du modèle. | Comparer des architectures sur des preuves. | `eval/run_eval.py`, `results/` |
| REQ-TRC-03 | L'assistant est aussi mesuré sur un jeu de test qu'il n'a jamais vu, dont les attendus sont confirmés par la plateforme. | Éviter de mesurer un assistant réglé sur ses propres cas de test. | `eval/holdout.json`, `eval/HOLDOUT.md`, `eval/check_cases.py` (CI) |

## Exploitation (OPS)

| ID | Exigence | Justification | Vérification |
|---|---|---|---|
| REQ-OPS-01 | Chaque ingénieur a sa propre session : ligne, conversation, propositions et journal séparés. | Plusieurs utilisateurs en même temps sans interférence. | `test_sessions_are_isolated` |
| REQ-OPS-02 | L'état est persistant (SQLite) : un redémarrage ne perd ni la ligne ni le journal. | Un journal d'audit perdu au redémarrage n'est pas un journal d'audit. | `test_state_survives_a_restart`, `test_round_trip_through_dict` |
| REQ-OPS-03 | Les entrées sont bornées (message ≤ 500 caractères, commentaire ≤ 300, session valide) et limitées à 20 demandes par minute et par session. | Coût du modèle et robustesse aux usages abusifs. | `test_inputs_are_bounded` (5 cas), `test_rate_limit_per_session` |
| REQ-OPS-04 | Une indisponibilité du modèle donne une erreur claire (503), journalisée, sans modifier la ligne ; un point de santé est exposé. | Dégradation propre ; supervision. | `test_llm_outage_is_a_clean_503`, `test_health`, CI Docker (healthcheck) |
