# Copilot Instructions for PCD Project

## Project Overview

**PCD (Power Consumption Diagnostics)**: Anomaly detection in elderly daily activities using electricity consumption data. Goal: Identify abnormal power usage patterns that may indicate health issues or safety concerns.

**Key Domain Context:**
- Time-series data: 1440 data points per day (1 per minute, 0-1440W range)
- Two dataset sources: Generated synthetic data (12 behavioral scenarios) + REFIT (real-world electricity data)
- Multiple model architectures (Dense Autoencoders, LSTM Autoencoders, CNN)
- Anomaly detection via reconstruction error thresholding

---

## Architecture & Data Flow

```
[Data Generation] → [Preprocessing] → [Training] → [Evaluation]
  (scenarios)     (normalize/scale)  (autoencoders)  (anomaly detection)
```

### 1. **Data Generation** (`src/data_generation/`)
- **day_manager_simulator.py**: `MasterDayManager` class generates realistic daily power patterns
  - Contains equipment loads (fridge: 100W, kettle: 2000W, etc.)
  - 12 scenarios (e.g., daily_routine, outside_day, winter_day) with hour:minute-level logic
  - Outputs: 1440-minute consumption profiles per day
- **generate_full_year.py**: Creates annual datasets with scenario assignments

### 2. **Preprocessing** (`src/preprocessing/`)
- **Data Pipeline**: 
  - Input: CSV with Date, Scenario, m_1...m_1440 columns
  - Extract temporal features: `day_of_week`, `is_weekend`
  - MinMaxScaler normalization (0-1 range) → saved as `.joblib` for later inverse transforms
  - Output: `processed_*_dataset.csv` + `scaler_*.joblib`
- **Key files**: `preprocess.py` (Generated data), `preprocess_refit.py`, `preprocess_refit2.py` (REFIT house-specific)
- **Convention**: Separate scalers per dataset (global vs per-house)

### 3. **Training** (`src/training/`)
- **Model Architectures**:
  - `Autoencoder`: Dense layers (1440→512→128→32→128→512→1440) with BatchNorm + Dropout
  - `LSTMAutoencoder`: Bidirectional LSTM encoder with latent dimension compression, fully connected decoder
  - `CNN.py`: Convolutional architecture (see file for specifics)
- **Training Scripts** (3 categories):
  1. Genre-based: `train_autoencoder.py`, `train_lstm_generated.py` (all data)
  2. REFIT global: `train_autoencoder_refit.py`, `train_lstm_refit.py` (aggregated houses)
  3. House-specific: `train_lstm_refit_house1.py`...`house21.py` (per-house models)
- **Loss**: MSE (reconstruction error), early stopping on validation loss, `patience=10`
- **Hyperparameters** (centralized in train scripts):
  - Batch size: 16, Learning rate: 0.001, Epochs: 100
  - Validation split: 10%, Anomaly threshold: 95th percentile of reconstruction errors
  - Device auto-detection: CUDA if available, else CPU

### 4. **Evaluation** (`src/evaluation/`)
- **Anomaly Detection Methods**:
  - `anomaly_detection.py`: Basic reconstruction error thresholding
  - `inject_and_detect*.py`: Inject synthetic anomalies (e.g., +5000W spikes), measure detection accuracy
  - `evaluate_models.py`: Comparative metrics across all model variants
- **Metrics**: MSE, detection sensitivity, false positive rate
- **Output**: CSV results, visualization plots (reports/figures/)

---

## Data Structure & Conventions

### CSV Format
```
Date (YYYY-MM-DD) | Scenario | day_of_week | is_weekend | m_1 | m_2 | ... | m_1440
```
- **m_i**: Consumption in Watts at minute i (normalized to [0, 1] after preprocessing)
- **Scenario**: Integer ID (1-12) identifying daily routine type
- **Temporal features**: Extracted during preprocessing, preserved in output

### Path Conventions
- **Project root**: Referenced as `os.path.join(os.path.dirname(__file__), "..", "..")` in src/
- **Data dirs**: 
  - Raw: `data/refit/raw/` (REFIT source)
  - Processed: `data/processed/` (normalized data + scalers)
  - Validation: `data/validation/` (holdout sets)
  - Scenarios: `data/scenarios/` (scenario CSVs)
  - Anomalies: `data/anomalous/` (injected results)
- **Models**: `models/saved_models/` (checkpoint pattern: `*_best.pth`)
- **Reports**: `reports/figures/`, `reports/anomaly/`, etc.

### Scaler Management
- One scaler per dataset → `scaler_*.joblib`
- Always load before inverse transform: `joblib.load(scaler_path)`
- Critical when comparing model outputs to original W values

---

## Key Patterns & Conventions

### 1. **System Path Setup** (universal pattern)
```python
import sys
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if project_root not in sys.path:
    sys.path.append(project_root)
from src.training.autoencoder import Autoencoder
```
Apply when importing across modules.

### 2. **Model Save/Load Pattern**
```python
# Save
torch.save(model.state_dict(), model_path)

# Load
model = Autoencoder(input_dim=1440)
model.load_state_dict(torch.load(model_path))
model.eval()
```

### 3. **Device Handling**
```python
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
# Always move tensors: tensor.to(DEVICE)
```

### 4. **Reconstruction Error Calculation**
```python
# Standard MSE-based anomaly score
error = ((x - model(x)) ** 2).mean(dim=1)  # Per sample
threshold = np.percentile(train_errors, 95)  # Context-dependent
is_anomaly = error > threshold
```

### 5. **Temporal Feature Extraction** (preprocessing only)
- `day_of_week`: 0-6 (Monday=0, Sunday=6)
- `is_weekend`: 0/1 binary
- Applied to all datasets for model consistency

### 6. **House-Specific Training** (REFIT)
- Individual models per house (house1-21) capture residence-specific patterns
- Use corresponding `processed_refit_house{X}.csv` + `scaler_refit_house{X}.joblib`
- Aggregated model uses `processed_refit_dataset.csv` (all houses combined)

---

## Critical Workflows

### Running Preprocessing
```bash
python src/preprocessing/preprocess.py  # Generated data
python src/preprocessing/preprocess_refit.py  # REFIT global
python src/preprocessing/preprocess_refit2.py  # REFIT per-house
```

### Training a Model
```bash
python src/training/train_autoencoder.py  # Dense on generated
python src/training/train_lstm_refit.py  # LSTM on REFIT
python src/training/train_lstm_refit_house1.py  # House-specific
```

### Evaluating Models
```bash
python src/evaluation/evaluate_models.py  # Comparison across all variants
python src/evaluation/inject_and_detectdense.py  # Dense model anomaly test
python src/evaluation/inject_and_detectlstm.py  # LSTM model anomaly test
```

### Adding New Model Variant
1. Define architecture in `src/training/` (e.g., `new_model.py`)
2. Create training script: `train_new_model.py`
   - Register paths, hyperparameters at top
   - Load data from `data/processed/`
   - Save checkpoint to `models/saved_models/`
3. Add to `evaluate_models.py` MODELS dict for comparison
4. Create injection test: `inject_and_detectnew.py`

---

## Dependencies & Environment

**Core packages** (torch, pandas, numpy, scikit-learn, joblib, matplotlib):
- Torch handles GPU auto-detection
- Scikit-learn used for scaling, train/test splits
- Joblib for model/scaler persistence
- Matplotlib configured with `Agg` backend in training scripts (non-interactive)

**No external API calls or cloud dependencies**—fully local execution.

---

## Debugging Tips

- **Import errors**: Verify project_root in sys.path (rebuild from module example above)
- **Model mismatch**: Ensure `input_dim=1440` matches data shape across train/eval
- **Scaling issues**: Always apply same scaler (loaded from `.joblib`) to new data
- **Missing files**: Check `data/processed/` and `models/saved_models/` exist before training
- **LSTM warnings**: Ensure `num_layers > 1` before setting dropout in LSTM (see `autoencoder_lstm.py`)

---

## Next Steps for New Contributors

1. **Understand data**: Run `src/data_generation/generate_full_year.py` to generate synthetic data
2. **Preprocess**: Run corresponding preprocessing script
3. **Train baseline**: Use `train_autoencoder.py` on generated data
4. **Test anomaly detection**: Use `inject_and_detectdense.py` with trained model
5. **Extend**: Add new scenario types, architectures, or evaluation metrics following patterns above
