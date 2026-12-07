from __future__ import annotations

import json
import re
from typing import Dict, Optional, Tuple

import requests

from config import FoxConfig
from hybrid_search import format_search_context, search_web_no_key
from os_actions import get_system_diagnostics

SYSTEM_PROMPT_BG = """Ти си Фокс (Fox) — лек, офлайн десктоп и терминален асистент за Linux (Ubuntu, Linux Mint, Arch).
Отговаряй кратко, ясно и практично на български език.
Когато потребителят иска действие на компютъра, можеш да добавиш на последен ред JSON обект:
{"action": "open_folder|find_file|launch_app|suggest_cmd", "arg": "стойност"}
Никога не предлагай разрушителни команди без предупреждение."""

SYSTEM_PROMPT_EN = """You are Fox — an offline-first Linux desktop and terminal assistant (Ubuntu, Mint, Arch).
Keep answers concise and practical.
When the user wants a desktop action, append a single JSON line at the end:
{"action": "open_folder|find_file|launch_app|suggest_cmd", "arg": "value"}"""


def should_trigger_web_search(prompt: str, cfg: FoxConfig) -> Tuple[bool, str]:
    if not cfg.hybrid_search:
        return False, ""
    stripped = prompt.strip()
    if stripped.startswith("/web "):
        return True, stripped[5:].strip()
    triggers = ("потърси онлайн", "в интернет", "актуалн", "днес", "search web", "latest version")
    low = stripped.lower()
    if any(t in low for t in triggers):
        return True, stripped
    return False, ""


def ask_local_fox(
    user_prompt: str,
    cfg: FoxConfig,
    include_sys_context: bool = False,
) -> Tuple[str, Optional[Dict[str, str]]]:
    sys_prompt = SYSTEM_PROMPT_BG if cfg.language == "bg" else SYSTEM_PROMPT_EN

    context_blocks = []
    if include_sys_context:
        context_blocks.append("[Системна диагностика на живо:]\n" + get_system_diagnostics())

    use_web, search_q = should_trigger_web_search(user_prompt, cfg)
    if use_web and search_q:
        web_res = search_web_no_key(search_q, max_results=4)
        formatted = format_search_context(web_res)
        if formatted:
            context_blocks.append(formatted)

    final_user_msg = user_prompt
    if context_blocks:
        final_user_msg = "\n\n".join(context_blocks) + "\n\nПотребител: " + user_prompt

    payload = {
        "model": cfg.model,
        "stream": False,
        "keep_alive": cfg.keep_alive,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": final_user_msg},
        ],
    }

    try:
        resp = requests.post(
            f"{cfg.ollama_url.rstrip('/')}/api/chat",
            json=payload,
            timeout=90,
        )
        if resp.status_code != 200:
            return f"Локалният модел върна грешка ({resp.status_code}): {resp.text[:250]}", None
        data = resp.json()
        text = str(data.get("message", {}).get("content", "")).strip()
    except requests.ConnectionError:
        return (
            "Локалният Ollama сървър не е стартиран. Пусни `ollama serve` в терминала.",
            None,
        )
    except Exception as exc:
        return f"Грешка при заявка към локалния модел: {exc}", None

    parsed_action: Optional[Dict[str, str]] = None
    lines = text.splitlines()
    if lines:
        last_line = lines[-1].strip()
        if re.match(r"^\{.*\"action\".*\}$", last_line):
            try:
                obj = json.loads(last_line)
                if isinstance(obj, dict) and "action" in obj:
                    parsed_action = {
                        "action": str(obj.get("action", "")),
                        "arg": str(obj.get("arg", "")),
                    }
                    text = "\n".join(lines[:-1]).strip()
            except Exception:
                pass

    return text, parsed_action
