# Reference corpus

24 drafts with expected drawdowns, run by `test_corpus.py`:

- the drawdown Thrums computes equals the expected one;
- thread colors equal the expected ones, when the file says what they are;
- rendered in the American and European conventions, the drawdown, threading, tie-up,
  treadling or liftplan are drawn where those conventions put them, worked out from the
  conventions' own rules rather than the layout code;
- the corpus still covers 2 to 32 shafts, treadles and liftplans, rising and sinking
  sheds, colors, yarns, draw cloth, unthreaded and doubled ends, and real WIF files from
  at least three other programs.

## Where the expected drawdowns come from

`build.py` works them out from the definitions with its own small WIF reader and weaver,
which share no code with Thrums's reader or drawdown (see its docstring). Run
`uv run python -m tests.corpus.build` after adding an entry and review the diff of
`expected/`. Never edit an expected file to make a test pass.

## Sources and licenses

Every file may be redistributed with Thrums (GPL-3.0-or-later). `corpus.json` records each
file's source, the exact commit it was taken from, and its license; the license texts are in
`licenses/`. Files from other programs are kept byte for byte (`.gitattributes`).

| File | Source | License |
|---|---|---|
| `wifviewer-basket-weave.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `wifviewer-dobby-liftplan.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `wifviewer-herringbone.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `wifviewer-houndstooth.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `wifviewer-plain-weave.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `wifviewer-point-twill-diamond.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `wifviewer-rainbow-stripes.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `wifviewer-satin-5.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `wifviewer-sinking-shed-3-1.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `wifviewer-twill.wif` | [WIFViewer](https://github.com/JGalego/WIFViewer/tree/09cd7f8464e46b2f8e438eb54cf0c00ee8022557/samples) | MIT |
| `weavedreamer-dummy.wif` | [WeaveDreamer](https://github.com/pdhammond42/weavedreamer/blob/a1d27f3058b2e0f58531f050c8cdd05785024753/weavedreamer/testdata/dummy.wif) | GPL-2.0-or-later |
| `weavedreamer-dummy2.wif` | [WeaveDreamer](https://github.com/pdhammond42/weavedreamer/blob/a1d27f3058b2e0f58531f050c8cdd05785024753/weavedreamer/testdata/dummy2.wif) | GPL-2.0-or-later |
| `wifstandard-twill-color-and-weave.wif` | [WIFStandard example](https://github.com/WIF-Format/WIFStandard/blob/72580a5bb61d8c286241d2171a99598cd40d4f56/v1.1/twill-color-and-weave.wif) | CC-BY-4.0 |
| `constructed-twill-3-shaft.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-log-cabin.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-satin-8.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-satin-16-liftplan-sinking.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-point-twill-12-sinking.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-twill-20-liftplan-sinking.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-twill-24-liftplan.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-twill-32-liftplan.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-twill-yarns.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-skeleton-gaps.thrums` | constructed (`build.py`) | GPL-3.0-or-later |
| `constructed-draw-cloth.thrums` | constructed (`build.py`) | GPL-3.0-or-later |

## Left out

- WeaveDreamer's other test files (`56737.wif`, `103.wif`, `12233.wif`, `sample.wif`,
  `11142.wif`) come from handweaving.net, whose drafts need the site's permission to
  redistribute.
- WeaveCue's `weavecue_synthetic_test.wif` (MIT) has no [WARP] section, so it is not a
  complete draft (Thrums refuses it with a clear error).
- No drafts from handweaving.net, books or magazines: their terms do not allow
  redistribution.

## Missing Rising Shed

`weavedreamer-dummy.wif` has no Rising Shed line. WIF 1.1 makes the line optional, and
until 2026-12-14 Thrums read a missing line as a sinking shed, which turned this file's
whole drawdown inside out. Most drafting software assumes a rising shed, so Thrums now
does too, and says so when the file opens (DECISIONS 2026-12-14).
