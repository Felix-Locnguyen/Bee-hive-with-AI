from dataclasses import dataclass, field
from pathlib import Path
import logging

PACKAGE_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class AudioConfig:
    sr: int = 16000
    clip_sec: float = 3.0
    hop_sec: float = 1.5
    peak: float = 0.95
    highpass_hz: float = 80.0
    highpass_order: int = 4


@dataclass(frozen=True)
class FeatureConfig:
    n_fft: int = 1024
    hop: int = 512
    n_mels: int = 64
    fmax: int = 8000
    n_mfcc: int = 20
    db_floor: float = 80.0
    use_extra_spectral: bool = True  # thêm centroid/bandwidth/rolloff/zcr cho ML


@dataclass(frozen=True)
class AugmentConfig:
    gain_db: float = 6.0
    shift_sec: float = 0.5
    snr_min_db: float = 15.0
    snr_max_db: float = 30.0
    noise_prob: float = 0.5


@dataclass(frozen=True)
class SpecAugmentConfig:
    time_masks: int = 2
    freq_masks: int = 2
    width_divisor: int = 8


@dataclass(frozen=True)
class TrainConfig:
    n_splits: int = 5
    epochs: int = 40
    batch_size: int = 32
    eval_batch_size: int = 128
    lr: float = 1e-3
    patience: int = 8
    val_fraction: float = 0.2
    early_stop_delta: float = 1e-4
    dropout: float = 0.3
    cnn_channels: tuple[int, int, int] = (32, 64, 128)
    pool_grid: tuple[int, int] = (2, 4)  # giữ cấu trúc (freq, time) thay vì ép về 1x1
    rf_n_estimators: int = 300


@dataclass(frozen=True)
class EvalConfig:
    threshold: float = 0.5
    dpi: int = 150
    fig_width: float = 4.0
    fig_height: float = 3.5


@dataclass(frozen=True)
class PathConfig:
    data_dir: Path = PACKAGE_DIR / "Data" / "AUDIO-BEE-DATA"
    feat_dir: Path = PACKAGE_DIR / "features"
    weights_dir: Path = PACKAGE_DIR / "weights"
    features_filename: str = "features.npz"
    manifest_filename: str = "manifest.csv"
    results_glob: str = "results_*.npz"


@dataclass(frozen=True)
class PipelineConfig:
    seed: int = 42
    audio: AudioConfig = field(default_factory=AudioConfig)
    features: FeatureConfig = field(default_factory=FeatureConfig)
    augment: AugmentConfig = field(default_factory=AugmentConfig)
    spec_augment: SpecAugmentConfig = field(default_factory=SpecAugmentConfig)
    train: TrainConfig = field(default_factory=TrainConfig)
    eval: EvalConfig = field(default_factory=EvalConfig)
    paths: PathConfig = field(default_factory=PathConfig)


DEFAULT = PipelineConfig()


def setup_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
