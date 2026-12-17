USE telemetry;
CREATE TABLE IF NOT EXISTS history_by_channel_day_ttl (
  channel_id text, day date, ts timestamp, value double, unit text,
  PRIMARY KEY ((channel_id, day), ts)
) WITH CLUSTERING ORDER BY (ts DESC) AND default_time_to_live = 60;
