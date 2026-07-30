import pandas as pd
import numpy as np
import time
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

def preprocess_cic_ids2017(input_csv="CICIDS2017_merged_deduplicated.csv", output_csv="CICIDS2017_cleaned_X_y.csv"):
    start_time = time.time()
    
    print(f"Loading '{input_csv}'...")
    df = pd.read_csv(input_csv, low_memory=False)
    initial_rows, initial_cols = df.shape
    print(f"Initial shape: {initial_rows:,} rows x {initial_cols} columns")
    
    # ----------------------------------------------------
    # STEP 1: Handle Missing & Infinite Values
    # ----------------------------------------------------
    print("\n--- Step 1: Handling Missing & Infinite Values ---")
    
    # Identify feature columns (all columns except 'Label')
    feature_cols = [c for c in df.columns if c != 'Label']
    
    # Replace infinity with NaN
    print("Replacing +inf and -inf values with NaN...")
    df[feature_cols] = df[feature_cols].replace([np.inf, -np.inf], np.nan)
    
    # Check total missing/nan rows
    nan_rows_before = df.isnull().any(axis=1).sum()
    print(f"Total rows containing NaN or Infinite values: {nan_rows_before:,} ({nan_rows_before/initial_rows*100:.4f}%)")
    
    # Drop rows with NaN / Infinite values
    df.dropna(inplace=True)
    clean_rows = len(df)
    dropped_rows = initial_rows - clean_rows
    print(f"Dropped {dropped_rows:,} rows containing NaN/Inf values.")
    print(f"Cleaned dataset shape: {clean_rows:,} rows x {len(df.columns)} columns")
    
    # ----------------------------------------------------
    # STEP 2 & 3: Separate Features (X) & Label (y) & Remove Non-Numeric Columns
    # ----------------------------------------------------
    print("\n--- Step 2 & 3: Separating Features (X) and Label (y) ---")
    
    # Extract Label (y)
    y = df['Label']
    
    # Drop Label column from features dataframe
    X = df.drop(columns=['Label'])
    
    # Ensure all remaining columns in X are numeric
    non_numeric_in_X = [col for col in X.columns if not pd.api.types.is_numeric_dtype(X[col])]
    if non_numeric_in_X:
        print(f"Removing non-numeric columns from X: {non_numeric_in_X}")
        X = X.drop(columns=non_numeric_in_X)
    else:
        print("Confirmed: All 78 feature columns in X are strictly numeric (int64 / float64).")
        
    print(f"Features (X) shape : {X.shape[0]:,} rows x {X.shape[1]} columns")
    print(f"Target   (y) shape : {y.shape[0]:,} rows")
    
    # Save cleaned processed dataset in chunks to prevent memory errors
    print(f"\nSaving cleaned dataset to '{output_csv}' in chunks...")
    save_start = time.time()
    
    # Re-combine X and y cleanly for storage
    cleaned_df = pd.concat([X, y], axis=1)
    cleaned_df.to_csv(output_csv, index=False, chunksize=100000)
    
    save_time = time.time() - save_start
    file_size_mb = os.path.getsize(output_csv) / (1024 * 1024)
    
    print(f"Successfully saved '{output_csv}' ({save_time:.2f}s)")
    print(f"Cleaned Output File Size: {file_size_mb:.2f} MB")
    print(f"Total Preprocessing Runtime: {time.time() - start_time:.2f}s")
    
    return X, y

if __name__ == "__main__":
    preprocess_cic_ids2017()
