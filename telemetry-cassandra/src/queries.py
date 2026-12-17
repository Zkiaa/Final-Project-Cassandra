from datetime import datetime, timedelta, date
from cassandra.concurrent import execute_concurrent_with_args
from config import connect
from channels import CHANNELS

_cache = {}
def P(s, cql):
    k = (id(s), cql)
    if k not in _cache:
        _cache[k] = s.prepare(cql)
    return _cache[k]

def _days(a, b):
    return [a + timedelta(n) for n in range((b - a).days + 1)]

def latest_all(s):                                   # Q1
    st = P(s, "SELECT channel_id, ts, value, unit FROM latest_by_channel WHERE channel_id=?")
    res = execute_concurrent_with_args(s, st, [(c,) for c in CHANNELS], concurrency=28)
    return [r.one() for ok, r in res if ok and r.one()]

def history(s, ch, start, end):                      # Q2
    st = P(s, "SELECT ts, value, unit FROM history_by_channel_day WHERE channel_id=? AND day=? AND ts>=? AND ts<=?")
    res = execute_concurrent_with_args(s, st, [(ch, d, start, end) for d in _days(start.date(), end.date())], concurrency=32)
    return sorted([row for ok, r in res if ok for row in r], key=lambda x: x.ts)

def by_metric(s, metric, day):                       # Q3
    st = P(s, "SELECT ts, channel_id, value, unit FROM measurements_by_metric_day WHERE metric_type=? AND day=?")
    return list(s.execute(st, (metric, day)))

def daily_summary(s, ch, d0, d1):                    # Q4
    st = P(s, "SELECT day, n_points, expected_points, min_value, max_value, avg_value FROM daily_summary_by_channel WHERE channel_id=? AND day>=? AND day<=?")
    return list(s.execute(st, (ch, d0, d1)))

# menambahkan fungsi test
def test(s):
    rows = daily_summary(s, "T1", date(2000, 1, 1), date(2100, 1, 1))
    d_first, d_last = rows[-1].day.date(), rows[0].day.date()
    t0 = datetime.combine(d_first, datetime.min.time())
    t1 = datetime.combine(d_last, datetime.min.time()) + timedelta(days=1)
    mid = datetime.combine(d_first + timedelta(days=30), datetime.min.time())

    # 1) rentang pendek vs panjang
    short = history(s, "T1", mid, mid + timedelta(hours=1))
    long_ = history(s, "T1", t0, t1)
    total = sum(r.n_points for r in rows)
    print("PASS" if len(short) == 7 else "FAIL", "rentang pendek:", len(short))
    print("PASS" if len(long_) == total else "FAIL", "rentang panjang:", len(long_), "vs ringkasan", total)

    # 2) hari tidak lengkap / data jarang + rentang tanpa data
    partial = [(r.day, r.n_points) for r in rows if r.n_points != r.expected_points]
    print("Hari tidak lengkap:", partial)
    empty = history(s, "T1", datetime(2015, 1, 1), datetime(2015, 1, 2))
    print("PASS" if len(empty) == 0 else "FAIL", "rentang tanpa data:", len(empty))

    # 3) timestamp duplikat -> upsert, bukan baris ganda
    ins = P(s, "INSERT INTO history_by_channel_day (channel_id, day, ts, value, unit) VALUES (?,?,?,?,?)")
    ts = datetime(2030, 1, 1, 0, 0); d = ts.date()
    s.execute(ins, ("TEST_DUP", d, ts, 1.0, "C"))
    s.execute(ins, ("TEST_DUP", d, ts, 2.0, "C"))
    r = list(s.execute("SELECT value FROM history_by_channel_day WHERE channel_id='TEST_DUP' AND day=%s", (d,)))
    print("PASS" if len(r) == 1 and r[0].value == 2.0 else "FAIL", "duplikat -> 1 baris, nilai terakhir menang")
    s.execute("DELETE FROM history_by_channel_day WHERE channel_id='TEST_DUP' AND day=%s", (d,))

if __name__ == "__main__":
    import sys
    cluster, s = connect()
    if "--test" in sys.argv:
        test(s)
    else:
        for r in latest_all(s)[:5]: print(r)
        rows = daily_summary(s, "T1", date(2000, 1, 1), date(2100, 1, 1))
        d_first, d_last = rows[-1].day.date(), rows[0].day.date()
        print("Rentang T1:", d_first, "->", d_last)
        mid = d_first + timedelta(days=30)
        h = history(s, "T1", datetime.combine(mid, datetime.min.time()), datetime.combine(mid, datetime.min.time()) + timedelta(hours=1))
        print("Riwayat T1 1 jam:", len(h), "titik")
        print("Suhu per-metrik 1 hari:", len(by_metric(s, "temperature", mid)), "baris")
    cluster.shutdown()

