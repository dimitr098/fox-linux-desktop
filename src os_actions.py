from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from config import BACKUP_DIR

FOLDER_ALIASES = {
    "downloads": Path.home() / "Downloads",
    "свалени": Path.home() / "Downloads",
    "изтегляния": Path.home() / "Downloads",
    "documents": Path.home() / "Documents",
    "документи": Path.home() / "Documents",
    "desktop": Path.home() / "Desktop",
    "работен плот": Path.home() / "Desktop",
    "pictures": Path.home() / "Pictures",
    "снимки": Path.home() / "Pictures",
    "music": Path.home() / "Music",
    "музика": Path.home() / "Music",
    "videos": Path.home() / "Videos",
    "видеа": Path.home() / "Videos",
    "home": Path.home(),
    "начало": Path.home(),
}

SAFE_APPS = {
    "terminal": ["x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "kitty", "alacritty"],
    "терминал": ["x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "kitty", "alacritty"],
    "browser": ["firefox", "chromium", "google-chrome", "brave-browser"],
    "браузър": ["firefox", "chromium", "google-chrome", "brave-browser"],
    "firefox": ["firefox"],
    "files": ["xdg-open"],
    "файлове": ["xdg-open"],
    "obs": ["obs"],
    "vscode": ["code"],
    "code": ["code"],
    "gimp": ["gimp"],
    "kdenlive": ["kdenlive"],
}

DANGEROUS_PATTERNS = re.compile(
    r"(^|\s)(rm\s+-rf|mkfs\.|dd\s+if=|:\(\)\{|shutdown|reboot|chmod\s+-R\s+777\s+/)",
    re.IGNORECASE,
)


def get_system_diagnostics() -> str:
    sections: List[str] = []

    try:
        uname = subprocess.check_output(["uname", "-sr"], text=True, timeout=3).strip()
        sections.append(f"Kernel: {uname}")
    except Exception:
        pass

    try:
        mem_lines = Path("/proc/meminfo").read_text(encoding="utf-8").splitlines()
        mem_map = {}
        for ln in mem_lines[:6]:
            k, v = ln.split(":", 1)
            mem_map[k.strip()] = int(v.strip().split()[0])
        total_mb = mem_map.get("MemTotal", 0) // 1024
        avail_mb = mem_map.get("MemAvailable", 0) // 1024
        used_mb = max(0, total_mb - avail_mb)
        sections.append(f"RAM: {used_mb} MB / {total_mb} MB used ({avail_mb} MB free)")
    except Exception:
        pass

    try:
        df_out = subprocess.check_output(["df", "-h", str(Path.home())], text=True, timeout=3).splitlines()
        if len(df_out) >= 2:
            sections.append(f"Disk ($HOME): {' '.join(df_out[1].split())}")
    except Exception:
        pass

    try:
        errs = subprocess.check_output(
            ["journalctl", "-p", "3", "-n", "6", "--no-pager"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=4,
        ).strip()
        if errs:
            sections.append(f"Recent System Errors:\n{errs}")
    except Exception:
        pass

    return "\n".join(sections)


def resolve_folder(target: str) -> Optional[Path]:
    clean = target.strip().strip('"').strip("'")
    key = clean.lower()
    if key in FOLDER_ALIASES and FOLDER_ALIASES[key].exists():
        return FOLDER_ALIASES[key]

    candidate = Path(clean).expanduser()
    if not candidate.is_absolute():
        candidate = Path.home() / clean

    try:
        resolved = candidate.resolve()
        home_resolved = Path.home().resolve()
        if resolved.exists() and resolved.is_dir() and (
            resolved == home_resolved or home_resolved in resolved.parents
        ):
            return resolved
    except Exception:
        return None

    for root, dirs, _ in os.walk(Path.home()):
        depth = len(Path(root).relative_to(Path.home()).parts)
        if depth >= 2:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for d in dirs:
            if key in d.lower():
                return Path(root) / d
    return None


def open_folder(target: str, permission_level: int) -> Tuple[bool, str]:
    if permission_level < 1:
        return False, "Отварянето на папки изисква поне Ниво 1 (Workspace)."

    folder = resolve_folder(target)
    if not folder:
        return False, f"Не намерих папка '{target}' в домашната директория."

    subprocess.Popen(["xdg-open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True, f"Отворих папката: {folder}"


def find_and_open_file(query: str, permission_level: int) -> Tuple[bool, str]:
    if permission_level < 1:
        return False, "Търсенето/отварянето на файлове изисква поне Ниво 1 (Workspace)."

    term = query.strip().lower()
    matches: List[Path] = []
    for root, dirs, files in os.walk(Path.home()):
        depth = len(Path(root).relative_to(Path.home()).parts)
        if depth > 4:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in {"node_modules", "venv", ".venv"}]
        for fn in files:
            if term in fn.lower():
                matches.append(Path(root) / fn)
                if len(matches) >= 5:
                    break
        if len(matches) >= 5:
            break

    if not matches:
        return False, f"Няма намерен файл с име '{query}' в {Path.home()}."

    top = matches[0]
    subprocess.Popen(["xdg-open", str(top)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    listed = "\n".join(f"- {m}" for m in matches)
    return True, f"Отворих най-близкия файл:\n{listed}"


def launch_safe_app(app_name: str, permission_level: int) -> Tuple[bool, str]:
    if permission_level < 1:
        return False, "Стартирането на програми изисква поне Ниво 1 (Workspace)."

    key = app_name.strip().lower()
    candidates = SAFE_APPS.get(key)
    if not candidates:
        return False, f"Програмата '{app_name}' не е в списъка с разрешени десктоп приложения."

    if candidates == ["xdg-open"]:
        subprocess.Popen(["xdg-open", str(Path.home())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, "Отворих файловия мениджър."

    for bin_name in candidates:
        exe = shutil.which(bin_name)
        if exe:
            subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True, f"Стартирах {bin_name}."

    return False, f"Не открих инсталирана програма за '{app_name}'."


def adjust_volume(action: str, permission_level: int) -> Tuple[bool, str]:
    if permission_level < 1:
        return False, "Управлението на звука изисква поне Ниво 1 (Workspace)."

    act = action.lower()
    if shutil.which("wpctl"):
        if "up" in act or "увелич" in act:
            subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "10%+"], check=False)
            return True, "Увеличих звука с 10%."
        if "down" in act or "намал" in act:
            subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "10%-"], check=False)
            return True, "Намалих звука с 10%."
        if "mute" in act or "заглуш" in act or "спри" in act:
            subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], check=False)
            return True, "Превключих заглушаването на звука."

    if shutil.which("pactl"):
        if "up" in act or "увелич" in act:
            subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "+10%"], check=False)
            return True, "Увеличих звука с 10%."
        if "down" in act or "намал" in act:
            subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "-10%"], check=False)
            return True, "Намалих звука с 10%."
        if "mute" in act or "заглуш" in act:
            subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"], check=False)
            return True, "Превключих звука."

    return False, "Не намерих wpctl или pactl за контрол на звука."


def backup_file_before_edit(file_path: Path) -> Optional[Path]:
    if not file_path.exists() or not file_path.is_file():
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = BACKUP_DIR / f"{file_path.name}.{stamp}.bak"
    shutil.copy2(file_path, dest)
    return dest


def run_confirmed_command(cmd: str, permission_level: int) -> Tuple[bool, str]:
    if permission_level < 2:
        return False, "Изпълнението на терминални команди изисква Ниво 2 (Confirm Exec)."

    if DANGEROUS_PATTERNS.search(cmd):
        return False, "Отказано: командата съдържа високорисков шаблон (rm -rf / mkfs / dd)."

    try:
        proc = subprocess.run(cmd, shell=True, text=True, capture_output=True, timeout=30)
        output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        return proc.returncode == 0, output.strip() or f"Завърши с код {proc.returncode}"
    except Exception as exc:
        return False, f"Грешка при изпълнение: {exc}"


def parse_direct_intent(text: str) -> Optional[Dict[str, str]]:
    low = text.strip().lower()
    m_folder = re.match(r"^(?:отвори|влез в|open)\s+(?:папка(?:та)?\s+)?(.+)$", low)
    if m_folder:
        target = m_folder.group(1).strip()
        if target in SAFE_APPS:
            return {"action": "launch_app", "arg": target}
        return {"action": "open_folder", "arg": target}

    m_file = re.match(r"^(?:намери|отвори файл|find file)\s+(.+)$", low)
    if m_file:
        return {"action": "find_file", "arg": m_file.group(1).strip()}

    m_app = re.match(r"^(?:пусни|стартирай|launch|start)\s+(.+)$", low)
    if m_app:
        return {"action": "launch_app", "arg": m_app.group(1).strip()}

    if any(w in low for w in ("увеличи звука", "намали звука", "заглуши звука", "volume up", "volume down", "mute")):
        return {"action": "volume", "arg": low}

    if low in {"диагностика", "система", "провери системата", "doctor", "sys"}:
        return {"action": "diagnostics", "arg": ""}

    return None
