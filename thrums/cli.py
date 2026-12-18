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
from thrums.cards import cards_text, loom_cards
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
from thrums.core.quantities import quantities_text
from thrums.core.sett import STRUCTURE_LABELS, Structure, estimate_sett, why_no_estimate
from thrums.core.units import CM_PER_INCH
from thrums.core.validate import INFORMATIONAL_RULES, Severity, Violation, has_hard, validate
from thrums.core.yarn import (
    FIBER_LABELS,
    SYSTEM_LABELS,
    CountParseError,
    CountSystem,
    Fiber,
    Yarn,
    YarnCount,
    YarnFileError,
    YarnLibrary,
    library_document,
    load_yarn_file,
    load_yarns,
    parse_count,
)
from thrums.io.native import (
    DraftFormatError,
    SaveRefusedError,
    atomic_write_bytes,
    atomic_write_text,
    load_with_notes,
    save,
)
from thrums.io.wif import EXTENSION as WIF_EXTENSION
from thrums.io.wif import load_wif, save_wif, wif_path
from thrums.paths import user_looms_dir, user_yarns_dir
from thrums.resources import BUILTIN_YARNS, LOOM_PRESETS_DIR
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
    """A .thrums or .wif file (by extension); WIF notes go to stderr."""
    try:
        if Path(path).suffix.lower() == WIF_EXTENSION:
            draft, notes = load_wif(path)
            for note in notes:
                _err(f"note: {note}")
            return draft
        draft, notes = load_with_notes(path)
        for note in notes:
            _err(f"note: {note}")
        return draft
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


GUI_INSTALL = (
    'install Thrums with its window: uv tool install "thrums[gui]", '
    "or use the install line at https://lubell.github.io/thrums/install/"
)


def _require_qt(needs: str) -> None:
    """Stop with a plain message when PySide6 (the "gui" extra) is not installed."""
    try:
        import PySide6  # noqa: F401
    except ImportError:
        raise CliError(f"{needs} needs PySide6, which is not installed; {GUI_INSTALL}") from None


def cmd_gui(args: argparse.Namespace) -> int:
    for path in args.files:
        if not path.exists():
            raise CliError(f"{path}: no such file")
    _require_qt("the Thrums window")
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


def cmd_wif_export(args: argparse.Namespace) -> int:
    draft = _load_draft(args.file)
    output = wif_path(args.output)
    _write_output(output, args.force)
    try:
        save_wif(draft, output)
    except OSError as exc:
        raise CliError(f"could not write {output}: {exc.strerror or exc}") from None
    print(f"Wrote {output}")
    return EXIT_OK


def cmd_wif_import(args: argparse.Namespace) -> int:
    draft = _load_draft(args.file)
    _write_output(args.output, args.force)
    try:
        save(draft, args.output)
    except SaveRefusedError as exc:
        raise CliError(str(exc)) from None
    print(f"Wrote {args.output} ({describe_loom(draft)})")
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


# ---------------------------------------------------------------- yarns


def _yarns() -> YarnLibrary:
    library = load_yarns(BUILTIN_YARNS, user_yarns_dir())
    for warning in library.warnings:
        _err(f"warning: {warning}")
    return library


def _find_yarn(library: YarnLibrary, name: str) -> Yarn:
    yarn = library.get(name)
    if yarn is None:
        wanted = name.casefold()
        matches = [y for y in library.yarns.values() if y.name.casefold() == wanted]
        yarn = matches[0] if len(matches) == 1 else None
    if yarn is None:
        raise CliError(f"no yarn named {name!r} (see 'thrums yarn list')")
    return yarn


def _grist(yarn_count: YarnCount) -> str:
    return f"{yarn_count.meters_per_kg():,.0f} m/kg, {yarn_count.yards_per_lb():,.0f} yd/lb"


def cmd_yarn_list(args: argparse.Namespace) -> int:
    fiber = Fiber(args.fiber.upper()) if args.fiber else None
    yarns = _yarns()
    found = yarns.filter(fiber=fiber)
    if not found:
        print("No yarns match.")
        return EXIT_OK
    rows = [("ID", "NAME", "FIBER", "COUNT", "YD/LB", "WPI", "")]
    for y in found:
        rows.append(
            (
                y.id,
                y.name,
                FIBER_LABELS[y.fiber].lower(),
                y.count.label() if y.count else "-",
                f"{y.count.yards_per_lb():,.0f}" if y.count else "-",
                f"{y.wpi:g}" if y.wpi else "-",
                "" if yarns.is_builtin(y.id) else "user",
            )
        )
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        print("  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)).rstrip())
    return EXIT_OK


def cmd_yarn_show(args: argparse.Namespace) -> int:
    library = _yarns()
    y = _find_yarn(library, args.yarn)

    def opt(value: object) -> str:
        return "not specified" if value is None or value == "" else str(value)

    lines = [
        y.name,
        f"  id:          {y.id}",
        f"  brand:       {opt(y.brand)}",
        f"  fiber:       {FIBER_LABELS[y.fiber].lower()}"
        + (f" ({y.fiber_detail})" if y.fiber_detail else ""),
        f"  count:       {y.count.label() if y.count else 'not specified'}",
    ]
    if y.count:
        lines.append(f"  grist:       {_grist(y.count)}")
    lines.append(
        f"  WPI:         {y.wpi:g} (about {y.wpi / CM_PER_INCH:.1f} per cm)"
        if y.wpi
        else "  WPI:         not measured"
    )
    if y.suggested_sett_epcm:
        o, b, d = y.suggested_sett_epcm
        lines.append(f"  sett:        {o:g} / {b:g} / {d:g} ends per cm (open / balanced / dense)")
    mercerized = {None: "not specified", True: "yes", False: "no"}[y.mercerized]
    lines += [
        f"  mercerized:  {mercerized}",
        f"  colors:      {_color_names(y) or 'none'}",
        f"  source:      {opt(y.source)}",
    ]
    if y.contributed_by:
        lines.append(f"  contributed: {y.contributed_by}")
    if y.notes:
        lines.append(f"  notes:       {y.notes}")
    lines.append(f"  from:        {'built in' if library.is_builtin(y.id) else 'your yarns'}")
    print("\n".join(lines))
    return EXIT_OK


def _color_names(y: Yarn) -> str:
    return ", ".join(c.name or f"#{c.r:02X}{c.g:02X}{c.b:02X}" for c in y.colors)


def cmd_yarn_grist(args: argparse.Namespace) -> int:
    system = CountSystem(args.system.upper()) if args.system else None
    try:
        count = parse_count(" ".join(args.count), system)
    except CountParseError as exc:
        systems = "|".join(s.value.lower() for s in CountSystem)
        raise CliError(f"{exc} (use --system {systems})") from None
    print(f"{count.label()}: {_grist(count)}")
    return EXIT_OK


def cmd_yarn_sett(args: argparse.Namespace) -> int:
    y = _find_yarn(_yarns(), args.yarn)
    structure = Structure(args.structure.upper())
    estimate = estimate_sett(y, structure)
    if estimate is None:
        print(why_no_estimate(y, structure))
        return EXIT_FAILED
    line = (
        f"{y.name}, {STRUCTURE_LABELS[structure]}: {estimate.epcm:.1f} ends per cm "
        f"({estimate.epi:.1f} per inch)"
    )
    if estimate.range_epcm:
        lo, hi = estimate.range_epcm
        line += f"; range {lo:g} to {hi:g} ends per cm"
    print(line)
    print(f"Basis: {estimate.basis}")
    print(estimate.note)
    return EXIT_OK


def cmd_yarn_validate(args: argparse.Namespace) -> int:
    try:
        yarns = load_yarn_file(args.file)
    except YarnFileError as exc:
        print(f"invalid: {exc}")
        return EXIT_FAILED
    print(f"{args.file}: valid ({len(yarns)} {'yarn' if len(yarns) == 1 else 'yarns'})")
    for y in yarns:
        print(f"  {y.id}  {y.name}")
    unsourced = [y.id for y in yarns if not y.source]
    if unsourced:
        print(
            "note: before sharing, give each yarn a source (a label, a supplier chart, or "
            "'measured by ...'); see CONTRIBUTING-YARNS.md"
        )
    return EXIT_OK


def cmd_yarn_export(args: argparse.Namespace) -> int:
    library = _yarns()
    if args.mine:
        chosen = [y for y in library.yarns.values() if not library.is_builtin(y.id)]
        if not chosen:
            raise CliError("you have no yarns of your own yet")
    elif args.yarns:
        chosen = [_find_yarn(library, name) for name in args.yarns]
    else:
        raise CliError("name the yarns to export, or use --mine")
    _write_output(args.output, args.force)
    data = library_document(sorted(chosen, key=lambda y: y.id))
    atomic_write_text(args.output, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {len(chosen)} {'yarn' if len(chosen) == 1 else 'yarns'} to {args.output}")
    return EXIT_OK


def cmd_yarn_import(args: argparse.Namespace) -> int:
    try:
        yarns = load_yarn_file(args.file)
    except YarnFileError as exc:
        print(f"invalid: {exc}")
        return EXIT_FAILED
    target = user_yarns_dir() / args.file.name
    if target.resolve() == args.file.resolve():
        raise CliError(f"{args.file} is already in your yarn folder")
    _write_output(target, args.force)
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(target, args.file.read_text(encoding="utf-8"))
    print(f"Added {len(yarns)} {'yarn' if len(yarns) == 1 else 'yarns'} to {target}")
    return EXIT_OK


def cmd_render(args: argparse.Namespace) -> int:
    # Qt is imported here so the other commands start quickly and work without it.
    _require_qt("thrums render")
    from thrums.convention import PRESETS, ConventionName
    from thrums.ui.export import (
        ExportError,
        ExportSettings,
        ImageFormat,
        Paper,
        export_bytes,
        format_for,
    )
    from thrums.ui.render import DrawdownMode, RenderOptions, png_bytes, render_image
    from thrums.ui.theme import THEMES

    try:
        fmt = format_for(args.output)
    except ExportError:
        raise CliError(f"{args.output}: the output must be a .png, .svg or .pdf file") from None
    if args.paper is not None and fmt is not ImageFormat.PDF:
        raise CliError("--paper is only for .pdf output")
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
        cloth_only=args.cloth_only,
        notation=True,
    )
    theme = THEMES[args.theme]
    if fmt is ImageFormat.PNG:
        # Unchanged since stage 5: the window's look, paper grain included.
        image = render_image(draft, theme, options, dpr=args.scale)
        atomic_write_bytes(args.output, png_bytes(image))
        print(f"Wrote {args.output} ({image.width()} x {image.height()} pixels)")
        return EXIT_OK
    settings = ExportSettings(fmt, options, paper=Paper(args.paper or "letter"))
    try:
        data = export_bytes(draft, settings, theme)
    except ExportError as exc:
        raise CliError(f"{args.output}: {exc}") from None
    atomic_write_bytes(args.output, data)
    print(f"Wrote {args.output}")
    return EXIT_OK


def cmd_quantities(args: argparse.Namespace) -> int:
    draft = _load_draft(args.file)
    sys.stdout.write(quantities_text(draft, imperial=args.units == "imperial"))
    return EXIT_OK


def cmd_cards(args: argparse.Namespace) -> int:
    out: Path | None = args.output
    suffix = out.suffix.lower() if out is not None else ".txt"
    if suffix not in (".txt", ".pdf"):
        raise CliError(f"{out}: loom cards are written as .txt or .pdf")
    if args.paper is not None and suffix != ".pdf":
        raise CliError("--paper is only for .pdf output")
    draft = _load_draft(args.file)
    cards = loom_cards(draft)
    for note in cards.notes:
        print(f"thrums: note: {note}", file=sys.stderr)
    if out is None:
        sys.stdout.write(cards_text(cards))
        return EXIT_OK
    _write_output(out, args.force)
    if suffix == ".txt":
        atomic_write_text(out, cards_text(cards))
    else:
        # Qt is imported here so the other commands start quickly and work without it.
        _require_qt("a PDF of loom cards")
        from thrums.ui.cards_pdf import cards_pdf_bytes
        from thrums.ui.export import Paper

        atomic_write_bytes(out, cards_pdf_bytes(cards, Paper(args.paper or "letter")))
    print(f"Wrote {out}")
    return EXIT_OK


def cmd_blocks(args: argparse.Namespace) -> int:
    from thrums.core.blocks import BlockError, BlockStructure, expand

    draft = _load_draft(args.file)
    _write_output(args.output, args.force)
    try:
        expansion = expand(draft, BlockStructure(args.structure))
    except BlockError as exc:
        raise CliError(str(exc)) from None
    for note in expansion.notes:
        print(f"thrums: note: {note}", file=sys.stderr)
    try:
        save(expansion.draft, args.output)
    except SaveRefusedError as exc:
        raise CliError(str(exc)) from None
    print(f"Wrote {args.output} ({describe_loom(expansion.draft)})")
    return EXIT_OK


def cmd_flip_shed(args: argparse.Namespace) -> int:
    from thrums.core.transforms import TransformError, flip_shed

    draft = _load_draft(args.file)
    _write_output(args.output, args.force)
    try:
        flipped = flip_shed(draft)
    except TransformError as exc:
        raise CliError(str(exc)) from None
    try:
        save(flipped, args.output)
    except SaveRefusedError as exc:
        raise CliError(str(exc)) from None
    print(f"Wrote {args.output} ({describe_loom(flipped)})")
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

    ren = sub.add_parser("render", help="draw a draft to a PNG, SVG or PDF file")
    ren.add_argument("file", type=Path, metavar="FILE", help="a .thrums or .wif draft")
    ren.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        metavar="OUT",
        help="the picture to write; .png, .svg or .pdf picks the format",
    )
    ren.add_argument("--theme", choices=["light", "dark"], default="light")
    ren.add_argument(
        "--convention",
        choices=["american", "european"],
        default="american",
        help="drafting convention (default: american)",
    )
    ren.add_argument("--drawdown", choices=["ink", "color", "thread", "fabric"], default="ink")
    ren.add_argument("--cell", type=int, default=16, metavar="PX", help="cell size (default 16)")
    ren.add_argument(
        "--scale", type=float, default=1.0, help="pixels per point, e.g. 2 for HiDPI (default 1)"
    )
    ren.add_argument("--no-header", action="store_true", help="leave out the title and loom line")
    ren.add_argument(
        "--cloth-only", action="store_true", help="draw the drawdown alone, without the grids"
    )
    ren.add_argument(
        "--paper",
        choices=["letter", "a4", "fit"],
        default=None,
        help="PDF page: letter (default), a4, or fit (a page the size of the picture)",
    )
    ren.add_argument("--force", action="store_true", help="replace OUT if it exists")
    ren.set_defaults(func=cmd_render)

    qty = sub.add_parser("quantities", help="warp and weft lengths, weights and how much to buy")
    qty.add_argument("file", type=Path, metavar="FILE", help="a .thrums or .wif draft")
    qty.add_argument(
        "--units", choices=["metric", "imperial"], default="metric", help="default: metric"
    )
    qty.set_defaults(func=cmd_quantities)

    cards = sub.add_parser(
        "cards", help="loom cards: the threading, tie-up and treadling to read at the loom"
    )
    cards.add_argument("file", type=Path, metavar="FILE", help="a .thrums or .wif draft")
    cards.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        metavar="OUT",
        help="a .pdf or .txt file (default: print the text)",
    )
    cards.add_argument(
        "--paper", choices=["letter", "a4"], default=None, help="PDF paper (default: letter)"
    )
    cards.add_argument("--force", action="store_true", help="replace OUT if it exists")
    cards.set_defaults(func=cmd_cards)

    blocks = sub.add_parser(
        "blocks", help="block substitution: expand a profile draft into a full draft"
    )
    blocks.add_argument(
        "file", type=Path, metavar="FILE", help="the profile: each shaft is one block"
    )
    blocks.add_argument(
        "--structure",
        choices=["summer-and-winter", "twill-blocks"],
        required=True,
        help="the unit each block square becomes",
    )
    blocks.add_argument(
        "-o", "--output", type=Path, required=True, metavar="OUT", help="a .thrums file"
    )
    blocks.add_argument("--force", action="store_true", help="replace OUT if it exists")
    blocks.set_defaults(func=cmd_blocks)

    flip = sub.add_parser(
        "flip-shed",
        help="switch between a rising and a sinking shed, keeping the tie-up "
        "(the cloth turns over)",
    )
    flip.add_argument("file", type=Path, metavar="FILE", help="a .thrums or .wif file")
    flip.add_argument(
        "-o", "--output", type=Path, required=True, metavar="OUT", help="a .thrums file"
    )
    flip.add_argument("--force", action="store_true", help="replace OUT if it exists")
    flip.set_defaults(func=cmd_flip_shed)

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

    yarn = sub.add_parser("yarn", help="yarns, counts and setts")
    ysub = yarn.add_subparsers(dest="yarn_command", metavar="COMMAND", required=True)
    yls = ysub.add_parser("list", help="list the yarn library")
    yls.add_argument("--fiber", choices=[f.value.lower() for f in Fiber])
    yls.set_defaults(func=cmd_yarn_list)
    yshow = ysub.add_parser("show", help="show one yarn")
    yshow.add_argument("yarn", metavar="YARN_ID")
    yshow.set_defaults(func=cmd_yarn_show)
    ygr = ysub.add_parser("grist", help="length per weight of a yarn count")
    ygr.add_argument(
        "count", nargs="+", metavar="COUNT", help='for example 8/2, "Nm 16/2", "tex 30x2"'
    )
    ygr.add_argument(
        "--system",
        choices=[s.value.lower() for s in CountSystem],
        help="count system, when COUNT does not name one: "
        + ", ".join(f"{s.value.lower()} ({SYSTEM_LABELS[s]})" for s in CountSystem),
    )
    ygr.set_defaults(func=cmd_yarn_grist)
    yse = ysub.add_parser(
        "sett", help="estimate a sett and its basis (exit 1 if there is no sound basis)"
    )
    yse.add_argument("yarn", metavar="YARN_ID")
    yse.add_argument("--structure", required=True, choices=[s.value.lower() for s in Structure])
    yse.set_defaults(func=cmd_yarn_sett)
    yval = ysub.add_parser("validate", help="check a yarn file against the schema")
    yval.add_argument("file", type=Path, metavar="FILE")
    yval.set_defaults(func=cmd_yarn_validate)
    yexp = ysub.add_parser("export", help="write yarns to a file ready to share")
    yexp.add_argument("yarns", nargs="*", metavar="YARN_ID")
    yexp.add_argument("--mine", action="store_true", help="all of your own yarns")
    yexp.add_argument("-o", "--output", type=Path, required=True, metavar="FILE")
    yexp.add_argument("--force", action="store_true", help="replace FILE if it exists")
    yexp.set_defaults(func=cmd_yarn_export)
    yimp = ysub.add_parser("import", help="add a yarn file to your yarn library")
    yimp.add_argument("file", type=Path, metavar="FILE")
    yimp.add_argument("--force", action="store_true", help="replace a file of the same name")
    yimp.set_defaults(func=cmd_yarn_import)

    wif = sub.add_parser("wif", help="WIF files, for other weaving programs")
    wsub = wif.add_subparsers(dest="wif_command", required=True)
    wexp = wsub.add_parser("export", help="write a draft as a WIF file")
    wexp.add_argument("file", type=Path, metavar="FILE")
    wexp.add_argument("-o", "--output", type=Path, required=True, metavar="OUT.wif")
    wexp.add_argument("--force", action="store_true", help="replace OUT if it exists")
    wexp.set_defaults(func=cmd_wif_export)
    wimp = wsub.add_parser("import", help="read a WIF file into a Thrums draft")
    wimp.add_argument("file", type=Path, metavar="FILE.wif")
    wimp.add_argument("-o", "--output", type=Path, required=True, metavar="OUT.thrums")
    wimp.add_argument("--force", action="store_true", help="replace OUT if it exists")
    wimp.set_defaults(func=cmd_wif_import)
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
