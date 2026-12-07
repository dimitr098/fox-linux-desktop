from __future__ import annotations

import argparse
import threading
from pathlib import Path
from typing import Optional

from config import DATA_DIR, PERMISSION_LABELS, FoxConfig, load_config, save_config
from llm_local import ask_local_fox
from os_actions import (
    adjust_volume,
    find_and_open_file,
    get_system_diagnostics,
    launch_safe_app,
    open_folder,
    parse_direct_intent,
    run_confirmed_command,
)
from voice_engine import LazyVoiceEngine


def execute_intent(action: str, arg: str, cfg: FoxConfig) -> Optional[str]:
    if action == "open_folder":
        _, msg = open_folder(arg, cfg.permission_level)
        return msg
    if action == "find_file":
        _, msg = find_and_open_file(arg, cfg.permission_level)
        return msg
    if action == "launch_app":
        _, msg = launch_safe_app(arg, cfg.permission_level)
        return msg
    if action == "volume":
        _, msg = adjust_volume(arg, cfg.permission_level)
        return msg
    if action == "diagnostics":
        return get_system_diagnostics()
    return None


def run_cli_ask(question: str, cfg: FoxConfig) -> int:
    direct = parse_direct_intent(question)
    if direct:
        res = execute_intent(direct["action"], direct["arg"], cfg)
        if res:
            print(res)
            return 0

    reply, parsed = ask_local_fox(question, cfg, include_sys_context=True)
    print(reply)
    if parsed:
        if parsed["action"] == "suggest_cmd":
            print(f"\n[Предложена команда]: {parsed['arg']}")
        else:
            res = execute_intent(parsed["action"], parsed["arg"], cfg)
            if res:
                print(res)
    return 0


def run_desktop_gui(cfg: FoxConfig) -> int:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    indicator_lib = None
    for mod_name in ("AyatanaAppIndicator3", "AppIndicator3"):
        try:
            gi.require_version(mod_name, "0.1")
            indicator_lib = __import__(f"gi.repository.{mod_name}", fromlist=[mod_name])
            break
        except Exception:
            continue

    voice = LazyVoiceEngine(cfg)

    css = b"""
    window { background-color: #0B0F17; color: #E6EDF3; }
    textview, textview text { background-color: #121822; color: #E6EDF3; font-size: 13px; }
    entry { background-color: #121822; color: #F8FAFC; border: 1px solid #334155; border-radius: 8px; padding: 8px; }
    button { background-color: #1A2230; color: #E6EDF3; border-radius: 8px; padding: 6px 12px; }
    button.accent { background-color: #F97316; color: #0B0F17; font-weight: bold; }
    """
    provider = Gtk.CssProvider()
    provider.load_from_data(css)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )

    class FoxWindow(Gtk.Window):
        def __init__(self) -> None:
            super().__init__(title="Fox Desktop (Offline)")
            self.set_default_size(430, 560)
            self.set_keep_above(True)
            self.set_position(Gtk.WindowPosition.CENTER)
            self.pending_cmd: Optional[str] = None

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            root.set_border_width(12)
            self.add(root)

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            root.pack_start(top, False, False, 0)

            self.mode_combo = Gtk.ComboBoxText()
            for lvl, label in PERMISSION_LABELS.items():
                self.mode_combo.append(str(lvl), label)
            self.mode_combo.set_active_id(str(cfg.permission_level))
            self.mode_combo.connect("changed", self.on_mode_changed)
            top.pack_start(self.mode_combo, True, True, 0)

            self.web_toggle = Gtk.CheckButton(label="Онлайн търсене")
            self.web_toggle.set_active(cfg.hybrid_search)
            self.web_toggle.connect("toggled", self.on_web_toggled)
            top.pack_start(self.web_toggle, False, False, 0)

            scrolled = Gtk.ScrolledWindow()
            scrolled.set_vexpand(True)
            self.chat_view = Gtk.TextView()
            self.chat_view.set_editable(False)
            self.chat_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            self.buf = self.chat_view.get_buffer()
            scrolled.add(self.chat_view)
            root.pack_start(scrolled, True, True, 0)

            self.confirm_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.confirm_label = Gtk.Label(label="")
            self.confirm_label.set_xalign(0)
            self.confirm_btn = Gtk.Button(label="Изпълни командата")
            self.confirm_btn.get_style_context().add_class("accent")
            self.confirm_btn.connect("clicked", self.on_confirm_cmd)
            self.confirm_box.pack_start(self.confirm_label, True, True, 0)
            self.confirm_box.pack_start(self.confirm_btn, False, False, 0)
            root.pack_start(self.confirm_box, False, False, 0)

            bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            root.pack_start(bottom, False, False, 0)

            self.entry = Gtk.Entry()
            self.entry.set_placeholder_text("Кажи или напиши: 'Отвори Downloads'...")
            self.entry.connect("activate", self.on_send)
            bottom.pack_start(self.entry, True, True, 0)

            self.mic_btn = Gtk.Button(label="Глас")
            self.mic_btn.connect("clicked", self.on_voice_click)
            bottom.pack_start(self.mic_btn, False, False, 0)

            self.send_btn = Gtk.Button(label="Прати")
            self.send_btn.get_style_context().add_class("accent")
            self.send_btn.connect("clicked", self.on_send)
            bottom.pack_start(self.send_btn, False, False, 0)

            self.connect("delete-event", self.on_close_to_tray)
            self.append_line("Фокс: Готов съм офлайн. Напиши команда или натисни 'Глас'.")
            GLib.timeout_add_seconds(30, self.on_idle_tick)

        def on_idle_tick(self) -> bool:
            voice.maybe_unload_idle()
            return True

        def on_close_to_tray(self, *_args) -> bool:
            if indicator_lib is not None:
                self.hide()
                return True
            Gtk.main_quit()
            return False

        def on_mode_changed(self, widget) -> None:
            active = widget.get_active_id()
            if active is not None:
                cfg.permission_level = int(active)
                save_config(cfg)

        def on_web_toggled(self, widget) -> None:
            cfg.hybrid_search = widget.get_active()
            save_config(cfg)

        def append_line(self, text: str) -> None:
            end_iter = self.buf.get_end_iter()
            self.buf.insert(end_iter, text + "\n\n")

        def handle_prompt(self, prompt: str) -> None:
            self.append_line(f"Ти: {prompt}")
            direct = parse_direct_intent(prompt)
            if direct:
                res = execute_intent(direct["action"], direct["arg"], cfg)
                if res:
                    self.append_line(f"Фокс: {res}")
                    voice.speak(res)
                    return

            def _worker():
                reply, parsed = ask_local_fox(prompt, cfg, include_sys_context=False)
                GLib.idle_add(self._finish_reply, reply, parsed)

            threading.Thread(target=_worker, daemon=True).start()

        def _finish_reply(self, reply: str, parsed) -> None:
            self.append_line(f"Фокс: {reply}")
            voice.speak(reply)
            if parsed:
                if parsed["action"] == "suggest_cmd":
                    self.pending_cmd = parsed["arg"]
                    self.confirm_label.set_text(f"$ {self.pending_cmd}")
                    self.confirm_box.show_all()
                else:
                    res = execute_intent(parsed["action"], parsed["arg"], cfg)
                    if res:
                        self.append_line(f"[Действие]: {res}")

        def on_send(self, *_args) -> None:
            text = self.entry.get_text().strip()
            if not text:
                return
            self.entry.set_text("")
            self.handle_prompt(text)

        def on_voice_click(self, *_args) -> None:
            self.mic_btn.set_sensitive(False)
            self.mic_btn.set_label("Слушам...")

            def _worker():
                heard = voice.record_and_transcribe(seconds=5)
                GLib.idle_add(self._after_voice, heard)

            threading.Thread(target=_worker, daemon=True).start()

        def _after_voice(self, heard: str) -> None:
            self.mic_btn.set_sensitive(True)
            self.mic_btn.set_label("Глас")
            if heard:
                self.handle_prompt(heard)
            else:
                self.append_line("Фокс: Не чух реч или липсва faster-whisper/arecord.")

        def on_confirm_cmd(self, *_args) -> None:
            if not self.pending_cmd:
                return
            ok, out = run_confirmed_command(self.pending_cmd, cfg.permission_level)
            self.confirm_box.hide()
            self.pending_cmd = None
            prefix = "Успех" if ok else "Отказ/Грешка"
            self.append_line(f"[{prefix}]:\n{out}")

    win = FoxWindow()
    if not cfg.start_minimized:
        win.show_all()
        win.confirm_box.hide()

    if indicator_lib is not None:
        icon_file = str(DATA_DIR / "packaging" / "fox.svg")
        icon_name = icon_file if Path(icon_file).exists() else "utilities-terminal"
        ind = indicator_lib.Indicator.new(
            "fox-linux-desktop",
            icon_name,
            indicator_lib.IndicatorCategory.APPLICATION_STATUS,
        )
        ind.set_status(indicator_lib.IndicatorStatus.ACTIVE)

        menu = Gtk.Menu()
        item_toggle = Gtk.MenuItem(label="Покажи / Скрий Фокс")
        item_toggle.connect(
            "activate",
            lambda *_: win.hide() if win.get_visible() else (win.show_all(), win.confirm_box.hide(), win.present()),
        )
        menu.append(item_toggle)

        item_diag = Gtk.MenuItem(label="Бърза Linux диагностика")
        item_diag.connect(
            "activate",
            lambda *_: (win.show_all(), win.confirm_box.hide(), win.append_line(get_system_diagnostics())),
        )
        menu.append(item_diag)

        item_quit = Gtk.MenuItem(label="Изход")
        item_quit.connect("activate", lambda *_: Gtk.main_quit())
        menu.append(item_quit)

        menu.show_all()
        ind.set_menu(menu)

    Gtk.main()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="fox", description="Fox Offline Linux Assistant")
    parser.add_argument("subcommand", nargs="?", help="ask | doctor")
    parser.add_argument("rest", nargs="*", help="Prompt text for `fox ask ...`")
    parser.add_argument("--minimized", action="store_true", help="Start hidden in system tray")
    parser.add_argument("--mode", type=int, choices=[0, 1, 2, 3], help="Set permission tier 0..3")
    args = parser.parse_args()

    cfg = load_config()
    if args.mode is not None:
        cfg.permission_level = args.mode
        save_config(cfg)
    if args.minimized:
        cfg.start_minimized = True

    if args.subcommand == "doctor":
        print(get_system_diagnostics())
        return 0
    if args.subcommand == "ask" and args.rest:
        return run_cli_ask(" ".join(args.rest), cfg)

    return run_desktop_gui(cfg)


if __name__ == "__main__":
    raise SystemExit(main())
