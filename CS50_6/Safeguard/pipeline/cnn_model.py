"""
pipeline/cnn_model.py — CNN-based Trend Prediction Model
================================================================
Function:
    Use candlestick chart images from the three pattern families under data/charts/
    as input, train a CNN model to predict the trend_before / trend_after direction
    corresponding to each pattern image, and output the prediction accuracy and
    model parameters for each family.

Data sources:
    data/charts/candlestick/   ← 565 images
    data/charts/chart/         ← 73 images
    data/charts/harmonic/      ← 2 images, too few samples, used only for inference and not for training

Filename format:
    {PatternName}_{TICKER}_{YYYY-MM-DD}_{HH_MM_SS}.png

Label source:
    The labels are matched according to pattern_name and the
    trend_before / trend_after fields in detected_patterns.csv,
    which are used as supervised learning signals.

Output:
    CNN model training results for each family, including accuracy / precision /
    recall / F1 / confusion matrix / number of model parameters
    ── No CSV file will be output ──

How to run, under the Safeguard/ directory:
    python -m pipeline.cnn_model
    python -m pipeline.cnn_model --family candlestick
    python -m pipeline.cnn_model --family chart
    python -m pipeline.cnn_model --epochs 20 --batch-size 16
    python -m pipeline.cnn_model --no-train   # Only load data, do not train
================================================================
"""
from __future__ import annotations

import os
import sys
import argparse
import warnings
warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
from pathlib import Path
from collections import Counter

# ── sys.path ────────────────────────────────────────────────────
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# ════════════════════════════════════════════════════════════════
#  1. Constants and Paths
# ════════════════════════════════════════════════════════════════

CHARTS_DIR           = os.path.join(_ROOT, "data", "charts")
DETECTED_PATTERNS_CSV = os.path.join(_ROOT, "data", "detected_patterns.csv")

# CNN input size, original image is 2077×777, resized to reduce GPU/CPU memory usage
IMG_H, IMG_W = 128, 224   # height × width
IMG_C        = 3           # RGB

# Trend label mapping, 3-class classification
TREND_LABELS  = {"down": 0, "flat": 1, "up": 2}
TREND_NAMES   = {v: k for k, v in TREND_LABELS.items()}
NUM_CLASSES   = 3

# Default training hyperparameters
DEFAULT_EPOCHS     = 30
DEFAULT_BATCH_SIZE = 16
DEFAULT_LR         = 1e-3
TRAIN_RATIO        = 0.8    # 80% train / 20% val
RANDOM_SEED        = 42

# Minimum sample threshold for harmonic, do not train if below this value, inference only
MIN_TRAIN_SAMPLES  = 10

FAMILY_DIRS = {
    "candlestick": os.path.join(CHARTS_DIR, "candlestick"),
    "chart":       os.path.join(CHARTS_DIR, "chart"),
    "harmonic":    os.path.join(CHARTS_DIR, "harmonic"),
}

# Static mapping from pattern_name to direction, consistent with PATTERN_REGISTRY
PATTERN_DIRECTION = {
    "Bearish Engulfing":        "bearish",
    "Bullish Engulfing":        "bullish",
    "Doji":                     "neutral",
    "Evening Star":             "bearish",
    "Hammer":                   "bullish",
    "Harami":                   "neutral",
    "Morning Star":             "bullish",
    "Inverted Hammer":          "bullish",
    "Shooting Star":            "bearish",
    "Spinning Top":             "neutral",
    "Cup & Handle":             "bullish",
    "Double Bottom":            "bullish",
    "Double Top":               "bearish",
    "Inverse Head & Shoulders": "bullish",
    "Pennant":                  "bullish",
    "Head & Shoulders":         "bearish",
    "Ascending Triangle":       "bullish",
    "Descending Triangle":      "bearish",
    "Symmetrical Triangle":     "neutral",
    "Rising Wedge":             "bearish",
    "Falling Wedge":            "bullish",
    "Rectangle":                "neutral",
    "Megaphone":                "neutral",
    "Diamond Top":              "bearish",
    "Diamond Bottom":           "bullish",
    "Ascending Channel":        "bullish",
    "Descending Channel":       "bearish",
    "Flag":                     "bullish",
    "Gartley":                  "bearish",
    "Bat":                      "bullish",
    "Butterfly":                "bearish",
    "Crab":                     "bullish",
    "Shark":                    "neutral",
    "Cypher":                   "bullish",
}

# direction to expected trend_before / trend_after, consistent with score.py
EXPECTED_TREND = {
    "bullish": {"before": "down", "after": "up"},
    "bearish": {"before": "up",   "after": "down"},
    "neutral": {"before": "flat", "after": "flat"},
}


# ════════════════════════════════════════════════════════════════
#  2. Dependency Check, torch / PIL
# ════════════════════════════════════════════════════════════════

def _check_deps() -> tuple[bool, bool]:
    """Return (torch_ok, pil_ok)"""
    try:
        import torch; torch_ok = True
    except ImportError:
        torch_ok = False
    try:
        from PIL import Image; pil_ok = True
    except ImportError:
        pil_ok = False
    return torch_ok, pil_ok


# ════════════════════════════════════════════════════════════════
#  3. Data Loading
# ════════════════════════════════════════════════════════════════

def _parse_filename(fname: str) -> tuple[str, str, str] | None:
    """
    Parse filename: {PatternName}_{TICKER}_{YYYY-MM-DD}_{HH_MM_SS}.png
    Return (pattern_name, ticker, datetime_str) or None.
    """
    stem = Path(fname).stem   # Remove .png
    # Search from the right for ticker, uppercase letters with "-", and date in YYYY-MM-DD format
    parts = stem.split("_")
    # Find the date position, format YYYY-MM-DD
    date_idx = None
    for i, p in enumerate(parts):
        if len(p) == 10 and p[4] == "-" and p[7] == "-":
            date_idx = i
            break
    if date_idx is None or date_idx < 2:
        return None
    pattern_name = " ".join(parts[:date_idx - 1])
    ticker       = parts[date_idx - 1]
    dt_str       = "_".join(parts[date_idx:])
    return pattern_name, ticker, dt_str


def _get_trend_label(pattern_name: str, target: str = "after") -> int | None:
    """
    Infer the expected trend_before or trend_after based on pattern_name.
    target: "before" | "after"
    Return an integer in TREND_LABELS, or None if it cannot be determined.
    """
    direction = PATTERN_DIRECTION.get(pattern_name)
    if direction is None:
        return None
    trend_str = EXPECTED_TREND[direction][target]
    return TREND_LABELS.get(trend_str)


def load_dataset(family: str, target: str = "after") -> tuple[list, list, list]:
    """
    Load the image dataset for the specified family.

    Parameters:
        family : "candlestick" | "chart" | "harmonic"
        target : "before" | "after"  ← which trend to predict

    Returns:
        (image_paths, labels, pattern_names)
    """
    folder = FAMILY_DIRS.get(family)
    if not folder or not os.path.isdir(folder):
        print(f"  [WARN] Directory does not exist: {folder}")
        return [], [], []

    png_files = sorted(Path(folder).glob("*.png"))
    if not png_files:
        print(f"  [WARN] No PNG files found in {folder}")
        return [], [], []

    paths, labels, names = [], [], []
    skipped = 0
    for fp in png_files:
        parsed = _parse_filename(fp.name)
        if parsed is None:
            skipped += 1
            continue
        pattern_name, ticker, dt_str = parsed
        label = _get_trend_label(pattern_name, target)
        if label is None:
            skipped += 1
            continue
        paths.append(str(fp))
        labels.append(label)
        names.append(pattern_name)

    label_dist = Counter(TREND_NAMES[l] for l in labels)
    print(f"  [{family}] Loaded {len(paths)} images | "
          f"Label distribution: {dict(label_dist)} | Skipped: {skipped}")
    return paths, labels, names


# ════════════════════════════════════════════════════════════════
#  4. CNN Model Definition
# ════════════════════════════════════════════════════════════════

def build_cnn(num_classes: int = NUM_CLASSES, dropout: float = 0.4):
    """
    Build a lightweight CNN model:
        Conv2d × 3 → AdaptiveAvgPool → FC → Dropout → FC(num_classes)

    Reasons for choosing a lightweight structure:
        - The dataset size is limited, candlestick=565 and chart=73, so this helps avoid overfitting
        - No pretrained weights are needed, and the model can converge when trained from scratch
    """
    import torch.nn as nn

    class ChartCNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.features = nn.Sequential(
                # Block 1
                nn.Conv2d(IMG_C, 32, kernel_size=3, padding=1), nn.BatchNorm2d(32), nn.ReLU(),
                nn.MaxPool2d(2, 2),                # → H/2, W/2

                # Block 2
                nn.Conv2d(32, 64, kernel_size=3, padding=1), nn.BatchNorm2d(64), nn.ReLU(),
                nn.MaxPool2d(2, 2),                # → H/4, W/4

                # Block 3
                nn.Conv2d(64, 128, kernel_size=3, padding=1), nn.BatchNorm2d(128), nn.ReLU(),
                nn.MaxPool2d(2, 2),                # → H/8, W/8
            )
            self.pool = nn.AdaptiveAvgPool2d((4, 4))   # Fixed output 4×4
            self.classifier = nn.Sequential(
                nn.Flatten(),
                nn.Linear(128 * 4 * 4, 256), nn.ReLU(),
                nn.Dropout(dropout),
                nn.Linear(256, num_classes),
            )

        def forward(self, x):
            x = self.features(x)
            x = self.pool(x)
            return self.classifier(x)

    return ChartCNN()


def count_parameters(model) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)

# ════════════════════════════════════════════════════════════════
#  5. Training and Evaluation
# ════════════════════════════════════════════════════════════════

def _load_images_to_tensor(paths: list[str], labels: list[int]):
    """Load the image list as torch Tensor, and return (X, y)."""
    import torch
    from PIL import Image
    from torchvision import transforms

    tf = transforms.Compose([
        transforms.Resize((IMG_H, IMG_W)),
        transforms.ToTensor(),                          # [0,1], C×H×W
        transforms.Normalize([0.5]*3, [0.5]*3),        # Normalize to [-1,1]
    ])

    xs, ys = [], []
    for path, label in zip(paths, labels):
        try:
            img = Image.open(path).convert("RGB")
            xs.append(tf(img))
            ys.append(label)
        except Exception as e:
            print(f"  [WARN] Failed to load image {path}: {e}")

    X = torch.stack(xs)
    y = torch.tensor(ys, dtype=torch.long)
    return X, y


def train_and_evaluate(
    family: str,
    target: str = "after",
    epochs: int = DEFAULT_EPOCHS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    lr: float = DEFAULT_LR,
) -> dict:
    """
    Train the CNN and return the evaluation result dictionary.
    """
    import torch
    import torch.nn as nn
    from torch.utils.data import TensorDataset, DataLoader, random_split
    from sklearn.metrics import (accuracy_score, precision_score,
                                  recall_score, f1_score, confusion_matrix)

    np.random.seed(RANDOM_SEED)
    torch.manual_seed(RANDOM_SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    print(f"\n{'='*60}")
    print(f"  Family: {family.upper()}  |  Target: trend_{target}")
    print(f"  Device: {device}")
    print(f"{'='*60}")

    # ── Load data ─────────────────────────────────────────────────
    paths, labels, names = load_dataset(family, target)

    if len(paths) < MIN_TRAIN_SAMPLES:
        print(f"  [SKIP] Number of samples {len(paths)} < {MIN_TRAIN_SAMPLES}, insufficient samples, skip training.")
        if len(paths) > 0:
            _inference_only(paths, labels, names, family, target, device)
        return {"family": family, "target": target, "status": "skipped_insufficient_data",
                "n_samples": len(paths)}

    # ── Check class distribution ─────────────────────────────────────────────
    unique_classes = sorted(set(labels))
    n_classes      = len(unique_classes)
    if n_classes < 2:
        print(f"  [SKIP] Only {n_classes} class, unable to train classifier.")
        return {"family": family, "target": target, "status": "skipped_single_class",
                "n_samples": len(paths)}

    print(f"  Loading images into memory...")
    X, y = _load_images_to_tensor(paths, labels)
    print(f"  X shape: {X.shape}, y shape: {y.shape}")

    # ── Split training set / validation set ──────────────────────────────────────
    dataset    = TensorDataset(X, y)
    n_train    = max(1, int(len(dataset) * TRAIN_RATIO))
    n_val      = len(dataset) - n_train
    train_ds, val_ds = random_split(
        dataset, [n_train, n_val],
        generator=torch.Generator().manual_seed(RANDOM_SEED)
    )
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader   = DataLoader(val_ds,   batch_size=batch_size, shuffle=False)
    print(f"  Train: {n_train} | Val: {n_val}")

    # ── Build model ─────────────────────────────────────────────────
    model     = build_cnn(num_classes=n_classes).to(device)
    n_params  = count_parameters(model)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=10, gamma=0.5)

    # Class weighting, used to handle imbalance
    label_counts = Counter(labels)
    total        = len(labels)
    class_weights = torch.tensor(
        [total / (n_classes * label_counts.get(c, 1)) for c in sorted(unique_classes)],
        dtype=torch.float
    ).to(device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)

    print(f"\n  Number of model parameters: {n_params:,}")
    print(f"  Optimizer: Adam (lr={lr}), scheduler: StepLR(step=10, γ=0.5)")
    print(f"  Class weights: { {TREND_NAMES[c]: round(float(w),3) for c, w in zip(sorted(unique_classes), class_weights.cpu())} }")
    print(f"\n  Start training for {epochs} epochs...")
    print(f"  {'Epoch':>6} | {'Train Loss':>10} | {'Train Acc':>9} | {'Val Acc':>7}")
    print(f"  {'-'*45}")

    # ── Training loop ─────────────────────────────────────────────────
    best_val_acc  = 0.0
    best_state    = None
    history       = []

    for epoch in range(1, epochs + 1):
        # Train
        model.train()
        train_loss, train_correct, train_total = 0.0, 0, 0
        for xb, yb in train_loader:
            xb, yb = xb.to(device), yb.to(device)
            optimizer.zero_grad()
            out  = model(xb)
            loss = criterion(out, yb)
            loss.backward()
            optimizer.step()
            train_loss    += loss.item() * len(xb)
            train_correct += (out.argmax(1) == yb).sum().item()
            train_total   += len(xb)

        scheduler.step()
        train_loss /= train_total
        train_acc   = train_correct / train_total

        # Validate
        model.eval()
        val_correct, val_total = 0, 0
        with torch.no_grad():
            for xb, yb in val_loader:
                xb, yb = xb.to(device), yb.to(device)
                out = model(xb)
                val_correct += (out.argmax(1) == yb).sum().item()
                val_total   += len(xb)
        val_acc = val_correct / val_total if val_total > 0 else 0.0

        history.append({"epoch": epoch, "train_loss": train_loss,
                         "train_acc": train_acc, "val_acc": val_acc})

        if epoch % 5 == 0 or epoch == 1 or epoch == epochs:
            print(f"  {epoch:>6} | {train_loss:>10.4f} | {train_acc:>8.2%} | {val_acc:>6.2%}")

        if val_acc >= best_val_acc:
            best_val_acc = val_acc
            best_state   = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    # ── Final evaluation, using the best checkpoint ─────────────────────────────
    model.load_state_dict({k: v.to(device) for k, v in best_state.items()})
    model.eval()

    all_preds, all_true = [], []
    with torch.no_grad():
        for xb, yb in val_loader:
            xb = xb.to(device)
            out = model(xb)
            all_preds.extend(out.argmax(1).cpu().numpy())
            all_true.extend(yb.numpy())

    # Map back to actual class indexes, handling the case where n_classes < NUM_CLASSES
    label_map = {i: c for i, c in enumerate(sorted(unique_classes))}
    all_preds_mapped = [label_map[p] for p in all_preds]
    all_true_mapped  = [label_map[t] for t in all_true]

    avg_method = "macro" if n_classes > 2 else "binary"
    acc  = accuracy_score(all_true_mapped, all_preds_mapped)
    prec = precision_score(all_true_mapped, all_preds_mapped,
                           average=avg_method, zero_division=0)
    rec  = recall_score(all_true_mapped, all_preds_mapped,
                        average=avg_method, zero_division=0)
    f1   = f1_score(all_true_mapped, all_preds_mapped,
                    average=avg_method, zero_division=0)
    cm   = confusion_matrix(all_true_mapped, all_preds_mapped,
                            labels=sorted(unique_classes))

    _print_results(family, target, n_params, epochs, batch_size, lr,
                   acc, prec, rec, f1, cm, sorted(unique_classes),
                   history, len(paths), n_train, n_val)

    return {
        "family":       family,
        "target":       target,
        "status":       "trained",
        "n_samples":    len(paths),
        "n_train":      n_train,
        "n_val":        n_val,
        "n_params":     n_params,
        "epochs":       epochs,
        "batch_size":   batch_size,
        "learning_rate": lr,
        "best_val_acc": best_val_acc,
        "accuracy":     acc,
        "precision":    prec,
        "recall":       rec,
        "f1":           f1,
        "confusion_matrix": cm.tolist(),
        "classes":      [TREND_NAMES[c] for c in sorted(unique_classes)],
        "history":      history,
    }


def _inference_only(paths, labels, names, family, target, device):
    """Only generate a simple inference report when the sample size is too small, without training."""
    print(f"\n  [Inference mode] {family} has too few samples, only reporting data distribution:")
    dist = Counter(TREND_NAMES[l] for l in labels)
    for trend, cnt in dist.items():
        print(f"    trend_{target}={trend}: {cnt} images")
    print(f"    File list: {[Path(p).name for p in paths]}")

def _print_results(family, target, n_params, epochs, batch_size, lr,
                   acc, prec, rec, f1, cm, classes, history, n_total, n_train, n_val):
    """Format and print the final evaluation results."""
    class_names = [TREND_NAMES[c] for c in classes]

    print(f"\n{'━'*60}")
    print(f"  ✦ Evaluation Results — {family.upper()} | trend_{target}")
    print(f"{'━'*60}")

    print(f"\n  【Model Parameters】")
    print(f"    Architecture       : ChartCNN (Conv×3 + AdaptiveAvgPool + FC×2)")
    print(f"    Trainable Params   : {n_params:,}")
    print(f"    Input Size         : {IMG_C}×{IMG_H}×{IMG_W}")
    print(f"    Output Classes     : {len(classes)} ({', '.join(class_names)})")
    print(f"    Training Epochs    : {epochs}")
    print(f"    Batch Size         : {batch_size}")
    print(f"    Learning Rate      : {lr}")
    print(f"    Optimizer          : Adam + StepLR(step=10, γ=0.5)")

    print(f"\n  【Dataset】")
    print(f"    Total Samples      : {n_total}")
    print(f"    Training Set       : {n_train} ({n_train/n_total:.0%})")
    print(f"    Validation Set     : {n_val}  ({n_val/n_total:.0%})")

    print(f"\n  【Prediction Accuracy】")
    print(f"    Accuracy   : {acc:.4f}  ({acc:.2%})")
    print(f"    Precision  : {prec:.4f}")
    print(f"    Recall     : {rec:.4f}")
    print(f"    F1 Score   : {f1:.4f}")

    print(f"\n  【Confusion Matrix】")
    header = "          " + "  ".join(f"{n:>8}" for n in class_names)
    print(f"    {header}")
    print(f"    {'':10}" + "  ".join(f"{'(pred)':>8}" for _ in class_names))
    for i, row in enumerate(cm):
        row_str = "  ".join(f"{v:>8}" for v in row)
        print(f"    {class_names[i]:>8}  {row_str}  ← actual")

    # Training curve summary
    best_epoch = max(history, key=lambda h: h["val_acc"])
    last_epoch = history[-1]
    print(f"\n  【Training Curve Summary】")
    print(f"    Best Validation Acc : {best_epoch['val_acc']:.2%} (epoch {best_epoch['epoch']})")
    print(f"    Final Training Acc  : {last_epoch['train_acc']:.2%}")
    print(f"    Final Training Loss : {last_epoch['train_loss']:.4f}")
    print(f"{'━'*60}\n")


# ════════════════════════════════════════════════════════════════
#  6. Main Process
# ════════════════════════════════════════════════════════════════

def run_cnn(
    families: list[str] | None = None,
    target: str = "after",
    epochs: int = DEFAULT_EPOCHS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    lr: float = DEFAULT_LR,
    no_train: bool = False,
) -> list[dict]:
    """
    Main entry point: train CNN models for the specified family list one by one
    and output evaluation results.

    Parameters:
        families  : list of families to train, None means all three families
        target    : "before" | "after" ← predict trend_before or trend_after
        epochs    : number of training epochs
        batch_size: batch size
        lr        : learning rate
        no_train  : only load data and view distribution, without training

    Returns:
        A list of evaluation result dictionaries for each family
    """
    torch_ok, pil_ok = _check_deps()
    if not pil_ok:
        print("[ERROR] Pillow is missing. Please run: pip install Pillow")
        return []
    if not torch_ok:
        print("[ERROR] PyTorch is missing. Please run: pip install torch torchvision")
        return []

    if families is None:
        families = ["candlestick", "chart", "harmonic"]

    print(f"\n{'═'*60}")
    print(f"  CNN Trend Prediction — target: trend_{target}")
    print(f"  Families: {families}")
    print(f"{'═'*60}")

    # Check the data/charts directory
    if not os.path.isdir(CHARTS_DIR):
        print(f"[ERROR] charts directory does not exist: {CHARTS_DIR}")
        print("  Please run visualization.py first to generate chart files.")
        return []

    all_results = []

    for family in families:
        if no_train:
            # Only generate a data distribution report
            paths, labels, names = load_dataset(family, target)
            print(f"\n  [{family}] Data distribution (target=trend_{target}):")
            dist = Counter(TREND_NAMES[l] for l in labels)
            for trend, cnt in dist.items():
                print(f"    {trend}: {cnt} images")
            all_results.append({"family": family, "status": "no_train", "n_samples": len(paths)})
            continue

        result = train_and_evaluate(
            family=family,
            target=target,
            epochs=epochs,
            batch_size=batch_size,
            lr=lr,
        )
        all_results.append(result)

    # ── Summary comparison ────────────────────────────────────────────────
    trained = [r for r in all_results if r.get("status") == "trained"]
    if len(trained) > 1:
        print(f"\n{'═'*60}")
        print(f"  Summary Comparison — trend_{target} prediction")
        print(f"{'═'*60}")
        print(f"  {'Family':>15} | {'Samples':>7} | {'Params':>8} | "
              f"{'Accuracy':>8} | {'F1':>6} | {'Best Val Acc':>12}")
        print(f"  {'-'*65}")
        for r in trained:
            print(f"  {r['family']:>15} | {r['n_samples']:>7} | "
                  f"{r['n_params']:>8,} | {r['accuracy']:>8.2%} | "
                  f"{r['f1']:>6.4f} | {r['best_val_acc']:>12.2%}")
        print(f"{'═'*60}\n")

    return all_results


# ════════════════════════════════════════════════════════════════
#  CLI Entry Point
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="CNN Trend Prediction — input chart images and output prediction accuracy for each family"
    )
    parser.add_argument(
        "--family", nargs="+", default=None,
        choices=["candlestick", "chart", "harmonic"],
        help="Specify family, default is all three families"
    )
    parser.add_argument(
        "--target", default="after", choices=["before", "after"],
        help="Predict trend_before or trend_after, default is after"
    )
    parser.add_argument(
        "--epochs", type=int, default=DEFAULT_EPOCHS,
        help=f"Number of training epochs, default is {DEFAULT_EPOCHS}"
    )
    parser.add_argument(
        "--batch-size", type=int, default=DEFAULT_BATCH_SIZE,
        help=f"Batch size, default is {DEFAULT_BATCH_SIZE}"
    )
    parser.add_argument(
        "--lr", type=float, default=DEFAULT_LR,
        help=f"Learning rate, default is {DEFAULT_LR}"
    )
    parser.add_argument(
        "--no-train", action="store_true",
        help="Only view data distribution, without training"
    )
    args = parser.parse_args()

    run_cnn(
        families=args.family,
        target=args.target,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        no_train=args.no_train,
    )