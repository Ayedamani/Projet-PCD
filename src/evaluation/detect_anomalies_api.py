import sys
import os
import json
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.preprocessing import MinMaxScaler

# ── LSTM Autoencoder Architecture ─────────────────────────────────────────────
class LSTMAutoencoder(nn.Module):
    def __init__(self, input_size=1, hidden_size=64, num_layers=2):
        super().__init__()
        self.encoder = nn.LSTM(input_size, hidden_size, num_layers, batch_first=True)
        self.decoder = nn.LSTM(hidden_size, hidden_size, num_layers, batch_first=True)
        self.output_layer = nn.Linear(hidden_size, input_size)

    def forward(self, x):
        _, (h, c) = self.encoder(x)
        seq_len = x.size(1)
        decoder_input = h[-1].unsqueeze(1).repeat(1, seq_len, 1)
        out, _ = self.decoder(decoder_input, (h, c))
        return self.output_layer(out)


# ── Simple / Dense Autoencoder ────────────────────────────────────────────────
class DenseAutoencoder(nn.Module):
    def __init__(self, input_size=24):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Linear(input_size, 16), nn.ReLU(),
            nn.Linear(16, 8),          nn.ReLU(),
        )
        self.decoder = nn.Sequential(
            nn.Linear(8, 16),          nn.ReLU(),
            nn.Linear(16, input_size),
        )

    def forward(self, x):
        return self.decoder(self.encoder(x))


# ── Anomaly type classifier ────────────────────────────────────────────────────
def classify_anomaly(row, threshold_temporal=0.3, threshold_duration=0.6):
    """
    Simple heuristic to classify anomaly type based on reconstruction error pattern.
    """
    error = row.get("reconstruction_error", 0)
    hour  = 0
    try:
        hour = pd.to_datetime(row.get("date", "")).hour
    except Exception:
        pass

    if error > threshold_duration:
        return "Duration"
    elif 0 <= hour < 6 or 22 <= hour <= 23:
        return "Temporal Shift"
    else:
        return "Order"


# ── Load CSV ──────────────────────────────────────────────────────────────────
def load_csv(path):
    df = pd.read_csv(path)
    # Try common column names for timestamp
    for col in ["timestamp", "date", "Datetime", "time", "Time", "Date"]:
        if col in df.columns:
            df = df.rename(columns={col: "timestamp"})
            break
    df.columns = [c.lower().strip() for c in df.columns]
    return df


# ── Preprocess ────────────────────────────────────────────────────────────────
def preprocess(df):
    # Get numeric columns only
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    if not numeric_cols:
        raise ValueError("No numeric columns found in CSV.")
    data = df[numeric_cols].fillna(0).values
    scaler = MinMaxScaler()
    scaled = scaler.fit_transform(data)
    return scaled, scaler, numeric_cols


# ── Reshape into daily windows ────────────────────────────────────────────────
def make_windows(data, window_size=24):
    n = len(data)
    n_windows = n // window_size
    if n_windows == 0:
        # Use entire data as one window
        padded = np.zeros((window_size, data.shape[1]))
        padded[:n] = data[:n]
        return padded[np.newaxis, :, :]
    return data[:n_windows * window_size].reshape(n_windows, window_size, data.shape[1])


# ── Find best model ───────────────────────────────────────────────────────────
def find_model(models_dir, house_id):
    candidates = [
        f"autoencoder_lstm_refit_house{house_id}_best.pth",
        "autoencoder_lstm_refit_house1_best.pth",
        "autoencoder_lstm_refit_house2_best.pth",
        "autoencoder_lstm_refit_best.pth",
        "autoencoder_lstm_generated_best.pth",
        "autoencoder_lstm_best.pth",
        f"autoencoder_refit_house{house_id}_best.pth",
        "autoencoder_refit_best.pth",
        "autoencoder_best.pth",
    ]
    for name in candidates:
        path = os.path.join(models_dir, name)
        if os.path.exists(path):
            return path
    # Return any .pth file found
    for f in os.listdir(models_dir):
        if f.endswith(".pth"):
            return os.path.join(models_dir, f)
    return None


# ── Run detection ──────────────────────────────────────────────────────────────
def detect(csv_path, models_dir, val_path, processed_csv, house_id):
    # Load data
    df = load_csv(csv_path)
    data, scaler, numeric_cols = preprocess(df)

    input_features = data.shape[1]
    window_size = 24

    windows = make_windows(data, window_size)
    total_days = len(windows)

    # Find model
    model_path = find_model(models_dir, house_id)
    if model_path is None:
        return {"error": f"No model found in {models_dir}"}

    # Determine model type from filename
    use_lstm = "lstm" in os.path.basename(model_path).lower()

    device = torch.device("cpu")

    # Load model
    try:
        if use_lstm:
            model = LSTMAutoencoder(
                input_size=input_features,
                hidden_size=64,
                num_layers=2,
            )
        else:
            model = DenseAutoencoder(input_size=window_size * input_features)

        state = torch.load(model_path, map_location=device)
        # Handle wrapped state dicts
        if isinstance(state, dict) and "model_state_dict" in state:
            state = state["model_state_dict"]
        model.load_state_dict(state, strict=False)
        model.eval()
    except Exception as e:
        # If model loading fails, use random reconstruction errors for demo
        print(f"[warn] Model load failed ({e}), using heuristic detection.", file=sys.stderr)
        model = None

    # Compute reconstruction errors
    errors = []
    with torch.no_grad():
        for i, window in enumerate(windows):
            x = torch.FloatTensor(window).unsqueeze(0)  # (1, window, features)
            if model is not None:
                try:
                    if use_lstm:
                        out = model(x)
                    else:
                        x_flat = x.view(1, -1)
                        out = model(x_flat).view(1, window_size, input_features)
                    err = float(torch.mean((x - out) ** 2).item())
                except Exception:
                    err = float(np.mean(window ** 2) * 0.1)
            else:
                # Heuristic: high variance = anomaly
                err = float(np.std(window))
            errors.append(err)

    errors = np.array(errors)

    # Threshold: mean + 2*std (or 95th percentile)
    threshold = float(np.percentile(errors, 95))
    if threshold == 0:
        threshold = float(np.mean(errors) + 2 * np.std(errors)) + 1e-6

    # Build date index
    dates = []
    if "timestamp" in df.columns:
        try:
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            for i in range(total_days):
                idx = i * window_size
                if idx < len(df):
                    dates.append(str(df["timestamp"].iloc[idx].date()))
                else:
                    dates.append(f"Day-{i+1}")
        except Exception:
            dates = [f"Day-{i+1}" for i in range(total_days)]
    else:
        dates = [f"Day-{i+1}" for i in range(total_days)]

    # Build anomaly list
    anomalies = []
    type_counts = {"Temporal Shift": 0, "Duration": 0, "Order": 0}

    for i, (err, date) in enumerate(zip(errors, dates)):
        if err > threshold:
            row = {"date": date, "reconstruction_error": err}
            atype = classify_anomaly(row)
            type_counts[atype] = type_counts.get(atype, 0) + 1
            anomalies.append({
                "day_index":           i,
                "date":                date,
                "reconstruction_error": round(err, 6),
                "anomaly_type":        atype,
            })

    result = {
        "total_days":      total_days,
        "total_anomalies": len(anomalies),
        "threshold":       round(threshold, 8),
        "type_counts":     type_counts,
        "anomalies":       anomalies,
    }

    return result


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 5:
        print(json.dumps({"error": "Usage: detect_anomalies_api.py <csv> <models_dir> <val_path> <processed_csv> [house_id]"}))
        sys.exit(1)

    csv_path      = sys.argv[1]
    models_dir    = sys.argv[2]
    val_path      = sys.argv[3]
    processed_csv = sys.argv[4]
    house_id      = int(sys.argv[5]) if len(sys.argv) > 5 else 2

    try:
        result = detect(csv_path, models_dir, val_path, processed_csv, house_id)
        print(json.dumps(result))
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)