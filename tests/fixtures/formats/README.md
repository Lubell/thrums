# Format fixtures

Files written by older versions of Thrums, kept so that every later version is tested
against them (`tests/io/test_format_fixtures.py`). Each was written once by the stage
that first wrote that format version, using `generate.py` run in a checkout of the tag.
Never regenerate them with newer code: they must stay old files.

| File | Format | Written by tag | Content |
|---|---|---|---|
| `draft-v1.thrums` | draft format 1 | `stage-4-done` | point twill with colors |
| `draft-v2.thrums` | draft format 2 | `stage-9-done` | as v1, plus a yarn linked to a palette entry, sett, picks per cm, structure |
| `draft-v3.thrums` | draft format 3 | `stage-11-done` | as v2, plus a draw cloth drawing |
| `draft-v4.thrums` | draft format 4 | `stage-15-done` | as v3, plus a quantity plan |
| `settings-v1.json` | settings 1 | `stage-6-done` | every setting changed from its default |
| `loom-preset-v1.json` | loom preset schema 1 | `stage-7-done` | a My Looms countermarch |
| `yarn-v1.json` | yarn schema 1 | `stage-9-done` | a My Yarns cotton |
| `wif-from-thrums-stage-12.wif` | WIF 1.1 with the private Thrums section | `stage-12-done` | the v3 draft above |

The yarn in the drafts and the yarn file is the built-in "8/2 unmercerized cotton", whose
data comes from `thrums/resources/yarns/builtin.json`.

When a format version goes up, check out the stage that introduced it, run
`generate.py` for the new kind (extend it if needed), and add the file here.
