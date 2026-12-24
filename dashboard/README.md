# Installer le dashboard « Bébé »

Il faut Home Assistant 2026.12 ou plus, et Bubble Card 3.4.3 ou plus. Les polices et la carte des formulaires sont livrées avec l'intégration.

Avant de commencer, faites une sauvegarde de Home Assistant.

## 1. Installer Gouzi

1. Ouvrez le **Marketplace** de Home Assistant et ajoutez `https://github.com/CleMatt-Studio/Gouzi` comme dépôt personnalisé, de type intégration. Vous pouvez aussi copier le dossier `custom_components/gouzi` dans le dossier `custom_components` de votre configuration.
2. Redémarrez Home Assistant.
3. Ouvrez **Paramètres > Appareils et services > Ajouter une intégration**, puis cherchez **Gouzi**.
4. Répondez aux questions : nom, date de naissance, comptes de Papa et de Maman.

Le dashboard **Bébé** apparaît dans la barre latérale de tous les comptes, avec son thème de jour et de nuit. Il n'y a rien à copier. Sur chaque téléphone, fermez et rouvrez l'application une fois.

## 2. Essayer avant de basculer

1. Utilisez Gouzi quelques jours à côté de votre outil actuel.
2. Faites une sauvegarde de Home Assistant, puis essayez une vraie restauration, si possible sur une autre machine.

## Si Bubble Card casse après une mise à jour

L'onglet **Secours**, avec l'icône de bouée, contient les boutons essentiels en cartes natives.

## Modifier le dashboard

Le dashboard est mis à jour avec Gouzi et ne se modifie pas depuis Home Assistant. Pour le changer, modifiez `generer.py`, lancez `python dashboard/generer.py`, puis publiez une nouvelle version.
