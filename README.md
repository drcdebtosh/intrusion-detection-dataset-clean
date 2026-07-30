# CIC-IDS2017 Intrusion Detection System (IDS) Preprocessing Pipeline

This repository implements a highly optimized, end-to-end data preprocessing and machine learning preparation pipeline for the **CIC-IDS2017 Dataset**, a widely recognized benchmark dataset for network intrusion detection.

---

## 🎯 The Actual Goal

The primary goal of this project is to build an accurate, robust, and computationally efficient machine learning pipeline capable of classifying network traffic as **BENIGN** or one of **14 distinct types of cyberattacks** (such as DDoS, PortScan, Botnets, Web Attacks, and Infiltration). 

The pipeline guarantees:
1. **Correctness**: Zero data leakage between training and testing splits.
2. **Computational Efficiency**: Memory optimization techniques to handle the 2.5M+ records seamlessly on standard consumer hardware.
3. **High Performance**: Proper feature selection and scaling to maximize downstream model metrics (Accuracy, Precision, Recall, F1-Score, and ROC-AUC).

---

## 🛠️ What We Have Done So Far

We have built and executed the first part of the machine learning pipeline (Data Cleaning, Feature Engineering, Dimensionality Reduction, and Data Splitting/Standardization):

```
                        Raw CSV Files (8 Days)
                                  │
                                  ▼
                        Merge into One Dataset
                                  │
                                  ▼
                       Remove Duplicate Records
                                  │
                                  ▼
                     Handle Missing & Inf Values
                                  │
                                  ▼
                 Remove Non-Numeric Columns & Separators
                                  │
                                  ▼
                    Drop Constant (Zero Variance)
                                  │
                                  ▼
                     Feature Selection (Corr > 0.95)
                                  │
                                  ▼
                     Stratified 80:20 Train/Test Split
                                  │
                                  ▼
                   StandardScaler & Label Encoding
                                  │
                                  ▼
                   Saved Compressed Data (.npz)
```

### Completed Steps & Execution Outputs

#### 1. Merging & Deduplication (`merge_and_clean.py`)
* **Merged raw datasets**: Loaded all 8 raw daily CSV files, combining them into a single dataframe of **2,830,743 rows × 79 columns**.
* **Deduplication**: Identified and removed **308,381 duplicate records** (10.89% of the dataset), leaving **2,522,362 unique records**.
* **Output**: Generated [CICIDS2017_merged_deduplicated.csv](file:///s:/intrusion%20detection%20dataset%20clean/CICIDS2017_merged_deduplicated.csv).

#### 2. Handling Missing/Inf Values & Verification (`preprocess.py`)
* **Cleaned Anomalies**: Replaced positive and negative infinity (`+inf`/`-inf`) values with `NaN` and dropped those rows (**1,564 rows** dropped).
* **Target Separation**: Separated the features ($X$) from the label target ($y$).
* **Output**: Generated [CICIDS2017_cleaned_X_y.csv](file:///s:/intrusion%20detection%20dataset%20clean/CICIDS2017_cleaned_X_y.csv).

#### 3. Feature Reduction (`correlation_reduction.py`)
* **Dropped Constant Features**: Identified and dropped **8 zero-variance features** carrying no predictive power (e.g. `Bwd PSH Flags`, `Fwd Avg Bulk Rate`).
* **Correlation Thresholding ($|r| > 0.95$)**: Computed the absolute Pearson correlation matrix and identified pairs with highly redundant patterns. Dropped **23 highly correlated features** (e.g. `SYN Flag Count` due to $1.0$ correlation with `Fwd PSH Flags`, and redundant subflow/mean metrics).
* **Dimensionality Reduction**: Reduced feature size from **78 features to 47 features**.
* **Output**: Generated [CICIDS2017_reduced.csv](file:///s:/intrusion%20detection%20dataset%20clean/CICIDS2017_reduced.csv) and [remaining_features.txt](file:///s:/intrusion%20detection%20dataset%20clean/remaining_features.txt).

#### 4. Splitting, Standard Scaling, and Encoding (`scale_and_split.py`)
* **Stratified 80:20 Split**: Split the dataset into a **Training Set** (2,016,638 rows) and a **Testing Set** (504,160 rows), ensuring the percentage distribution of each attack category matches exactly.
* **Leakage-Free Standard Scaling**: Fit `StandardScaler` strictly on the training set and transformed both sets.
* **Target Encoding**: Encoded string categories (e.g. `BENIGN`, `DDoS`) into integers `0`-`14` using `LabelEncoder`.
* **Output**: 
  * [train_data.npz](file:///s:/intrusion%20detection%20dataset%20clean/train_data.npz) & [test_data.npz](file:///s:/intrusion%20detection%20dataset%20clean/test_data.npz) (compressed NumPy arrays for fast disk reads).
  * [scaler.joblib](file:///s:/intrusion%20detection%20dataset%20clean/scaler.joblib) & [label_encoder.joblib](file:///s:/intrusion%20detection%20dataset%20clean/label_encoder.joblib).

---

## 🚀 How to Run the Pipeline

### 1. Download the Dataset
The raw CSV files must be downloaded from Kaggle:
* **Kaggle Link**: [CIC-IDS2017 Dataset on Kaggle](https://www.kaggle.com/datasets/cicdataset/cicids2017)
* Download the ZIP, extract it, and place the **8 raw CSV files** directly into the root folder of this repository.

### 2. Setup the Environment
Clone this repository, navigate into the project folder, set up a virtual environment, and install dependencies:
```bash
# Clone the repository
git clone https://github.com/drcdebtosh/intrusion-detection-dataset-clean.git
cd intrusion-detection-dataset-clean

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# On Windows:
.venv\Scripts\activate
# On Linux/macOS:
source .venv/bin/activate

# Install required libraries
pip install -r requirements.txt
```

### 3. Run the Preprocessing Pipeline
Execute the scripts in the following order:

#### Step A: Merge & Deduplicate
Combine the 8 daily CSV files and remove duplicate records:
```bash
python merge_and_clean.py
```
* **Output**: `CICIDS2017_merged_deduplicated.csv`

#### Step B: Handle Missing/Infinite Values & Target Isolation
Replace infinite/null values and separate features ($X$) from the classification targets ($y$):
```bash
python preprocess.py
```
* **Output**: `CICIDS2017_cleaned_X_y.csv`

#### Step C: Dimensionality Reduction (Correlation Analysis)
Identify and drop zero-variance features and highly redundant features with a correlation threshold $> 0.95$:
```bash
python correlation_reduction.py
```
* **Output**: `CICIDS2017_reduced.csv`

#### Step D: Stratified Splitting & Scaling
Perform a stratified 80:20 train/test split, standard scale the features, and integer-encode the target classes:
```bash
python scale_and_split.py
```
* **Outputs**: `train_data.npz`, `test_data.npz`, `scaler.joblib`, `label_encoder.joblib`

---

## 💡 Why We Did This (The Rationale)

1. **Deduplication to Prevent Overfitting**: Having duplicate network packets across training and testing splits creates artificial model performance (overfitting on memorized flows). Removing them ensures realistic evaluation.
2. **Multicollinearity & Dimensionality Reduction**: In network traffic, features like packet counts (`Total Fwd Packets`) and subflow counts (`Subflow Fwd Packets`) represent identical measurements and have a correlation coefficient of $1.00$. Removing these redundant features prevents multicollinearity issues (which destabilizes linear models and makes tree models biased) and cuts computation costs in half.
3. **No-Leakage Scaling**: Fitting a scaler on the entire dataset before splitting leaks test set statistics (mean/variance) to the training environment. Splitting first and scaling afterwards maintains a mathematically clean validation loop.
4. **Stratified Splitting**: The dataset is highly imbalanced (e.g. `BENIGN` has $2.09$ million records, whereas `Heartbleed` has only $11$). A standard random split could easily leave the testing set with zero representations of rare attacks. Stratification preserves classes down to the exact percentage in both sets.
5. **Integer Target Encoding**: Machine learning algorithms (such as XGBoost, LightGBM, and Neural Networks) require numeric labels. Setting up a standard label encoder transforms the text labels into sequential integers (`0` to `14`).

---

## 📈 The Benefits

* **Massive File Compression**: Storing features as standard float strings in CSV format is highly inefficient. Storing them as compressed binary NumPy arrays reduced file size from **840+ MB** to just **~245 MB total** (a **70% storage savings**).
* **Super-Fast Training Cycles**: By dropping 31 redundant features and storing arrays in `.npz` format, we can read the entire dataset into memory instantly, cutting model training times by an estimated **40% to 50%**.
* **Ready for Any Model**: The output arrays (`X_train`, `y_train`, `X_test`, `y_test`) are fully numeric, clean, scaled, and directly compatible with modern ML libraries like scikit-learn, XGBoost, LightGBM, PyTorch, or TensorFlow.

---

## 🚀 Future Roadmap

Now that the data preprocessing foundation is fully built and verified, the next phase is:
1. **Model Training**: Train multiple classifiers (e.g., Random Forest, XGBoost, and LightGBM).
2. **Hyperparameter Tuning**: Optimize model parameters.
3. **Evaluation**: Generate detailed performance reports (Precision, Recall, F1-Scores, Confusion Matrices, and ROC-AUC curves) focusing on high classification rate of rare attack categories.
