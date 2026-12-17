# Cassandra Telemetri — Analitik Telemetri Berbasis Wide-Column Database

Proyek akhir mata kuliah **Basis Data Non Relasional** (Politeknik Elektronika Negeri Surabaya).
Prototipe sistem penyimpanan dan analitik telemetri sensor gedung menggunakan **Apache Cassandra 4.1**
dengan dataset publik **UCI Appliances Energy Prediction**.

**Penulis:** Zakkia Nur Rizqi Fauziah Rakhmadiana (NRP 3325600029)
**Dosen pengampu:** Isbat Uzzin Nadhori, S.Kom., M.T.

## Ringkasan

- **Data:** 19.735 observasi (interval 10 menit, 2016-01-11 17:00 s.d. 2016-05-27 18:00) dari 28 kolom pengukuran, diubah dari format *wide* menjadi *long*: **552.580 baris**, tanpa data sintetis buatan sendiri.
- **Kanal logis:** dataset tidak memiliki ID perangkat fisik, sehingga `channel_id` adalah nama kolom sumber (misalnya `T1`, `RH_1`, `Appliances`). Ini pemetaan analitis, bukan ID perangkat.
- **Model data:** 5 tabel pada keyspace `telemetry` (4 tabel utama + `channel_meta`) ditambah 1 tabel eksperimen TTL.
- **Validasi:** seluruh pemeriksaan jumlah baris, rentang waktu, sampel nilai, nilai terbaru, dan ringkasan harian berstatus PASS.

## Sumber data, sitasi, dan lisensi

| Item | Keterangan |
|---|---|
| Dataset | Appliances Energy Prediction |
| Sumber | UCI Machine Learning Repository |
| Tautan | https://archive.ics.uci.edu/dataset/374/appliances+energy+prediction |
| DOI | 10.24432/C5VC8G |
| Berkas | `uci374.zip` (11.979.507 bytes), berisi `energydata_complete.csv` (±11,4 MiB), dipakai seluruhnya |
| SHA-256 arsip | `2fccf354445d886e7917620b0195db1f3e3e34d5a067a93b844694a4c561255a` |
| Lisensi | CC BY 4.0 |
| Tanggal akses | 16 Desember 2026 |

Sitasi:

> Candanedo, L. (2017). *Appliances Energy Prediction* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5VC8G

Catatan data: zona waktu tidak dinyatakan sumber, sehingga stempel waktu disimpan apa adanya dan diperlakukan sebagai UTC. Satuan asli dipertahankan tanpa konversi. Kolom `rv1` dan `rv2` adalah variabel acak bawaan dataset dan diberi label `metric_type = random`.

## Prasyarat

- Ubuntu Linux (diuji pada Ubuntu)
- Docker
- Python 3 dengan `venv`
- Ruang disk bebas minimal beberapa GB (Docker image dan data Cassandra)

## Struktur direktori

```
telemetry-cassandra/
├── README.md
├── requirements.txt
├── cql/
│   ├── 01_keyspace.cql              # keyspace telemetry (RF=1)
│   ├── 02_tables.cql                # channel_meta + 4 tabel utama
│   └── 99_retention_experiment.cql  # tabel eksperimen TTL 60 detik
├── data/raw/                        # CSV sumber (tidak di-commit)
├── src/
│   ├── config.py                    # host, keyspace, path CSV, EXPECTED_PER_DAY
│   ├── channels.py                  # pemetaan 28 kanal logis
│   ├── profile.py                   # profiling data
│   ├── ingest.py                    # pipeline ingest
│   ├── validate.py                  # validasi integritas pasca-ingest
│   ├── queries.py                   # fungsi kueri Q1-Q4 dan uji kasus tepi
│   └── benchmark.py                 # throughput tulis dan latensi baca
├── results/                         # profiling, validasi, hasil benchmark
└── docs/                            # inventory, query_matrix, data_model, diagram
```

## Cara menjalankan

### 1. Persiapan lingkungan

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

docker run -d --name cass -p 9042:9042 \
  -e MAX_HEAP_SIZE=2G -e HEAP_NEWSIZE=400M cassandra:4.1
docker logs -f cass     # tunggu "Starting listening for CQL clients", lalu Ctrl+C
docker exec -it cass cqlsh -e "DESCRIBE KEYSPACES"
```

### 2. Unduh dataset

```bash
mkdir -p data/raw && cd data/raw
wget -c "https://archive.ics.uci.edu/static/public/374/appliances+energy+prediction.zip" -O uci374.zip
sha256sum uci374.zip | tee uci374.sha256
unzip -o uci374.zip
cd ../..
```

Pastikan `wc -l data/raw/energydata_complete.csv` menampilkan `19736` (19.735 data + 1 header).

### 3. Profiling data (opsional)

```bash
python src/profile.py | tee results/profiling.txt
```

### 4. Terapkan skema

```bash
for f in cql/01_keyspace.cql cql/02_tables.cql; do
  docker exec -i cass cqlsh < "$f"
done
docker exec -it cass cqlsh -e "DESCRIBE KEYSPACE telemetry"
```

### 5. Ingest

```bash
python src/ingest.py --truncate --conc 32 | tee results/ingest_full.txt
```

| Opsi | Fungsi |
|---|---|
| `--limit N` | impor hanya N timestamp pertama (dipakai pada benchmark subset) |
| `--truncate` | kosongkan seluruh tabel sebelum impor |
| `--conc N` | tingkat konkurensi penulisan (bawaan 128; laporan memakai 32) |

Ingest penuh menulis 1.661.604 baris ke seluruh tabel (552.580 × 3 tabel + 3.864 ringkasan harian).

### 6. Validasi

```bash
python src/validate.py | tee results/validation_report.txt
```

### 7. Demo kueri dan uji kasus tepi

```bash
python src/queries.py
```

Uji kasus tepi (rentang pendek dan panjang, hari tidak lengkap, rentang tanpa data, timestamp duplikat) ada pada fungsi `test()` di `src/queries.py`. Jalankan dengan memanggil fungsi tersebut sesuai blok `__main__` pada berkasmu (misalnya `python src/queries.py --test` bila opsi itu tersedia).

### 8. Eksperimen retensi (TTL)

```bash
docker exec -i cass cqlsh < cql/99_retention_experiment.cql
docker exec -it cass cqlsh -e "
INSERT INTO telemetry.history_by_channel_day_ttl (channel_id, day, ts, value, unit)
VALUES ('T1','2016-01-12','2016-01-12 00:00:00',19.9,'C');
SELECT ts, value, TTL(value) FROM telemetry.history_by_channel_day_ttl
WHERE channel_id='T1' AND day='2016-01-12';"
sleep 65
docker exec -it cass cqlsh -e "SELECT * FROM telemetry.history_by_channel_day_ttl WHERE channel_id='T1' AND day='2016-01-12';"
```

TTL hanya eksperimen desain. TTL **bukan** atribut yang berasal dari dataset.

### 9. Benchmark

```bash
python src/benchmark.py
column -s, -t results/benchmark_ingest.csv
column -s, -t results/benchmark_read.csv
```

Benchmark mengosongkan dan mengisi ulang tabel pada empat ukuran subset (1.000, 5.000, 10.000, dan 19.735 timestamp) dengan konkurensi ingest bawaan (128), sehingga kondisi akhir database adalah data lengkap. Tiap kueri baca diulang 30 kali (median dan P95).

## Model data

| Kueri | Tabel | Partition key | Clustering key |
|---|---|---|---|
| Q1 Nilai terbaru per kanal | `latest_by_channel` | `channel_id` | — |
| Q2 Riwayat kanal per rentang waktu | `history_by_channel_day` | `(channel_id, day)` | `ts DESC` |
| Q3 Pengukuran per parameter dan hari | `measurements_by_metric_day` | `(metric_type, day)` | `ts DESC, channel_id ASC` |
| Q4 Ringkasan harian kanal | `daily_summary_by_channel` | `channel_id` | `day DESC` |
| Q5 Katalog kanal | `channel_meta` | `channel_id` | — |

Strategi partisi: *time-bucketing* harian membatasi partisi riwayat maksimal 144 baris (24 jam × 6 titik/jam) dan partisi metrik maksimal 1.440 baris (10 kanal × 144). Tidak ada kueri yang memakai `ALLOW FILTERING`.

Tabel `latest_by_channel` ditulis dengan `USING TIMESTAMP <epoch_mikrodetik>` dari waktu kejadian sensor, sehingga data lama yang dimasukkan ulang tidak menimpa pembacaan terbaru.

## Hasil ringkas

**Validasi:** semua pemeriksaan PASS (552.580 baris cocok dengan CSV, rentang 2016-01-11 17:00:00 s.d. 2016-05-27 18:00:00).

**Throughput ingest (dataset penuh, `--conc 32`):** 337,8 baris/detik atau 1.015,8 penulisan/detik (1.635,7 detik).

**Latensi baca pada dataset penuh (median / P95, ms):**

| Kueri | Partisi dibuka | Median | P95 |
|---|---|---|---|
| `summary_full` (Q4) | 1 | 5,86 | 7,32 |
| `by_metric_day` (Q3) | 1 | 9,98 | 13,38 |
| `history_1day` (Q2a) | 1 | 10,17 | 12,05 |
| `latest_all` (Q1) | 28 | 44,81 | 56,58 |
| `history_full` (Q2b) | 138 | 353,88 | 477,96 |

Kueri satu partisi stabil pada kisaran 6–10 ms. Riwayat 138 hari paling lambat karena harus membuka 138 partisi harian.

## Keterbatasan

- Dataset berasal dari satu bangunan rumah tinggal, tanpa ID perangkat fisik, tanpa kolom kualitas pengukuran, dan tanpa RSSI. Pelacakan kualitas data dipenuhi lewat kelengkapan harian (`n_points` dibanding 144 titik yang diharapkan) dan pemeriksaan nilai hilang.
- Pengujian dilakukan pada satu node dengan RF=1 di perangkat Intel Core i3, sehingga hasil performa tidak dapat langsung digeneralisasi ke klaster produksi.
- Partisi harian pada data berinterval 10 menit tergolong kecil. *Bucket* bulanan dan `TimeWindowCompactionStrategy` direkomendasikan untuk pengembangan lanjutan, tetapi belum diuji.
- Replikasi produksi (`NetworkTopologyStrategy`, RF=3, `LOCAL_QUORUM`) tidak dapat diuji pada satu node.

## Laporan

Laporan lengkap (Bab 1–10) tersedia pada berkas `Laporan_Final_Project_Cassandra_Telemetri.docx`.
