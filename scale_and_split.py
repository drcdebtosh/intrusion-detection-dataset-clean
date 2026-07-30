import pandas as pd
import numpy as np
import time
import os
import sys
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, LabelEncoder
import joblib

sys.stdout.reconfigure(encoding='utf-8')

def scale_and_split(input_csv="CICIDS2017_reduced.csv", train_out="train_data.npz", test_out="test_data.npz", scaler_out="scaler.joblib"):
    start_time = time.time()
    
    print(f"Loading '{input_csv}'...")
    df = pd.read_csv(input_csv)
    initial_rows, initial_cols = df.shape
    print(f"Loaded shape: {initial_rows:,} rows x {initial_cols} columns")
    
    # 1. Separate features (X) and label (y)
    y = df['Label']
    X = df.drop(columns=['Label'])
    
    # 2. Perform 80:20 Train/Test Split with stratification
    print("\nStep 2: Splitting dataset into 80% train and 20% test (stratified)...")
    split_start = time.time()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )
    print(f"Split completed in {time.time() - split_start:.2f}s")
    print(f"  Training set size : {X_train.shape[0]:,} rows x {X_train.shape[1]} features")
    print(f"  Testing set size  : {X_test.shape[0]:,} rows x {X_test.shape[1]} features")
    
    # Verify label distributions
    print("\nClass Distribution in Train vs Test Set:")
    train_counts = y_train.value_counts()
    test_counts = y_test.value_counts()
    
    # Print label distribution comparison
    for label in train_counts.index:
        clean_label = str(label).encode('ascii', errors='replace').decode('ascii')
        train_pct = train_counts[label] / len(y_train) * 100
        test_pct = test_counts.get(label, 0) / len(y_test) * 100
        print(f"  {clean_label:30s} | Train: {train_counts[label]:9,} ({train_pct:.4f}%) | Test: {test_counts.get(label, 0):9,} ({test_pct:.4f}%)")
        
    # 3. Fit scaler on training set and transform both sets
    print("\nStep 3: Scaling features using StandardScaler (to prevent data leakage)...")
    scaler_start = time.time()
    scaler = StandardScaler()
    
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    print(f"Scaling completed in {time.time() - scaler_start:.2f}s")
    
    # 3.5. Label encoding for target classes
    print("\nStep 3.5: Encoding target labels using LabelEncoder...")
    le_start = time.time()
    label_encoder = LabelEncoder()
    y_train_encoded = label_encoder.fit_transform(y_train)
    y_test_encoded = label_encoder.transform(y_test)
    print(f"Label encoding completed in {time.time() - le_start:.2f}s")
    print("Label Mapping:")
    for idx, class_name in enumerate(label_encoder.classes_):
        clean_name = str(class_name).encode('ascii', errors='replace').decode('ascii')
        print(f"  {idx:2d} -> {clean_name}")
    
    # Quick sanity check on scaled data
    train_mean = np.mean(X_train_scaled, axis=0)
    train_std = np.std(X_train_scaled, axis=0)
    print("\nScaling Verification (First 5 features):")
    feature_names = list(X.columns)
    for idx in range(min(5, X.shape[1])):
        print(f"  Feature '{feature_names[idx]}': Mean = {train_mean[idx]:.6f}, Std = {train_std[idx]:.6f}")
        
    # 4. Save scaled data and scaler object
    print("\nStep 4: Saving scaled train/test splits and scaler...")
    save_start = time.time()
    
    # Save train/test as compressed NPZ
    np.savez_compressed(train_out, X_train=X_train_scaled, y_train=y_train_encoded)
    np.savez_compressed(test_out, X_test=X_test_scaled, y_test=y_test_encoded)
    
    # Save scaler and label encoder using joblib
    joblib.dump(scaler, scaler_out)
    joblib.dump(label_encoder, "label_encoder.joblib")
    
    print(f"Data saved successfully in {time.time() - save_start:.2f}s")
    print(f"  Saved '{train_out}' (Size: {os.path.getsize(train_out)/(1024*1024):.2f} MB)")
    print(f"  Saved '{test_out}' (Size: {os.path.getsize(test_out)/(1024*1024):.2f} MB)")
    print(f"  Saved '{scaler_out}' (Size: {os.path.getsize(scaler_out)/(1024):.2f} KB)")
    print(f"  Saved 'label_encoder.joblib' (Size: {os.path.getsize('label_encoder.joblib')/(1024):.2f} KB)")
    
    print(f"\nTotal Split & Scaling Pipeline Runtime: {time.time() - start_time:.2f}s")

if __name__ == "__main__":
    scale_and_split()
