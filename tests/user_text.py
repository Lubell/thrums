"""User-facing text in the source, for the text checks (DECISIONS 2026-12-14).

Found by reading the code, not by running it, so every message counts, including
rare ones:

- interface text: the string given to ``tr(...)``, ``self.tr(...)`` or
  ``QCoreApplication.translate(context, text)``;
- messages: the text of every ``raise`` in ``thrums/`` (they reach the user through
  dialogs, the status bar and the CLI), notes a reader gives the user
  (``notes.append(...)``), validation messages (``message=...``), and CLI output
  (``print``, ``_err``, ``CliError``).

Log messages, docstrings and assertions are not user-facing and are skipped. In an
f-string or a ``.format`` template the parts filled in at run time become ``{}``.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "thrums"

# Calls whose string argument is shown to the user as an error or warning.
WARNING_CALLS = {
    "show_error",
    "show_warning",
    "show_blocked",
    "show_notes",
    "warning",
    "critical",
    "_err",
}
# Exceptions that only signal programming errors; their text never reaches the user.
INTERNAL_RAISES = {"NotImplementedError", "AssertionError", "KeyError", "RuntimeError"}


@dataclass(frozen=True)
class Text:
    text: str
    where: str  # file:line
    kind: str  # "interface" or "message"
    warning: bool  # an error or warning message (for the readability check)


def _literal(node: ast.AST) -> str | None:
    """A string literal or f-string, with run-time parts as ``{}``; None otherwise."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                parts.append(v.value)
            else:
                parts.append("{}")
        return "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _literal(node.left), _literal(node.right)
        if left is not None or right is not None:
            return (left or "{}") + (right or "{}")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr == "format":
            return _literal(node.func.value)
        if node.func.attr in ("tr", "translate"):
            return _tr_text(node)
    return None


def _name(func: ast.AST) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _tr_text(call: ast.Call) -> str | None:
    name = _name(call.func)
    if name == "tr" and call.args:
        return _literal(call.args[0])
    if name == "translate" and len(call.args) >= 2:
        return _literal(call.args[1])
    return None


class _Collector(ast.NodeVisitor):
    def __init__(self, path: Path) -> None:
        self.path = path
        self.out: list[Text] = []
        self.calls: list[str] = []  # names of the calls we are inside

    def _add(self, node: ast.AST, text: str | None, kind: str, warning: bool) -> None:
        if text and text.strip("{} "):
            line = getattr(node, "lineno", 0)
            rel = self.path.relative_to(ROOT.parent)
            self.out.append(Text(_clean(text), f"{rel}:{line}", kind, warning))

    def visit_Call(self, node: ast.Call) -> None:
        name = _name(node.func)
        if name in ("debug", "info", "exception") or (
            name in ("warning", "error") and _is_logger(node.func)
        ):
            return  # log messages
        if name in ("tr", "translate"):
            warning = any(c in WARNING_CALLS for c in self.calls)
            self._add(node, _tr_text(node), "interface", warning)
        elif name in ("print", "_err", "CliError") and node.args:
            self._add(node, _literal(node.args[0]), "message", name != "print")
        elif name == "append" and _is_notes(node.func) and node.args:
            self._add(node, _literal(node.args[0]), "message", True)
        for kw in node.keywords:
            if kw.arg == "message":
                self._add(kw.value, _literal(kw.value), "message", True)
        self.calls.append(name)
        self.generic_visit(node)
        self.calls.pop()

    def visit_Raise(self, node: ast.Raise) -> None:
        exc = node.exc
        if isinstance(exc, ast.Call) and _name(exc.func) not in INTERNAL_RAISES and exc.args:
            self._add(exc, _literal(exc.args[0]), "message", True)
        self.generic_visit(node)

    def visit_Assert(self, node: ast.Assert) -> None:
        return


def _is_logger(func: ast.AST) -> bool:
    return isinstance(func, ast.Attribute) and _name(func.value) in ("log", "logger", "logging")


def _is_notes(func: ast.AST) -> bool:
    return isinstance(func, ast.Attribute) and _name(func.value) in ("notes", "warnings")


def _clean(text: str) -> str:
    """Placeholders ``{0}``, ``{name}``, ``{:.1f}`` become ``{}``; keyboard accelerators
    (``&Save``) lose their ampersand."""
    text = re.sub(r"\{[^{}]*\}", "{}", text)
    return re.sub(r"&(?=\w)", "", text)


def user_texts() -> list[Text]:
    texts: list[Text] = []
    for path in sorted(ROOT.rglob("*.py")):
        collector = _Collector(path)
        collector.visit(ast.parse(path.read_text(encoding="utf-8")))
        texts.extend(collector.out)
    return texts


# ---------------------------------------------------------------- jargon

# Words that mean something to a programmer and little to a weaver. Matched as whole
# words; the ones in CASE_SENSITIVE only in that spelling ("none of them" is fine,
# "None" is Python).
JARGON = [
    "exception",
    "None",
    "null",
    "index",
    "indices",
    "JSON",
    "schema",
    "traceback",
    "stack trace",
    "NaN",
    "boolean",
    "integer",
    "string",
    "parse",
    "parsed",
    "parser",
    "enum",
    "dict",
    "UUID",
    "stderr",
    "stdout",
    "errno",
    "Errno",
    "regex",
    "serialize",
    "payload",
    "argv",
    "num_ends",
    "num_picks",
    "num_shafts",
    "num_treadles",
    "invalid literal",
    "TypeError",
    "ValueError",
    "KeyError",
]
CASE_SENSITIVE = {"None", "NaN", "JSON", "UUID", "Errno"}

# Words a new weaver does not know, avoided in user-facing text only (the code may
# still use them as names): "ink" for the black and white drawdown (DECISIONS
# 2026-12-16).
TERMS_TO_AVOID = ["ink"]

# Places where a jargon word is the right word for the reader.
JARGON_ALLOWED = {
    # The CLI's JSON output option is for programs, and says so.
    ("JSON", "thrums/cli.py"),
}


def jargon_in(text: str) -> list[str]:
    found = []
    for word in [*JARGON, *TERMS_TO_AVOID]:
        flags = 0 if word in CASE_SENSITIVE else re.IGNORECASE
        if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text, flags):
            found.append(word)
    return found


# ---------------------------------------------------------------- readability

_WORD = re.compile(r"[A-Za-z]+(?:'[a-z]+)?|\d+(?:\.\d+)?|\{\}")


def syllables(word: str) -> int:
    """A common English syllable estimate: vowel groups, less a silent final e."""
    w = word.lower()
    if not w.isalpha():
        return 1  # numbers and placeholders read as one beat
    groups = re.findall(r"[aeiouy]+", w)
    count = len(groups)
    if w.endswith("e") and not w.endswith(("le", "ee")) and count > 1:
        count -= 1
    if w.endswith("ed") and len(w) > 3 and w[-3] not in "dt" and count > 1:
        count -= 1
    return max(1, count)


def grade_level(text: str) -> float:
    """Flesch-Kincaid grade level (Kincaid et al. 1975):
    0.39 x words per sentence + 11.8 x syllables per word - 15.59."""
    sentences = [s for s in re.split(r"[.!?;:]+(?:\s|$)|\n", text) if _WORD.search(s)]
    words = _WORD.findall(text)
    if not words:
        return 0.0
    n_sent = max(1, len(sentences))
    n_syl = sum(syllables(w) for w in words)
    return 0.39 * len(words) / n_sent + 11.8 * n_syl / len(words) - 15.59
