# Journal des versions

## 1.3.2

- Repères de sommeil, à titre indicatif : sous le sommeil du jour, « Synthèse » montre le sommeil total et le temps de sieste habituels à l'âge du bébé, par 24 heures.
- Toucher ce repère ouvre le tableau complet, de la naissance à 5 ans. L'âge du bébé y est en couleur. Sans date de naissance, le tableau reste consultable.
- Gouzi ne compare pas et n'alerte jamais : les besoins varient beaucoup d'un bébé à l'autre. Les sources sont citées sous le tableau.

## 1.3.1

- Un chrono lancé en retard se rattrape en un appui : « +5 min », sur la tétée, le dodo et le tummy time, pendant la première demi-heure. Ce qu'il avait terminé en démarrant s'arrête plus tôt lui aussi.
- Démarrer un dodo termine la tétée, le tummy time ou tout autre chrono en cours. « Annuler » les rétablit.
- « À vérifier » ouvre la saisie dont la durée paraît trop longue. S'il y en a plusieurs, il ouvre leur liste, et y revient après chaque correction. Le bouton est dans « Synthèse » et dans « Journal ».
- Correction : une durée à vérifier d'un jour passé restait hors des moyennes sans être signalée. Le bouton compte maintenant tous les jours.
- « Album souvenir en PDF » est en bas de « Synthèse », et non plus dans les réglages. Seuls les parents voient le bouton.
- Correction : le bas des pages restait parfois caché derrière la barre du bas. Une petite marge laisse toujours voir la dernière carte.

## 1.3.0

- **PDF souvenir** : un petit livre des premiers mois, avec les notes cochées « Souvenir » en face des chiffres de chaque mois. Il se prépare dès que la date de naissance est connue.
- **PDF « Résumé pour la visite médicale »** : les questions des parents, les 15 derniers jours en une page, les moyennes depuis la dernière visite, la fièvre et les médicaments donnés. Il ne contient ni le poids ni la taille, déjà dans le carnet de santé, et ne donne aucune interprétation.
- Les deux PDF sont dessinés par Gouzi, sans rien envoyer sur Internet et sans en garder de copie. Ils sont réservés aux parents.
- « Visite chez le médecin » dans « Soins », passée ou à venir. Jusqu'à six médecins favoris, avec leur fonction et leur nom, dans les réglages.
- Le bouton « Note » passe dans « Saisir ». Deux cases à cocher : « Souvenir », qui remplace « Moment important ⭐ », et « Question ». Les notes déjà marquées d'une étoile deviennent des souvenirs.
- Mesures : toucher le poids, la taille ou le périmètre crânien ouvre la courbe selon l'âge du bébé.
- Courbes de référence : Gouzi n'en contient pas. Il peut afficher celles d'un fichier rangé dans la configuration de Home Assistant, si « Fille ou garçon » est renseigné. Le format est décrit dans [`docs/ENTITIES.md`](docs/ENTITIES.md).
- Couleur de selles « blanche ou grise ».
- Démarrer un tummy time termine le dodo en cours. « Annuler » rétablit les deux. À désactiver dans les réglages si besoin.
- Jours précédents : une flèche de chaque côté de la date passe d'un jour à l'autre.
- Correction : fermer une saisie ouverte depuis un jour précédent ramène à ce jour, et non au journal.
- Une copie de la base est faite avant la mise à jour. Une fois en 1.3, la base ne s'ouvre plus avec Gouzi 1.2.

## 1.2.0

- Toucher un chiffre de « Synthèse » ouvre son graphique, sur 7 jours, 30 jours, 90 jours ou un an. Il couvre toutes les saisies depuis le premier jour, et suit chaque correction.
- **Nouvelle carte à installer depuis le Marketplace : Statistics Graph Chart Card.** Un message dans les réparations le rappelle si elle manque. Le reste de Gouzi fonctionne sans elle.
- Dans « Soins », toucher une mesure ouvre sa courbe. « Ajouter une mesure » en note une nouvelle.
- Frise des dernières 24 heures : sommeil, repas et couches.
- Moyennes et totaux de la semaine et du mois, sans compter aujourd'hui ni les jours où rien n'a été noté.
- Répartitions nuit et siestes, sein gauche et sein droit.
- Diversification : un bouton « Repas solide », à activer dans les réglages. Aliment, premier goût, réaction et note.
- La petite maison est tout à gauche dans la barre du haut.
- La flèche « retour » de chaque page mène toujours à « Saisir ».
- Correction : dans un biberon, toucher les mots « Quantité bue » retirait 10 ml.
- Une mise à jour est refusée si la moindre saisie manquait après coup. L'ancienne base reste alors intacte.
- Chaque version est essayée sur de vraies bases des versions précédentes, et la carte des formulaires dans un vrai navigateur.
- Une copie de la base est faite avant la mise à jour. Une fois en 1.2, la base ne s'ouvre plus avec Gouzi 1.1.

## 1.1.0

- Nouvelle vue « Soins » : bain, cordon, tummy time avec chrono, médicaments, vaccins, température, poids, taille, périmètre crânien et notes.
- Jusqu'à six médicaments favoris, donnés en un appui. Le bouton montre l'heure et l'auteur de la dernière prise.
- Repère « fièvre » à partir de 38 °C. Ce n'est pas un avis médical.
- Biberon : après l'appui, − et + corrigent la quantité bue par 10 ml.
- Relais : ce que les autres ont noté depuis votre dernière saisie, notes comprises. La carte disparaît quand il n'y a rien à lire.
- Résumé de la nuit, en haut de « Saisir » jusqu'à midi et toute la journée dans « Synthèse ».
- Une petite maison, dans la barre du haut, ouvre le dashboard d'accueil de chaque compte.
- Dans « Tout le journal », chaque point a la couleur de son domaine.
- Le dashboard « Bébé » se modifie dans Home Assistant, avec le crayon ou l'éditeur YAML.
- Une mise à jour de Gouzi n'écrase jamais un dashboard modifié. Elle signale la nouvelle version dans les réparations.
- Nouvelle action « Rétablir le dashboard », réservée aux parents. Elle garde une copie de la version remplacée.
- Une copie de la base est faite avant la mise à jour. Une fois en 1.1, la base ne s'ouvre plus avec Gouzi 1.0.

## 1.0.1

- Le guide d'installation décrit les étapes exactes dans le Marketplace. Le fonctionnement de Gouzi ne change pas.

## 1.0.0

- Gouzi s'installe depuis l'interface de Home Assistant : nom, date de naissance, comptes de Papa et de Maman.
- Logo clair et sombre, textes en français et en anglais.
- Base de données `gouzi.db`, conservée sans limite de temps, avec une corbeille de 10 jours.
- Une copie de sécurité est faite avant chaque évolution du format de la base.
- Une base abîmée ou trop récente est refusée avec un message clair, sans être modifiée.
- Actions pour enregistrer, enregistrer après coup, corriger, supprimer et restaurer une saisie.
- « Annuler » défait le dernier appui de la personne pendant 10 minutes.
- Les droits sont contrôlés à chaque action : la tierce personne ne change que ses propres saisies.
- Chaque changement est annoncé à Home Assistant, sans le texte des notes.
- Chronos de tétée et de sommeil : démarrer, pause, reprendre, changer de côté, terminer, abandonner.
- Une tétée termine le dodo en cours, et « Annuler » rétablit les deux.
- Nuit ou sieste est choisi automatiquement et reste corrigeable.
- Entités pour le dashboard : âge, tétée en cours, côté proposé, dernières saisies, chiffres du jour et de la veille, journal.
- Calendrier en lecture seule avec toutes les saisies.
- « Annuler » est proposé pendant 10 secondes, seulement à la personne qui a appuyé.
- Réglages modifiables sans droits administrateur : quantités de biberon, plage de nuit, tétée pendant un dodo, vues et données affichées.
- Nom du bébé, date de naissance et comptes des parents modifiables par les parents.
- Chaque sauvegarde de Home Assistant contient une copie propre de la base, utilisée automatiquement après une restauration.
- Export de toutes les saisies en JSON et en CSV.
- Carte « Gouzi » pour les formulaires, livrée avec l'intégration : détails, modifier, saisie après coup, jours précédents, corbeille, bébé et parents.
- Dashboard « Bébé » en Bubble Card, avec thème de jour et de nuit et une vue de secours en cartes natives. Gouzi l'installe et le met à jour tout seul, avec son thème.
