# Journal des versions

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
