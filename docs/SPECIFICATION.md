# Gouzi : spécification

Gouzi est une intégration Home Assistant (HA) autonome pour suivre un bébé : repas, couches, sommeil, soins et mesures. Tout est stocké à la maison, dans une seule base conservée sans limite de temps.

Trois principes guident les choix : simple à l’usage, adaptable dans le temps, robuste et local. Les règles marquées ◇ sont des choix par défaut, faciles à revoir à l’usage.

## Principe

1. Un appui sur le dashboard « Bébé », ou sur le bouton physique, appelle une action de Gouzi.
2. Gouzi l’enregistre dans sa base, `gouzi.db`, dans le dossier de configuration de HA.
3. Gouzi met à jour ses entités, et tous les téléphones affichent le changement.

Pas d’app HA séparée (ex add-on), aucun appel réseau, aucune dépendance externe. L’historique d’un autre outil de suivi n’est pas importé.

## Règles d’ergonomie

- **Un appui = une saisie.** Chaque bouton enregistre la valeur la plus courante. Les détails sont facultatifs et s’ajoutent après.
- **« Annuler » à la place des confirmations.** Un bandeau reste 10 secondes, seulement chez la personne qui a saisi. Il vise cette saisie précise.
- **L’annulation reste possible 10 minutes** depuis l’action `annuler`. Ensuite, on passe par le journal.
- **Annuler une fin de chrono relance le chrono**, sans effacer la tétée ou le dodo.

## Personnes et droits

Gouzi contrôle lui-même les droits à chaque action, car cacher un bouton dans HA ne protège rien. Aucune action ne demande d’être administrateur de HA.

|  | Papa et Maman | Tierce personne ◇ |
| --- | --- | --- |
| Saisir et consulter | Oui | Oui |
| Corriger, supprimer | Tout | Ses propres saisies |
| Réglages, export, corbeille | Oui | Non, roue dentée cachée |

Chaque saisie garde son auteur et son origine : dashboard, bouton physique ou automatisation. Avec le bouton physique, l’auteur affiché est « Bouton », car HA ne sait pas qui a appuyé.

## Ce qu’on enregistre

| Domaine | En un appui | Détails facultatifs | Livraison |
| --- | --- | --- | --- |
| **Tétée** | Démarrer du côté proposé, changer de côté, pause, reprise, fin | Durées par côté, note | 1.0 |
| **Biberon** | Quatre quantités réglables (60, 90, 120, 150 ml par défaut), puis − et + 10 ml pour noter la quantité bue (1.1) | Autre quantité, note | 1.0 |
| **Couches** | Pipi, Caca, Mixte, Change | Couleur (dont « blanche ou grise », 1.3) et consistance, quantité de pipi, irritation, note | 1.0 |
| **Sommeil** | Dodo, Réveil | Correction nuit ou sieste, note | 1.0 |
| **Médicament** | Donnée aujourd’hui | Note | 1.0 |
| **Soins** | Bain, cordon (jusqu’à « cordon tombé »), tummy time (chrono) | Vaccin, note | 1.1 |
| **Médicaments** | Favoris, avec nom et dose | Autre médicament, note | 1.1 |
| **Mesures** | Aucun, il faut saisir la valeur | Température, poids, taille, périmètre crânien, note | 1.1 |
| **Notes** | Aucun, il faut écrire le texte | Cases « Souvenir », pour l’album en PDF, et « Question », pour la prochaine visite (1.3) | 1.1 |
| **Visite chez le médecin** | Médecin favori, puis la date, passée ou à venir | Autre médecin (fonction et nom), note | 1.3 |
| **Repas solide** | Un appui, si la diversification est activée | Aliment, premier goût, réaction, note | 1.2 |

Le côté proposé est l’inverse du côté de fin de la dernière tétée. La **saisie après coup** existe pour chaque type dès sa livraison : heure de début, durée, et durées par côté pour une tétée.

## Règles de calcul

| Cas | Règle |
| --- | --- |
| Deux démarrages de la même tétée | Un seul chrono par type. Le second appui affiche celui en cours. |
| Double appui involontaire | La même saisie, par la même personne, en moins de 3 secondes, est ignorée. |
| Chrono oublié | Après 1 h 30 de tétée ou 14 h de sommeil : « à vérifier », hors des moyennes. Rien n’est effacé. Un bouton, dans Synthèse et Journal, ouvre la saisie, ou la liste s’il y en a plusieurs. |
| Tétée démarrée pendant un dodo | Le dodo se termine. « Annuler » rétablit les deux. Désactivable dans les réglages. |
| Dodo démarré pendant une tétée ou un tummy time | Le dodo termine tout autre chrono. Une tétée en pause s’arrête au début de la pause. « Annuler » les rétablit. |
| Chrono démarré en retard | « +5 min » recule son début à chaque appui, pendant la première demi-heure. Ce qu’il a terminé en démarrant s’arrête plus tôt aussi. |
| Tummy time démarré pendant un dodo | Même règle : le dodo se termine, « Annuler » rétablit les deux. Désactivable dans les réglages. |
| Visite à venir | Seul type de saisie accepté dans le futur, deux ans au plus. Elle n’apparaît dans le journal qu’une fois passée. |
| Nuit ou sieste | Nuit si la plus grande partie du sommeil tombe dans la plage de nuit (19 h à 7 h par défaut). |
| Dodo en cours | Classé provisoirement selon l’heure de début, puis définitivement au réveil. |
| Sommeil à cheval sur minuit | La durée est répartie entre les deux jours. |
| Tétée à cheval sur minuit | Elle compte pour le jour où elle commence. |
| Biberon pas fini | Seule la quantité bue est gardée. On la corrige avec − et + pendant 3 heures, puis dans le journal. |
| Cordon tombé | Le bouton du cordon disparaît. Supprimer la saisie, depuis les réglages, le ramène. |
| Couche « Mixte » | Une couche, un pipi, un caca. |
| Couche « Change » | Une couche, sans pipi ni caca. |
| Tétée puis biberon de complément | Deux repas. ◇ |
| Médicament ou vitamine D déjà donné | Le bouton montre l’heure et l’auteur de la dernière prise. Gouzi ne conseille jamais de dose. |
| Température | Repère visuel « fièvre » à partir de 38 °C. Ce n’est pas un avis médical. |

Les calculs par jour et par nuit restent justes aux changements d’heure de mars et d’octobre.

## Dashboard

Le dashboard « Bébé » est en Bubble Card.

- **Saisir :** derniers états, tétée, biberon, couches, sommeil, note, vitamine D. Le relais entre parents s’y ajoute en 1.1.
- **Soins :** bain, cordon, tummy time, médicaments, mesures et visites chez le médecin.
- **Retour à l’accueil :** la petite maison, tout à gauche dans la barre du haut, ouvre le dashboard par défaut de chaque compte.
- **Flèche « retour » :** depuis n’importe quelle page, elle mène à Saisir.
- **Journal :** les dernières saisies, puis les jours plus anciens dans un calendrier en lecture seule. Deux flèches passent d’un jour à l’autre, et fermer une saisie ramène au jour d’où l’on vient.
- **Synthèse :** chiffres du jour en 1.0, résumé de la nuit en 1.1, le reste en 1.2.
- **Réglages :** ouverts par la roue dentée.
- **Modifiable :** c’est un dashboard ordinaire de HA. Une mise à jour de Gouzi n’écrase jamais une modification.
- **Secours :** une vue simple en cartes natives, au cas où une mise à jour casserait Bubble Card. ◇

**Une seule carte sur mesure**, livrée avec l’intégration, sert aux formulaires : Détails, Modifier, Saisie après coup, note et mesure. Chaque téléphone y garde sa propre saisie jusqu’à la validation.

## Synthèses

| Synthèse | Contenu | Livraison |
| --- | --- | --- |
| Chiffres du jour | Repas, temps au sein, ml, couches, sommeil, comparés à hier | 1.0 |
| Relais entre parents | Ce que les autres ont noté depuis ta dernière saisie, sur 24 heures au plus. La carte est cachée quand il n’y a rien | 1.1 |
| Résumé de la nuit | Tétées, biberons, couches, plus long sommeil, réveils. En haut de Saisir jusqu’à midi, toute la journée dans Synthèse | 1.1 |
| Frise 24 h | Sommeils, tétées et couches sur une ligne de temps | 1.2 |
| Graphiques | Au toucher de chaque donnée chiffrée, avec la carte Statistics Graph Chart Card du Marketplace | 1.2 |
| Semaine et mois | Totaux et moyennes par jour, sans aujourd’hui ni les jours où rien n’a été noté | 1.2 |
| Nuit et siestes, gauche et droit | Répartitions | 1.2 |
| Repères de sommeil | Sommeil total et siestes à l’âge du bébé, sous le sommeil du jour. Le toucher ouvre le tableau de la naissance à 5 ans. À titre indicatif : ni alerte, ni jauge, ni jugement | 1.3.2 |

Tout est calculé depuis `gouzi.db`, jamais depuis l’historique de HA. Une correction met donc à jour les chiffres passés. Les graphiques couvrent aussi les saisies faites depuis le premier jour.

## Courbes de croissance

Toucher une mesure ouvre la courbe selon l’âge. Les courbes de référence françaises ne sont pas libres : elles ne sont **jamais** dans le dépôt ni dans une version publiée. Gouzi les lit dans un fichier privé, rangé dans la configuration de HA. Sans ce fichier, ou sans « Fille ou garçon », seule la courbe du bébé s’affiche.

## PDF

Les deux PDF sont réservés aux parents, dessinés sur place, sans appel réseau, et Gouzi n’en garde pas de copie.

- **Résumé pour la visite médicale :** les questions notées depuis la dernière visite, un graphique des 15 derniers jours, les moyennes sur 15 jours et depuis la visite, la fièvre, les médicaments et la vitamine D donnés. Rien de ce qui est déjà dans le carnet de santé : ni poids, ni taille, ni courbes. Gouzi ne dit jamais ce qui est normal ou non.
- **Souvenir :** un livre au format A5. Pour chaque mois, les notes cochées « Souvenir » à gauche et les chiffres du mois à droite. Il faut une date de naissance.

## Réglages

La vue Réglages modifie les valeurs, et Gouzi les garde. Elles valent pour tout le monde. La fenêtre de configuration de HA ne sert qu’à l’installation : nom, date de naissance, qui est Papa et qui est Maman.

- **Bébé :** nom ou surnom, date de naissance, fille ou garçon (facultatif, pour les courbes de référence).
- **Qui est qui :** Papa, Maman ou Autre pour chaque compte HA.
- **Biberon :** les quatre quantités.
- **Nuit :** début et fin de la plage.
- **Tétée pendant un dodo :** terminer le dodo ou non.
- **Médicaments favoris :** six au plus, nom et dose.
- **Tummy time pendant un dodo :** terminer le dodo ou non.
- **Médecins favoris :** six au plus, fonction et nom.
- **Diversification :** ajoute « Repas solide » (1.2).
- **Vues et données affichées :** un interrupteur pour chacune. Masquer retire les boutons et les chiffres, jamais les saisies passées. Saisir reste toujours visible.

## Données

### Conservation

- **Aucune limite de temps.** Gouzi ne purge jamais les saisies. La limite de 10 jours par défaut ne concerne que l’historique de HA.
- **Corbeille :** une saisie supprimée reste récupérable 10 jours, puis elle est effacée.
- **Désinstallation :** retirer l’intégration ne supprime pas `gouzi.db`. ◇

### Contenu

- Une table des saisies : type, début, fin, durées par côté, valeur, détails, note, ⭐, auteur, origine, dates de création et de modification.
- Un identifiant de bébé dès le départ, même si la v1 n’en gère qu’un. La v2 permettra d’ajouter un autre bébé, avec son propre identifiant.
- Les chronos en cours sont dans la base et survivent à un redémarrage.
- Les heures sont stockées en temps universel et affichées à l’heure locale.
- Le format de la base est numéroté. Une copie est faite avant chaque évolution. Si une saisie manquait après l’évolution, elle est annulée et l’ancienne base reste en place. Chaque version est essayée sur de vraies bases des versions précédentes.

### Ajouter un type de saisie

Un catalogue unique décrit chaque type : nom, icône, champs, chrono ou non. Ajouter le tire-lait revient à compléter ce catalogue, sans transformer les données existantes.

## Local, accès distant et sauvegardes

- **À la maison :** l’usage quotidien ne dépend d’aucun service en ligne.
- **Dehors :** l’accès passe par celui de Home Assistant. Il faut Internet à la maison et sur le téléphone. Sans réseau, on utilise la saisie après coup.
- **Sauvegardes :** `gouzi.db` est inclus dans celles de HA. Gouzi en prépare une copie propre juste avant, sans bloquer les saisies, avec le [mécanisme prévu par HA](https://developers.home-assistant.io/docs/core/platform/backup).
- **Copie des sauvegardes :** à prévoir sur un autre appareil que celui de Home Assistant.
- **Restauration :** à essayer pour de vrai avant de compter sur Gouzi.
- **Export :** une action produit un JSON complet et un CSV, lisibles sans Gouzi. Depuis la 1.3, un PDF « souvenir » joliment mis en page.
- **Vie privée :** notes et prénoms ne vont ni dans les journaux techniques ni dans l’historique de HA. Les entités ne sont pas exposées aux assistants en ligne.

## Contrat avec Home Assistant

Les noms exacts seront figés dans `docs/ENTITIES.md` pendant le développement. Ensuite, ils ne changent plus.

- **Entités :** peu nombreuses, seulement ce que le dashboard ou une automatisation utilise. Préfixe `gouzi_`.
- **Actions :** `enregistrer`, `enregistrer_apres_coup`, `modifier`, `ajuster`, `supprimer`, `restaurer`, `annuler`, `exporter`, `retablir_dashboard`, et pour les chronos `demarrer`, `pause`, `reprendre`, `changer_cote`, `avancer_debut`, `terminer`, `abandonner`.
- **Événement :** `gouzi_change` à chaque création, modification ou suppression, sans le texte des notes.
- **Bouton physique :** une automatisation HA, dans une version ultérieure.

## Qualité et installation

- Python 3.14.2 ou plus, comme HA 2026.12. Schémas avec `probatio`.
- Tests automatiques avant chaque livraison, sur la version stable de HA et sur la bêta du mois.
- Cas de test obligatoires : redémarrage pendant un chrono, minuit, changements d’heure, appuis simultanés, droits, annulation, évolution de la base, sauvegarde et restauration.
- Installation depuis le Marketplace de HA, ou par copie des fichiers.
- Le logo est livré dans l’intégration.

## Livraisons

| Livraison | Objectif | Prête quand |
| --- | --- | --- |
| **1.0 : l’essentiel** | Remplacer les saisies de tous les jours | Quelques jours d’essai sans perte, et une restauration réussie |
| **1.1 : le suivi** | Soins, médicaments, mesures, notes, relais, résumé de la nuit, quantité bue | Gouzi suffit pour tout le suivi quotidien |
| **1.2 : le recul** | Frise, graphiques, semaines et mois, diversification | Chaque chiffre du dashboard ouvre son graphique |
| **1.3 : le partage** | PDF souvenir, résumé pour la visite médicale, visites, questions, courbes selon l’âge | Les deux PDF se téléchargent depuis les téléphones des deux parents |

**v2, selon les envies :** ajout d’un autre bébé, veilleuse pendant les tétées de nuit, import des visites depuis un calendrier.

**Hors périmètre :** photos, contractions, rappels et notifications, IA et prédictions, fournitures, checklist, tire-lait, objectifs, commande vocale, widgets.
