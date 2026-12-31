"""Collects the numbers, logs each new set and sends it to the page."""

from __future__ import annotations

import json
import platform
import sys
from typing import Any

import aqt
from anki.buildinfo import version as anki_version
from aqt import gui_hooks
from aqt.deckbrowser import DeckBrowser
from aqt.qt import (
    PYQT_VERSION_STR,
    QApplication,
    QEvent,
    QObject,
    QPoint,
    QTimer,
    qconnect,
    qVersion,
)
from aqt.reviewer import Reviewer

from . import layout, native

PREFIX = "duoprobe:"
SETTLE_MS = 150
# the phone's animation can still be moving things after the size is steady
CHECK_AGAIN_MS = 1200
SCREENS = ("deckBrowser", "review")
MODULE = __name__.split(".")[0]

probe: Probe | None = None


def log(text: str) -> None:
    print(f"[duo] {text}", flush=True)


def start() -> None:
    global probe
    probe = Probe(aqt.mw)


class Probe(QObject):
    def __init__(self, mw: Any) -> None:
        super().__init__(mw)
        self.mw = mw
        self.app = {
            "anki": anki_version,
            "qt": qVersion(),
            "pyqt": PYQT_VERSION_STR,
            "python": platform.python_version(),
            "platform": sys.platform,
            **native.app_info(),
        }
        self.page: dict = {}  # what the page measured
        self.last: dict | None = None
        self.seen: list[dict] = []  # every different set, for Copy
        self.bars = True
        self.read_regions = False
        self.handle: Any = None

        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.setInterval(SETTLE_MS)
        qconnect(self.settle.timeout, self.ask_page)
        self.again = QTimer(self)
        self.again.setSingleShot(True)
        self.again.setInterval(CHECK_AGAIN_MS)
        qconnect(self.again.timeout, self.update)

        log(f"probe on {json.dumps(self.app)}")
        log(f"UIView methods about reserved regions: {json.dumps(native.region_methods())}")

        mw.addonManager.setWebExports(MODULE, r"web/.*\.js")
        gui_hooks.webview_will_set_content.append(self.on_content)
        gui_hooks.webview_did_receive_js_message.append(self.on_message)
        gui_hooks.state_did_change.append(self.on_state)
        mw.installEventFilter(self)
        mw.web.installEventFilter(self)
        qconnect(QApplication.instance().applicationStateChanged, lambda _s: self.changed())
        # shown before this add-on was ready
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()

    # When to look -----------------------------------------------------------

    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:
        if event is not None and event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            self.changed()
        return False

    def changed(self) -> None:
        self.settle.start()
        self.again.start()

    def on_state(self, _new: str, _old: str) -> None:
        # not `new`: a deck with nothing due has moved on already
        if self.mw.state not in SCREENS and not self.bars:
            self.show_bars(True)

    def ask_page(self) -> None:
        """Its answer leads to update(); without one, self.again does."""
        self.mw.web.eval("window.duoProbe && duoProbe.measure()")

    # Anki's bars ------------------------------------------------------------

    def show_bars(self, on: bool) -> None:
        mw = self.mw
        self.bars = on
        # not hide()/show(): Anki overrides both on its bars
        mw.toolbarWeb.setVisible(on)
        mw.bottomWeb.setVisible(on)
        if sys.platform == "ios":
            mw.setProperty("kioku_hide_menu_row", None if on else True)
        elif on:
            mw.show_menubar()
        else:
            mw.hide_menubar()
        if on:
            mw.toolbarWeb.adjustHeightToFit()
            mw.bottomWeb.adjustHeightToFit()
        log(f"bars {'shown' if on else 'hidden'}")
        self.changed()

    # The page ---------------------------------------------------------------

    def on_content(self, content: Any, context: Any) -> None:
        if isinstance(context, (DeckBrowser, Reviewer)):
            content.js.append(f"/_addons/{MODULE}/web/probe.js")

    def on_message(self, handled: tuple[bool, Any], message: str, context: Any) -> tuple[bool, Any]:
        if not message.startswith(PREFIX):
            return handled
        command, _, argument = message[len(PREFIX):].partition(":")
        if command == "page":
            self.page = json.loads(argument)
            self.update()
        elif command == "changed":
            self.changed()
        elif command == "bars":
            self.show_bars(not self.bars)
        elif command == "regions":
            log("asking iOS for the reserved regions; if this is the last line, that closed the app")
            self.read_regions = True
            self.update()
        elif command == "copy":
            QApplication.clipboard().setText(self.report())
            self.send(note="Copied. Paste it into a message to me.")
        return (True, None)

    def send(self, note: str = "") -> None:
        if self.mw.state in SCREENS and self.last is not None:
            data = json.dumps({"app": self.app, "now": self.last, "number": len(self.seen),
                               "bars": self.bars, "note": note})
            self.mw.web.eval(f"window.duoProbe && duoProbe.show({data})")

    def report(self) -> str:
        return "\n".join([json.dumps(self.app)] + [json.dumps(s) for s in self.seen])

    # The numbers ------------------------------------------------------------

    def collect(self) -> dict:
        mw = self.mw
        web = mw.web
        at = web.mapTo(mw, QPoint(0, 0))
        margins = mw.contentsMargins()
        out: dict = {
            "window": [mw.width(), mw.height()],
            "web": [at.x(), at.y(), web.width(), web.height()],
            "margins": [margins.top(), margins.right(), margins.bottom(), margins.left()],
            "rows": {
                "menu": mw.form.menubar.height(),
                "top": mw.toolbarWeb.height() if mw.toolbarWeb.isVisible() else 0,
                "bottom": mw.bottomWeb.height() if mw.bottomWeb.isVisible() else 0,
            },
            "zoom": round(web.zoomFactor(), 3),
            "uiScale": mw.pm.uiScale(),
            "hideBars": [mw.pm.hide_top_bar(), mw.pm.hide_bottom_bar()],
        }
        safe = self.safe_area()
        if safe is not None:
            out["safe"] = safe
        screen = mw.screen()
        if screen is not None:
            size = screen.geometry()
            out["screen"] = [size.width(), size.height(), round(screen.devicePixelRatio(), 2)]
        _top, right, _bottom, left = safe or (0, 0, 0, 0)
        chosen = layout.choose(mw.width(), mw.height(), left, right)
        out["layout"] = [chosen.name, chosen.column]
        if native.available():
            win_id = int(mw.winId())
            out["ios"] = native.window_info(win_id)
            if self.read_regions:
                out["regions"] = native.reserved_regions(win_id)
        out["page"] = self.page
        return out

    def safe_area(self) -> list[int] | None:
        """top, right, bottom, left as Qt has them, which Kioku goes by"""
        handle = self.mw.windowHandle()
        if handle is None or not hasattr(handle, "safeAreaMargins"):
            return None
        if handle is not self.handle:
            self.handle = handle
            if hasattr(handle, "safeAreaMarginsChanged"):
                qconnect(handle.safeAreaMarginsChanged, lambda _m: self.changed())
        m = handle.safeAreaMargins()
        return [m.top(), m.right(), m.bottom(), m.left()]

    def update(self) -> None:
        try:
            now = self.collect()
        except Exception as error:
            log(f"error: {type(error).__name__}: {error}")
            return
        if now != self.last:
            self.last = now
            if now not in self.seen:
                self.seen.append(now)
            log(f"#{len(self.seen)} {json.dumps(now)}")
        self.send()
