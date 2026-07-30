import pandas as pd
import numpy as np
import time
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

def correlation_reduction(input_csv="CICIDS2017_cleaned_X_y.csv", output_csv="CICIDS2017_reduced.csv", threshold=0.95):
    start_time = time.time()
    
    print(f"Loading '{input_csv}'...")
    df = pd.read_csv(input_csv)
    initial_rows, initial_cols = df.shape
    print(f"Initial shape: {initial_rows:,} rows x {initial_cols} columns")
    
    # Separate Features and Label
    y = df['Label']
    X = df.drop(columns=['Label'])
    
    # 1. Identify and drop constant columns (zero variance)
    print("\nStep 1: Identifying constant columns (zero variance)...")
    constant_cols = [col for col in X.columns if X[col].nunique() <= 1]
    if constant_cols:
        print(f"Found {len(constant_cols)} constant columns to drop: {constant_cols}")
        X = X.drop(columns=constant_cols)
    else:
        print("No constant columns found.")
        
    # 2. Compute absolute correlation matrix
    print("\nStep 2: Computing correlation matrix...")
    corr_start = time.time()
    corr_matrix = X.corr().abs()
    print(f"Correlation matrix computed in {time.time() - corr_start:.2f}s")
    
    # 3. Identify highly correlated features
    print(f"\nStep 3: Identifying highly correlated features (Threshold > {threshold})...")
    
    # Find all pairs above threshold
    high_corr_pairs = []
    for i in range(len(corr_matrix.columns)):
        for j in range(i):
            val = corr_matrix.iloc[i, j]
            if val > threshold:
                high_corr_pairs.append((corr_matrix.columns[j], corr_matrix.columns[i], val))
                
    # Sort pairs by correlation value in descending order
    high_corr_pairs.sort(key=lambda x: x[2], reverse=True)
    
    print(f"Found {len(high_corr_pairs)} highly correlated feature pairs:")
    for f1, f2, val in high_corr_pairs[:30]:  # Show first 30
        print(f"  - {f1} <-> {f2} : {val:.6f}")
    if len(high_corr_pairs) > 30:
        print(f"  ... and {len(high_corr_pairs) - 30} more pairs.")
        
    # Select upper triangle of correlation matrix
    upper = corr_matrix.where(np.triu(np.ones(corr_matrix.shape), k=1).astype(bool))
    
    # Find index of feature columns to drop
    to_drop = [column for column in upper.columns if any(upper[column] > threshold)]
    
    print(f"\nTotal columns marked for removal due to correlation: {len(to_drop)}")
    print(f"Features to drop: {to_drop}")
    
    # Drop columns from X
    X_reduced = X.drop(columns=to_drop)
    
    print(f"\nFeatures remaining in X: {X_reduced.shape[1]} columns")
    print(f"Remaining features: {list(X_reduced.columns)}")
    
    # 4. Save reduced dataset
    print(f"\nSaving reduced dataset to '{output_csv}'...")
    save_start = time.time()
    
    # Combine X_reduced and y
    reduced_df = pd.concat([X_reduced, y], axis=1)
    reduced_df.to_csv(output_csv, index=False)
    
    print(f"Successfully saved '{output_csv}' ({time.time() - save_start:.2f}s)")
    
    file_size_mb = os.path.getsize(output_csv) / (1024 * 1024)
    print(f"Reduced Output File Size: {file_size_mb:.2f} MB")
    print(f"Total Pipeline Runtime: {time.time() - start_time:.2f}s")
    
    # Save the list of remaining features to a text file for verification/next steps
    features_txt = "remaining_features.txt"
    with open(features_txt, "w") as f:
        f.write("\n".join(X_reduced.columns))
    print(f"Saved remaining features list to '{features_txt}'")
    
    return X_reduced.columns.tolist()

if __name__ == "__main__":
    correlation_reduction()
