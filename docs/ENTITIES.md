# Entités et événement de Gouzi

Ces noms sont définitifs : une fois livrés, ils ne changent plus. Ils ne dépendent pas de la langue de Home Assistant.

Aucune entité n'est exposée aux assistants (Alexa, Google, conversation), sauf si quelqu'un l'active.

## Capteurs

| Entité | État | Attributs |
| --- | --- | --- |
| `sensor.gouzi_age` | Âge en jours | `baby_name`, `birth_date`, `parents` |
| `sensor.gouzi_chrono` | `none`, `left`, `right` ou `paused` | saisie*, `side`, `elapsed_seconds`, `running_since` |
| `sensor.gouzi_cote_propose` | `left` ou `right` | |
| `sensor.gouzi_dernier_repas` | Heure de début du dernier repas | saisie* |
| `sensor.gouzi_derniere_couche` | Heure de la dernière couche | saisie* |
| `sensor.gouzi_repas_jour` | Repas du jour | `yesterday`, `breastfeedings`, `bottles`, `to_check` |
| `sensor.gouzi_sein_jour` | Minutes au sein du jour, tétées terminées | `yesterday` |
| `sensor.gouzi_biberon_jour` | mL du jour | `yesterday` |
| `sensor.gouzi_couches_jour` | Couches du jour | `yesterday`, `pees`, `poops` |
| `sensor.gouzi_sommeil_jour` | Minutes de sommeil du jour, dodo en cours compris | `yesterday`, `night`, `nap` |
| `sensor.gouzi_journal` | Type de la dernière saisie | `entries` : les 20 dernières saisies* |

Le chrono affiché vaut `elapsed_seconds`, plus le temps écoulé depuis `running_since`.

## Capteurs oui/non

| Entité | Activé quand | Attributs |
| --- | --- | --- |
| `binary_sensor.gouzi_dort` | Un dodo est en cours | saisie*, `since` |
| `binary_sensor.gouzi_vitamine_d` | La vitamine D a été donnée aujourd'hui | saisie* de la dernière prise |
| `binary_sensor.gouzi_annulation_possible` | Quelqu'un a appuyé il y a moins de 10 secondes | `taps` : pour chaque compte, `tap_id`, `entry_id` et `label` |

## Réglages

Ils valent pour tout le monde. Seuls les parents et les administrateurs peuvent les changer.

| Entité | Réglage |
| --- | --- |
| `number.gouzi_biberon_1`, `number.gouzi_biberon_2`, `number.gouzi_biberon_3`, `number.gouzi_biberon_4` | Quantités proposées en un appui, en mL |
| `time.gouzi_nuit_debut`, `time.gouzi_nuit_fin` | Plage de nuit, pour les prochains sommeils |
| `switch.gouzi_tetee_termine_dodo` | Une tétée termine le dodo en cours |
| `switch.gouzi_afficher_tetee`, `switch.gouzi_afficher_biberon`, `switch.gouzi_afficher_couches`, `switch.gouzi_afficher_sommeil`, `switch.gouzi_afficher_vitamine_d` | Données affichées sur le dashboard |
| `switch.gouzi_afficher_journal`, `switch.gouzi_afficher_synthese` | Vues affichées |

Le nom du bébé, sa date de naissance et les comptes des parents se changent avec l'action `gouzi.identite`. Ce ne sont pas des entités, car leur état irait dans l'historique de Home Assistant.

## Calendrier

`calendar.gouzi_journal` contient toutes les saisies, en lecture seule. Son état indique le chrono en cours.

## Saisie*

`entry_id`, `type`, `title`, `summary`, `author`, `icon`, `started_at`, `ended_at`, `needs_check`.

Le nom du bébé, la date de naissance, les auteurs et les textes restent hors de l'historique de Home Assistant. Le texte des notes n'est dans aucune entité ; on le lit dans le calendrier.

## Événement `gouzi_change`

Émis à chaque changement : `action` (`created`, `updated`, `deleted`, `restored`), `tap_id`, `entry_id`, `type`, `subtype`, `started_at`, `ended_at`, `left_seconds`, `right_seconds`, `value`, `unit`, `details`, `starred`, `author_id`, `source`. Le texte des notes n'y est jamais.
