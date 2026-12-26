from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from . import data_io, eval_model, features, preprocessing, train_model
from .config import DEFAULT, setup_logging

logger = logging.getLogger(__name__)


def _extract_row(
    row: pd.Series, aug: int, rng: np.random.Generator,
) -> tuple[list[np.ndarray], list[np.ndarray], list[int], list[str], list[str], int]:
    wav = preprocessing.load_audio(row["path"])
    lab = row["lab"] if row["has_lab"] else None
    clips = preprocessing.slice_clips(wav, lab_path=lab)

    X_mel, X_tab, y, groups, files = [], [], [], [], []
    for clip, _t0 in clips:
        waves = [clip] + [preprocessing.augment(clip, rng=rng) for _ in range(aug)]
        for wave in waves:
            X_mel.append(features.log_mel(wave))
            X_tab.append(features.tabular_features(wave))
            y.append(row["label_id"])
            groups.append(row["group"])
            files.append(row["filename"])
    return X_mel, X_tab, y, groups, files, len(clips)


def _stack_and_validate(
    X_mel: list[np.ndarray],
    X_tab: list[np.ndarray],
    y: list[int],
    groups: list[str],
    files: list[str],
) -> dict[str, np.ndarray]:
    if not y:
        raise RuntimeError("No valid 3-second clips were produced; check audio files and .lab segments")

    X_mel_a = np.stack(X_mel).astype(np.float32)
    X_tab_a = np.stack(X_tab).astype(np.float32)

    expected_tab_dim = 4 * DEFAULT.features.n_mfcc + (8 if DEFAULT.features.use_extra_spectral else 0)
    if X_mel_a.ndim != 3 or X_mel_a.shape[1] != features.N_MELS:
        raise RuntimeError(f"Unexpected log-mel shape: {X_mel_a.shape}")
    if X_tab_a.ndim != 2 or X_tab_a.shape[1] != expected_tab_dim:
        raise RuntimeError(f"Unexpected tabular shape: {X_tab_a.shape}")

    return {
        "X_mel": X_mel_a,
        "X_mfcc": X_tab_a,
        "y": np.array(y, dtype=np.int64),
        "groups": np.array(groups),
        "files": np.array(files),
    }


def stage_preprocess(data_dir: Path = DEFAULT.paths.data_dir, aug: int = 0, seed: int = DEFAULT.seed) -> None:
    rng = np.random.default_rng(seed)
    df = data_io.build_manifest(data_dir)

    all_mel, all_tab, all_y, all_groups, all_files = [], [], [], [], []
    for _, row in df.iterrows():
        X_mel, X_tab, y, groups, files, n_clips = _extract_row(row, aug, rng)
        all_mel += X_mel
        all_tab += X_tab
        all_y += y
        all_groups += groups
        all_files += files
        logger.debug("  %s -> %d clip", row["filename"][:50], n_clips)

    arrays = _stack_and_validate(all_mel, all_tab, all_y, all_groups, all_files)
    feat_dir: Path = DEFAULT.paths.feat_dir
    feat_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(feat_dir / DEFAULT.paths.features_filename, **arrays)
    df.to_csv(feat_dir / DEFAULT.paths.manifest_filename, index=False)
    logger.info("Saved %d clips -> %s/%s (x%d)", len(all_y), feat_dir, DEFAULT.paths.features_filename, 1 + aug)


def _load_feature_arrays() -> dict[str, np.ndarray]:
    feat_path = DEFAULT.paths.feat_dir / DEFAULT.paths.features_filename
    data = np.load(feat_path)
    y, groups = data["y"], data["groups"]
    if len(np.unique(groups)) < 2:
        raise RuntimeError("At least 2 recording groups are required for cross-validation")
    if set(np.unique(y).tolist()) - {0, 1}:
        raise RuntimeError("Feature labels must use 0=queenright and 1=queenless")
    if data["X_mfcc"].shape[0] != len(y) or data["X_mel"].shape[0] != len(y):
        raise RuntimeError("Feature rows do not match labels")
    logger.info("Training on %d clips, %d groups, %s clips/class",
                len(y), len(np.unique(groups)), np.bincount(y).tolist())
    return data


def stage_train(
    model: str = "baseline",
    splits: int = DEFAULT.train.n_splits,
    epochs: int = DEFAULT.train.epochs,
    *,
    seed: int = DEFAULT.seed,
    lr: float = DEFAULT.train.lr,
    batch_size: int = DEFAULT.train.batch_size,
) -> None:
    data = _load_feature_arrays()
    y, groups = data["y"], data["groups"]
    weights_dir: Path = DEFAULT.paths.weights_dir
    weights_dir.mkdir(parents=True, exist_ok=True)

    if model in ("baseline", "all"):
        scores, oof = train_model.train_baseline(data["X_mfcc"], y, groups, splits, seed=seed)
        np.savez(weights_dir / "results_baseline.npz", oof=oof, y=y, files=data["files"], fold_scores=scores)
        logger.info("[baseline-rf] macro-F1 = %.3f ± %.3f", scores.mean(), scores.std())

    if model in ("gb", "all"):
        scores, oof = train_model.train_gb(data["X_mfcc"], y, groups, splits, seed=seed)
        np.savez(weights_dir / "results_gb.npz", oof=oof, y=y, files=data["files"], fold_scores=scores)
        logger.info("[ml-gb] macro-F1 = %.3f ± %.3f", scores.mean(), scores.std())

    if model in ("cnn", "all"):
        scores, oof = train_model.train_cnn(
            data["X_mel"], y, groups, splits, epochs=epochs,
            batch_size=batch_size, lr=lr, seed=seed,
        )
        np.savez(weights_dir / "results_cnn.npz", oof=oof, y=y, files=data["files"], fold_scores=scores)
        logger.info("[cnn] macro-F1 = %.3f ± %.3f", scores.mean(), scores.std())


def stage_eval(*, threshold: float = DEFAULT.eval.threshold) -> None:
    manifest = pd.read_csv(DEFAULT.paths.feat_dir / DEFAULT.paths.manifest_filename)
    data_io.validate_manifest(manifest)
    weights_dir: Path = DEFAULT.paths.weights_dir
    found = sorted(weights_dir.glob(DEFAULT.paths.results_glob))
    if not found:
        logger.warning("No results yet — run first: python -m src.pipeline train")
        return
    for rp in found:
        eval_model.evaluate_results(rp, manifest, weights_dir, threshold=threshold)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Beehive sound pipeline")
    ap.add_argument("stage", choices=["preprocess", "train", "eval"])
    ap.add_argument("--data", default=str(DEFAULT.paths.data_dir))
    ap.add_argument("--model", default="baseline", choices=["baseline", "gb", "cnn", "all"])
    ap.add_argument("--aug", type=int, default=0)
    ap.add_argument("--splits", type=int, default=DEFAULT.train.n_splits)
    ap.add_argument("--epochs", type=int, default=DEFAULT.train.epochs)
    ap.add_argument("--seed", type=int, default=DEFAULT.seed)
    ap.add_argument("--lr", type=float, default=DEFAULT.train.lr)
    ap.add_argument("--batch-size", type=int, default=DEFAULT.train.batch_size)
    ap.add_argument("--threshold", type=float, default=DEFAULT.eval.threshold)
    ap.add_argument("-v", "--verbose", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    setup_logging(args.verbose)
    if args.stage == "preprocess":
        stage_preprocess(Path(args.data), aug=args.aug, seed=args.seed)
    elif args.stage == "train":
        stage_train(args.model, args.splits, args.epochs, seed=args.seed, lr=args.lr, batch_size=args.batch_size)
    else:
        stage_eval(threshold=args.threshold)


if __name__ == "__main__":
    main()
