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
| `sensor.gouzi_dernier_bain` | Heure du dernier bain | saisie* |
| `sensor.gouzi_medicaments` | Heure de la dernière prise, tous médicaments confondus | `favorites` : pour chaque favori, `name`, `dose` et `last`, sa dernière prise* |
| `sensor.gouzi_temperature` | Dernière température, en °C | saisie*, `text`, `fever` à partir de 38 °C |
| `sensor.gouzi_poids` | Dernier poids, en kg | saisie*, `text` |
| `sensor.gouzi_taille` | Dernière taille, en cm | saisie*, `text` |
| `sensor.gouzi_perimetre_cranien` | Dernier périmètre crânien, en cm | saisie*, `text` |
| `sensor.gouzi_resume_nuit` | Minutes de sommeil de la dernière nuit finie | `started_at`, `ended_at`, `breastfeedings`, `breast_minutes`, `bottles`, `bottle_ml`, `diapers`, `longest_sleep`, `wakings`, `empty`, `morning` |
| `sensor.gouzi_journal` | Type de la dernière saisie | `entries` : les 20 dernières saisies* ; `relay` : pour chaque compte, `count` et `text`, ce que les autres ont noté depuis sa dernière saisie |

Le chrono affiché vaut `elapsed_seconds`, plus le temps écoulé depuis `running_since`.

## Capteurs oui/non

| Entité | Activé quand | Attributs |
| --- | --- | --- |
| `binary_sensor.gouzi_dort` | Un dodo est en cours | saisie*, `since` |
| `binary_sensor.gouzi_vitamine_d` | La vitamine D a été donnée aujourd'hui | saisie* de la dernière prise |
| `binary_sensor.gouzi_cordon` | Le cordon n'est pas encore tombé | saisie* du dernier soin, ou de « Cordon tombé » |
| `binary_sensor.gouzi_tummy_time` | Un tummy time est en cours | saisie*, `today` : minutes du jour |
| `binary_sensor.gouzi_annulation_possible` | Quelqu'un a appuyé il y a moins de 10 secondes | `taps` : pour chaque compte, `tap_id`, `entry_id` et `label` |

## Réglages

Ils valent pour tout le monde. Seuls les parents et les administrateurs peuvent les changer.

| Entité | Réglage |
| --- | --- |
| `number.gouzi_biberon_1`, `number.gouzi_biberon_2`, `number.gouzi_biberon_3`, `number.gouzi_biberon_4` | Quantités proposées en un appui, en mL |
| `time.gouzi_nuit_debut`, `time.gouzi_nuit_fin` | Plage de nuit, pour les prochains sommeils |
| `switch.gouzi_tetee_termine_dodo` | Une tétée termine le dodo en cours |
| `switch.gouzi_afficher_tetee`, `switch.gouzi_afficher_biberon`, `switch.gouzi_afficher_couches`, `switch.gouzi_afficher_sommeil`, `switch.gouzi_afficher_vitamine_d` | Données affichées sur le dashboard |
| `switch.gouzi_afficher_bain`, `switch.gouzi_afficher_tummy_time`, `switch.gouzi_afficher_medicaments`, `switch.gouzi_afficher_mesures`, `switch.gouzi_afficher_notes` | Données affichées dans la vue Soins |
| `switch.gouzi_afficher_soins`, `switch.gouzi_afficher_journal`, `switch.gouzi_afficher_synthese` | Vues affichées |
| `switch.gouzi_afficher_relais`, `switch.gouzi_afficher_resume_nuit` | Cartes affichées |

Le nom du bébé, sa date de naissance et les comptes des parents se changent avec l'action `gouzi.identite`, et les médicaments favoris avec `gouzi.medicaments_favoris`. Ce ne sont pas des entités, car leur état irait dans l'historique de Home Assistant.

## Calendrier

`calendar.gouzi_journal` contient toutes les saisies, en lecture seule. Son état indique le chrono en cours.

`calendar.gouzi_repas`, `calendar.gouzi_couches`, `calendar.gouzi_sommeil` et `calendar.gouzi_suivi` contiennent chacun une partie du journal. Ils donnent ses couleurs au journal du dashboard et sont masqués ailleurs dans Home Assistant.

## Saisie*

`entry_id`, `type`, `title`, `summary`, `author`, `icon`, `started_at`, `ended_at`, `needs_check`, `value`.

Le nom du bébé, la date de naissance, les auteurs, les médicaments et les textes restent hors de l'historique de Home Assistant. Le texte des notes n'est dans aucune entité ; on le lit dans le calendrier.

## Événement `gouzi_change`

Émis à chaque changement : `action` (`created`, `updated`, `deleted`, `restored`), `tap_id`, `entry_id`, `type`, `subtype`, `started_at`, `ended_at`, `left_seconds`, `right_seconds`, `value`, `unit`, `details`, `starred`, `author_id`, `source`. Le texte des notes et le nom des médicaments n'y sont jamais.
