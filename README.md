# CIC-IDS2017 Network Traffic Data Pipeline

A reproducible, scaler-leakage-free data preparation pipeline for the **CIC-IDS2017** intrusion detection dataset. It takes 8 raw daily CSV files (2.83M network-flow records) and produces clean, deduplicated, scaled, stratified train/test arrays ready for modeling.

> **Status:** Stage 1 (batch preprocessing in Python) is complete and verified. Stage 2 (data engineering upgrade) is in progress. Done so far: the **Parquet + DuckDB benchmark** (up to ~107x faster queries, 70% smaller files, see [Benchmarks](#-benchmarks-csv-vs-parquet-pandas-vs-duckdb)) and **automated data-quality checks** (33 checks across all stages, see [Data Quality Checks](#-data-quality-checks)). PostgreSQL and Airflow are next. See the [Roadmap](#-roadmap).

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
| Web Attack - SQL Injection | 21 | 17 | 4 |
| Heartbleed | 11 | 9 | 2 |

The stratified split keeps every class at the same proportion in train and test. Even so, the test set holds only 2 Heartbleed, 4 SQL Injection and 7 Infiltration records, so metrics for these classes are statistically unreliable.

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

Run it after the pipeline:

```bash
python validate.py
```

---

## ⚠️ Known Limitations

- **Feature-selection leakage (mild).** The constant-feature and correlation steps (Step 3) are computed on the full dataset *before* the train/test split. They are unsupervised and never use labels, so the effect is small, but it is not strictly leakage-free. The scaler *is* fit on training data only. Moving Step 3 to run after the split, on the training set only, is on the roadmap.
- **Known dataset issues.** CIC-IDS2017 has documented flow-construction and labeling errors (Engelen et al., 2021, *"Troubleshooting an Intrusion Detection Dataset: the CICIDS2017 Case Study"*). This pipeline does not correct them, so results should be read as benchmark-style, not production-grade.
- **Heavy class imbalance.** BENIGN is about 83% of the data, while Heartbleed has 11 records. Stratification keeps rare classes in both splits, but evaluation on them will be noisy.
- **Label encoding artifact.** The raw labels for web attacks contain a non-ASCII dash that some environments show as `?`. Label normalization is on the roadmap.
- **Single-machine benchmarks.** All timings come from one laptop and one query. Treat them as a comparison between approaches, not as absolute numbers.
- **Dataset-specific validation.** `validate.py` checks against the known numbers of this dataset and this pipeline run. It is not a generic validator, and it does not yet detect train/test row overlap.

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

### 5. (Optional) Run the Parquet + DuckDB benchmark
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

---

## 🗺️ Roadmap

**Data engineering upgrade (in progress)**
- [x] Benchmark **Parquet + DuckDB** against CSV + pandas (size and query time, see above)
- [ ] Replace intermediate CSVs with **Parquet** inside the pipeline, partitioned by capture day
- [ ] Complete the 47-feature storage format table (load times, Parquet size)
- [ ] Move dedup and cleaning to **DuckDB** to avoid holding 2.8M rows in pandas memory
- [x] Add **data-quality checks** for every stage output (`validate.py`: schema, null/inf counts, row-count assertions, duplicates, correlation, class distribution before/after split)
- [ ] Run the data-quality checks **between stages** inside the orchestrated pipeline
- [ ] Move constant/correlation feature selection to the **training split only**
- [ ] Normalize label names (remove the non-ASCII dash) and replace deprecated `inplace=True` pandas calls
- [ ] Orchestrate with **Apache Airflow** (Docker), one task per pipeline step
- [ ] Load cleaned data into **PostgreSQL** with a star schema (`fact_flows`, `dim_attack_type`, `dim_capture_day`) and add analytical SQL queries
- [ ] Move thresholds, paths and seed into `config.yaml`
- [ ] Add **pytest** unit tests and a **GitHub Actions** CI workflow
- [ ] Add an architecture diagram and a `docker compose up` quickstart
- [ ] Re-run and report v2 runtime and storage against the v1 baseline above

**Modeling (after the pipeline is complete)**
- [ ] Train Random Forest / XGBoost / LightGBM and report Precision, Recall, F1, confusion matrix and ROC-AUC, with attention to rare classes

---

## 🧰 Tech Stack

**Used:** Python, pandas, NumPy, scikit-learn, joblib, DuckDB (benchmarking and validation), PyArrow (Parquet)

**Planned:** Apache Airflow, Docker, PostgreSQL, pytest, GitHub Actions