"""
validate.py - data-quality checks for the CIC-IDS2017 pipeline.

Run it from the project folder AFTER the pipeline has produced its files:

    python validate.py

Every check prints PASS or FAIL. If any check fails, the script exits with
code 1, so a scheduler (Airflow) or CI (GitHub Actions) can stop the pipeline.
Checks do not stop at the first failure, so you see every problem in one run.
"""
import os
import re
import sys
import time

import duckdb
import joblib
import numpy as np

# ---------------------------------------------------------------------------
# What we expect. These are the baseline numbers from the README.
# If you intentionally change the pipeline, update them here (one place).
# ---------------------------------------------------------------------------
FILES = {
    "merged": "CICIDS2017_merged_deduplicated.csv",
    "cleaned": "CICIDS2017_cleaned_X_y.csv",
    "reduced": "CICIDS2017_reduced.csv",
    "features": "remaining_features.txt",
    "train": "train_data.npz",
    "test": "test_data.npz",
    "scaler": "scaler.joblib",
    "encoder": "label_encoder.joblib",
}
EXPECTED = {
    "merged_rows": 2_522_362,
    "merged_cols": 79,          # 78 features + Label
    "cleaned_rows": 2_520_798,
    "cleaned_features": 78,
    "reduced_features": 47,
    "n_classes": 15,
    "train_rows": 2_016_638,
    "test_rows": 504_160,
    "corr_threshold": 0.95,
    "test_share": 0.20,         # stratified 80:20 split
    "share_tolerance": 0.03,
}

con = duckdb.connect()
results = []


# ---------------------------------------------------------------------------
# Tiny helpers
# ---------------------------------------------------------------------------
def check(name, ok, detail=""):
    """Record and print one check."""
    ok = bool(ok)
    results.append((name, ok))
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name}" + (f"  ->  {detail}" if detail else ""))
    return ok


_loaded = {}


def csv_src(path):
    """Read each CSV from disk ONCE into an in-memory DuckDB table, then reuse it.

    Re-reading an 800 MB CSV for every check was what made the first version slow.
    sample_size=-1 looks at every row to decide column types (safer).
    """
    if path not in _loaded:
        table = "t_" + re.sub(r"\W", "_", path)
        con.execute(f"CREATE TEMP TABLE {table} AS "
                    f"SELECT * FROM read_csv_auto('{path}', sample_size=-1)")
        _loaded[path] = table
    return _loaded[path]


def free(path):
    """Drop a table once its stage is finished, to give the memory back."""
    table = _loaded.pop(path, None)
    if table:
        con.execute(f"DROP TABLE IF EXISTS {table}")


def describe(path):
    rows = con.execute(f"DESCRIBE SELECT * FROM {csv_src(path)}").fetchall()
    return [r[0] for r in rows], [r[1] for r in rows]


def find_label(cols):
    for c in cols:
        if c.strip().lower() == "label":
            return c
    return None


NUMERIC_TYPES = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT",
                 "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT",
                 "FLOAT", "DOUBLE", "DECIMAL")


def is_numeric(type_name):
    return type_name.startswith(NUMERIC_TYPES)


def scalar(sql):
    return con.execute(sql).fetchone()[0]


# ---------------------------------------------------------------------------
# Stage 1: merged + deduplicated CSV
# ---------------------------------------------------------------------------
def validate_merged(path, exp_rows, exp_cols, n_classes):
    print(f"\n== Stage 1: merge and deduplicate ({path}) ==")
    cols, _ = describe(path)
    n = scalar(f"SELECT COUNT(*) FROM {csv_src(path)}")
    check("merged: row count", n == exp_rows, f"{n:,} rows, expected {exp_rows:,}")
    check("merged: column count", len(cols) == exp_cols,
          f"{len(cols)} columns, expected {exp_cols}")

    unique = scalar(f"SELECT COUNT(*) FROM (SELECT DISTINCT * FROM {csv_src(path)})")
    check("merged: no duplicate rows", unique == n, f"{n - unique:,} duplicate rows")

    label = find_label(cols)
    if check("merged: Label column exists", label is not None):
        k = scalar(f'SELECT COUNT(DISTINCT "{label}") FROM {csv_src(path)}')
        check("merged: number of classes", k == n_classes, f"{k} classes, expected {n_classes}")


# ---------------------------------------------------------------------------
# Stages 2 and 3: cleaned CSV and reduced CSV
# strict=True adds the feature-reduction checks (only valid for the reduced file)
# ---------------------------------------------------------------------------
def validate_features_csv(tag, path, exp_rows, exp_features, n_classes,
                          strict=False, corr_threshold=0.95):
    print(f"\n== {tag} ({path}) ==")
    cols, types = describe(path)
    label = find_label(cols)
    check(f"{tag}: Label column exists", label is not None)
    feats = [c for c in cols if c != label]

    check(f"{tag}: feature count", len(feats) == exp_features,
          f"{len(feats)} features, expected {exp_features}")

    non_numeric = [c for c, t in zip(cols, types) if c != label and not is_numeric(t)]
    if not check(f"{tag}: all features numeric", not non_numeric,
                 ", ".join(non_numeric[:5])):
        print("   (skipping remaining checks for this file: non-numeric columns)")
        return

    n = scalar(f"SELECT COUNT(*) FROM {csv_src(path)}")
    check(f"{tag}: row count", n == exp_rows, f"{n:,} rows, expected {exp_rows:,}")

    cond = " OR ".join(
        f'"{c}" IS NULL OR NOT isfinite(CAST("{c}" AS DOUBLE))' for c in feats)
    bad = scalar(f"SELECT COUNT(*) FROM {csv_src(path)} WHERE {cond}")
    check(f"{tag}: no missing / NaN / infinite values", bad == 0, f"{bad:,} bad rows")

    if label is not None:
        k = scalar(f'SELECT COUNT(DISTINCT "{label}") FROM {csv_src(path)}')
        check(f"{tag}: number of classes", k == n_classes, f"{k} classes, expected {n_classes}")

    if strict:
        agg = ", ".join(f'MIN("{c}") = MAX("{c}")' for c in feats)
        flags = con.execute(f"SELECT {agg} FROM {csv_src(path)}").fetchone()
        constant = [c for c, f in zip(feats, flags) if f]
        check(f"{tag}: no constant (zero-variance) features", not constant,
              ", ".join(constant[:5]))

        cols_sql = ", ".join(f'"{c}"' for c in feats)
        df = con.execute(f"SELECT {cols_sql} FROM {csv_src(path)}").fetchdf()
        corr = np.array(df.corr().abs(), dtype=float)
        np.fill_diagonal(corr, 0)
        worst = float(np.nanmax(corr))
        check(f"{tag}: no feature pair with |r| > {corr_threshold}",
              worst <= corr_threshold + 1e-9, f"highest |r| = {worst:.4f}")


def validate_feature_list(path, reduced_csv, exp_features):
    print(f"\n== Feature list ({path}) ==")
    with open(path, encoding="utf-8", errors="replace") as f:
        names = [line.strip() for line in f if line.strip()]
    cols, _ = describe(reduced_csv)
    label = find_label(cols)
    in_csv = {c.strip() for c in cols if c != label}
    check("features.txt: feature count", len(names) == exp_features,
          f"{len(names)} names, expected {exp_features}")
    check("features.txt: matches columns of the reduced CSV", set(names) == in_csv,
          f"only in txt: {sorted(set(names) - in_csv)[:3]}, only in csv: {sorted(in_csv - set(names))[:3]}")


# ---------------------------------------------------------------------------
# Stage 4: train/test arrays, scaler and label encoder
# ---------------------------------------------------------------------------
def load_xy(path):
    """Load an .npz that holds one 2-D array (features) and one 1-D array (labels)."""
    with np.load(path, allow_pickle=False) as d:
        keys = list(d.files)
        arrays = {k: d[k] for k in keys}
    xs = [a for a in arrays.values() if a.ndim == 2]
    ys = [a for a in arrays.values() if a.ndim == 1]
    if len(xs) != 1 or len(ys) != 1:
        raise ValueError(f"expected one 2-D and one 1-D array in {path}, found keys {keys}")
    return xs[0], ys[0], keys


def validate_arrays(train_path, test_path, scaler_path, encoder_path, exp_train, exp_test,
                    n_features, n_classes, test_share, tolerance):
    print(f"\n== Stage 4: split, scale, encode ({train_path}, {test_path}) ==")
    Xtr, ytr, ktr = load_xy(train_path)
    Xte, yte, kte = load_xy(test_path)
    print(f"   arrays found: train {ktr}, test {kte}")

    check("train: row count", Xtr.shape[0] == exp_train, f"{Xtr.shape[0]:,}, expected {exp_train:,}")
    check("test: row count", Xte.shape[0] == exp_test, f"{Xte.shape[0]:,}, expected {exp_test:,}")
    check("X and y lengths match", len(ytr) == Xtr.shape[0] and len(yte) == Xte.shape[0])
    check("feature count in train and test",
          Xtr.shape[1] == n_features and Xte.shape[1] == n_features,
          f"train {Xtr.shape[1]}, test {Xte.shape[1]}, expected {n_features}")
    check("no NaN / infinite values in X",
          bool(np.isfinite(Xtr).all()) and bool(np.isfinite(Xte).all()))

    # Scaler was fit on train only, so TRAIN features should have mean ~0 and std ~1
    mean_err = float(np.abs(Xtr.mean(axis=0)).max())
    stds = Xtr.std(axis=0)
    check("train features scaled (mean ~ 0)", mean_err < 0.01, f"largest |mean| = {mean_err:.5f}")
    check("train features scaled (std ~ 1)", bool(np.all(np.abs(stds - 1) < 0.05)),
          f"std range {stds.min():.3f} to {stds.max():.3f}")

    classes = np.arange(n_classes)
    check("train labels are exactly 0..N-1", np.array_equal(np.unique(ytr), classes))
    check("test labels are exactly 0..N-1", np.array_equal(np.unique(yte), classes))

    off = []
    for c in classes:
        tr, te = int((ytr == c).sum()), int((yte == c).sum())
        share = te / (tr + te) if tr + te else 0.0
        if abs(share - test_share) > tolerance:
            off.append(f"class {c}: {share:.3f}")
    check(f"stratified split (each class ~{test_share:.0%} in test)", not off, "; ".join(off[:3]))

    scaler = joblib.load(scaler_path)
    encoder = joblib.load(encoder_path)
    check("scaler expects the same number of features",
          getattr(scaler, "n_features_in_", None) == Xtr.shape[1],
          f"scaler {getattr(scaler, 'n_features_in_', None)}, data {Xtr.shape[1]}")
    check("label encoder has the expected classes", len(encoder.classes_) == n_classes,
          f"{len(encoder.classes_)} classes, expected {n_classes}")


# ---------------------------------------------------------------------------
# Run everything
# ---------------------------------------------------------------------------
def run_stage(name, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except Exception as e:  # a crash inside a stage is itself a failed check
        check(f"{name}: ran without errors", False, repr(e))


def main():
    t0 = time.perf_counter()
    missing = [p for p in FILES.values() if not os.path.exists(p)]
    if missing:
        print("Missing files (run the pipeline first):")
        for p in missing:
            print(f"  - {p}")
        sys.exit(1)

    E, F = EXPECTED, FILES
    run_stage("Stage 1", validate_merged, F["merged"], E["merged_rows"], E["merged_cols"], E["n_classes"])
    free(F["merged"])
    run_stage("Stage 2", validate_features_csv, "Stage 2: clean and separate target", F["cleaned"],
              E["cleaned_rows"], E["cleaned_features"], E["n_classes"])
    free(F["cleaned"])
    run_stage("Stage 3", validate_features_csv, "Stage 3: feature reduction", F["reduced"],
              E["cleaned_rows"], E["reduced_features"], E["n_classes"],
              strict=True, corr_threshold=E["corr_threshold"])
    run_stage("Feature list", validate_feature_list, F["features"], F["reduced"], E["reduced_features"])
    free(F["reduced"])
    run_stage("Stage 4", validate_arrays, F["train"], F["test"], F["scaler"], F["encoder"],
              E["train_rows"], E["test_rows"], E["reduced_features"], E["n_classes"],
              E["test_share"], E["share_tolerance"])

    failed = [name for name, ok in results if not ok]
    print("\n" + "=" * 60)
    print(f"{len(results) - len(failed)} passed, {len(failed)} failed "
          f"({time.perf_counter() - t0:.1f}s)")
    if failed:
        print("FAILED CHECKS:")
        for name in failed:
            print(f"  - {name}")
        sys.exit(1)
    print("All data-quality checks passed.")


if __name__ == "__main__":
    main()