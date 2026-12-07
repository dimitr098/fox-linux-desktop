from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "fox-linux"
CONFIG_FILE = CONFIG_DIR / "config.json"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "fox-linux"
BACKUP_DIR = DATA_DIR / "backups"
VOICE_DIR = DATA_DIR / "voices"

PERMISSION_LABELS = {
    0: "Ниво 0 · Само четене (Read-Only)",
    1: "Ниво 1 · Папки и програми (Workspace)",
    2: "Ниво 2 · Команди с потвърждение (Confirm Exec)",
    3: "Ниво 3 · Доверени макроси (Trusted Macros)",
}


@dataclass
class FoxConfig:
    language: str = "bg"
    ollama_url: str = "http://127.0.0.1:11434"
    model: str = "qwen2.5:3b"
    keep_alive: str = "2m"
    whisper_size: str = "tiny"
    voice_unload_sec: int = 120
    permission_level: int = 1
    hybrid_search: bool = False
    tts_enabled: bool = True
    piper_voice: str = str(VOICE_DIR / "bg_BG-dimitar-medium.onnx")
    start_minimized: bool = False


def load_config() -> FoxConfig:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    VOICE_DIR.mkdir(parents=True, exist_ok=True)

    if not CONFIG_FILE.exists():
        cfg = FoxConfig()
        save_config(cfg)
        return cfg

    try:
        raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        base = asdict(FoxConfig())
        base.update({k: v for k, v in raw.items() if k in base})
        return FoxConfig(**base)
    except Exception:
        return FoxConfig()


def save_config(cfg: FoxConfig) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(asdict(cfg), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
