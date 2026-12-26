from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd
import soundfile as sf

from .config import DEFAULT

logger = logging.getLogger(__name__)

AUDIO_EXTS = {".wav", ".mp3", ".flac"}
LABEL_MAP = {"queenright": 0, "queenless": 1}
CLASS_NAMES = ["queenright", "queenless"]


def parse_label(filename: str) -> str | None:
    n = filename.lower()
    if "no_queenbee" in n or "missing queen" in n:
        return "queenless"
    if "queenbee" in n or "queenright" in n or "queen right" in n:
        return "queenright"
    return None


def parse_group(filename: str) -> str:
    m = re.search(r"Hive\d+_\d{2}_\d{2}_\d{4}", filename)
    if m:
        return m.group(0)
    m = re.match(r"([A-Z]{2}\d{3})", filename)
    if m:
        return m.group(1)
    return Path(filename).stem


def _audio_info(path: Path) -> tuple[int | None, float, int | None]:
    try:
        info = sf.info(str(path))
        return info.samplerate, float(info.duration), info.channels
    except Exception:
        logger.debug("soundfile.info failed for %s; falling back to librosa", path)
        import librosa
        return None, float(librosa.get_duration(path=str(path))), None


def build_manifest(data_dir: str | Path) -> pd.DataFrame:
    data_dir = Path(data_dir)
    if not data_dir.exists():
        raise FileNotFoundError(f"Directory does not exist: {data_dir}")

    rows = []
    skipped = 0
    for p in sorted(data_dir.iterdir()):
        if not p.is_file() or p.suffix.lower() not in AUDIO_EXTS:
            continue
        label = parse_label(p.name)
        if label is None:
            skipped += 1
            continue
        sr, dur, ch = _audio_info(p)
        rows.append({
            "path": str(p),
            "filename": p.name,
            "label": label,
            "label_id": LABEL_MAP[label],
            "group": parse_group(p.name),
            "sr": sr,
            "duration": round(dur, 2),
            "channels": ch,
            "lab": str(p.with_suffix(".lab")),
        })

    if not rows:
        raise FileNotFoundError(f"No valid audio files found in {data_dir}")

    df = pd.DataFrame(rows)
    df["has_lab"] = df["lab"].map(lambda x: Path(x).exists())
    grp_per_label = df.groupby("label")["group"].nunique().to_dict()
    logger.info("Manifest built: %d files, skipped=%d, unique groups/label=%s",
                len(df), skipped, grp_per_label)
    return df


def validate_manifest(manifest: pd.DataFrame) -> dict[str, int]:
    if manifest["filename"].duplicated().any():
        dupes = sorted(manifest.loc[manifest["filename"].duplicated(), "filename"])
        raise RuntimeError(f"Manifest contains duplicate filenames: {dupes}")
    return dict(zip(manifest["filename"], manifest["label_id"]))


if __name__ == "__main__":
    from .config import setup_logging
    setup_logging()
    m = build_manifest(DEFAULT.paths.data_dir)
    logger.info("\n%s", m.groupby(["label", "group"]).size())
    logger.info("Total: %d files, %.2f hours", len(m), m.duration.sum() / 3600)
