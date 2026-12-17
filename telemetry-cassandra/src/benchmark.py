import csv, statistics, time
from datetime import timedelta
from ingest import ingest
import queries as q
from config import connect

SIZES, REPEAT = [1000, 5000, 10000, 19735], 30

def timeit(fn):
    xs = []
    for _ in range(REPEAT):
        t = time.perf_counter(); fn(); xs.append((time.perf_counter() - t) * 1000)
    xs.sort()
    return round(statistics.median(xs), 2), round(xs[int(0.95 * (len(xs) - 1))], 2)

w = csv.writer(open("results/benchmark_ingest.csv", "w", newline=""))
r = csv.writer(open("results/benchmark_read.csv", "w", newline=""))
w.writerow(["csv_timestamps", "rows", "writes", "write_s", "rows_per_s", "writes_per_s"])
r.writerow(["csv_timestamps", "query", "median_ms", "p95_ms"])

for n in SIZES:
    st = ingest(limit=n, truncate=True)
    w.writerow([n, st["kept"], st["writes"], st["write_s"], st["rows_per_s"], st["writes_per_s"]])
    cluster, s = connect()
    t0, t1 = st["tmin"], st["tmax"]
    cases = {
        "latest_all":       lambda: q.latest_all(s),
        "history_1day":     lambda: q.history(s, "T1", t0, t0 + timedelta(days=1)),
        "history_full":     lambda: q.history(s, "T1", t0, t1),
        "by_metric_day":    lambda: q.by_metric(s, "temperature", t0.date()),
        "summary_full":     lambda: q.daily_summary(s, "T1", t0.date(), t1.date()),
    }
    for name, fn in cases.items():
        r.writerow([n, name, *timeit(fn)])
    cluster.shutdown()
    print("selesai", n)
