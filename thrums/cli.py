"""Command-line entry point for Thrums (SPEC section 11).

Exit codes: 0 success; 1 the check failed (HARD violations, invalid preset);
2 the command could not run (unreadable file, unknown preset, bad arguments).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from thrums import __version__
from thrums.core.convert import change_loom, to_liftplan
from thrums.core.loom import (
    LoomPreset,
    LoomProfile,
    LoomType,
    PresetError,
    PresetLibrary,
    load_preset_file,
    load_presets,
    preset_to_dict,
)
from thrums.core.model import ControlMode, Draft
from thrums.core.validate import INFORMATIONAL_RULES, Severity, Violation, has_hard, validate
from thrums.io.native import (
    DraftFormatError,
    SaveRefusedError,
    atomic_write_bytes,
    atomic_write_text,
    load,
    save,
)
from thrums.paths import user_looms_dir
from thrums.resources import LOOM_PRESETS_DIR
from thrums.textview import TextMode, describe_loom, render_draft

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_ERROR = 2


class CliError(Exception):
    """A problem to report on stderr with exit code 2."""


# ---------------------------------------------------------------- helpers


def _err(message: str) -> None:
    print(f"thrums: {message}", file=sys.stderr)


def _library() -> PresetLibrary:
    library = load_presets(LOOM_PRESETS_DIR, user_looms_dir())
    for warning in library.warnings:
        _err(f"warning: {warning}")
    return library


def _load_draft(path: Path) -> Draft:
    try:
        return load(path)
    except DraftFormatError as exc:
        raise CliError(str(exc)) from None


def _resolve_loom(spec: str) -> LoomProfile:
    """A preset id or display name, or a path to a preset file."""
    path = Path(spec)
    if path.suffix == ".json" or path.exists():
        try:
            return load_preset_file(path)[0].to_profile()
        except PresetError as exc:
            raise CliError(str(exc)) from None
    preset = _library().find(spec)
    if preset is None:
        raise CliError(f"no loom preset named {spec!r} (see 'thrums loom list')")
    return preset.to_profile()


def _write_output(path: Path, force: bool) -> None:
    if path.exists() and not force:
        raise CliError(f"{path} already exists; use --force to replace it")


def _format_violation(v: Violation) -> str:
    tag = (
        "error"
        if v.severity is Severity.HARD
        else ("note" if v.rule in INFORMATIONAL_RULES else "warning")
    )
    return f"{tag}: {v.message} [{v.rule}]"


# ---------------------------------------------------------------- commands


def cmd_show(args: argparse.Namespace) -> int:
    draft = _load_draft(args.file)
    if args.convention is None:
        sys.stdout.write(render_draft(draft, TextMode(args.mode)))
    else:
        from thrums.convention import PRESETS, ConventionName
        from thrums.textview import render_draft_in

        convention = PRESETS[ConventionName(args.convention)]
        sys.stdout.write(render_draft_in(draft, convention, TextMode(args.mode)))
    return EXIT_OK


def cmd_gui(args: argparse.Namespace) -> int:
    for path in args.files:
        if not path.exists():
            raise CliError(f"{path}: no such file")
    from thrums.ui.application import run

    return run(list(args.files))


def cmd_validate(args: argparse.Namespace) -> int:
    draft = _load_draft(args.file)
    violations = validate(draft)
    for v in violations:
        print(_format_violation(v))
    hard = sum(v.severity is Severity.HARD for v in violations)
    soft = len(violations) - hard
    print(
        f"{args.file}: {hard} {'error' if hard == 1 else 'errors'}, "
        f"{soft} {'warning or note' if soft == 1 else 'warnings and notes'}"
    )
    return EXIT_FAILED if hard else EXIT_OK


def cmd_convert(args: argparse.Namespace) -> int:
    draft = _load_draft(args.file)
    _write_output(args.output, args.force)
    problems: list[Violation] = []
    target = ControlMode.LIFTPLAN if args.to == "liftplan" else ControlMode.TREADLE
    if args.loom is None:
        if target is ControlMode.TREADLE:
            raise CliError("converting to treadling needs --loom (a loom with treadles)")
        result = to_liftplan(draft)
    else:
        loom = _resolve_loom(args.loom)
        if loom.control_mode is not target:
            raise CliError(
                f"loom {loom.name!r} uses {loom.control_mode.value.lower()} control, not {args.to}"
            )
        result, problems = change_loom(draft, loom)
    if has_hard(problems):
        for v in problems:
            print(_format_violation(v), file=sys.stderr)
        _err("not converted; nothing was written")
        return EXIT_FAILED
    try:
        save(result, args.output)
    except SaveRefusedError as exc:
        raise CliError(str(exc)) from None
    print(f"Wrote {args.output} ({describe_loom(result)})")
    return EXIT_OK


def _preset_row(p: LoomPreset) -> tuple[str, ...]:
    prof = p.profile
    return (
        p.id,
        p.display_name,
        prof.loom_type.value.replace("_", " ").lower(),
        str(prof.num_shafts),
        "-" if prof.num_treadles is None else str(prof.num_treadles),
        "user" if not p.builtin else "",
    )


def cmd_loom_list(args: argparse.Namespace) -> int:
    loom_type = LoomType(args.type.upper()) if args.type else None
    presets = _library().filter(
        manufacturer=args.manufacturer, shafts=args.shafts, loom_type=loom_type
    )
    if not presets:
        print("No loom presets match.")
        return EXIT_OK
    rows = [("ID", "NAME", "TYPE", "SHAFTS", "TREADLES", ""), *map(_preset_row, presets)]
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        print("  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)).rstrip())
    return EXIT_OK


def cmd_loom_show(args: argparse.Namespace) -> int:
    preset = _library().find(args.preset)
    if preset is None:
        raise CliError(f"no loom preset named {args.preset!r} (see 'thrums loom list')")
    p = preset.profile

    def opt(value: object, unit: str = "") -> str:
        return "not specified" if value is None else f"{value}{unit}"

    lines = [
        preset.display_name,
        f"  id:                  {preset.id}",
        f"  manufacturer:        {preset.manufacturer}",
        f"  model:               {preset.model}",
        f"  type:                {p.loom_type.value.replace('_', ' ').lower()}",
        f"  control:             {p.control_mode.value.lower()}",
        f"  shed:                {p.shed_type.value.lower()}",
        f"  shafts:              {p.num_shafts}",
        f"  treadles:            {opt(p.num_treadles)}",
        f"  treadles per pick:   {p.max_treadles_per_pick}",
    ]
    if p.loom_type is LoomType.DOBBY_MECHANICAL:
        lines.append(f"  dobby bars:          {opt(p.max_dobby_bars)}")
    lines += [
        f"  weaving width:       {opt(p.weaving_width_cm, ' cm')}",
        f"  heddles per shaft:   {opt(p.heddles_per_shaft and list(p.heddles_per_shaft))}",
    ]
    if preset.upgradable_to:
        ups = "; ".join(
            f"{k.replace('num_', '')}: {', '.join(map(str, v))}"
            for k, v in preset.upgradable_to.items()
        )
        lines.append(f"  upgradable to:       {ups}")
    lines += [
        f"  source:              {opt(preset.source_url)}",
        f"  verified:            {'yes' if preset.verified else 'no'}",
    ]
    if preset.discontinued:
        lines.append("  discontinued:        yes")
    if preset.notes:
        lines.append(f"  notes:               {preset.notes}")
    lines.append(f"  from:                {preset.source_path or 'built in'}")
    print("\n".join(lines))
    return EXIT_OK


def cmd_loom_validate(args: argparse.Namespace) -> int:
    try:
        presets = load_preset_file(args.file)
    except PresetError as exc:
        print(f"invalid: {exc}")
        return EXIT_FAILED
    print(
        f"{args.file}: valid ({len(presets)} "
        f"{'preset' if len(presets) == 1 else 'presets'} including variants)"
    )
    for p in presets:
        print(f"  {p.id}  {p.display_name}")
    if not presets[0].is_generic and not presets[0].source_url:
        print(
            "note: add a source_url (manufacturer or dealer page) before submitting; "
            "see CONTRIBUTING-LOOMS.md"
        )
    return EXIT_OK


def cmd_loom_export(args: argparse.Namespace) -> int:
    library = _library()
    preset = library.find(args.name)
    if preset is None:
        raise CliError(f"no loom named {args.name!r} (see 'thrums loom list')")
    _write_output(args.output, args.force)
    data = preset_to_dict(preset)
    data["verified"] = False
    atomic_write_text(args.output, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {args.output}")
    if not preset.is_generic and not data["source_url"]:
        print(
            "Before sharing, add a source_url (manufacturer or dealer page). "
            "See CONTRIBUTING-LOOMS.md."
        )
    return EXIT_OK


def cmd_render(args: argparse.Namespace) -> int:
    # Qt is imported here so the other commands start quickly and work without it.
    from thrums.convention import PRESETS, ConventionName
    from thrums.ui.render import DrawdownMode, RenderOptions, png_bytes, render_image
    from thrums.ui.theme import THEMES

    if args.output.suffix.lower() != ".png":
        raise CliError(f"{args.output}: the output must be a .png file")
    if not 4 <= args.cell <= 64:
        raise CliError("--cell must be between 4 and 64 pixels")
    if not 0.5 <= args.scale <= 4:
        raise CliError("--scale must be between 0.5 and 4")
    draft = _load_draft(args.file)
    _write_output(args.output, args.force)
    options = RenderOptions(
        convention=PRESETS[ConventionName(args.convention)],
        cell=float(args.cell),
        drawdown=DrawdownMode(args.drawdown),
        header=not args.no_header,
    )
    image = render_image(draft, THEMES[args.theme], options, dpr=args.scale)
    atomic_write_bytes(args.output, png_bytes(image))
    print(f"Wrote {args.output} ({image.width()} x {image.height()} pixels)")
    return EXIT_OK


# ---------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="thrums", description="Thrums: design handweaving drafts."
    )
    parser.add_argument("--version", action="version", version=f"thrums {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    show = sub.add_parser("show", help="print a draft's quadrants and drawdown as text")
    show.add_argument("file", type=Path, metavar="FILE", help="a .thrums draft")
    show.add_argument(
        "--mode",
        choices=[m.value for m in TextMode],
        default=TextMode.ASCII.value,
        help="ascii: X and . (default); ink: solid blocks and dots",
    )
    show.add_argument(
        "--convention",
        choices=["american", "european"],
        default=None,
        help="arrange the quadrants as in that drafting convention "
        "(default: end 1 on the left, pick 1 at the top)",
    )
    show.set_defaults(func=cmd_show)

    val = sub.add_parser("validate", help="check a draft against its loom")
    val.add_argument("file", type=Path, metavar="FILE")
    val.set_defaults(func=cmd_validate)

    conv = sub.add_parser("convert", help="convert between treadling and liftplan, or change loom")
    conv.add_argument("file", type=Path, metavar="FILE")
    conv.add_argument("--to", choices=["liftplan", "treadling"], required=True)
    conv.add_argument(
        "--loom",
        metavar="PRESET_ID_OR_FILE",
        help="target loom: a preset id or name, or a preset file",
    )
    conv.add_argument("-o", "--output", type=Path, required=True, metavar="OUT")
    conv.add_argument("--force", action="store_true", help="replace OUT if it exists")
    conv.set_defaults(func=cmd_convert)

    ren = sub.add_parser("render", help="draw a draft to a PNG image")
    ren.add_argument("file", type=Path, metavar="FILE", help="a .thrums draft")
    ren.add_argument("-o", "--output", type=Path, required=True, metavar="OUT.png")
    ren.add_argument("--theme", choices=["light", "dark"], default="light")
    ren.add_argument(
        "--convention",
        choices=["american", "european"],
        default="american",
        help="drafting convention (default: american)",
    )
    ren.add_argument("--drawdown", choices=["ink", "color", "thread"], default="ink")
    ren.add_argument("--cell", type=int, default=16, metavar="PX", help="cell size (default 16)")
    ren.add_argument(
        "--scale", type=float, default=1.0, help="pixels per point, e.g. 2 for HiDPI (default 1)"
    )
    ren.add_argument("--no-header", action="store_true", help="leave out the title and loom line")
    ren.add_argument("--force", action="store_true", help="replace OUT if it exists")
    ren.set_defaults(func=cmd_render)

    gui = sub.add_parser("gui", help="open the Thrums window")
    gui.add_argument("files", type=Path, nargs="*", metavar="FILE", help="drafts to open")
    gui.set_defaults(func=cmd_gui)

    loom = sub.add_parser("loom", help="loom presets")
    lsub = loom.add_subparsers(dest="loom_command", metavar="COMMAND", required=True)
    ls = lsub.add_parser("list", help="list loom presets")
    ls.add_argument("--manufacturer", metavar="M")
    ls.add_argument("--shafts", type=int, metavar="N")
    ls.add_argument("--type", choices=[t.value.lower() for t in LoomType])
    ls.set_defaults(func=cmd_loom_list)
    lshow = lsub.add_parser("show", help="show one preset")
    lshow.add_argument("preset", metavar="PRESET_ID")
    lshow.set_defaults(func=cmd_loom_show)
    lval = lsub.add_parser("validate", help="check a preset file against the schema")
    lval.add_argument("file", type=Path, metavar="FILE")
    lval.set_defaults(func=cmd_loom_validate)
    lexp = lsub.add_parser("export", help="write a loom as a preset file ready to share")
    lexp.add_argument("name", metavar="NAME", help="preset id or name")
    lexp.add_argument("-o", "--output", type=Path, required=True, metavar="FILE")
    lexp.add_argument("--force", action="store_true", help="replace FILE if it exists")
    lexp.set_defaults(func=cmd_loom_export)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return EXIT_OK
    try:
        result: int = args.func(args)
    except CliError as exc:
        _err(str(exc))
        return EXIT_ERROR
    return result


if __name__ == "__main__":
    raise SystemExit(main())
