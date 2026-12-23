# CIC-IDS2017 Network Traffic Data Pipeline

A reproducible, scaler-leakage-free data preparation pipeline for the **CIC-IDS2017** intrusion detection dataset. It takes 8 raw daily CSV files (2.83M network-flow records) and produces clean, deduplicated, scaled, stratified train/test arrays ready for modeling.

> **Status:** Stage 1 (batch preprocessing in Python) is complete and verified. Stage 2 (data engineering upgrade) is in progress. Done so far: the **Parquet + DuckDB benchmark** (up to ~107x faster queries, 70% smaller files, see [Benchmarks](#-benchmarks-csv-vs-parquet-pandas-vs-duckdb)), **33 automated data-quality checks** (see [Data Quality Checks](#-data-quality-checks)) a **PostgreSQL warehouse** with a star schema (see [PostgreSQL Warehouse](#-postgresql-warehouse)) and **Airflow orchestration** of the whole pipeline (see [Orchestration](#-orchestration-apache-airflow)). Moving the intermediate files to Parquet inside the pipeline is next. See the [Roadmap](#-roadmap).

---

## 📊 Results at a Glance

| Metric | Value |
|---|---|
| Raw input | 8 daily CSV files, **2,830,743 rows x 79 columns** (78 features + label) |
| Duplicates removed | **308,381** rows (10.89%) |
| Infinite / missing rows removed | **1,564** rows (0.062%) |
| Clean records | **2,520,798** |
| Train / test split | **2,016,638 / 504,160** (stratified 80:20) |
| Features | **78 -> 47** (8 constant + 23 highly correlated dropped, abs(r) > 0.95) |
| Classes | **15** (BENIGN + 14 attack types) |
| Query speedup (CSV + pandas -> Parquet + DuckDB) | **22.40 s -> 0.21 s (~107x)** |
| File size (merged, deduplicated data) | **883.1 MB (CSV) -> 261.4 MB (Parquet), 70% smaller** |
| Data-quality checks | **33 automated checks, all passing** (155.4 s) |
| PostgreSQL warehouse | **2,520,798 rows** loaded into a star schema in **62.6 s**, all class counts verified |
| Orchestrated run (Airflow in Docker) | **7 tasks, all succeeded on the first try, 14 min 4 s** end to end (merge to warehouse load) |

### Class distribution (after cleaning)

| Class | Total | Train | Test |
|---|---:|---:|---:|
| BENIGN | 2,095,057 | 1,676,045 | 419,012 |
| DoS Hulk | 172,846 | 138,277 | 34,569 |
| DDoS | 128,014 | 102,411 | 25,603 |
| PortScan | 90,694 | 72,555 | 18,139 |
| DoS GoldenEye | 10,286 | 8,229 | 2,057 |
| FTP-Patator | 5,931 | 4,745 | 1,186 |
| DoS slowloris | 5,385 | 4,308 | 1,077 |
| DoS Slowhttptest | 5,228 | 4,182 | 1,046 |
| SSH-Patator | 3,219 | 2,575 | 644 |
| Bot | 1,948 | 1,558 | 390 |
| Web Attack - Brute Force | 1,470 | 1,176 | 294 |
| Web Attack - XSS | 652 | 522 | 130 |
| Infiltration | 36 | 29 | 7 |
| Web Attack - Sql Injection | 21 | 17 | 4 |
| Heartbleed | 11 | 9 | 2 |

The stratified split keeps every class at the same proportion in train and test. Even so, the test set holds only 2 Heartbleed, 4 Sql Injection and 7 Infiltration records, so metrics for these classes are statistically unreliable.

---

## ⚡ Benchmarks: CSV vs Parquet, pandas vs DuckDB

**Test machine:** AMD Ryzen 5 4600H (6 cores) | 15 GB usable RAM | Python 3.11.9 | Windows

**Query:** record count and average flow duration per attack label, run on `CICIDS2017_merged_deduplicated.csv` (2,522,362 rows x 79 columns). Each timing is the **median of 3 runs**.

| Tool | Format | Median time | vs baseline |
|---|---|---:|---:|
| pandas | CSV | 22.40 s | 1x (baseline) |
| DuckDB | CSV | 10.92 s | ~2x faster |
| pandas | Parquet | 1.28 s | ~17x faster |
| **DuckDB** | **Parquet** | **0.21 s** | **~107x faster** |

### File size (same merged, deduplicated data)

| Format | Size | Change |
|---|---:|---:|
| CSV | 883.1 MB | n/a |
| Parquet (ZSTD) | 261.4 MB | **70% smaller** |

Converting CSV to Parquet took **55.2 s**. This is a one-time cost, paid once and recovered on every later query.

### How to read these numbers

- **Why Parquet is faster:** it stores data by column, so this query reads 2 of 79 columns instead of the whole file. The pandas-on-Parquet runs read only those 2 columns, while pandas-on-CSV must parse all 79. That is a real advantage of the format, and also why the gain is largest for column-selective queries like this one. Queries that touch most columns will see smaller gains.
- **Why DuckDB is faster:** it runs SQL directly on the file, in parallel, without loading everything into memory first.
- **Units:** sizes in this section are in decimal MB (1 MB = 1,000,000 bytes), as printed by the benchmark script. The baseline table below reports sizes in MiB (1 MiB = 1,048,576 bytes), so the same merged CSV appears as 842.17 MB there and 883.1 MB here. They are the same file.

Reproduce: `python parquet_duckdb_benchmark.py`

### Baseline (v1: pandas + intermediate CSVs)

Measured on a single run on the same laptop. This is the baseline the remaining data engineering work will be compared against.

| Step | Script | Runtime | Output size |
|---|---|---:|---:|
| Merge & deduplicate | `merge_and_clean.py` | 102.68 s | 842.17 MB (CSV) |
| Clean & separate target | `preprocess.py` | 74.65 s | 841.82 MB (CSV) |
| Feature reduction | `correlation_reduction.py` | 68.61 s | 537.83 MB (CSV) |
| Split, scale, encode | `scale_and_split.py` | 31.27 s | 245.22 MB (`.npz`) |
| **Total** | | **277.21 s** | **~2.2 GB of intermediate CSVs** |

About 175 s (63%) of total runtime is spent writing intermediate CSV files.

### Storage format comparison (47-feature data)

| Format | Size on disk | Load time |
|---|---:|---:|
| CSV (`CICIDS2017_reduced.csv`) | 537.83 MB | _TODO_ |
| `.npz` (`train_data.npz` + `test_data.npz`) | 245.22 MB (about 54% smaller than CSV) | _TODO_ |
| Parquet (47 features) | _TODO_ | _TODO_ |

The Parquet benchmark above uses the 79-column merged file, so it is not directly comparable to this table. Part of the saving from the merged CSV to `.npz` (about 71%) comes from dropping 31 features, not from the format.

---

## 🎯 Goal

Prepare CIC-IDS2017 so that a model can classify network traffic as **BENIGN** or one of **14 attack types** (DDoS, PortScan, Botnet, Web Attacks, Infiltration, and others), with:

1. **Correct evaluation**: duplicates removed and the scaler fit on training data only.
2. **Memory efficiency**: 2.8M records handled on standard consumer hardware.
3. **Reproducibility**: fixed scripts, fixed order, saved scaler and label encoder.

---

## 🧱 Pipeline

```
 Raw CSV Files (8 days)
          │
          ▼
 Merge into one dataset
          │
          ▼
 Remove duplicate records
          │
          ▼
 Replace inf with NaN, drop missing rows
          │
          ▼
 Verify all features are numeric, separate X and y
          │
          ▼
 Drop constant (zero-variance) features
          │
          ▼
 Drop highly correlated features (abs(r) > 0.95)
          │
          ▼
 Stratified 80:20 train/test split
          │
          ▼
 StandardScaler (fit on train only) + LabelEncoder
          │
          ▼
 Compressed arrays (.npz) + saved scaler/encoder (.joblib)
```

### Step 1: Merge & Deduplicate (`merge_and_clean.py`)
- Loads all 8 raw daily CSV files into one dataframe of **2,830,743 rows x 79 columns**.
- Removes **308,381 duplicate records** (10.89%), leaving **2,522,362 unique records**.
- Output: `CICIDS2017_merged_deduplicated.csv`

### Step 2: Clean & Separate Target (`preprocess.py`)
- Replaces `+inf` / `-inf` with `NaN` and drops those rows (**1,564 rows**), leaving **2,520,798**.
- Confirms all 78 feature columns are numeric (int64 / float64) and separates features (X) from the label (y).
- Output: `CICIDS2017_cleaned_X_y.csv`

### Step 3: Feature Reduction (`correlation_reduction.py`)
- Drops **8 zero-variance features** (e.g. `Bwd PSH Flags`, `Fwd Avg Bulk Rate`).
- Computes the absolute Pearson correlation matrix (39 pairs above threshold) and drops **23 redundant features** at abs(r) > 0.95 (e.g. `SYN Flag Count`, which correlates 1.0 with `Fwd PSH Flags`).
- Reduces **78 features to 47**.
- Outputs: `CICIDS2017_reduced.csv`, `remaining_features.txt`

### Step 4: Split, Scale, Encode (`scale_and_split.py`)
- **Stratified 80:20 split** (train 2,016,638 / test 504,160) so each attack class keeps the same proportion in both sets.
- **`StandardScaler` fit on the training set only**, then applied to both sets.
- **`LabelEncoder`** maps class names (`BENIGN`, `DDoS`, ...) to integers `0`-`14`.
- Outputs: `train_data.npz` (196.20 MB), `test_data.npz` (49.02 MB), `scaler.joblib`, `label_encoder.joblib`

### Step 5: Validate (`validate.py`)
- Checks the output of every stage against the expected numbers (33 checks) and exits with code 1 on any failure. See [Data Quality Checks](#-data-quality-checks).

### Step 6: Load to PostgreSQL (`load_to_postgres.py`)
- Builds a star schema (`dim_attack_type`, `fact_flows`) in PostgreSQL and loads all 2,520,798 rows. See [PostgreSQL Warehouse](#-postgresql-warehouse).

### Benchmark (`parquet_duckdb_benchmark.py`)
- Run after Step 1. Converts `CICIDS2017_merged_deduplicated.csv` to Parquet (ZSTD) with DuckDB, compares file sizes, and times the same aggregation four ways (pandas/DuckDB on CSV/Parquet).
- Output: `CICIDS2017_merged_deduplicated.parquet` (not committed)

> Large generated files are not committed to the repo. Run the pipeline locally to produce them.

---

## ✅ Data Quality Checks

`validate.py` verifies the output of every stage against the expected numbers and exits with code 1 if anything is wrong, so an orchestrator or CI job can stop a bad run. It prints PASS or FAIL for each of **33 checks** and reports every failure in one run, instead of stopping at the first one.

| Stage | Checks |
|---|---|
| Merge & deduplicate | Row count, column count, **zero duplicate rows**, Label column present, 15 classes |
| Clean & separate target | Row count, 78 numeric features, **no missing / NaN / infinite values**, 15 classes |
| Feature reduction | 47 features, **no constant features**, **no feature pair with abs(r) > 0.95** (highest: 0.9472), `remaining_features.txt` matches the CSV |
| Split, scale, encode | Train / test row counts, no NaN or infinity, **train mean 0 and std 1**, labels 0-14, **each class about 20% in test**, scaler and encoder match the data |

**Performance:** the first version re-read each CSV from disk for every check and took **698.6 s**. Loading each CSV into DuckDB once and reusing it cut this to **155.4 s (4.5x faster)** with identical results.

**Scope and limits:**
- The expected values (row counts, feature counts, class count) are the baseline numbers from this dataset, stored in one `EXPECTED` block at the top of `validate.py`. If the pipeline is changed on purpose, update them there.
- The checks currently run after the whole pipeline, not between stages. Wiring them between stages is part of the Airflow step.

```bash
python validate.py
```

---

## 🐘 PostgreSQL Warehouse

The reduced dataset is loaded into PostgreSQL 16 (running in Docker) as a **star schema**:

| Table | Rows | Purpose |
|---|---:|---|
| `dim_attack_type` | 15 | One row per traffic class: id, name, `is_attack` flag |
| `fact_flows` | 2,520,798 | One row per network flow: 47 numeric features + `attack_type_id` |

`load_to_postgres.py` bulk-loads the CSV with `COPY` into a staging table, swaps each label for its dimension id, and **verifies the total and every per-class count against the expected values before committing**. If anything differs, the whole load is rolled back and nothing is saved. A full load takes about **62.6 s**. Credentials are read from a git-ignored `.env` file, never hard-coded.

Example results (queries in `sql/analytics_queries.sql`):

| Query | Result |
|---|---|
| Attack vs benign | 83.11% benign (2,095,057), 16.89% attack (425,741) |
| Rarest classes | Heartbleed 11, Web Attack - Sql Injection 21, Infiltration 36 |
| Longest average flow | Heartbleed, Infiltration, DoS Hulk, DoS slowloris, DoS Slowhttptest (the slow DoS attacks hold connections open for about 60 s) |
| Shortest average flow | PortScan, Bot |

An index on `fact_flows(attack_type_id)` lets per-class lookups run as an index-only scan (50.9 ms for a count on one class).

**Notes:**
- The web-attack labels contain a non-ASCII dash in the raw data. The loader normalizes it to `-` in the database only; the CSV files are unchanged.
- `dim_capture_day` is not built yet, because the capture day is not kept after the merge step.
- The database listens on host port **5433** (not the default 5432) to avoid clashing with other local installs.

---

## 🛠️ Orchestration (Apache Airflow)

The whole pipeline runs as an Apache Airflow 3 DAG (`dags/cicids2017_pipeline.py`) in Docker, one task per step, in strict order:

```
check_raw_files -> merge_and_deduplicate -> clean_and_separate_target -> reduce_features
    -> split_scale_encode -> validate_outputs -> load_to_postgres
```

- **Validation gates the warehouse.** `validate_outputs` runs `validate.py` (33 checks). If any check fails, the task fails and `load_to_postgres` never runs, so bad data cannot reach the database. I tested this failure path on Airflow 3.4.0 with a stub project.
- **Fail fast on missing input.** `check_raw_files` stops the run immediately unless all 8 raw CSV files are present.
- **Retries, timeouts, logs.** Each step retries once after 2 minutes, has an execution timeout, and keeps its own log in the Airflow UI. Only one run can be active at a time.
- **Manual trigger.** The dataset is static, so the DAG has no schedule.

### First orchestrated run (all tasks succeeded on try 1)

![Airflow DAG run, all 7 tasks green](Benchmark/Apache_Airflow.png)

| Task | Airflow run (Docker) | v1 baseline (native scripts) |
|---|---:|---:|
| `check_raw_files` | 4.8 s | n/a |
| `merge_and_deduplicate` | 3 min 46 s | 102.68 s |
| `clean_and_separate_target` | 3 min 12 s | 74.65 s |
| `reduce_features` | 2 min 13 s | 68.61 s |
| `split_scale_encode` | 48.2 s | 31.27 s |
| `validate_outputs` | 3 min 1 s | 155.4 s |
| `load_to_postgres` | 53.7 s | 62.6 s |
| **Whole DAG** | **14 min 4 s** | n/a |

The four data steps took about 599 s in Airflow against 277 s natively, so roughly **2.2x slower**. My working explanation is that the project folder is a Windows drive shared into the Linux container, which makes the heavy CSV reads and writes slow. I have not isolated that cause yet. This is also the cost the Parquet migration on the roadmap targets, since writing intermediate CSVs was already 63% of the v1 runtime.

Run it:

```bash
docker compose up -d --build      # builds the Airflow image and starts PostgreSQL + Airflow
```

Open http://localhost:8080, select `cicids2017_pipeline` and click **Trigger**. Docker needs about 10 GB of memory on a 15 GB machine (WSL2: `memory=10GB` in `.wslconfig`).

---

## ⚠️ Known Limitations

- **Feature-selection leakage (mild).** The constant-feature and correlation steps (Step 3) are computed on the full dataset *before* the train/test split. They are unsupervised and never use labels, so the effect is small, but it is not strictly leakage-free. The scaler *is* fit on training data only. Moving Step 3 to run after the split, on the training set only, is on the roadmap.
- **Known dataset issues.** CIC-IDS2017 has documented flow-construction and labeling errors (Engelen et al., 2021, *"Troubleshooting an Intrusion Detection Dataset: the CICIDS2017 Case Study"*). This pipeline does not correct them, so results should be read as benchmark-style, not production-grade.
- **Heavy class imbalance.** BENIGN is about 83% of the data, while Heartbleed has 11 records. Stratification keeps rare classes in both splits, but evaluation on them will be noisy.
- **Label encoding artifact.** The raw labels for web attacks contain a non-ASCII dash that some environments show as `?`. The PostgreSQL loader normalizes it, but the CSV files and the saved label encoder still hold the raw labels.
- **Single-machine benchmarks.** All timings come from one laptop and one query. Treat them as a comparison between approaches, not as absolute numbers.
- **Local-only Airflow setup.** Airflow runs in `standalone` mode with a SQLite metadata database and no login screen. That is fine for local development on one machine, but not for a shared or production deployment (that would use a server database and a proper executor and authentication).
- **Orchestrated run is slower than native.** See the timings above; the intermediate CSV files make it I/O heavy.
- **Dataset-specific validation.** `validate.py` and the loader check against the known numbers of this dataset and this pipeline run. They are not generic validators, and `validate.py` does not yet detect train/test row overlap.

---

## 🚀 How to Run

### 1. Get the dataset
Download from Kaggle: [CIC-IDS2017](https://www.kaggle.com/datasets/cicdataset/cicids2017). Extract the **8 raw CSV files** into the repository root.

### 2. Set up the environment
```bash
git clone https://github.com/drcdebtosh/intrusion-detection-dataset-clean.git
cd intrusion-detection-dataset-clean

python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Run the pipeline in order
```bash
python merge_and_clean.py          # Step 1
python preprocess.py               # Step 2
python correlation_reduction.py    # Step 3
python scale_and_split.py          # Step 4
```

### 4. Validate the outputs
```bash
python validate.py                   # 33 checks, exits with code 1 on any failure
```

### 5. Load into PostgreSQL
Requires Docker. Create a `.env` file in the repository root (it is git-ignored) with your own values:

```
POSTGRES_USER=ids_user
POSTGRES_PASSWORD=<choose-a-password>
POSTGRES_DB=ids_warehouse
```

Use only letters, numbers and underscores in the password. Then:

```bash
docker compose up -d                 # start PostgreSQL (wait until `docker compose ps` shows "healthy")
python load_to_postgres.py           # create tables and load 2.5M rows
```

Try the example queries: `docker exec -it ids_postgres psql -U ids_user -d ids_warehouse`, then paste from `sql/analytics_queries.sql`.

### 6. (Optional) Run everything with Airflow instead of steps 3 to 5
```bash
docker compose up -d --build       # first build takes several minutes
```
Open http://localhost:8080, select `cicids2017_pipeline`, click **Trigger**. Airflow runs steps 3 to 5 in order and stops before the load if validation fails.

### 7. (Optional) Run the Parquet + DuckDB benchmark
```bash
python parquet_duckdb_benchmark.py   # needs Step 1 output
```

---

## 💡 Design Decisions

1. **Deduplicate first.** Duplicate flows appearing in both train and test inflate scores because the model is tested on records it has already seen.
2. **Drop redundant features.** Many features measure the same thing (e.g. `Total Fwd Packets` vs `Subflow Fwd Packets`, r = 1.00). Removing them reduces multicollinearity and compute.
3. **Fit the scaler on train only.** Fitting on the full dataset leaks test-set mean and variance into training.
4. **Stratify the split.** A plain random split could leave rare attack classes out of the test set entirely.
5. **Save the scaler and encoder.** `scaler.joblib` and `label_encoder.joblib` make inference-time preprocessing identical to training.
6. **Store arrays as compressed `.npz`.** Binary arrays are much smaller than float strings in CSV (537.83 MB -> 245.22 MB for the same 47 features).
7. **Move intermediate storage to Parquet + DuckDB.** The benchmark shows a columnar format and an analytical engine cut both file size (70%) and query time (up to ~107x) on the same data, so the next pipeline version replaces intermediate CSVs with Parquet.
8. **Validate every stage output automatically.** Silent bad data is worse than a crash. `validate.py` fails loudly with a non-zero exit code, and loads each CSV into memory once instead of re-reading it per check (698.6 s -> 155.4 s).
9. **Model the warehouse as a star schema and verify before committing.** Class names live once in `dim_attack_type` and the fact table stores a small integer id. The load runs in a single transaction and compares per-class counts with the expected values, so a bad load leaves the database unchanged. On the first real run this check caught a label-spelling mismatch.
10. **Orchestrate with a gated DAG.** Each step is its own Airflow task and validation sits between the data steps and the warehouse load. A failed check stops the run instead of silently loading bad data, and every step has its own log, retry and timeout.

---

## 🗺️ Roadmap

**Data engineering upgrade (in progress)**
- [x] Benchmark **Parquet + DuckDB** against CSV + pandas (size and query time, see above)
- [ ] Replace intermediate CSVs with **Parquet** inside the pipeline, partitioned by capture day
- [ ] Complete the 47-feature storage format table (load times, Parquet size)
- [ ] Move dedup and cleaning to **DuckDB** to avoid holding 2.8M rows in pandas memory
- [x] Add **data-quality checks** for every stage output (`validate.py`: schema, null/inf counts, row-count assertions, duplicates, correlation, class distribution before/after split)
- [ ] Run the data-quality checks **between stages** inside the orchestrated pipeline (today one `validate_outputs` task gates the warehouse load)
- [ ] Move constant/correlation feature selection to the **training split only**
- [ ] Normalize label names in the CSVs and the saved label encoder (the PostgreSQL loader already does it) and replace deprecated `inplace=True` pandas calls
- [x] Orchestrate with **Apache Airflow** (Docker), one task per pipeline step (first full run: 7 tasks, 14 min 4 s)
- [x] Load cleaned data into **PostgreSQL** with a star schema (`fact_flows`, `dim_attack_type`) and add analytical SQL queries
- [ ] Add `dim_capture_day` (requires keeping the capture day at merge time)
- [ ] Move thresholds, paths and seed into `config.yaml`
- [ ] Add **pytest** unit tests and a **GitHub Actions** CI workflow
- [ ] Add an architecture diagram and a `docker compose up` quickstart
- [ ] Re-run and report v2 runtime and storage against the v1 baseline above (needs the Parquet migration; first Airflow run is reported in the Orchestration section)

**Modeling (after the pipeline is complete)**
- [ ] Train Random Forest / XGBoost / LightGBM and report Precision, Recall, F1, confusion matrix and ROC-AUC, with attention to rare classes

---

## 🧰 Tech Stack

**Used:** Python, pandas, NumPy, scikit-learn, joblib, DuckDB (benchmarking and validation), PyArrow (Parquet), PostgreSQL 16, Docker Compose, psycopg 3, SQL, Apache Airflow 3

**Planned:** pytest, GitHub Actions