import random
import pandas as pd
from cassandra.concurrent import execute_concurrent_with_args
from config import CSV_PATH, connect
from channels import CHANNELS

df = pd.read_csv(CSV_PATH); df["date"] = pd.to_datetime(df["date"])
long = (df.melt(id_vars="date", var_name="channel_id", value_name="value")
          .dropna(subset=["value"]).drop_duplicates(["channel_id", "date"], keep="last"))
days = sorted(long["date"].dt.date.unique())
cluster, s = connect()
ok_all = True
def check(name, cond, detail=""):
    global ok_all; ok_all &= bool(cond)
    print(("PASS" if cond else "FAIL"), name, detail)

def count_total(table, keys):
    st = s.prepare(f"SELECT count(*) FROM {table} WHERE {keys[0]}=? AND day=?")
    res = execute_concurrent_with_args(s, st, [(k, d) for k in (CHANNELS if keys[0]=="channel_id" else sorted({v[0] for v in CHANNELS.values()})) for d in days], concurrency=64)
    assert all(ok for ok, _ in res)
    return sum(r.one()[0] for _, r in res)

# 1) jumlah baris (per partisi, bukan scan tabel)
check("jumlah baris history == CSV", count_total("history_by_channel_day", ["channel_id"]) == len(long), f"CSV={len(long)}")
check("jumlah baris per-metrik == CSV", count_total("measurements_by_metric_day", ["metric_type"]) == len(long))

# 2) rentang waktu (kanal T1)
t1 = long[long.channel_id == "T1"]
first = s.execute("SELECT ts FROM history_by_channel_day WHERE channel_id='T1' AND day=%s ORDER BY ts ASC LIMIT 1", (t1.date.min().date(),)).one()
last = s.execute("SELECT ts FROM history_by_channel_day WHERE channel_id='T1' AND day=%s LIMIT 1", (t1.date.max().date(),)).one()
check("ts awal T1", first.ts == t1.date.min().to_pydatetime(), str(first.ts))
check("ts akhir T1", last.ts == t1.date.max().to_pydatetime(), str(last.ts))

# 3) sampel nilai acak
random.seed(42)
bad = 0
for _, r in long.sample(30, random_state=42).iterrows():
    ts = r.date.to_pydatetime()
    row = s.execute("SELECT value FROM history_by_channel_day WHERE channel_id=%s AND day=%s AND ts=%s", (r.channel_id, ts.date(), ts)).one()
    bad += (row is None or abs(row.value - r.value) > 1e-9)
check("30 sampel nilai cocok", bad == 0, f"salah={bad}")

# 4) nilai terbaru per kanal
bad = 0
for cid, g in long.groupby("channel_id"):
    lr = g.sort_values("date").iloc[-1]
    row = s.execute("SELECT ts, value FROM latest_by_channel WHERE channel_id=%s", (cid,)).one()
    bad += (row is None or row.ts != lr.date.to_pydatetime() or abs(row.value - lr.value) > 1e-9)
check("latest_by_channel cocok untuk semua kanal", bad == 0, f"salah={bad}")

# 5) ringkasan harian
g = long.groupby(["channel_id", long.date.dt.date])["value"].agg(["count", "mean"])
bad = 0
for (cid, d), r in g.sample(20, random_state=1).iterrows():
    row = s.execute("SELECT n_points, avg_value FROM daily_summary_by_channel WHERE channel_id=%s AND day=%s", (cid, d)).one()
    bad += (row is None or row.n_points != r["count"] or abs(row.avg_value - r["mean"]) > 1e-9)
check("20 ringkasan harian cocok", bad == 0, f"salah={bad}")
print("\nHASIL AKHIR:", "SEMUA LULUS" if ok_all else "ADA YANG GAGAL")
cluster.shutdown()
