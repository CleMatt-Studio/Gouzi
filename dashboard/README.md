# Le dashboard « Bébé »

Gouzi installe ce dashboard et son thème, puis les met à jour avec lui. Il n'y a rien à copier. Les étapes sont dans le [README principal](../README.md#installer-gouzi).

Il faut deux cartes du Marketplace : Bubble Card 3.4.3 ou plus récent, et Statistics Graph Chart Card pour les graphiques. Les polices et la carte des formulaires sont livrées avec l'intégration.

## Si Bubble Card casse après une mise à jour

L'onglet **Secours**, avec l'icône de bouée, contient les boutons essentiels en cartes natives.

## Modifier le dashboard

« Bébé » est un dashboard ordinaire de Home Assistant. Un administrateur le modifie avec le crayon, ou avec le menu à trois points puis **Éditeur de configuration** pour le YAML.

- **Tant qu'il n'est pas modifié**, il est mis à jour avec Gouzi.
- **Dès qu'il est modifié**, Gouzi n'y touche plus. Si une nouvelle version existe, un message apparaît dans les réparations.
- **Pour revenir à la version d'origine**, un parent lance l'action **Gouzi : Rétablir le dashboard** dans **Outils > Actions**. Une copie de votre version est gardée dans le dossier `gouzi_exports`.

Si vous retirez l'intégration, supprimez aussi ce dashboard dans **Paramètres > Tableaux de bord**.

La version livrée est générée par `generer.py`. Après une modification, lancez `python dashboard/generer.py`.
