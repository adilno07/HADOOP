FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV HADOOP_VERSION=3.3.4
ENV HADOOP_HOME=/opt/hadoop
ENV JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64
ENV PATH=$PATH:$HADOOP_HOME/bin:$HADOOP_HOME/sbin

# ── System packages ───────────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y \
    openjdk-11-jdk python3 python3-pip \
    ssh rsync wget curl bc unzip \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install pandas matplotlib numpy tabulate kaggle --quiet

# ── SSH for pseudo-distributed mode ──────────────────────────────────────────
RUN ssh-keygen -t rsa -P '' -f /root/.ssh/id_rsa && \
    cat /root/.ssh/id_rsa.pub >> /root/.ssh/authorized_keys && \
    chmod 0600 /root/.ssh/authorized_keys && \
    echo "StrictHostKeyChecking no"   >> /etc/ssh/ssh_config && \
    echo "UserKnownHostsFile /dev/null" >> /etc/ssh/ssh_config

# ── Hadoop install ────────────────────────────────────────────────────────────
RUN wget -q https://archive.apache.org/dist/hadoop/common/hadoop-${HADOOP_VERSION}/hadoop-${HADOOP_VERSION}.tar.gz && \
    tar -xzf hadoop-${HADOOP_VERSION}.tar.gz -C /opt && \
    mv /opt/hadoop-${HADOOP_VERSION} ${HADOOP_HOME} && \
    rm hadoop-${HADOOP_VERSION}.tar.gz

# ── hadoop-env.sh: Java home + ROOT USER FIX ─────────────────────────────────
#    Hadoop 3 refuses to start as root unless these 5 vars are explicitly set.
RUN { \
    echo "export JAVA_HOME=${JAVA_HOME}"; \
    echo "export HADOOP_HOME=${HADOOP_HOME}"; \
    echo "export HDFS_NAMENODE_USER=root"; \
    echo "export HDFS_DATANODE_USER=root"; \
    echo "export HDFS_SECONDARYNAMENODE_USER=root"; \
    echo "export YARN_RESOURCEMANAGER_USER=root"; \
    echo "export YARN_NODEMANAGER_USER=root"; \
    } >> ${HADOOP_HOME}/etc/hadoop/hadoop-env.sh

# ── Hadoop XML config ─────────────────────────────────────────────────────────
COPY hadoop-config/core-site.xml   ${HADOOP_HOME}/etc/hadoop/core-site.xml
COPY hadoop-config/hdfs-site.xml   ${HADOOP_HOME}/etc/hadoop/hdfs-site.xml
COPY hadoop-config/mapred-site.xml ${HADOOP_HOME}/etc/hadoop/mapred-site.xml
COPY hadoop-config/yarn-site.xml   ${HADOOP_HOME}/etc/hadoop/yarn-site.xml

# ── Project files ─────────────────────────────────────────────────────────────
COPY src/       /opt/mapreduce/
COPY data/      /opt/data/
COPY scripts/   /opt/scripts/
COPY dashboard/ /opt/dashboard/

RUN chmod +x /opt/scripts/*.sh && \
    find /opt/mapreduce /opt/data /opt/dashboard -name "*.py" -exec chmod +x {} \;

# ── Directories ───────────────────────────────────────────────────────────────
RUN mkdir -p ${HADOOP_HOME}/data/namenode \
             ${HADOOP_HOME}/data/datanode \
             /opt/results /opt/data

EXPOSE 9870 8088 8042 19888 9000

ENTRYPOINT ["/opt/scripts/entrypoint.sh"]
