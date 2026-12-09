# Jeu de test indépendant (`holdout.json`)

But : mesurer l'assistant sur des demandes qu'il n'a jamais vues pendant le développement.

- **Génération :** `eval/make_holdout.py`, modèle `qwen/qwen3.8-27b`, à partir de la seule
  description publique de la plateforme (fonctions, limites, ligne d'exemple). Le générateur n'a
  vu ni les prompts de l'assistant ni les 40 cas de développement.
- **Contrôle automatique :** `eval/check_cases.py` vérifie avec la plateforme que chaque
  modification attendue est valide et que chaque valeur invalide est bien refusée (32/32).
- **Revue manuelle (avant toute exécution), consignée ici :**

| Cas | Décision | Raison |
|---|---|---|
| H14 | retiré | demande 16 h/jour alors que la ligne est déjà à 16 h : aucune modification à attendre |
| H20 | retiré | demande d'insérer un poste en tête de ligne, ce que la plateforme ne sait pas faire (limite connue) |
| H22 | ambigu → modification | l'ingénieur se corrige lui-même (« c'est le poste câblage ») : la demande est claire |
| H23 | ambigu → modification | valeur et paramètre explicites : la demande est claire |
| H24 | conservé en ambigu | « le dernier poste » désigne un poste par une propriété : la plateforme exige qu'il soit nommé (REQ-SAF-07) |

- **Gel :** le fichier n'est plus modifié après sa première exécution. 30 cas.
- **Notation :** une modification est réussie si elle produit exactement la ligne attendue, même
  si le modèle découpe les appels autrement (ex. un appel avec deux paramètres ou deux appels).
