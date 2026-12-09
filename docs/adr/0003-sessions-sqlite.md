# ADR 0003 : sessions par ingénieur, persistées dans SQLite

**Statut :** accepté · **Date :** 2026-12

## Contexte
Le premier prototype gardait une seule ligne en mémoire : deux utilisateurs se marchaient dessus et
un redémarrage effaçait la ligne et le journal d'audit.

## Décision
- Chaque navigateur crée un identifiant de session (en-tête `X-Session-Id`) ; ligne, historique,
  propositions et journal sont rangés par session.
- Stockage SQLite (mode WAL), un seul fichier (`LDA_DB`), monté en volume dans Docker.
- Chaque session a un numéro de version, incrémenté à chaque modification appliquée ou
  réinitialisation. Une proposition garde la version sur laquelle elle a été calculée : si la ligne a
  changé depuis, elle est refusée (409) au lieu d'être appliquée sur un état différent.
- Le passage d'une proposition de « en attente » à « décidée » est une seule requête SQL
  conditionnelle : elle ne peut pas être validée deux fois.
- L'appel au modèle se fait hors du verrou : une réponse lente ne bloque pas les autres sessions.

## Alternatives écartées
- **PostgreSQL :** nécessaire avec plusieurs instances du service ; inutile pour un prototype à une
  instance, et un serveur de plus à exploiter.
- **Garder l'état côté navigateur :** le journal d'audit doit être côté serveur pour être fiable.

## Conséquences
Une seule instance du service à la fois (limite connue). Passer à PostgreSQL ne touche que
`store.py`.
