"""Persona walkthrough: an AI agent drives Thrums from screenshots, as a defined persona,
and the run ends in a findings report of where it hesitated, misread or got stuck.

Not part of scripts/check.sh: it needs a person or a model in the loop, and its results
are judgments, not pass or fail (DECISIONS 2026-12-14).

    uv run python scripts/persona_walkthrough.py OUT_DIR [--persona NAME ...]
        [--task TEXT] [--driver stepwise|api] [--max-steps N] [--seed N]
        [--target desktop|phone]

Thrums runs offscreen, the real program with its real menus, dialogs and canvas. Each
step it writes a screenshot as the persona sees it and waits for one action.

With --target phone the persona uses the web app instead (MOBILE-SPEC section 5.1):
the built app (run `npx vite build` in web/ first) in Chromium as a Pixel 7, through
web/scripts/phone_device.mjs. Actions are touch gestures, and the phone's file picker
offers one draft, a striped point twill.

Drivers
  stepwise  (default) For any agent that can read images and write files, including
            a person. The script writes OUT_DIR/<persona>/step-NNN.png and
            prompt-NNN.md, then waits for OUT_DIR/<persona>/action-NNN.json. When the
            run ends, the agent writes OUT_DIR/<persona>/findings.md.
  api       Claude through the Anthropic API. Needs the anthropic package, which is
            not a Thrums dependency:  uv run --with anthropic python scripts/...
            and a credential (`ant auth login`, or ANTHROPIC_API_KEY). Costs money.

An action is JSON:
  {"thought": "what I see and what I'm unsure of",
   "action": "click" | "double_click" | "right_click" | "type" | "key" | "scroll"
             | "done" | "give_up",
   "x": 0, "y": 0,            # click and scroll: pixels in the screenshot
   "text": "...",             # type: the text; key: e.g. "Return", "Escape", "Ctrl+Z"
   "dy": -3}                  # scroll: notches, negative is down

On a phone an action is:
  {"thought": "...",
   "action": "tap" | "double_tap" | "long_press" | "swipe" | "pinch" | "back"
             | "rotate" | "type" | "done" | "give_up",
   "x": 0, "y": 0,            # pixels in the screenshot
   "dx": 0, "dy": -300,       # swipe: how far the finger moves
   "scale": 2,                # pinch: fingers apart (above 1) or together
   "text": "..."}             # type

The personas are defined by needs, not by age. Two needs are simulated, not only
described: weaker eyesight sees a blurred screenshot (what small text looks like
without the right glasses), and less precise hand control has every click land up to
a few pixels off and, now and then, as a double-click.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PERSONAS: dict[str, dict[str, Any]] = {
    "low-confidence": {
        "title": "A weaver new to drafting software",
        "needs": (
            "You have woven for decades and read paper drafts well, but you use a "
            "computer only for email and photos and have never used weaving software. "
            "You are afraid of breaking something or losing work. You read every label "
            "and don't guess what an icon means; you avoid right-clicking and keyboard "
            "shortcuts because you don't know them. If a word is unfamiliar you say so. "
            "When something unexpected happens you stop and look for a way back."
        ),
        "blur": 1.0,
        "jitter": 0,
        "double_click_chance": 0.0,
    },
    "low-vision": {
        "title": "A weaver with weaker eyesight",
        "needs": (
            "You know weaving software a little, but your eyesight is weak and you "
            "often forget your reading glasses. Small or faint text is a blur to you: "
            "you don't act on text you can't read, you say what you can't make out, and "
            "you look for ways to make things bigger. Thin lines and low contrast are "
            "hard for you."
        ),
        "blur": 2.2,  # the screenshot is shrunk by this factor, then enlarged again
        "jitter": 0,
        "double_click_chance": 0.0,
    },
    "unsteady-hands": {
        "title": "A weaver with less precise hand control",
        "needs": (
            "You are comfortable with computers but have a tremor, so your clicks often "
            "land a little off target and sometimes come out as double-clicks. Small "
            "targets and dragging are hard. You check after each click that it did what "
            "you meant, and you look for ways to fix it when it didn't."
        ),
        "blur": 1.0,
        "jitter": 6,  # pixels, in each direction
        "double_click_chance": 0.15,
    },
}

DEFAULT_TASK = "Make this twill wider and print a loom card."

PHONE_TASK = (
    "A friend sent you a weaving draft to your phone, a point twill. Put it in Thrums, "
    "then look at how it is threaded and see what the cloth looks like in its colors."
)

PHONE_SYSTEM = """You are testing a phone app for looking at handweaving drafts, Thrums,
by acting as a particular person. Stay in character: only know what this person would
know, and see only what is in the screenshot. You are not a software tester; you are
this weaver trying to get something done on your phone.

{needs}

Each turn you get one screenshot of the phone's screen and answer with exactly one JSON
object: {{"thought": "...", "action": "...", ...}}
- thought: in the first person, what you see, what you think you should do and why,
  and anything you can't read, don't understand or are unsure of. Be honest about
  hesitation; that is what the test is for.
- action: one of tap, double_tap, long_press (x, y in screenshot pixels), swipe (x, y
  where the finger starts, dx, dy how far it moves), pinch (x, y, scale: above 1
  spreads two fingers apart, below 1 brings them together), back (the phone's back
  gesture), rotate (turn the phone), type (text), done (you believe the task is
  finished), give_up (you would stop here and ask someone for help).
When the phone's file picker opens, you choose the draft your friend sent.
Answer with the JSON object only."""

SYSTEM = """You are testing a desktop program for designing handweaving drafts, Thrums,
by acting as a particular person. Stay in character: only know what this person would
know, and see only what is in the screenshot. You are not a software tester; you are
this weaver trying to get something done.

{needs}

Each turn you get one screenshot of the screen and answer with exactly one JSON object:
{{"thought": "...", "action": "...", ...}}
- thought: in the first person, what you see, what you think you should do and why,
  and anything you can't read, don't understand or are unsure of. Be honest about
  hesitation; that is what the test is for.
- action: one of click, double_click, right_click (x, y in screenshot pixels), type
  (text), key (text such as "Return", "Escape", "Ctrl+Z"), scroll (x, y, dy notches,
  negative scrolls down), done (you believe the task is finished), give_up (you would
  stop here and ask someone for help).
Answer with the JSON object only."""


# ---------------------------------------------------------------- the app


@dataclass
class Step:
    n: int
    image: Path
    thought: str
    action: dict[str, Any]
    effect: str


class Harness:
    """Thrums, offscreen, with a screen made of its visible windows."""

    def __init__(self, workdir: Path, persona: dict[str, Any], seed: int) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ["XDG_CONFIG_HOME"] = str(workdir / "config")
        os.environ["XDG_STATE_HOME"] = str(workdir / "state")
        from PySide6.QtWidgets import QApplication

        from thrums.ui.application import ThrumsApp

        self.qapp = QApplication.instance() or QApplication(sys.argv[:1])
        self.persona = persona
        self.random = random.Random(seed)
        self.folder = workdir / "Documents"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.app = ThrumsApp(self.qapp)  # type: ignore[arg-type]
        self.app.quit = lambda: setattr(self, "quit", True)  # type: ignore[method-assign]
        self.quit = False

    def open_twill(self) -> Path:
        from thrums.core.model import Draft
        from thrums.io import native
        from thrums.ui.application import default_draft

        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from tests.helpers import load_fixture

        draft: Draft = load_fixture("twill_2_2").draft
        draft = _repeat_once(draft)  # 8 ends, 8 picks
        path = self.folder / "Twill.thrums"
        native.save(draft, path)
        window = self.app.open_path(path) or self.app.new_draft(default_draft())
        window.resize(1100, 760)
        self._file_choosers(window)
        self.settle()
        return path

    def _file_choosers(self, window: Any) -> None:
        """Qt's own file chooser in place of the system one, which offscreen has not."""
        from PySide6.QtWidgets import QFileDialog

        def chooser(title: str, save: bool, name: str, filter_: str) -> Path | None:
            dialog = QFileDialog(window, title, str(self.folder / name), filter_)
            dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
            dialog.setAcceptMode(
                QFileDialog.AcceptMode.AcceptSave if save else QFileDialog.AcceptMode.AcceptOpen
            )
            if dialog.exec() and dialog.selectedFiles():
                return Path(dialog.selectedFiles()[0])
            return None

        window.ask_cards_path = lambda: _pdf(
            chooser(
                "Export Loom Cards",
                True,
                Path(window.document.path or "Untitled draft").stem + " loom cards.pdf",
                "PDF documents (*.pdf)",
            )
        )
        window.ask_open_path = lambda: chooser("Open Draft", False, "", "Drafts (*.thrums *.wif)")
        window.ask_save_path = lambda: chooser(
            "Save Draft", True, "Untitled draft.thrums", "Thrums drafts (*.thrums)"
        )

    def settle(self) -> None:
        for _ in range(5):
            self.qapp.processEvents()
            time.sleep(0.02)

    def tops(self) -> list[Any]:
        """Visible top-level widgets, topmost first."""
        from PySide6.QtWidgets import QApplication

        popup = QApplication.activePopupWidget()
        modal = QApplication.activeModalWidget()
        others = [
            w
            for w in QApplication.topLevelWidgets()
            if w.isVisible() and w not in (popup, modal) and w.width() > 1
        ]
        main = [w for w in others if w in self.app.windows]
        rest = [w for w in others if w not in main]
        return [w for w in [popup, modal] if w is not None] + rest + main

    def origin(self) -> Any:
        return self.app.windows[-1].geometry().topLeft() if self.app.windows else None

    def screenshot(self, path: Path) -> None:
        """The windows as the persona sees them: composed, then blurred for low vision."""
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QImage, QPainter

        main = self.app.windows[-1] if self.app.windows else None
        width, height = (main.width(), main.height()) if main else (1100, 760)
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.darkGray)
        painter = QPainter(image)
        origin = main.geometry().topLeft() if main else QPoint(0, 0)
        for widget in reversed(self.tops()):
            pos = widget.geometry().topLeft() - origin
            painter.drawPixmap(pos, widget.grab())
        painter.end()
        blur = float(self.persona["blur"])
        if blur > 1:
            small = image.scaled(
                int(width / blur),
                int(height / blur),
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            image = small.scaled(
                width,
                height,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        image.save(str(path))

    def act(self, action: dict[str, Any]) -> str:
        """Do ``action``; return what the hand actually did."""
        kind = action.get("action")
        if kind in ("click", "double_click", "right_click", "scroll"):
            return self._pointer(kind, int(action["x"]), int(action["y"]), action)
        if kind == "type":
            return self._type(str(action.get("text", "")))
        if kind == "key":
            return self._key(str(action.get("text", "")))
        return f"no action ({kind})"

    def _target(self, x: int, y: int) -> tuple[Any, Any]:
        from PySide6.QtCore import QPoint

        origin = self.origin()
        global_pos = QPoint(x, y) + (origin if origin is not None else QPoint(0, 0))
        for top in self.tops():
            if top.geometry().contains(global_pos):
                local = top.mapFromGlobal(global_pos)
                child = top.childAt(local) or top
                return child, child.mapFromGlobal(global_pos)
        return None, None

    def _pointer(self, kind: str, x: int, y: int, action: dict[str, Any]) -> str:
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtTest import QTest

        jitter = int(self.persona["jitter"])
        note = ""
        if jitter and kind != "scroll":
            x += self.random.randint(-jitter, jitter)
            y += self.random.randint(-jitter, jitter)
            note = f" (the hand landed at {x}, {y})"
            if kind == "click" and self.random.random() < self.persona["double_click_chance"]:
                kind = "double_click"
                note += " (it came out as a double-click)"
        widget, pos = self._target(x, y)
        if widget is None:
            return f"{kind} at {x}, {y} hit nothing{note}"
        none = Qt.KeyboardModifier.NoModifier
        if kind == "scroll":
            delta = int(action.get("dy", -3)) * 120
            event = QWheelEvent(
                pos.toPointF(),
                widget.mapToGlobal(pos).toPointF(),
                QPoint(0, 0),
                QPoint(0, delta),
                Qt.MouseButton.NoButton,
                none,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            self.qapp.sendEvent(widget, event)
        elif kind == "right_click":
            QTest.mouseClick(widget, Qt.MouseButton.RightButton, none, pos)
        elif kind == "double_click":
            QTest.mouseDClick(widget, Qt.MouseButton.LeftButton, none, pos)
            QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, none, pos)
        else:
            QTest.mouseClick(widget, Qt.MouseButton.LeftButton, none, pos)
        return f"{kind} on {type(widget).__name__} at {x}, {y}{note}"

    def _focus(self) -> Any:
        from PySide6.QtWidgets import QApplication

        return (
            QApplication.activePopupWidget()
            or QApplication.focusWidget()
            or QApplication.activeModalWidget()
            or (self.app.windows[-1] if self.app.windows else None)
        )

    def _type(self, text: str) -> str:
        from PySide6.QtTest import QTest

        widget = self._focus()
        if widget is None:
            return "typed into nothing"
        QTest.keyClicks(widget, text)
        return f"typed {text!r} into {type(widget).__name__}"

    def _key(self, text: str) -> str:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QKeySequence
        from PySide6.QtTest import QTest

        sequence = QKeySequence(text)
        if sequence.isEmpty():
            return f"unknown key {text!r}"
        combo = sequence[0]  # type: ignore[index]  # indexable at run time; the stubs miss __getitem__
        widget = self._focus()
        if widget is None:
            return "pressed a key with nothing to receive it"
        QTest.keyClick(widget, Qt.Key(combo.key()), combo.keyboardModifiers())
        return f"pressed {text}"

    def outcome(self, original: Path) -> dict[str, Any]:
        """What actually happened, checked from the files, not from the agent's word."""
        from thrums.io import native

        before = native.load(original) if original.exists() else None
        window = self.app.windows[-1] if self.app.windows else None
        draft = window.document.draft if window else None
        pdfs = sorted(p.name for p in self.folder.rglob("*.pdf"))
        return {
            "ends at the start": 8,
            "ends now": draft.num_ends if draft else None,
            "wider": bool(draft and draft.num_ends > 8),
            "unsaved changes": bool(window and window.document.dirty),
            "saved file ends": before.num_ends if before else None,
            "loom card PDFs": pdfs,
            "windows open": len(self.app.windows),
        }


def _repeat_once(draft: Any) -> Any:
    """Twice the ends and picks: one more repeat of the twill each way."""
    from thrums.core.transforms import Axis, Span, repeat

    draft = repeat(draft, Axis.ENDS, Span(0, draft.num_ends), 1)
    return repeat(draft, Axis.PICKS, Span(0, draft.num_picks), 1)


def _pdf(path: Path | None) -> Path | None:
    if path is None:
        return None
    return path if path.suffix.lower() == ".pdf" else path.with_name(path.name + ".pdf")


class PhoneHarness:
    """The web app on a phone-sized Chromium, through web/scripts/phone_device.mjs."""

    WEB = Path(__file__).resolve().parents[1] / "web"
    ACTIONS = ("tap", "double_tap", "long_press", "swipe", "pinch", "back", "rotate", "type")

    def __init__(self, workdir: Path, persona: dict[str, Any], seed: int) -> None:
        self.persona = persona
        self.random = random.Random(seed)
        self.workdir = workdir
        self.quit = False
        self.process = subprocess.Popen(
            ["node", "scripts/phone_device.mjs"],
            cwd=self.WEB,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

    def _send(self, command: dict[str, Any]) -> dict[str, Any]:
        assert self.process.stdin is not None
        assert self.process.stdout is not None
        self.process.stdin.write(json.dumps(command) + "\n")
        self.process.stdin.flush()
        answer = dict(json.loads(self.process.stdout.readline() or '{"ok": false}'))
        if not answer.get("ok"):
            raise RuntimeError(f"phone: {command.get('cmd')}: {answer.get('error')}")
        return answer

    def open_twill(self) -> Path:
        """Starts the phone with an empty library; its file picker offers the twill."""
        import runpy

        drafts = runpy.run_path(str(self.WEB / "tests" / "e2e" / "make_drafts.py"))
        drafts["main"](self.workdir)
        offered = self.workdir / "Point twill.thrums"
        self._send({"cmd": "start", "file": str(offered)})
        return offered

    def settle(self) -> None:
        return None

    def screenshot(self, path: Path) -> None:
        self._send({"cmd": "screenshot", "path": str(path), "blur": self.persona["blur"]})

    def act(self, action: dict[str, Any]) -> str:
        kind = str(action.get("action"))
        if kind not in self.ACTIONS:
            return f"nothing: {kind!r} is not something you can do on the phone"
        command: dict[str, Any] = {"cmd": kind}
        for key in ("x", "y", "dx", "dy", "scale", "text"):
            if key in action:
                command[key] = action[key]
        note = ""
        jitter = int(self.persona["jitter"])
        if jitter and "x" in action and "y" in action:
            command["x"] = int(action["x"]) + self.random.randint(-jitter, jitter)
            command["y"] = int(action["y"]) + self.random.randint(-jitter, jitter)
            note = f" (your finger landed at {command['x']}, {command['y']})"
            if kind == "tap" and self.random.random() < self.persona["double_click_chance"]:
                command["cmd"] = "double_tap"
                note += " (it came out as a double tap)"
        answer = self._send(command)
        effect = f"{command['cmd']} done{note}"
        if answer.get("picked"):
            effect += f"; the phone's file picker opened and you chose {answer['picked']}"
        return effect

    def outcome(self, original: Path) -> dict[str, Any]:
        state = self._send({"cmd": "state"})
        state.pop("ok", None)
        state["draft_added"] = "Point twill" in state.get("library", [])
        return state

    def close(self) -> None:
        try:
            self._send({"cmd": "stop"})
        finally:
            if self.process.stdin is not None:
                self.process.stdin.close()
            try:
                self.process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.process.kill()


# ---------------------------------------------------------------- drivers


class StepwiseDriver:
    """Waits for an action file per step: for an agent or a person at the keyboard."""

    def __init__(self, folder: Path, system: str, poll: float = 0.25) -> None:
        self.folder = folder
        self.poll = poll
        (folder / "SYSTEM.md").write_text(system, encoding="utf-8")

    def next_action(
        self, n: int, image: Path, history: list[Step], harness: Harness | PhoneHarness
    ) -> dict[str, Any]:
        lines = [f"Step {n}. Screenshot: {image.name}", "", "What happened so far:"]
        lines += [f"- {s.n}: {s.action.get('action')} -> {s.effect}" for s in history[-8:]]
        (self.folder / f"prompt-{n:03d}.md").write_text("\n".join(lines), encoding="utf-8")
        target = self.folder / f"action-{n:03d}.json"
        while not target.exists():
            harness.settle()
            time.sleep(self.poll)
        time.sleep(0.05)
        return dict(json.loads(target.read_text(encoding="utf-8")))

    def findings(self, steps: list[Step], outcome: dict[str, Any]) -> str | None:
        return None  # the agent writes findings.md itself


class ApiDriver:
    """Claude through the Anthropic Messages API (the anthropic package, not bundled)."""

    MODEL = "claude-opus-5-5"

    def __init__(self, system: str) -> None:
        try:
            import anthropic  # type: ignore[import-not-found]  # optional, not a Thrums dependency
        except ImportError:
            sys.exit(
                "The api driver needs the anthropic package, which Thrums does not "
                "install. Run:\n  uv run --with anthropic python scripts/persona_walkthrough.py ..."
            )
        self.anthropic = anthropic
        self.client = anthropic.Anthropic()  # `ant auth login`, or ANTHROPIC_API_KEY
        self.system = system

    def _ask(self, content: list[dict[str, Any]], max_tokens: int = 2000) -> str:
        response = self.client.beta.messages.create(
            model=self.MODEL,
            max_tokens=max_tokens,
            system=self.system,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("the model declined this step")
        return "".join(b.text for b in response.content if b.type == "text")

    def next_action(
        self, n: int, image: Path, history: list[Step], harness: Harness | PhoneHarness
    ) -> dict[str, Any]:
        past = "\n".join(
            f"Step {s.n}: you thought: {s.thought}\n  you did: {json.dumps(s.action)}\n"
            f"  what happened: {s.effect}"
            for s in history[-12:]
        )
        data = base64.standard_b64encode(image.read_bytes()).decode()
        text = self._ask(
            [
                {
                    "type": "text",
                    "text": f"Your task: {TASK}\n\nSo far:\n{past or '(nothing yet)'}",
                },
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/png", "data": data},
                },
                {"type": "text", "text": f"Step {n}. Answer with one JSON action."},
            ]
        )
        return _parse(text)

    def findings(self, steps: list[Step], outcome: dict[str, Any]) -> str:
        log = "\n".join(
            f"{s.n}. thought: {s.thought}\n   action: {json.dumps(s.action)}\n   effect: {s.effect}"
            for s in steps
        )
        return self._ask(
            [
                {
                    "type": "text",
                    "text": (
                        "Out of character now, as a usability researcher: from this log of "
                        "your attempt, write a findings report in Markdown. Sections: "
                        "Where I hesitated, Where I misread something, Where I got stuck, "
                        "What worked, Suggested changes. Quote step numbers. Keep it plain "
                        f"and specific.\n\nTask: {TASK}\n"
                        f"Checked outcome: {json.dumps(outcome)}\n\n{log}"
                    ),
                }
            ],
            max_tokens=6000,
        )


def _log(folder: Path, step: Step) -> None:
    with (folder / "log.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"step": step.n, **step.action, "effect": step.effect}) + "\n")


def _parse(text: str) -> dict[str, Any]:
    start, end = text.find("{"), text.rfind("}")
    try:
        return dict(json.loads(text[start : end + 1]))
    except (ValueError, json.JSONDecodeError):
        return {"thought": text.strip(), "action": "give_up"}


# ---------------------------------------------------------------- the run


TASK = DEFAULT_TASK


def walk(name: str, out: Path, driver_name: str, max_steps: int, seed: int) -> dict[str, Any]:
    persona = PERSONAS[name]
    folder = out / name
    folder.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(prefix=f"thrums-{name}-"))
    harness = Harness(workdir, persona, seed)
    original = harness.open_twill()
    system = SYSTEM.format(needs=f"Who you are: {persona['title']}. {persona['needs']}")
    system += f"\n\nYour task: {TASK}"
    driver: StepwiseDriver | ApiDriver = (
        ApiDriver(system) if driver_name == "api" else StepwiseDriver(folder, system)
    )
    steps: list[Step] = []
    result: dict[str, Any] = {"persona": name, "end": "step limit"}

    from PySide6.QtCore import QTimer

    busy = [False]
    acting = [0]  # actions under way: more than 1 when one runs inside a dialog

    def one_step() -> None:
        """Runs from a timer, so it also runs inside the event loop of a dialog that an
        action opened: the action is still "in progress" while the dialog is up."""
        from PySide6.QtWidgets import QApplication

        if busy[0]:
            return
        if acting[0] and QApplication.activeModalWidget() is None:
            return  # an action is still finishing, not waiting in a dialog
        n = len(steps) + 1
        if n > max_steps or harness.quit or not harness.app.windows:
            result["end"] = "quit" if harness.quit else result["end"]
            timer.stop()
            harness.qapp.exit(0)
            return
        busy[0] = True
        image = folder / f"step-{n:03d}.png"
        harness.screenshot(image)
        action = driver.next_action(n, image, steps, harness)
        step = Step(n, image, str(action.get("thought", "")), action, "")
        steps.append(step)
        busy[0] = False
        if action.get("action") in ("done", "give_up"):
            _log(folder, step)
            result["end"] = action["action"]
            timer.stop()
            harness.qapp.exit(0)
            return
        busy[0] = True  # until the action has started

        def do_act() -> None:
            # From its own one-shot timer: Qt never fires a timer again while its own
            # handler runs, so the step timer must be free while a dialog is up.
            busy[0] = False
            acting[0] += 1
            step.effect = harness.act(action)  # may open a dialog; steps go on inside it
            harness.settle()
            acting[0] -= 1
            if step is not steps[-1]:
                step.effect += " (the window it opened stayed open for the next steps)"
            _log(folder, step)

        QTimer.singleShot(0, do_act)

    timer = QTimer()
    timer.timeout.connect(one_step)
    timer.start(50)
    harness.qapp.exec()
    timer.stop()
    harness.screenshot(folder / "final.png")
    result["outcome"] = harness.outcome(original)
    result["steps"] = len(steps)
    (folder / "outcome.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    report = driver.findings(steps, result["outcome"])
    if report:
        (folder / "findings.md").write_text(report, encoding="utf-8")
    for w in list(harness.app.windows):
        w.close_without_prompt()
    return result


def walk_phone(name: str, out: Path, driver_name: str, max_steps: int, seed: int) -> dict[str, Any]:
    """The same walkthrough on the web app at phone size: one action per step, no event
    loop of our own (the browser runs its own)."""
    persona = PERSONAS[name]
    folder = out / name
    folder.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(prefix=f"thrums-phone-{name}-"))
    harness = PhoneHarness(workdir, persona, seed)
    try:
        original = harness.open_twill()
        system = PHONE_SYSTEM.format(needs=f"Who you are: {persona['title']}. {persona['needs']}")
        system += f"\n\nYour task: {TASK}"
        driver: StepwiseDriver | ApiDriver = (
            ApiDriver(system) if driver_name == "api" else StepwiseDriver(folder, system)
        )
        steps: list[Step] = []
        result: dict[str, Any] = {"persona": name, "target": "phone", "end": "step limit"}
        for n in range(1, max_steps + 1):
            image = folder / f"step-{n:03d}.png"
            harness.screenshot(image)
            action = driver.next_action(n, image, steps, harness)
            step = Step(n, image, str(action.get("thought", "")), action, "")
            steps.append(step)
            if action.get("action") in ("done", "give_up"):
                _log(folder, step)
                result["end"] = action["action"]
                break
            step.effect = harness.act(action)
            _log(folder, step)
        harness.screenshot(folder / "final.png")
        result["outcome"] = harness.outcome(original)
        result["steps"] = len(steps)
        (folder / "outcome.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        report = driver.findings(steps, result["outcome"])
        if report:
            (folder / "findings.md").write_text(report, encoding="utf-8")
    finally:
        harness.close()
    return result


def main(argv: list[str] | None = None) -> int:
    global TASK
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--persona", action="append", choices=sorted(PERSONAS))
    parser.add_argument("--task", default=DEFAULT_TASK)
    parser.add_argument("--driver", choices=["stepwise", "api"], default="stepwise")
    parser.add_argument("--max-steps", type=int, default=30)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--target", choices=["desktop", "phone"], default="desktop")
    args = parser.parse_args(argv)
    phone = args.target == "phone"
    TASK = PHONE_TASK if phone and args.task == DEFAULT_TASK else args.task
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    for name in args.persona or list(PERSONAS):
        run = walk_phone if phone else walk
        result = run(name, args.out, args.driver, args.max_steps, args.seed)
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
