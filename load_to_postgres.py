"""
load_to_postgres.py - load the reduced CIC-IDS2017 data into PostgreSQL.

Creates two tables:
    dim_attack_type  one row per traffic class (15 rows)
    fact_flows       one row per network flow (47 numeric features + attack_type_id)

Run from the project folder, with Docker Postgres running (docker compose up -d):

    python load_to_postgres.py

Safe to re-run: it drops and rebuilds both tables each time.
Credentials come from the .env file (never hard-code passwords).
"""
import os
import re
import sys
import time

import joblib
import psycopg
from dotenv import load_dotenv

CSV = "CICIDS2017_reduced.csv"
ENCODER = "label_encoder.joblib"

# Expected results, from the README (same numbers validate.py checks)
EXPECTED_ROWS = 2_520_798
EXPECTED_CLASS_COUNTS = {
    "BENIGN": 2_095_057, "DoS Hulk": 172_846, "DDoS": 128_014, "PortScan": 90_694,
    "DoS GoldenEye": 10_286, "FTP-Patator": 5_931, "DoS slowloris": 5_385,
    "DoS Slowhttptest": 5_228, "SSH-Patator": 3_219, "Bot": 1_948,
    "Web Attack - Brute Force": 1_470, "Web Attack - XSS": 652,
    "Infiltration": 36, "Web Attack - Sql Injection": 21, "Heartbleed": 11,
}


def clean_label(label):
    """Replace any run of non-printable-ASCII characters (the odd dash in the
    web-attack labels) with '-'. The SQL below uses the same rule."""
    return re.sub(r"[^ -~]+", "-", label)


def snake(col):
    """' Flow Bytes/s' -> 'flow_bytes_s'"""
    return re.sub(r"[^0-9a-zA-Z]+", "_", col.strip()).strip("_").lower()


def read_header(csv_path):
    with open(csv_path, encoding="utf-8-sig", errors="replace") as f:
        return f.readline().rstrip("\r\n").split(",")


def connect():
    load_dotenv()
    missing = [k for k in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
               if not os.getenv(k)]
    if missing:
        sys.exit(f"Missing in .env: {', '.join(missing)}")
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5433")),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        options="-c client_encoding=UTF8",   # same text encoding on every machine
    )


def step(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def load(conn, csv_path, encoder_path, expected_rows, expected_counts):
    t0 = time.perf_counter()

    # ---- 1. Work out the columns from the CSV header -----------------------
    header = read_header(csv_path)
    label_raw = next((c for c in header if c.strip().lower() == "label"), None)
    if label_raw is None:
        sys.exit("No Label column found in the CSV header")
    feature_raw = [c for c in header if c != label_raw]
    features = [snake(c) for c in feature_raw]
    if len(set(features)) != len(features):
        sys.exit("Two columns have the same name after cleaning; fix the names first")
    step(f"CSV has {len(features)} feature columns + label")

    # staging columns must follow the CSV column order exactly
    staging_cols = ["label" if c == label_raw else snake(c) for c in header]
    stage_def = ", ".join(f'"{c}" ' + ("TEXT" if c == "label" else "DOUBLE PRECISION")
                          for c in staging_cols)
    feat_def = ", ".join(f'"{c}" DOUBLE PRECISION NOT NULL' for c in features)
    feat_list = ", ".join(f'"{c}"' for c in features)
    feat_list_s = ", ".join(f's."{c}"' for c in features)

    # ---- 2. Dimension rows: ids come from the saved label encoder ----------
    encoder = joblib.load(encoder_path)
    classes = [clean_label(str(c)) for c in encoder.classes_]
    if len(set(classes)) != len(classes):
        sys.exit("Two classes have the same name after cleaning")
    dim_rows = [(i, name, name != "BENIGN") for i, name in enumerate(classes)]

    with conn.cursor() as cur:
        # ---- 3. Rebuild the tables -------------------------------------------
        step("Creating tables")
        cur.execute("DROP TABLE IF EXISTS fact_flows, staging_flows, dim_attack_type CASCADE")
        cur.execute("""
            CREATE TABLE dim_attack_type (
                attack_type_id SMALLINT PRIMARY KEY,
                attack_type    TEXT NOT NULL UNIQUE,
                is_attack      BOOLEAN NOT NULL
            )""")
        cur.executemany("INSERT INTO dim_attack_type VALUES (%s, %s, %s)", dim_rows)
        cur.execute(f"""
            CREATE TABLE fact_flows (
                flow_id        BIGSERIAL PRIMARY KEY,
                attack_type_id SMALLINT NOT NULL REFERENCES dim_attack_type (attack_type_id),
                {feat_def}
            )""")
        cur.execute(f"CREATE UNLOGGED TABLE staging_flows ({stage_def})")

        # ---- 4. Bulk-load the CSV into staging with COPY --------------------
        step("Loading CSV into staging with COPY (a few minutes)")
        with open(csv_path, encoding="utf-8", errors="replace", newline="") as f, \
                cur.copy("COPY staging_flows FROM STDIN WITH (FORMAT csv, HEADER true)") as copy:
            while chunk := f.read(1 << 20):
                copy.write(chunk)
        staged = cur.execute("SELECT COUNT(*) FROM staging_flows").fetchone()[0]
        step(f"Staged {staged:,} rows")

        # ---- 5. Move into the fact table, swapping label text for its id ----
        step("Inserting into fact_flows")
        cur.execute(f"""
            INSERT INTO fact_flows (attack_type_id, {feat_list})
            SELECT d.attack_type_id, {feat_list_s}
            FROM staging_flows s
            JOIN dim_attack_type d
              ON d.attack_type = regexp_replace(s.label, '[^ -~]+', '-', 'g')""")
        cur.execute("DROP TABLE staging_flows")

        step("Creating index and updating statistics")
        cur.execute("CREATE INDEX idx_fact_flows_attack ON fact_flows (attack_type_id)")
        cur.execute("ANALYZE fact_flows")

        # ---- 6. Verify before committing ------------------------------------
        loaded = cur.execute("SELECT COUNT(*) FROM fact_flows").fetchone()[0]
        per_class = dict(cur.execute("""
            SELECT d.attack_type, COUNT(*)
            FROM fact_flows f JOIN dim_attack_type d USING (attack_type_id)
            GROUP BY 1""").fetchall())

    problems = []
    if staged != expected_rows:
        problems.append(f"CSV rows {staged:,}, expected {expected_rows:,}")
    if loaded != staged:
        problems.append(f"fact_flows has {loaded:,} rows but {staged:,} were staged "
                        f"(some labels did not match dim_attack_type)")
    if per_class != expected_counts:
        for name in sorted(set(per_class) | set(expected_counts)):
            if per_class.get(name) != expected_counts.get(name):
                problems.append(f"class '{name}': {per_class.get(name)} loaded, "
                                f"expected {expected_counts.get(name)}")
    if problems:
        conn.rollback()
        print("\nVERIFICATION FAILED, nothing was saved:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)

    conn.commit()
    step(f"Done in {time.perf_counter() - t0:.1f}s: {loaded:,} rows, "
         f"{len(per_class)} classes, all counts match the README")


def main():
    for p in (CSV, ENCODER):
        if not os.path.exists(p):
            sys.exit(f"File not found: {p} (run the pipeline first)")
    with connect() as conn:
        load(conn, CSV, ENCODER, EXPECTED_ROWS, EXPECTED_CLASS_COUNTS)


if __name__ == "__main__":
    main()