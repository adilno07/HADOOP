#!/bin/bash
# ============================================================
#  setup_hdfs.sh
#  Crée l'arborescence HDFS et charge les données brutes
# ============================================================

HDFS_ROOT="/transport"

echo "=== Configuration de l'espace HDFS ==="

# Supprimer l'ancien espace si on refait une démo propre
hdfs dfs -rm -r -f "${HDFS_ROOT}" 2>/dev/null || true

# Créer les zones HDFS (architecture du projet)
echo "Création de l'arborescence HDFS..."
for zone in raw clean aggregated scored anomalies ranking; do
  hdfs dfs -mkdir -p "${HDFS_ROOT}/${zone}"
done

echo ""
echo "Structure HDFS créée :"
hdfs dfs -ls "${HDFS_ROOT}"

# Générer les données si elles n'existent pas
if [ ! -f /opt/data/transport_raw.csv ]; then
  echo ""
  echo "=== Génération du dataset transport ==="
  python3 /opt/data/generate_sample_data.py 80000 /opt/data/transport_raw.csv
fi

# Charger dans la Raw Zone
echo ""
echo "=== Chargement dans HDFS Raw Zone ==="
hdfs dfs -put -f /opt/data/transport_raw.csv "${HDFS_ROOT}/raw/"

echo ""
echo "Vérification Raw Zone :"
hdfs dfs -ls    "${HDFS_ROOT}/raw/"
hdfs dfs -du -s -h "${HDFS_ROOT}/raw/"

echo ""
echo "=== HDFS prêt. ==="
