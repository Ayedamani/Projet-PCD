import os
import sys
import torch
import torch.nn as nn
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from torch.utils.data import DataLoader, TensorDataset
from sklearn.model_selection import train_test_split

project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if project_root not in sys.path:
    sys.path.append(project_root)

from src.training.autoencoder      import Autoencoder
from src.training.autoencoder_lstm import LSTMAutoencoder

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

MODELS = {
    "Dense — Generated" : {
        "path"     : os.path.join(project_root, "models", "saved_models", "autoencoder_best.pth"),
        "data"     : os.path.join(project_root, "data", "processed", "processed_full_year_dataset.csv"),
        "type"     : "dense",
        "color"    : "royalblue",
        "val_loss" : 0.004473,
        "epochs"   : 56,
    },
    "Dense — REFIT" : {
        "path"     : os.path.join(project_root, "models", "saved_models", "autoencoder_refit_best.pth"),
        "data"     : os.path.join(project_root, "data", "processed", "processed_refit_dataset.csv"),
        "type"     : "dense",
        "color"    : "navy",
        "val_loss" : 0.001629,
        "epochs"   : 100,
    },
    "LSTM — Generated" : {
        "path"     : os.path.join(project_root, "models", "saved_models", "autoencoder_lstm_generated_best.pth"),
        "data"     : os.path.join(project_root, "data", "processed", "processed_full_year_dataset.csv"),
        "type"     : "lstm",
        "color"    : "crimson",
        "val_loss" : 0.047330,
        "epochs"   : 27,
    },
    "LSTM — REFIT" : {
        "path"     : os.path.join(project_root, "models", "saved_models", "autoencoder_lstm_refit_best.pth"),
        "data"     : os.path.join(project_root, "data", "processed", "processed_refit_dataset.csv"),
        "type"     : "lstm",
        "color"    : "darkred",
        "val_loss" : 0.003893,
        "epochs"   : 29,
    },
}

FIGURES_DIR = os.path.join(project_root, "reports", "figures")
os.makedirs(FIGURES_DIR, exist_ok=True)


# ─────────────────────────────────────────────
# LOAD MODEL
# ─────────────────────────────────────────────

def load_model(config):
    if not os.path.exists(config["path"]):
        print(f"  ❌ Model not found: {config['path']}")
        return None

    if config["type"] == "dense":
        model = Autoencoder(input_dim=1440)
    else:
        model = LSTMAutoencoder(input_dim=1440, hidden_dim=128, latent_dim=32, num_layers=2)

    model.load_state_dict(torch.load(config["path"], weights_only=True))
    model.eval()
    return model


# ─────────────────────────────────────────────
# EVALUATE MODEL ON TEST SET
# ─────────────────────────────────────────────

def evaluate_model(model, config):
    if not os.path.exists(config["data"]):
        print(f"  ❌ Data not found: {config['data']}")
        return None

    df               = pd.read_csv(config["data"])
    consumption_cols = [f"m_{i}" for i in range(1, 1441)]
    data             = df[consumption_cols].values

    data_tensor           = torch.tensor(data, dtype=torch.float32)
    _, temp               = train_test_split(data_tensor, test_size=0.3,  random_state=42)
    val_data, test_data   = train_test_split(temp,        test_size=1/3,  random_state=42)

    criterion    = nn.MSELoss()
    test_loader  = DataLoader(TensorDataset(test_data), batch_size=32, shuffle=False)
    val_loader   = DataLoader(TensorDataset(val_data),  batch_size=32, shuffle=False)

    # ── Test Loss
    total_test = 0
    all_errors = []
    with torch.no_grad():
        for batch in test_loader:
            inputs  = batch[0]
            outputs = model(inputs)
            loss    = criterion(outputs, inputs)
            total_test += loss.item()
            errors = torch.mean((inputs - outputs)**2, dim=1).numpy()
            all_errors.extend(errors)

    test_loss = total_test / len(test_loader)

    # ── Val Loss
    total_val = 0
    with torch.no_grad():
        for batch in val_loader:
            inputs  = batch[0]
            outputs = model(inputs)
            loss    = criterion(outputs, inputs)
            total_val += loss.item()

    val_loss = total_val / len(val_loader)

    return {
        "val_loss"   : val_loss,
        "test_loss"  : test_loss,
        "errors"     : np.array(all_errors),
        "n_test"     : len(test_data),
        "n_val"      : len(val_data),
        "n_train"    : len(data) - len(val_data) - len(test_data),
    }


# ─────────────────────────────────────────────
# PLOTS
# ─────────────────────────────────────────────

def plot_results(results):
    fig = plt.figure(figsize=(18, 14))
    fig.suptitle("Model Evaluation — Dense vs LSTM | Generated vs REFIT",
                 fontsize=16, fontweight='bold', y=0.98)

    gs = gridspec.GridSpec(2, 2, figure=fig, hspace=0.45, wspace=0.35)

    names  = list(results.keys())
    colors = [MODELS[n]["color"] for n in names]

    # ── 1. Val Loss comparison
    ax1 = fig.add_subplot(gs[0, 0])
    val_losses = [results[n]["val_loss"] for n in names]
    bars = ax1.bar(names, val_losses, color=colors, alpha=0.85, width=0.5)
    for bar, val in zip(bars, val_losses):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.0001,
                 f'{val:.6f}', ha='center', va='bottom', fontsize=9, fontweight='bold')
    ax1.set_title('Validation Loss (MSE)', fontsize=12, fontweight='bold')
    ax1.set_ylabel('MSE Loss')
    ax1.tick_params(axis='x', rotation=15)
    ax1.grid(True, alpha=0.3, axis='y')
    best_idx = val_losses.index(min(val_losses))
    bars[best_idx].set_edgecolor('gold')
    bars[best_idx].set_linewidth(3)

    # ── 2. Test Loss comparison
    ax2 = fig.add_subplot(gs[0, 1])
    test_losses = [results[n]["test_loss"] for n in names]
    bars2 = ax2.bar(names, test_losses, color=colors, alpha=0.85, width=0.5)
    for bar, val in zip(bars2, test_losses):
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.0001,
                 f'{val:.6f}', ha='center', va='bottom', fontsize=9, fontweight='bold')
    ax2.set_title('Test Loss (MSE)', fontsize=12, fontweight='bold')
    ax2.set_ylabel('MSE Loss')
    ax2.tick_params(axis='x', rotation=15)
    ax2.grid(True, alpha=0.3, axis='y')
    best_idx2 = test_losses.index(min(test_losses))
    bars2[best_idx2].set_edgecolor('gold')
    bars2[best_idx2].set_linewidth(3)

    # ── 3. Distribution des erreurs de reconstruction
    ax3 = fig.add_subplot(gs[1, 0])
    for name, color in zip(names, colors):
        errors = results[name]["errors"]
        ax3.hist(errors, bins=50, color=color, alpha=0.5,
                 label=name, density=True)
    ax3.set_title('Distribution of Reconstruction Errors', fontsize=12, fontweight='bold')
    ax3.set_xlabel('MSE per sample')
    ax3.set_ylabel('Density')
    ax3.legend(fontsize=8)
    ax3.grid(True, alpha=0.3)

    # ── 4. Dataset size comparison
    ax4 = fig.add_subplot(gs[1, 1])
    train_sizes = [results[n]["n_train"] for n in names]
    val_sizes   = [results[n]["n_val"]   for n in names]
    test_sizes  = [results[n]["n_test"]  for n in names]
    x = np.arange(len(names))
    w = 0.25
    ax4.bar(x - w, train_sizes, w, label='Train', color='steelblue',  alpha=0.8)
    ax4.bar(x,     val_sizes,   w, label='Val',   color='darkorange', alpha=0.8)
    ax4.bar(x + w, test_sizes,  w, label='Test',  color='seagreen',   alpha=0.8)
    ax4.set_title('Dataset Split per Model', fontsize=12, fontweight='bold')
    ax4.set_ylabel('Number of days')
    ax4.set_xticks(x)
    ax4.set_xticklabels(names, rotation=15, fontsize=9)
    ax4.legend()
    ax4.grid(True, alpha=0.3, axis='y')

    path = os.path.join(FIGURES_DIR, "model_evaluation_comparison.png")
    plt.savefig(path, dpi=150, bbox_inches='tight')
    plt.show()
    print(f"\n✅ Plot saved: {path}")


# ─────────────────────────────────────────────
# PRINT SUMMARY TABLE
# ─────────────────────────────────────────────

def print_summary(results):
    print("\n" + "="*75)
    print(f"  {'MODEL':<22} {'TRAIN':>8} {'VAL':>8} {'TEST':>8} {'VAL LOSS':>12} {'TEST LOSS':>12}")
    print("="*75)

    for name, res in results.items():
        marker = " 🏆" if res["val_loss"] == min(r["val_loss"] for r in results.values()) else ""
        print(f"  {name:<22} {res['n_train']:>8} {res['n_val']:>8} {res['n_test']:>8} "
              f"{res['val_loss']:>12.6f} {res['test_loss']:>12.6f}{marker}")

    print("="*75)
    best = min(results, key=lambda n: results[n]["val_loss"])
    print(f"\n  🏆 Best model : {best}")
    print(f"     Val Loss  : {results[best]['val_loss']:.6f}")
    print(f"     Test Loss : {results[best]['test_loss']:.6f}")
    print("="*75)


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    print("="*60)
    print("  Model Evaluation — All 4 Models")
    print("="*60)

    results = {}

    for name, config in MODELS.items():
        print(f"\n📊 Evaluating : {name}")
        model = load_model(config)
        if model is None:
            continue
        res = evaluate_model(model, config)
        if res is None:
            continue
        results[name] = res
        print(f"   Val Loss  : {res['val_loss']:.6f}")
        print(f"   Test Loss : {res['test_loss']:.6f}")
        print(f"   Test days : {res['n_test']}")

    if len(results) == 0:
        print("❌ No models found!")
        return

    print_summary(results)
    plot_results(results)


if __name__ == "__main__":
    main()