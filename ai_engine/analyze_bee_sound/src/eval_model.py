from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import classification_report, confusion_matrix, f1_score

from .config import DEFAULT
from .data_io import CLASS_NAMES, validate_manifest

logger = logging.getLogger(__name__)


def log_report(y_true: np.ndarray, y_pred: np.ndarray, title: str = "") -> np.ndarray:
    report = classification_report(
        y_true, y_pred, target_names=CLASS_NAMES, digits=3, zero_division=0,
    )
    macro = f1_score(y_true, y_pred, average="macro", zero_division=0)
    logger.info("\n=== %s ===\n%s\nmacro-F1 = %.3f", title, report, macro)
    return confusion_matrix(y_true, y_pred, labels=[0, 1])


def save_confusion_png(cm: np.ndarray, out_path: str | Path, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cfg = DEFAULT.eval
    fig, ax = plt.subplots(figsize=(cfg.fig_width, cfg.fig_height))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(CLASS_NAMES)), CLASS_NAMES, rotation=30)
    ax.set_yticks(range(len(CLASS_NAMES)), CLASS_NAMES)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title(title)
    fig.colorbar(im, fraction=0.046)
    fig.tight_layout()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=cfg.dpi)
    plt.close(fig)
    logger.info("saved %s", out_path)


def recording_level(
    proba: np.ndarray,
    files: np.ndarray,
    file_label: dict[str, int],
    threshold: float = DEFAULT.eval.threshold,
) -> pd.DataFrame:
    df = pd.DataFrame({"file": list(files), "p_qr": proba[:, 0], "p_ql": proba[:, 1]})
    g = df.groupby("file")[["p_qr", "p_ql"]].mean()
    g["y_true"] = [file_label[f] for f in g.index]
    g["y_pred"] = (g["p_ql"] > threshold).astype(int)
    return g.reset_index()


def _validate_results(r: np.lib.npyio.NpzFile, path: str | Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    proba, y, files = r["oof"], r["y"], r["files"]
    if not (len(proba) == len(y) == len(files)):
        raise RuntimeError(f"Inconsistent result lengths in {path}")
    if proba.shape[1] != len(CLASS_NAMES):
        raise RuntimeError(f"Expected {len(CLASS_NAMES)} probability columns in {path}")
    return proba, y, files


def evaluate_results(
    results_path: str | Path,
    manifest: pd.DataFrame,
    out_dir: str | Path,
    threshold: float = DEFAULT.eval.threshold,
) -> None:
    r = np.load(results_path, allow_pickle=True)
    proba, y, files = _validate_results(r, results_path)
    name = Path(results_path).stem.replace("results_", "")

    cm_clip = log_report(y, proba.argmax(1), title=f"{name} — CLIP level")
    save_confusion_png(cm_clip, Path(out_dir) / f"confusion_{name}_clip.png", f"{name} — clip-level")

    file_label = validate_manifest(manifest)
    missing = sorted(set(files.tolist()) - set(file_label))
    if missing:
        raise RuntimeError(f"Result files missing from manifest: {missing}")

    rec = recording_level(proba, files, file_label, threshold=threshold)
    logger.info("[%s] rec p_ql min=%.3f median=%.3f max=%.3f (thr=%.2f)",
                name, rec["p_ql"].min(), rec["p_ql"].median(), rec["p_ql"].max(), threshold)

    cm_rec = log_report(rec["y_true"].values, rec["y_pred"].values,
                        title=f"{name} — RECORDING level ({len(rec)} file)")
    save_confusion_png(cm_rec, Path(out_dir) / f"confusion_{name}_recording.png", f"{name} — recording-level")
    rec.to_csv(Path(out_dir) / f"recording_preds_{name}.csv", index=False)
