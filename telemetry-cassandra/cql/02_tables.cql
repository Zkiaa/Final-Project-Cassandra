USE telemetry;

CREATE TABLE IF NOT EXISTS channel_meta (
  channel_id text PRIMARY KEY,
  metric_type text, unit text, location text, source_type text
);

CREATE TABLE IF NOT EXISTS latest_by_channel (
  channel_id text PRIMARY KEY,
  ts timestamp, value double, metric_type text, unit text
);

CREATE TABLE IF NOT EXISTS history_by_channel_day (
  channel_id text, day date, ts timestamp, value double, unit text,
  PRIMARY KEY ((channel_id, day), ts)
) WITH CLUSTERING ORDER BY (ts DESC);

CREATE TABLE IF NOT EXISTS measurements_by_metric_day (
  metric_type text, day date, ts timestamp, channel_id text, value double, unit text,
  PRIMARY KEY ((metric_type, day), ts, channel_id)
) WITH CLUSTERING ORDER BY (ts DESC, channel_id ASC);

CREATE TABLE IF NOT EXISTS daily_summary_by_channel (
  channel_id text, day date,
  n_points int, expected_points int,
  sum_value double, min_value double, max_value double, avg_value double,
  PRIMARY KEY ((channel_id), day)
) WITH CLUSTERING ORDER BY (day DESC);
