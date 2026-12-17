import argparse, calendar, time
import pandas as pd
from cassandra.concurrent import execute_concurrent_with_args
from config import CSV_PATH, EXPECTED_PER_DAY, connect
from channels import CHANNELS

TABLES = ["latest_by_channel", "history_by_channel_day",
          "measurements_by_metric_day", "daily_summary_by_channel"]

def load_long(limit=None):
    df = pd.read_csv(CSV_PATH)
    if limit:
        df = df.head(limit)
    df["date"] = pd.to_datetime(df["date"])
    long = df.melt(id_vars="date", var_name="channel_id", value_name="value")
    unknown = set(long.channel_id) - set(CHANNELS)
    assert not unknown, f"Belum dipetakan di channels.py: {unknown}"
    n_raw = len(long)
    long = long.dropna(subset=["value"])
    n_null = n_raw - len(long)
    n_dup = int(long.duplicated(["channel_id", "date"]).sum())
    long = long.drop_duplicates(["channel_id", "date"], keep="last")
    return long, dict(raw=n_raw, null=n_null, dup=n_dup, kept=len(long))

def run(s, cql, params, conc):
    st = s.prepare(cql)
    for i in range(0, len(params), 20000):
        execute_concurrent_with_args(s, st, params[i:i + 20000], concurrency=conc)

def ingest(limit=None, truncate=False, conc=128):
    cluster, s = connect()
    if truncate:
        for t in TABLES:
            s.execute(f"TRUNCATE {t}")
    long, stats = load_long(limit)

    meta = s.prepare("INSERT INTO channel_meta (channel_id, metric_type, unit, location, source_type) VALUES (?,?,?,?,?)")
    for cid, (m, u, loc, src) in CHANNELS.items():
        s.execute(meta, (cid, m, u, loc, src))

    ph, pm, pl = [], [], []
    for r in long.itertuples(index=False):
        ts = r.date.to_pydatetime()          # naif, diperlakukan sebagai UTC oleh driver
        day, v = ts.date(), float(r.value)
        m, u = CHANNELS[r.channel_id][0], CHANNELS[r.channel_id][1]
        ph.append((r.channel_id, day, ts, v, u))
        pm.append((m, day, ts, r.channel_id, v, u))
        # write-time = waktu kejadian (mikrodetik) -> "latest" benar walau impor tak berurutan
        pl.append((r.channel_id, ts, v, m, u, calendar.timegm(ts.timetuple()) * 1_000_000))

    g = (long.groupby(["channel_id", long["date"].dt.date])["value"]
             .agg(n="count", s="sum", mn="min", mx="max").reset_index())
    ps = [(r.channel_id, r.date, int(r.n), EXPECTED_PER_DAY, float(r.s),
           float(r.mn), float(r.mx), float(r.s) / int(r.n)) for r in g.itertuples(index=False)]

    t0 = time.perf_counter()
    run(s, "INSERT INTO history_by_channel_day (channel_id, day, ts, value, unit) VALUES (?,?,?,?,?)", ph, conc)
    run(s, "INSERT INTO measurements_by_metric_day (metric_type, day, ts, channel_id, value, unit) VALUES (?,?,?,?,?,?)", pm, conc)
    run(s, "INSERT INTO latest_by_channel (channel_id, ts, value, metric_type, unit) VALUES (?,?,?,?,?) USING TIMESTAMP ?", pl, conc)
    run(s, "INSERT INTO daily_summary_by_channel (channel_id, day, n_points, expected_points, sum_value, min_value, max_value, avg_value) VALUES (?,?,?,?,?,?,?,?)", ps, conc)
    dt = time.perf_counter() - t0

    out = dict(stats, csv_timestamps=int(long["date"].nunique()),
               writes=len(ph) + len(pm) + len(pl) + len(ps), write_s=round(dt, 2),
               tmin=long["date"].min().to_pydatetime(), tmax=long["date"].max().to_pydatetime())
    out["rows_per_s"] = round(stats["kept"] / dt, 1)
    out["writes_per_s"] = round(out["writes"] / dt, 1)
    cluster.shutdown()
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--truncate", action="store_true")
    ap.add_argument("--conc", type=int, default=128)
    a = ap.parse_args()
    for k, v in ingest(a.limit, a.truncate, a.conc).items():
        print(f"{k}: {v}")
