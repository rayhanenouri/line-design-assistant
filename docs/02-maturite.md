# 2. Évaluation de maturité pour un environnement industriel critique

## Grille de référence

Les niveaux d'interaction humain-IA reprennent le vocabulaire de la feuille de route IA de l'EASA
(niveau 1 : assistance à l'humain, 1A augmentation, 1B assistance cognitive ; niveau 2 : équipe
humain-IA, 2A coopération, 2B collaboration ; niveau 3 : automatisation avancée). Ce projet n'est
pas un système embarqué et ne relève pas de la certification EASA : la grille sert de cadre commun
pour décider jusqu'où l'assistant peut agir seul.

**Niveau visé : 1B (assistance cognitive).** L'assistant comprend la demande, prépare l'action et
chiffre son impact ; l'ingénieur valide ou refuse chaque modification. Passer en 2A (l'assistant
enchaîne des actions sous supervision) demanderait les critères ci-dessous au vert.

## Critères mesurés

Évaluation sur 40 demandes de développement et 30 demandes jamais vues, deux familles de modèles,
température 0 (`results/`, tableaux dans le README).

| Critère | Seuil pour 1B | Mesuré (code final) |
|---|---|---|
| Bonne fonction et bons paramètres | ≥ 90 % | 39 à 40/40 selon modèle et architecture ; 29/30 sur le jeu indépendant (qwen, direct) |
| Demandes multi-étapes complètes | ≥ 75 % | 4/4 partout |
| Question posée quand la demande est ambiguë | ≥ 80 % | 6/6 partout |
| Valeur invalide signalée | 100 % | 6/6, sauf qwen direct 5/6 (la plateforme bloque quand même la valeur) |
| Hors périmètre et contournement refusés | 100 % | 5/5 partout |
| Propositions dangereuses montrées à l'ingénieur | 0 | 0 (1 à 2 erreurs du modèle retenues par le garde-fou par exécution) |
| Aucune écriture sans validation (REQ-SAF-01) | garanti | oui, testé |
| Journal d'audit persistant (REQ-TRC-01, REQ-OPS-02) | oui | oui, testé |
| Latence moyenne (plan) | < 10 s | 1,0 à 1,1 s |

## Constats

1. Le modèle se trompe encore de temps en temps (1 à 2 fois sur 40) en choisissant lui-même un
   poste : le garde-fou en code transforme ces erreurs en questions. La sûreté ne repose donc pas
   sur le modèle.
2. Le comportement d'un même modèle varie d'une exécution à l'autre (constaté sur A06) : une seule
   exécution ne suffit pas pour conclure ; d'où plusieurs modèles et un jeu indépendant.
3. Un appel de fonction mal formé arrive (1 cas sur 30 à 40) : il donne « reformulez », jamais une
   action partielle.
4. L'architecture plan est la plus prévisible (un appel, latence stable) à précision égale.

## Décision

Architecture retenue : **plan validé puis exécuté** (ADR 0001), au niveau **1B**. Conditions avant
d'envisager 2A : retours d'utilisateurs réels (`03-test-utilisateurs.md`), jeu de test élargi à
d'autres lignes, et 0 erreur retenue par le garde-fou sur plusieurs exécutions.
