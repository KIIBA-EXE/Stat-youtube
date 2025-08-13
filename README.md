# Sync YouTube -> Notion (FR)

Ce projet récupère automatiquement vos vidéos YouTube et alimente une base de données Notion avec les métriques clés (vues, likes, commentaires, date de publication, etc.).

## Prérequis
- Python 3.10+
- Une base de données Notion avec les propriétés suivantes (noms exacts) :
  - `Nom` (Titre)
  - `URL` (URL)
  - `Vues` (Nombre)
  - `Likes` (Nombre)
  - `Commentaires` (Nombre)
  - `Date de publication` (Date)
  - `ID` (Texte)
- Un Token d’intégration Notion et l’ID de la base de données.
- Une API Key YouTube Data (v3) et l’ID de votre chaîne (ou un handle @monhandle).

## Configuration
1. Dupliquez le fichier `.env.example` en `.env` et complétez :
```
NOTION_TOKEN=secret_xxx
NOTION_DATABASE_ID=xxxxxxxxxxxxxxxxxxxxxxxx
YOUTUBE_API_KEY=AIzaSy...
YOUTUBE_CHANNEL_ID=UCxxxxxxxxxxxxxx
# ou à la place du CHANNEL_ID, un handle :
# YOUTUBE_HANDLE=@monhandle
```

2. Installez les dépendances :
```
pip install -r requirements.txt
```

## Utilisation
- Lancer une synchronisation unique :
```
python -m src.sync
```

- Planification (cron) sous Linux, par exemple toutes les 6h :
```
crontab -e
# Ajoutez la ligne (adapter le chemin de Python et du projet):
0 */6 * * * /usr/bin/python3 -m src.sync -q >> /var/log/yt_notion_sync.log 2>&1
```

## Comportement
- Le script récupère les vidéos publiques de la chaîne, puis pour chaque vidéo :
  - crée une page si elle n’existe pas dans Notion (via la propriété `ID`),
  - sinon met à jour les propriétés.
- Les champs attendus correspondent au screenshot fourni.

## Dépannage
- Erreur 404 Notion: vérifiez `NOTION_DATABASE_ID` et les permissions de l’intégration sur la base.
- Erreur quota YouTube: la Data API a un quota quotidien, réduisez la fréquence ou la taille des pages.
- Mapping champs: assurez-vous que les noms des propriétés Notion correspondent exactement.

## Licence
MIT
