from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

import librosa
import numpy as np
from scipy.signal import butter, sosfilt

from .config import DEFAULT

logger = logging.getLogger(__name__)

TARGET_SR = DEFAULT.audio.sr
CLIP_SEC = DEFAULT.audio.clip_sec
HOP_SEC = DEFAULT.audio.hop_sec
PEAK = DEFAULT.audio.peak

_HP_HZ = DEFAULT.audio.highpass_hz
_HP_ORDER = DEFAULT.audio.highpass_order
_AUG = DEFAULT.augment


@lru_cache(maxsize=8)
def _highpass_sos(sr: int, cut: float, order: int) -> np.ndarray:
    return butter(order, cut / (sr / 2), btype="highpass", output="sos")


def highpass(y: np.ndarray, sr: int, cut: float = _HP_HZ, order: int = _HP_ORDER) -> np.ndarray:
    return sosfilt(_highpass_sos(sr, cut, order), y).astype(np.float32)


def normalize_peak(y: np.ndarray, peak: float = PEAK) -> np.ndarray:
    m = float(np.max(np.abs(y))) or 1.0
    return (y / m) * peak


def load_audio(path: str | Path, sr: int = TARGET_SR, hp: float = _HP_HZ) -> np.ndarray:
    y, _ = librosa.load(str(path), sr=sr, mono=True)
    if hp:
        y = highpass(y, sr, hp)
    return normalize_peak(y).astype(np.float32)


def parse_lab(lab_path: str | Path) -> list[tuple[float, float, str]]:
    p = Path(lab_path)
    if not p.exists():
        return []
    segs: list[tuple[float, float, str]] = []
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            start, end = float(parts[0]), float(parts[1])
        except ValueError:
            continue
        segs.append((start, end, parts[2]))
    return segs


def _select_segments(y_len: int, sr: int, lab_path: str | Path | None) -> list[tuple[float, float]]:
    whole = [(0.0, y_len / sr)]
    if not lab_path or not Path(lab_path).exists():
        return whole
    bee = [(s, e) for s, e, lab in parse_lab(lab_path) if lab == "bee"]
    return bee or whole


def slice_clips(
    y: np.ndarray,
    sr: int = TARGET_SR,
    lab_path: str | Path | None = None,
    clip_sec: float = CLIP_SEC,
    hop_sec: float = HOP_SEC,
) -> list[tuple[np.ndarray, float]]:
    n, hop = int(clip_sec * sr), int(hop_sec * sr)
    clips: list[tuple[np.ndarray, float]] = []
    for s, e in _select_segments(len(y), sr, lab_path):
        if e - s < clip_sec:
            continue
        i0, i1 = int(s * sr), min(int(e * sr), len(y))
        for st in range(i0, i1 - n + 1, hop):
            clips.append((y[st:st + n].copy(), st / sr))
    return clips


def apply_gain(y: np.ndarray, db: float) -> np.ndarray:
    return y * np.float32(10 ** (db / 20))


def time_shift(y: np.ndarray, shift: int) -> np.ndarray:
    out = np.zeros_like(y)
    if shift > 0:
        out[shift:] = y[:-shift]
    elif shift < 0:
        out[:shift] = y[-shift:]
    else:
        out[:] = y
    return out


def add_noise(y: np.ndarray, snr_db: float, rng: np.random.Generator) -> np.ndarray:
    noise = rng.standard_normal(len(y), dtype=np.float32)
    ps = float(np.mean(y ** 2)) + 1e-9
    pn = float(np.mean(noise ** 2)) + 1e-9
    return y + noise * np.sqrt(ps / (pn * 10 ** (snr_db / 10)))


def augment(y: np.ndarray, sr: int = TARGET_SR, rng: np.random.Generator | None = None) -> np.ndarray:
    rng = rng or np.random.default_rng()
    y = apply_gain(y, float(rng.uniform(-_AUG.gain_db, _AUG.gain_db)))
    y = time_shift(y, int(rng.uniform(-_AUG.shift_sec, _AUG.shift_sec) * sr))
    if rng.random() < _AUG.noise_prob:
        y = add_noise(y, snr_db=float(rng.uniform(_AUG.snr_min_db, _AUG.snr_max_db)), rng=rng)
    return y.astype(np.float32)
