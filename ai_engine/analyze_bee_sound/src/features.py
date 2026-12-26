from __future__ import annotations

import logging
from functools import lru_cache

import librosa
import numpy as np

from .config import DEFAULT

logger = logging.getLogger(__name__)

SR = DEFAULT.audio.sr
N_FFT = DEFAULT.features.n_fft
HOP = DEFAULT.features.hop
N_MELS = DEFAULT.features.n_mels
FMAX = DEFAULT.features.fmax
N_MFCC = DEFAULT.features.n_mfcc
DB_FLOOR = DEFAULT.features.db_floor


@lru_cache(maxsize=4)
def _mel_filterbank(sr: int) -> np.ndarray:
    return librosa.filters.mel(sr=sr, n_fft=N_FFT, n_mels=N_MELS, fmax=FMAX)


def log_mel(y: np.ndarray, sr: int = SR) -> np.ndarray:
    if sr != SR:
        raise ValueError(f"log_mel requires sr={SR}; received sr={sr}")

    power = np.abs(librosa.stft(y, n_fft=N_FFT, hop_length=HOP)) ** 2
    mel = _mel_filterbank(sr) @ power
    # Dùng ref=1.0 (sau normalize_peak toàn file) để giữ tương quan năng lượng giữa các clip
    db = librosa.power_to_db(mel, ref=1.0, top_db=DB_FLOOR)
    return np.clip((db + DB_FLOOR) / DB_FLOOR, 0.0, 1.0).astype(np.float32)


def mfcc_stats(y: np.ndarray, sr: int = SR) -> np.ndarray:
    if sr != SR:
        raise ValueError(f"mfcc_stats requires sr={SR}; received sr={sr}")

    m = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=N_MFCC, n_fft=N_FFT, hop_length=HOP)
    d = librosa.feature.delta(m)
    return np.concatenate([m.mean(1), m.std(1), d.mean(1), d.std(1)]).astype(np.float32)


def tabular_features(y: np.ndarray, sr: int = SR, include_extra: bool = DEFAULT.features.use_extra_spectral) -> np.ndarray:
    """MFCC stats (80 dims) + optional spectral/ZCR stats (8 dims)."""
    base = mfcc_stats(y, sr=sr)
    if not include_extra:
        return base

    S = np.abs(librosa.stft(y, n_fft=N_FFT, hop_length=HOP))
    cent = librosa.feature.spectral_centroid(S=S, sr=sr)
    bw = librosa.feature.spectral_bandwidth(S=S, sr=sr)
    roll = librosa.feature.spectral_rolloff(S=S, sr=sr)
    zcr = librosa.feature.zero_crossing_rate(y=y, frame_length=N_FFT, hop_length=HOP)

    extra = np.array([
        cent.mean(), cent.std(),
        bw.mean(), bw.std(),
        roll.mean(), roll.std(),
        zcr.mean(), zcr.std(),
    ], dtype=np.float32)
    return np.concatenate([base, extra]).astype(np.float32)
