# Smart Mobility & Transport Intelligent
### Big Data MapReduce Pipeline — Hadoop sur Docker

> **Projet** : Détection et prédiction des embouteillages en temps réel  
> **Stack** : Hadoop 3.3.4 · Hadoop Streaming · Python 3 · Docker  
> **Données** : NYC Yellow Taxi · Metro Interstate I-94 · Uber Movement · Unisys Weather

---

## Architecture du projet

```
smart-mobility-hadoop/
├── Dockerfile                     ← Ubuntu 22.04 + Java 11 + Hadoop 3.3.4 + Python 3
├── docker-compose.yml             ← Service unique, ports exposés
├── hadoop-config/
│   ├── core-site.xml              ← fs.defaultFS = hdfs://localhost:9000
│   ├── hdfs-site.xml              ← replication=1, chemins namenode/datanode
│   ├── mapred-site.xml            ← framework=yarn, mémoire
│   └── yarn-site.xml              ← shuffle, ressources
├── src/
│   ├── job1_cleaning/             ← Nettoyage et validation des données
│   │   ├── mapper.py
│   │   └── reducer.py
│   ├── job2_aggregation/          ← Agrégation par route et heure
│   │   ├── mapper.py
│   │   └── reducer.py
│   ├── job3_score/                ← Calcul du score de congestion
│   │   ├── mapper.py
│   │   └── reducer.py
│   ├── job4_anomalies/            ← Détection des anomalies
│   │   ├── mapper.py
│   │   └── reducer.py
│   └── job5_ranking/              ← Classement final des zones critiques
│       ├── mapper.py
│       └── reducer.py
├── data/
│   └── generate_sample_data.py   ← Générateur de dataset (80 000 lignes)
├── scripts/
│   ├── entrypoint.sh             ← Démarre SSH, HDFS, YARN
│   ├── setup_hdfs.sh             ← Crée l'arborescence HDFS + charge les données
│   └── run_pipeline.sh           ← Lance les 5 jobs MapReduce
├── dashboard/
│   └── visualize.py              ← Graphiques matplotlib (dashboard.png)
└── results/                      ← Volume Docker → résultats accessibles sur l'hôte
```

---

## Architecture HDFS

```
/transport/
  ├── raw/          ← Sources de données brutes (CSV)
  ├── clean/        ← Après Job 1 : nettoyage
  ├── aggregated/   ← Après Job 2 : agrégation route×heure
  ├── scored/       ← Après Job 3 : score de congestion
  ├── anomalies/    ← Après Job 4 : détection anomalies
  └── ranking/      ← Après Job 5 : classement final
```

---

## Pipeline MapReduce (5 jobs)

| Job | Nom | Mapper | Reducer | Entrée → Sortie |
|-----|-----|--------|---------|-----------------|
| 1 | **Nettoyage** | Valide, normalise, enrichit | Pass-through | raw → clean |
| 2 | **Agrégation** | Clé = route\|heure\|jour | Moyennes + totaux | clean → aggregated |
| 3 | **Score** | Score = f(vitesse, trafic, temps, météo) | Pass-through | aggregated → scored |
| 4 | **Anomalies** | Groupe par route | Compare aux historiques | scored → anomalies |
| 5 | **Classement** | Tri inversé par score | TOP 20 zones critiques | anomalies → ranking |

### Formule du score de congestion (Job 3)

```
Score =  (1 − vitesse_normalisée)      × 0.35
       +  densité_trafic_normalisée     × 0.30
       +  durée_trajet_normalisée       × 0.20
       +  facteur_précipitations        × 0.15
```

| Score | Niveau |
|-------|--------|
| ≥ 75  | 🔴 CRITIQUE |
| 55–74 | 🟠 ÉLEVÉ |
| 35–54 | 🟡 MODÉRÉ |
| < 35  | 🟢 FAIBLE |

### Règle de détection d'anomalie (Job 4)

```python
if score_heure > moyenne_route × 1.5 and score_heure >= 55:
    alerte = "OUI"
```

---

## Prérequis

| Outil | Version minimale |
|-------|-----------------|
| Docker | 24.x |
| Docker Compose | 2.x |
| RAM disponible | 4 Go (8 Go recommandés) |
| Espace disque | 10 Go |

---

## Démarrage rapide

### Étape 1 — Cloner et construire

```bash
# Se placer dans le dossier du projet
cd smart-mobility-hadoop

# Construire l'image Docker (télécharge Hadoop ~500MB)
docker compose build
```

> ⏳ La construction prend 5–10 minutes selon votre connexion.

### Étape 2 — Démarrer le cluster

```bash
docker compose up -d
```

Attendre que le conteneur soit prêt (30–60 secondes) :

```bash
docker logs -f smart-mobility-hadoop
# Arrêter quand vous voyez : "✓ Cluster Hadoop démarré avec succès !"
```

### Étape 3 — Vérifier les interfaces web

| Interface | URL |
|-----------|-----|
| HDFS NameNode | http://localhost:9870 |
| YARN ResourceManager | http://localhost:8088 |
| Job History | http://localhost:19888 |

### Étape 4 — Lancer le pipeline

```bash
docker exec -it smart-mobility-hadoop /opt/scripts/run_pipeline.sh
```

Le script :
1. Génère 80 000 lignes de données transport (NYC Taxi + I-94 + Uber + Weather)
2. Les charge dans HDFS `/transport/raw/`
3. Exécute les 5 jobs MapReduce dans l'ordre
4. Exporte les résultats dans `./results/`

### Étape 5 — Visualisation

```bash
docker exec -it smart-mobility-hadoop python3 /opt/dashboard/visualize.py
```

Le dashboard `./results/dashboard.png` s'ouvre directement sur votre machine.

---

## Utiliser les vrais datasets Kaggle

### Téléchargement

1. Installer l'API Kaggle : `pip install kaggle`
2. Placer votre `kaggle.json` dans `~/.kaggle/`

```bash
# NYC Yellow Taxi
kaggle datasets download -d elemento/nyc-yellow-taxi-trip-data

# Metro Interstate Traffic Volume
kaggle datasets download -d anshtanwar/metro-interstate-traffic-volume

# Uber Movement
kaggle datasets download -d ishandutta/uber-travel-movement-data-2-billion-trips

# Unisys Weather
kaggle datasets download -d rednivrug/unisys
```

### Adaptation du schéma

Chaque dataset a ses propres colonnes. Voici le mapping vers le schéma unifié :

**NYC Yellow Taxi** (`yellow_tripdata_*.csv`)
```
tpep_pickup_datetime  → datetime
PULocationID          → origin_zone
DOLocationID          → dest_zone
trip_distance × 1.609 → distance_km
(dropoff - pickup)    → travel_time_sec
```

**Metro Interstate** (`Metro_Interstate_Traffic_Volume.csv`)
```
date_time             → datetime
"I94"                 → route (fixe)
traffic_volume        → traffic_volume
temp - 273.15         → temperature_c
rain_1h               → precipitation_mm
weather_main          → weather
```

**Uber Movement** (`uber-raw-data-*.csv`)
```
mean_travel_time      → travel_time_sec
hod                   → hour (dans datetime)
sourceid              → origin_zone
dstid                 → dest_zone
```

Convertissez vos fichiers CSV Kaggle en exécutant :

```bash
# Copier les CSV dans le conteneur
docker cp yellow_tripdata_2015-01.csv smart-mobility-hadoop:/opt/data/
docker cp Metro_Interstate_Traffic_Volume.csv smart-mobility-hadoop:/opt/data/

# Relancer le pipeline avec les vraies données
docker exec smart-mobility-hadoop \
  python3 /opt/data/generate_sample_data.py --use-real
```

---

## Commandes utiles

```bash
# Entrer dans le conteneur
docker exec -it smart-mobility-hadoop bash

# Voir l'état du cluster HDFS
docker exec smart-mobility-hadoop hdfs dfsadmin -report

# Voir les fichiers dans HDFS
docker exec smart-mobility-hadoop hdfs dfs -ls -R /transport/

# Lire les 20 premières lignes du ranking
docker exec smart-mobility-hadoop \
  hdfs dfs -cat /transport/ranking/part-* | head -25

# Tester un mapper manuellement (sans Hadoop)
head -100 results/clean.csv | python3 src/job2_aggregation/mapper.py

# Tester le pipeline local (sans HDFS)
cat results/clean.csv \
  | python3 src/job2_aggregation/mapper.py \
  | sort \
  | python3 src/job2_aggregation/reducer.py \
  | head -20

# Arrêter le cluster
docker compose down

# Tout supprimer (volumes inclus)
docker compose down -v
```

---

## Résultats attendus

### Résultats dans `./results/`

| Fichier | Contenu |
|---------|---------|
| `clean.csv` | Données nettoyées (colonnes enrichies) |
| `aggregated.csv` | Agrégats route×heure×jour×mois |
| `scored.csv` | Scores de congestion avec niveau de risque |
| `anomalies.csv` | Anomalies flaggées avec déviation |
| `ranking.csv` | TOP 20 zones les plus congestionnées |
| `dashboard.png` | Tableau de bord graphique |
| `pipeline_*.log` | Logs complets de l'exécution |

### Exemple de ligne ranking.csv

```
#1  Cross_Bronx_Expressway        H08   Lundi   87.3  CRITIQUE  🚨 OUI  56.2  +55.3%
#2  FDR_Drive_North               H17   Vendredi 83.1  CRITIQUE  🚨 OUI  52.1  +59.5%
#3  Lincoln_Tunnel_Approach       H08   Mercredi 79.4  CRITIQUE     NON  63.2  +25.6%
```

---

## Dépannage

### Le conteneur ne démarre pas
```bash
# Vérifier les logs
docker logs smart-mobility-hadoop

# Problème de mémoire : augmenter dans docker-compose.yml
deploy:
  resources:
    limits:
      memory: 4G
```

### YARN ResourceManager timeout
```bash
# Attendre plus longtemps après le démarrage
docker exec smart-mobility-hadoop bash -c \
  "until yarn node -list 2>/dev/null; do sleep 5; done"
```

### Relancer depuis zéro
```bash
docker compose down -v
docker compose up -d
docker exec -it smart-mobility-hadoop /opt/scripts/run_pipeline.sh
```

---

## Auteurs & contexte

Projet académique EMSI — Big Data & Hadoop  
Encadrement : **Smart Mobility & Transport Intelligent**  
Sources de données :
- [NYC Yellow Taxi](https://www.kaggle.com/datasets/elemento/nyc-yellow-taxi-trip-data)
- [Metro Interstate Traffic](https://www.kaggle.com/datasets/anshtanwar/metro-interstate-traffic-volume)
- [Uber Movement Data](https://www.kaggle.com/datasets/ishandutta/uber-travel-movement-data-2-billion-trips)
- [Unisys Weather](https://www.kaggle.com/datasets/rednivrug/unisys)
