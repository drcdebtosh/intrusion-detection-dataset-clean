import glob
import os
import sys
import time
import pandas as pd

# Force stdout to use UTF-8 encoding on Windows to prevent UnicodeEncodeError
sys.stdout.reconfigure(encoding='utf-8')

def process_cic_ids2017():
    start_time = time.time()
    
    # 1. Locate all 8 CSV files
    csv_files = [
        "Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv",
        "Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv",
        "Friday-WorkingHours-Morning.pcap_ISCX.csv",
        "Monday-WorkingHours.pcap_ISCX.csv",
        "Thursday-WorkingHours-Afternoon-Infilteration.pcap_ISCX.csv",
        "Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv",
        "Tuesday-WorkingHours.pcap_ISCX.csv",
        "Wednesday-workingHours.pcap_ISCX.csv"
    ]
    
    # Verify files existence
    missing_files = [f for f in csv_files if not os.path.exists(f)]
    if missing_files:
        raise FileNotFoundError(f"Missing required CSV files: {missing_files}")
    
    print(f"Found all {len(csv_files)} CSV files. Starting loading...")
    
    dfs = []
    total_initial_rows = 0
    
    # 2. Load each CSV file
    for i, file_path in enumerate(csv_files, 1):
        file_start = time.time()
        print(f"[{i}/{len(csv_files)}] Loading '{file_path}'...")
        
        try:
            df = pd.read_csv(file_path, low_memory=False, encoding='utf-8')
        except UnicodeDecodeError:
            df = pd.read_csv(file_path, low_memory=False, encoding='latin1')
            
        # Strip leading/trailing whitespaces from column names
        df.columns = [col.strip() for col in df.columns]
        
        num_rows = len(df)
        total_initial_rows += num_rows
        print(f"   -> Loaded {num_rows:,} rows, {len(df.columns)} columns ({time.time() - file_start:.2f}s)")
        dfs.append(df)
        
    print("\n--------------------------------------------------")
    print(f"Total Combined Rows Before Deduplication: {total_initial_rows:,}")
    print("--------------------------------------------------\n")
    
    # 3. Merge into One Dataset
    print("Merging DataFrames into a single dataset...")
    merge_start = time.time()
    merged_df = pd.concat(dfs, ignore_index=True)
    del dfs  # Free memory
    print(f"Merged dataset shape: {merged_df.shape} ({time.time() - merge_start:.2f}s)")
    
    # 4. Remove Duplicate Records
    print("\nIdentifying and removing duplicate records...")
    dedup_start = time.time()
    
    initial_count = len(merged_df)
    merged_df.drop_duplicates(inplace=True)
    final_count = len(merged_df)
    duplicates_removed = initial_count - final_count
    
    print(f"Duplicates Removed : {duplicates_removed:,}")
    print(f"Final Unique Rows  : {final_count:,} ({time.time() - dedup_start:.2f}s)")
    print(f"Percentage Dropped : {duplicates_removed / initial_count * 100:.2f}%")
    
    # 5. Class Label Summary
    if 'Label' in merged_df.columns:
        print("\nClass Distribution Summary:")
        counts = merged_df['Label'].value_counts()
        for label, count in counts.items():
            # Clean label display representation to avoid encoding issues
            clean_label = str(label).encode('ascii', errors='replace').decode('ascii')
            print(f"  {clean_label:45s}: {count:,}")
        
    # 6. Save the Merged & Deduplicated Dataset
    output_filename = "CICIDS2017_merged_deduplicated.csv"
    print(f"\nSaving merged dataset to '{output_filename}'...")
    save_start = time.time()
    merged_df.to_csv(output_filename, index=False, encoding='utf-8')
    print(f"Successfully saved '{output_filename}' ({time.time() - save_start:.2f}s)")
    
    file_size_mb = os.path.getsize(output_filename) / (1024 * 1024)
    print(f"Output File Size: {file_size_mb:.2f} MB")
    print(f"Total Pipeline Runtime: {time.time() - start_time:.2f}s")
    
    return total_initial_rows, duplicates_removed, final_count

if __name__ == "__main__":
    process_cic_ids2017()
