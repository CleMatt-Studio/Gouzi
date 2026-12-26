# Gouzi

Intégration [Home Assistant](https://www.home-assistant.io/) pour suivre un nouveau-né : tétées chronométrées par côté, biberons, couches, sommeil. Les données restent chez vous, dans une base locale, sans limite de temps. L'interface est un dashboard Home Assistant.

*Gouzi* vient de « gouzi-gouzi », ce que disent les parents français pour faire sourire un bébé.

Gouzi suit les tétées, les biberons, les couches, le sommeil, les soins, les médicaments, les mesures, les visites chez le médecin et les notes. Chaque chiffre ouvre son graphique. Deux PDF se préparent en un appui : un résumé pour la visite médicale, et un livre souvenir.

- Le dashboard « Bébé » : [`dashboard/README.md`](dashboard/README.md)
- Les entités et l'événement, pour vos automatisations : [`docs/ENTITIES.md`](docs/ENTITIES.md)
- Ce que fait Gouzi : [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md)
- Les consignes techniques : [`CLAUDE.md`](CLAUDE.md)

## Avant de commencer

- Home Assistant 2026.12 ou plus récent, et un compte administrateur.
- [Bubble Card](https://github.com/Clooos/Bubble-Card) 3.4.3 ou plus récent, installée depuis le Marketplace.
- [Statistics Graph Chart Card](https://github.com/cataseven/Statistics-Graph-Chart-Card), pour les graphiques, installée depuis le Marketplace elle aussi.
- Un compte GitHub connecté au Marketplace. Home Assistant le demande pour ajouter un dépôt qui n'est pas dans son catalogue.
- Une sauvegarde de Home Assistant, par prudence.

## Installer Gouzi

Le Marketplace est le nom de HACS depuis qu'il est intégré à Home Assistant.

1. Ouvrez le **Marketplace** et touchez **Ajouter grâce à un lien**.
2. Collez `https://github.com/CleMatt-Studio/Gouzi`, puis touchez **Ajouter**.
3. Cherchez **Gouzi** dans la liste et ouvrez sa fiche.
4. Touchez **Installer**. Home Assistant rappelle qu'il ne vérifie pas les dépôts de la communauté. Touchez **Installer** une seconde fois pour confirmer.
5. La fenêtre **Bienvenue dans Gouzi** s'ouvre. Remplissez-la, puis touchez **Valider** :
   - le nom ou le surnom du bébé ;
   - sa date de naissance, à laisser vide s'il n'est pas encore né ;
   - le compte Home Assistant de Papa et celui de Maman.
6. Home Assistant propose une pièce pour l'appareil Gouzi. Touchez **Ignorer et terminer**.

C'est tout. Le dashboard **Bébé** et son thème de jour et de nuit s'installent seuls, et « Bébé » apparaît dans la barre latérale de tous les comptes. Il n'y a aucun fichier à copier.

Si la fenêtre de l'étape 5 ne s'ouvre pas, redémarrez Home Assistant, puis allez dans **Paramètres > Appareils et services > Ajouter une intégration** et cherchez **Gouzi**. Si « Bébé » n'apparaît pas sur un téléphone, fermez et rouvrez l'application.

## Vérifier que tout marche

1. Ouvrez **Bébé** et touchez **Pipi**.
2. Touchez **Annuler** dans le bandeau, dans les 10 secondes.

Utilisez ensuite Gouzi quelques jours à côté de votre outil actuel. Avant de vous y fier, essayez une vraie restauration de sauvegarde, si possible sur une autre machine.

## Contribuer

Personne ne pousse directement sur `main` : chaque modification passe par une branche et une pull request, relue par une autre personne.
