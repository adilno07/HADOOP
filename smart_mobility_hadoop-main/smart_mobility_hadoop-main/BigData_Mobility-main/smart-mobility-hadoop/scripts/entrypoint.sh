#!/bin/bash
# ============================================================
#  Smart Mobility Hadoop — Entrypoint
#  Fixed: Hadoop 3 requires explicit user vars when running as root
# ============================================================
set -e

GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
NC='\033[0m'

banner() {
  echo -e "${CYAN}"
  echo "╔══════════════════════════════════════════════════════════╗"
  echo "║   Smart Mobility & Transport Intelligent — Hadoop        ║"
  echo "║   Big Data MapReduce Pipeline                            ║"
  echo "╚══════════════════════════════════════════════════════════╝"
  echo -e "${NC}"
}

banner

# ── FIX: Hadoop 3 refuses to start as root unless these are set ──────────────
export HDFS_NAMENODE_USER=root
export HDFS_DATANODE_USER=root
export HDFS_SECONDARYNAMENODE_USER=root
export YARN_RESOURCEMANAGER_USER=root
export YARN_NODEMANAGER_USER=root

# Also write them into hadoop-env.sh so child processes inherit them
{
  echo "export HDFS_NAMENODE_USER=root"
  echo "export HDFS_DATANODE_USER=root"
  echo "export HDFS_SECONDARYNAMENODE_USER=root"
  echo "export YARN_RESOURCEMANAGER_USER=root"
  echo "export YARN_NODEMANAGER_USER=root"
} >> "${HADOOP_HOME}/etc/hadoop/hadoop-env.sh"

# ── SSH ───────────────────────────────────────────────────────────────────────
echo -e "${YELLOW}[1/4] Démarrage du service SSH...${NC}"
service ssh start

# ── Format NameNode (first run only) ─────────────────────────────────────────
if [ ! -d "${HADOOP_HOME}/data/namenode/current" ]; then
  echo -e "${YELLOW}[2/4] Formatage du NameNode (première exécution)...${NC}"
  "${HADOOP_HOME}/bin/hdfs" namenode -format -force -nonInteractive 2>/dev/null
else
  echo -e "${GREEN}[2/4] NameNode déjà formaté — skip.${NC}"
fi

# ── Start HDFS ────────────────────────────────────────────────────────────────
echo -e "${YELLOW}[3/4] Démarrage de HDFS...${NC}"
"${HADOOP_HOME}/sbin/start-dfs.sh"

# Wait for NameNode to be ready
echo "  En attente du NameNode..."
for i in $(seq 1 20); do
  if hdfs dfsadmin -report > /dev/null 2>&1; then
    echo -e "${GREEN}  ✓ HDFS opérationnel (${i}s)${NC}"
    break
  fi
  sleep 3
done

# ── Start YARN ────────────────────────────────────────────────────────────────
echo -e "${YELLOW}[4/4] Démarrage de YARN...${NC}"
"${HADOOP_HOME}/sbin/start-yarn.sh"
sleep 3

# History Server (optional, ignore errors)
"${HADOOP_HOME}/bin/mapred" --daemon start historyserver 2>/dev/null || true

# ── Verify everything is up ───────────────────────────────────────────────────
echo ""
echo -e "${GREEN}════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✓ Cluster Hadoop démarré avec succès !${NC}"
echo -e "${GREEN}════════════════════════════════════════════════════════════${NC}"
echo ""
echo "  HDFS Web UI  → http://localhost:9870"
echo "  YARN UI      → http://localhost:8088"
echo "  History      → http://localhost:19888"
echo ""
echo "  Services actifs :"
"${JAVA_HOME}/bin/jps" 2>/dev/null || jps 2>/dev/null || true
echo ""

# ── Execution mode ────────────────────────────────────────────────────────────
if [ "${1}" = "pipeline" ]; then
  echo -e "${CYAN}  → Lancement automatique du pipeline...${NC}"
  /opt/scripts/run_pipeline.sh
else
  echo "  Commandes utiles :"
  echo "    docker exec -it smart-mobility-hadoop /opt/scripts/run_pipeline.sh"
  echo "    docker exec -it smart-mobility-hadoop /opt/scripts/ingest_real_data.sh --help"
  echo ""
  tail -f /dev/null
fi
