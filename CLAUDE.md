# Gouzi : consignes pour Claude Code

Intégration Home Assistant personnalisée (`custom_components/gouzi`) pour suivre un nouveau-né. L'interface est un dashboard HA (Bubble Card) qui lit les entités et appelle les actions de l'intégration.

**`docs/SPECIFICATION.md` fait foi pour le fonctionnel, ce fichier pour la technique. Les lire avant toute tâche.** En cas de doute sur un comportement, demander plutôt que deviner.

Avant tout travail, charger le skill `home-assistant-best-practices` (https://github.com/homeassistant-ai/skills).

## Contexte

- Home Assistant OS **2026.12** au minimum. Interface en français et en anglais.
- Deux parents et une tierce personne sans droits administrateur, chacun sur son téléphone.
- Usage réel, souvent la nuit, d'une main : **la fiabilité des données passe avant tout le reste.**
- Distribution par le Marketplace de HA (dépôt personnalisé, `hacs.json`). Pas d'app HA séparée.

## Stack et conventions

- **Python 3.14.2 ou plus**, asynchrone, typage complet.
- `config_flow` pour l'installation seulement. Les réglages se modifient ensuite par des entités, sans droits administrateur.
- `ConfigEntry.runtime_data`, `has_entity_name = True`, `translation_key`, `unique_id` stables, un appareil « Gouzi ».
- Actions décrites dans `services.yaml` et traduites. Schémas **`probatio`** (et non `voluptuous`). Erreurs `ServiceValidationError` traduites.
- Aucune lecture ou écriture bloquante dans la boucle d'événements : tout accès SQLite passe par `hass.async_add_executor_job`.
- **Aucune dépendance externe** (`requirements: []`) et **aucun appel réseau**.
- Identifiants de code en anglais ; textes visibles dans `translations/fr.json` et `translations/en.json` ; commentaires et docstrings en français.
- Une seule carte sur mesure, pour les formulaires, livrée avec l'intégration. Tout le reste est en Bubble Card.

## Données : règles non négociables

1. Base SQLite unique, `<config>/gouzi.db`, conservée **sans limite de temps**. Seule la corbeille est purgée, après 10 jours.
2. Horodatages stockés en UTC. Les calculs par jour et par nuit sont justes aux changements d'heure et à cheval sur minuit.
3. Schéma versionné (`PRAGMA user_version`), migrations testées, copie automatique avant chaque migration. Une base plus récente que le code est refusée sans y toucher.
4. Jamais de suppression silencieuse. Chaque changement émet `gouzi_change`, sans le texte des notes.
5. Les chronos en cours sont en base et survivent à un redémarrage.
6. Chaque saisie garde son auteur (`context.user_id`) et son origine (dashboard, bouton, automatisation).
7. Les chiffres, la frise et les graphiques sont calculés depuis `gouzi.db`, jamais depuis l'historique de HA.
8. Le calendrier est en lecture seule : HA n'indique pas à l'intégration qui modifie un événement.
9. `async_pre_backup` prépare une copie propre de la base, sans bloquer les saisies.
10. **Gouzi contrôle les droits dans chaque action.** Cacher un bouton dans HA ne protège rien.
11. Notes et prénoms ne vont ni dans les journaux techniques ni dans l'historique de HA (`_unrecorded_attributes`).

## Entités

Peu nombreuses, préfixe `gouzi_`, listées dans `docs/ENTITIES.md`. Une fois livrées, elles ne sont plus renommées.

## Tests

- `pytest` avec **`pytest-homeassistant`**, l'outil officiel, dans la même version que HA. Ne pas installer `pytest-homeassistant-custom-component`, abandonné.
- La carte des formulaires se teste dans un navigateur : `npm ci`, puis `npm test`, dans `tests/carte`.
- Tout passe avant chaque commit : `ruff check`, `ruff format --check`, `mypy`, `pytest`. Hassfest tourne sur GitHub.
- Couverture visée : 90 % ou plus.
- Scénarios obligatoires : redémarrage pendant un chrono, minuit, changements d'heure, appuis simultanés, droits, annulation, migration, sauvegarde et restauration.

## Façon de travailler

- Une étape = une branche et une pull request, avec un résumé en français simple, lisible sans être développeur.
- Personne ne pousse sur `main`.
- Tenir à jour `CHANGELOG.md` et `docs/ENTITIES.md`.
- Ne jamais commiter de données personnelles : ni base, ni export, ni vrai prénom, même dans les tests.
- Si une exigence semble impossible ou risquée côté HA, le signaler avec une alternative.
