from cassandra.cluster import Cluster

CSV_PATH = "data/raw/energydata_complete.csv"
HOSTS, KEYSPACE = ["127.0.0.1"], "telemetry"
EXPECTED_PER_DAY = 144          # 24 jam x 6 titik/jam (interval 10 menit)

def connect():
    cluster = Cluster(HOSTS)
    return cluster, cluster.connect(KEYSPACE)
