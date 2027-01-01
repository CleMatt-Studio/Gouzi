# Entités et événement de Gouzi

Ces noms sont définitifs : une fois livrés, ils ne changent plus. Ils ne dépendent pas de la langue de Home Assistant.

Aucune entité n'est exposée aux assistants (Alexa, Google, conversation), sauf si quelqu'un l'active.

## Capteurs

| Entité | État | Attributs |
| --- | --- | --- |
| `sensor.gouzi_age` | Âge en jours | `baby_name`, `birth_date`, `parents` ; `sleep_guide` : les repères de sommeil de chaque tranche d'âge, `total` et `nap`, minimum et maximum en minutes par 24 heures ; `sleep_guide_index` : la tranche d'âge du bébé, à partir de 0 |
| `sensor.gouzi_chrono` | `none`, `left`, `right` ou `paused` | saisie*, `side`, `elapsed_seconds`, `running_since` |
| `sensor.gouzi_cote_propose` | `left` ou `right` | |
| `sensor.gouzi_dernier_repas` | Heure de début du dernier repas | saisie* |
| `sensor.gouzi_derniere_couche` | Heure de la dernière couche | saisie* |
| `sensor.gouzi_repas_jour` | Repas du jour | `yesterday`, `breastfeedings`, `bottles`, `solids`, `to_check`, moyennes† |
| `sensor.gouzi_sein_jour` | Minutes au sein du jour, tétées terminées | `yesterday`, `left`, `right`, moyennes†, `week_left`, `week_right`, `month_left`, `month_right` |
| `sensor.gouzi_biberon_jour` | mL du jour | `yesterday`, moyennes† |
| `sensor.gouzi_couches_jour` | Couches du jour | `yesterday`, `pees`, `poops`, moyennes† |
| `sensor.gouzi_sommeil_jour` | Minutes de sommeil du jour, dodo en cours compris | `yesterday`, `night`, `nap`, moyennes†, `week_night`, `week_nap`, `month_night`, `month_nap` |
| `sensor.gouzi_dernier_bain` | Heure du dernier bain | saisie* |
| `sensor.gouzi_medicaments` | Heure de la dernière prise, tous médicaments confondus | `favorites` : pour chaque favori, `name`, `dose` et `last`, sa dernière prise* |
| `sensor.gouzi_prochaine_visite` | Date de la visite d'aujourd'hui, ou de la prochaine | saisie* |
| `sensor.gouzi_temperature` | Dernière température, en °C | saisie*, `text`, `fever` à partir de 38 °C |
| `sensor.gouzi_poids` | Dernier poids, en kg | saisie*, `text` |
| `sensor.gouzi_taille` | Dernière taille, en cm | saisie*, `text` |
| `sensor.gouzi_perimetre_cranien` | Dernier périmètre crânien, en cm | saisie*, `text` |
| `sensor.gouzi_resume_nuit` | Minutes de sommeil de la dernière nuit finie | `started_at`, `ended_at`, `breastfeedings`, `breast_minutes`, `bottles`, `bottle_ml`, `diapers`, `longest_sleep`, `wakings`, `empty`, `morning` ; moyennes des 7 dernières nuits : `week_sleep`, `week_longest_sleep`, `week_wakings`, `week_breast_minutes`, `week_bottle_ml` |
| `sensor.gouzi_journal` | Type de la dernière saisie | `entries` : les 20 dernières saisies* ; `relay` : pour chaque compte, `count` et `text`, ce que les autres ont noté depuis sa dernière saisie ; `timeline` : la frise des dernières 24 heures, début et fin en secondes pour `meals`, `sleep` et `diapers` ; `to_check` : nombre de durées à vérifier, tous jours confondus |

Moyennes† : `week_days`, `week_total`, `week_average`, puis `month_days`, `month_total`, `month_average`. Elles portent sur les 7 et les 30 derniers jours, sans aujourd'hui, qui n'est pas fini. Les jours où rien n'a été noté ne comptent pas : `week_days` et `month_days` disent combien de jours ont servi. Les autres attributs `week_…` et `month_…` sont des moyennes par jour.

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
| `switch.gouzi_tummy_time_termine_dodo` | Un tummy time termine le dodo en cours |
| `switch.gouzi_afficher_tetee`, `switch.gouzi_afficher_biberon`, `switch.gouzi_afficher_couches`, `switch.gouzi_afficher_sommeil`, `switch.gouzi_afficher_vitamine_d` | Données affichées sur le dashboard |
| `switch.gouzi_diversification` | Bouton « Repas solide » dans Saisir. Désactivé au départ |
| `switch.gouzi_afficher_bain`, `switch.gouzi_afficher_tummy_time`, `switch.gouzi_afficher_medicaments`, `switch.gouzi_afficher_mesures`, `switch.gouzi_afficher_visites` | Données affichées dans la vue Soins |
| `switch.gouzi_afficher_notes` | Bouton « Note » dans Saisir |
| `switch.gouzi_afficher_soins`, `switch.gouzi_afficher_journal`, `switch.gouzi_afficher_synthese` | Vues affichées |
| `switch.gouzi_afficher_relais`, `switch.gouzi_afficher_resume_nuit` | Cartes affichées |

Le nom du bébé, sa date de naissance, fille ou garçon et les comptes des parents se changent avec l'action `gouzi.identite`, les médicaments favoris avec `gouzi.medicaments_favoris` et les médecins favoris avec `gouzi.medecins_favoris`. Ce ne sont pas des entités, car leur état irait dans l'historique de Home Assistant.

## Calendrier

`calendar.gouzi_journal` contient toutes les saisies, en lecture seule. Son état indique le chrono en cours.

`calendar.gouzi_repas`, `calendar.gouzi_couches`, `calendar.gouzi_sommeil` et `calendar.gouzi_suivi` contiennent chacun une partie du journal. Ils donnent ses couleurs au journal du dashboard et sont masqués ailleurs dans Home Assistant.

## Statistiques

Les graphiques lisent ces courbes, une valeur par jour. Gouzi les calcule depuis sa base et les écrit dans les statistiques à long terme de Home Assistant. Une saisie ajoutée, corrigée ou supprimée met la courbe à jour, même des mois après.

| Courbe | Valeur du jour |
| --- | --- |
| `gouzi:repas` | Nombre de repas |
| `gouzi:sein_gauche`, `gouzi:sein_droit` | Minutes au sein, par côté |
| `gouzi:biberon` | mL bus |
| `gouzi:couches`, `gouzi:pipis`, `gouzi:cacas` | Nombre de couches, de pipis et de cacas |
| `gouzi:sommeil_nuit`, `gouzi:siestes` | Heures de sommeil du jour, de minuit à minuit |
| `gouzi:nuit_sommeil`, `gouzi:nuit_affilee`, `gouzi:nuit_reveils`, `gouzi:nuit_sein`, `gouzi:nuit_biberon` | La nuit qui se termine ce jour-là |
| `gouzi:temperature` | La plus haute du jour, en °C |
| `gouzi:poids`, `gouzi:taille`, `gouzi:perimetre_cranien` | La dernière mesure connue |

## Courbes de référence

Gouzi ne livre aucune courbe de référence, car leurs valeurs appartiennent à leurs auteurs. Il lit celles que vous rangez dans le dossier de configuration de Home Assistant, sans jamais les envoyer ailleurs : `gouzi-courbes-filles.json` et `gouzi-courbes-garcons.json`. Sans fichier, ou sans « Fille ou garçon », la courbe du bébé s'affiche seule.

Le fichier contient `ages_mois`, une liste d'âges en mois, puis une valeur par âge pour chaque ligne :

| Clé | Lignes |
| --- | --- |
| `poids_kg` | `3`, `50` et `97` : les percentiles |
| `taille_cm`, `perimetre_cranien_cm` | `-2`, `M` et `+2` : la moyenne et les écarts-types |

Une mesure absente ou incomplète est laissée de côté.

## PDF

`/api/gouzi/pdf/visit`, `/api/gouzi/pdf/visit/<entry_id>`, `/api/gouzi/pdf/album` et `/api/gouzi/pdf/album/year` préparent les PDF, pour les parents et les administrateurs seulement. Rien n'est gardé sur le disque.

## Saisie*

`entry_id`, `type`, `title`, `summary`, `author`, `icon`, `started_at`, `ended_at`, `needs_check`, `value`.

Le nom du bébé, la date de naissance, les auteurs, les médicaments, les médecins et les textes restent hors de l'historique de Home Assistant. Le texte des notes n'est dans aucune entité ; on le lit dans le calendrier.

## Événement `gouzi_change`

Émis à chaque changement : `action` (`created`, `updated`, `deleted`, `restored`), `tap_id`, `entry_id`, `type`, `subtype`, `started_at`, `ended_at`, `left_seconds`, `right_seconds`, `value`, `unit`, `details`, `starred`, `author_id`, `source`. Le texte des notes, le nom des médicaments, celui des aliments et celui des médecins n'y sont jamais.
