from __future__ import annotations

import logging

import numpy as np
import torch
import torch.nn as nn
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold

from .config import DEFAULT
from .data_io import CLASS_NAMES

logger = logging.getLogger(__name__)

N_CLASSES = len(CLASS_NAMES)
SEED = DEFAULT.seed


def set_seed(seed: int = SEED) -> None:
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def make_folds(
    groups: np.ndarray, y: np.ndarray, n_splits: int = 5, *, seed: int = SEED,
) -> list[tuple[np.ndarray, np.ndarray]]:
    groups = np.asarray(groups)
    n_groups = len(np.unique(groups))
    if n_groups < 2:
        raise ValueError("StratifiedGroupKFold requires at least 2 recording groups")
    n_splits = max(2, min(n_splits, n_groups))
    sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    return list(sgkf.split(np.zeros(len(y)), y, groups))


def _split_train_val(
    tr: np.ndarray, y: np.ndarray, groups: np.ndarray, rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray]:
    """Chọn nhóm validation theo group nhưng ưu tiên có đủ cả 2 class."""
    tr_groups = np.unique(groups[tr])
    n_val_groups = max(1, int(len(tr_groups) * DEFAULT.train.val_fraction))

    best_split = None
    for _ in range(20):
        cand = tr_groups.copy()
        rng.shuffle(cand)
        val_groups = cand[:n_val_groups]
        is_val = np.isin(groups[tr], val_groups)
        tr_i, va_i = tr[~is_val], tr[is_val]
        if len(tr_i) > 0 and len(va_i) > 0:
            best_split = (tr_i, va_i)
            if len(np.unique(y[va_i])) >= 2 and len(np.unique(y[tr_i])) >= 2:
                return tr_i, va_i

    if best_split is not None:
        return best_split
    return tr, tr


def train_baseline(
    X: np.ndarray, y: np.ndarray, groups: np.ndarray, n_splits: int = 5, *, seed: int = SEED,
) -> tuple[np.ndarray, np.ndarray]:
    folds = make_folds(groups, y, n_splits, seed=seed)
    oof = np.zeros((len(y), N_CLASSES), dtype=np.float32)
    scores = []
    for k, (tr, te) in enumerate(folds):
        clf = RandomForestClassifier(
            n_estimators=DEFAULT.train.rf_n_estimators,
            class_weight="balanced",
            random_state=seed,
            n_jobs=-1,
        )
        clf.fit(X[tr], y[tr])
        oof[te] = clf.predict_proba(X[te])
        f = f1_score(y[te], oof[te].argmax(1), average="macro")
        scores.append(f)
        logger.info("[baseline-rf] fold %d/%d: test macro-F1 = %.3f (n=%d)", k + 1, len(folds), f, len(te))
    return np.array(scores), oof


def train_gb(
    X: np.ndarray, y: np.ndarray, groups: np.ndarray, n_splits: int = 5, *, seed: int = SEED,
) -> tuple[np.ndarray, np.ndarray]:
    """Mô hình ML dạng boosting gọn nhẹ (có sẵn trong scikit-learn)."""
    folds = make_folds(groups, y, n_splits, seed=seed)
    oof = np.zeros((len(y), N_CLASSES), dtype=np.float32)
    scores = []
    for k, (tr, te) in enumerate(folds):
        # Cân bằng mẫu thiểu số bằng sample_weight để tránh thiên lệch class
        counts = np.bincount(y[tr], minlength=N_CLASSES)
        weights_map = {c: (len(y[tr]) / (N_CLASSES * max(counts[c], 1))) for c in range(N_CLASSES)}
        sample_w = np.array([weights_map[int(lbl)] for lbl in y[tr]], dtype=np.float32)

        clf = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, random_state=seed)
        clf.fit(X[tr], y[tr], sample_weight=sample_w)
        oof[te] = clf.predict_proba(X[te])
        f = f1_score(y[te], oof[te].argmax(1), average="macro")
        scores.append(f)
        logger.info("[ml-gb] fold %d/%d: test macro-F1 = %.3f (n=%d)", k + 1, len(folds), f, len(te))
    return np.array(scores), oof


def _conv_block(c_in: int, c_out: int) -> nn.Sequential:
    return nn.Sequential(
        nn.Conv2d(c_in, c_out, 3, padding=1),
        nn.BatchNorm2d(c_out),
        nn.ReLU(),
        nn.MaxPool2d(2),
    )


class SmallCNN(nn.Module):
    def __init__(self, n_classes: int = N_CLASSES, dropout: float = DEFAULT.train.dropout):
        super().__init__()
        c1, c2, c3 = DEFAULT.train.cnn_channels
        gh, gw = DEFAULT.train.pool_grid
        self.features = nn.Sequential(
            _conv_block(1, c1),
            _conv_block(c1, c2),
            _conv_block(c2, c3),
        )
        self.head = nn.Sequential(
            nn.AdaptiveAvgPool2d((gh, gw)),
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(c3 * gh * gw, n_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.head(self.features(x))


def spec_augment(mel: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    cfg = DEFAULT.spec_augment
    out = mel.copy()
    n_freq, n_time = out.shape
    for _ in range(cfg.time_masks):
        w = int(rng.integers(0, n_time // cfg.width_divisor + 1))
        if w:
            s = int(rng.integers(0, n_time - w + 1))
            out[:, s:s + w] = 0.0
    for _ in range(cfg.freq_masks):
        w = int(rng.integers(0, n_freq // cfg.width_divisor + 1))
        if w:
            s = int(rng.integers(0, n_freq - w + 1))
            out[s:s + w, :] = 0.0
    return out


@torch.no_grad()
def _predict_proba(model: nn.Module, X: np.ndarray, device: str, batch: int = DEFAULT.train.eval_batch_size) -> np.ndarray:
    model.eval()
    outs = []
    for s in range(0, len(X), batch):
        xb = torch.from_numpy(X[s:s + batch, None, :, :]).float().to(device)
        outs.append(torch.softmax(model(xb), dim=1).cpu().numpy())
    return np.vstack(outs)


def _class_weights(y_tr: np.ndarray, device: str) -> torch.Tensor:
    counts = np.bincount(y_tr, minlength=N_CLASSES).astype(np.float32)
    return torch.tensor(len(y_tr) / (N_CLASSES * np.maximum(counts, 1)), device=device)


def _train_epoch(
    model: nn.Module,
    opt: torch.optim.Optimizer,
    crit: nn.Module,
    X: np.ndarray,
    y: np.ndarray,
    tr_i: np.ndarray,
    rng: np.random.Generator,
    device: str,
    batch_size: int,
) -> None:
    model.train()
    order = rng.permutation(len(tr_i))
    for s in range(0, len(order), batch_size):
        idx = tr_i[order[s:s + batch_size]]
        xb = np.stack([spec_augment(m, rng) for m in X[idx]])[:, None]
        xb = torch.from_numpy(xb).float().to(device)
        yb = torch.from_numpy(y[idx]).long().to(device)
        opt.zero_grad()
        crit(model(xb), yb).backward()
        opt.step()


def _val_macro_f1(model: nn.Module, X: np.ndarray, va_i: np.ndarray, y: np.ndarray, device: str) -> float:
    val_pred = _predict_proba(model, X[va_i], device).argmax(1)
    return float(f1_score(y[va_i], val_pred, average="macro"))


def _fit_one_fold(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    tr: np.ndarray,
    rng: np.random.Generator,
    device: str,
    epochs: int,
    batch_size: int,
    lr: float,
    patience: int,
) -> tuple[nn.Module, float]:
    cfg = DEFAULT.train
    tr_i, va_i = _split_train_val(tr, y, groups, rng)

    model = SmallCNN().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    crit = nn.CrossEntropyLoss(weight=_class_weights(y[tr_i], device))

    best_f1, best_state, bad = -1.0, None, 0
    for _ in range(epochs):
        _train_epoch(model, opt, crit, X, y, tr_i, rng, device, batch_size)
        val_f1 = _val_macro_f1(model, X, va_i, y, device)
        if val_f1 > best_f1 + cfg.early_stop_delta:
            best_f1, bad = val_f1, 0
            best_state = {n: v.detach().cpu().clone() for n, v in model.state_dict().items()}
        else:
            bad += 1
            if bad >= patience:
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    return model, best_f1


def train_cnn(
    X: np.ndarray,
    y: np.ndarray,
    groups: np.ndarray,
    n_splits: int = DEFAULT.train.n_splits,
    epochs: int = DEFAULT.train.epochs,
    batch_size: int = DEFAULT.train.batch_size,
    lr: float = DEFAULT.train.lr,
    patience: int = DEFAULT.train.patience,
    device: str | None = None,
    *,
    seed: int = SEED,
) -> tuple[np.ndarray, np.ndarray]:
    set_seed(seed)
    rng = np.random.default_rng(seed)
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    logger.info("[cnn] device = %s", device)

    folds = make_folds(groups, y, n_splits, seed=seed)
    oof = np.zeros((len(y), N_CLASSES), dtype=np.float32)
    scores = []

    for k, (tr, te) in enumerate(folds):
        model, best_f1 = _fit_one_fold(X, y, groups, tr, rng, device, epochs, batch_size, lr, patience)
        oof[te] = _predict_proba(model, X[te], device)
        f = f1_score(y[te], oof[te].argmax(1), average="macro")
        scores.append(f)
        logger.info("[cnn] fold %d/%d: test macro-F1 = %.3f (val best %.3f, n=%d)",
                    k + 1, len(folds), f, best_f1, len(te))

    return np.array(scores), oof
