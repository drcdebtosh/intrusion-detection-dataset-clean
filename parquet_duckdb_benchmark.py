import os, time, statistics
import duckdb
import pandas as pd

CSV = "CICIDS2017_merged_deduplicated.csv"
PARQUET = "CICIDS2017_merged_deduplicated.parquet"

# Find the real column names (this dataset sometimes has leading spaces)
cols = pd.read_csv(CSV, nrows=0).columns
label = next(c for c in cols if c.strip() == "Label")
dur = next(c for c in cols if c.strip() == "Flow Duration")

con = duckdb.connect()

# 1. Convert CSV -> Parquet
t = time.perf_counter()
con.execute(f"COPY (SELECT * FROM read_csv_auto('{CSV}')) "
            f"TO '{PARQUET}' (FORMAT PARQUET, COMPRESSION ZSTD)")
print(f"Convert CSV -> Parquet: {time.perf_counter() - t:.1f}s")

# 2. File sizes
print(f"CSV size:     {os.path.getsize(CSV) / 1e6:.1f} MB")
print(f"Parquet size: {os.path.getsize(PARQUET) / 1e6:.1f} MB")

# 3. Same question asked four ways: rows and average duration per label
SQL = f'SELECT "{label}", COUNT(*), AVG("{dur}") FROM {{src}} GROUP BY 1'

def pandas_csv():
    df = pd.read_csv(CSV)
    return df.groupby(label)[dur].agg(["count", "mean"])

def pandas_parquet():
    df = pd.read_parquet(PARQUET, columns=[label, dur])
    return df.groupby(label)[dur].agg(["count", "mean"])

def duck_csv():
    return con.execute(SQL.format(src=f"read_csv_auto('{CSV}')")).fetchdf()

def duck_parquet():
    return con.execute(SQL.format(src=f"'{PARQUET}'")).fetchdf()

for name, fn in [("pandas on CSV", pandas_csv),
                 ("pandas on Parquet", pandas_parquet),
                 ("DuckDB on CSV", duck_csv),
                 ("DuckDB on Parquet", duck_parquet)]:
    times = []
    for _ in range(3):
        t = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t)
    print(f"{name}: median {statistics.median(times):.2f}s")