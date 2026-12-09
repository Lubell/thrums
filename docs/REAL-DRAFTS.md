# Real-draft validation

SPEC 14.3 asks for known drafts to be recreated after stage 6 and their drawdowns compared with the published ones. Drafts that reveal a bug become test fixtures.

## Source

Josephine E. Estes, *Original Miniature Patterns for Hand Weaving, Part II* (Newtonville, Mass., 1958). Scanned by the University of Arizona digital archive of weaving documents, which marks it "Copyright expired":
https://www2.cs.arizona.edu/patterns/weaving/monographs/eje_min2.pdf

The book's conventions: threading above the drawdown, end 1 at the left, pick 1 at the bottom, treadling given as "harnesses down" (a sinking shed), and drawdowns showing the pattern weft only (no tabby). In Thrums these drafts are a 4-shaft liftplan on a sinking shed.

## Method

1. The threading grid was read from a 300 dpi render of the page by detecting the ruled lines and the filled cells. The treadling was read from the printed lists.
2. The printed drawdown was sampled into cells (dark means weft on top), trying a range of grid sizes.
3. For each column of the printed drawdown, the shaft whose Thrums drawdown column fits it best was found. That sequence was then located in the printed threading (repeats, then the border, with the twill border carried on).
4. The draft was built in Thrums with that threading and treadling, and its drawdown compared with the printed one, cell by cell.

## Results (2026-12-09)

| Draft (book page) | Printed drawdown, cells | Columns matching the printed threading | Cells agreeing |
|---|---|---|---|
| Sweet Brier Beauty, A (19) | 41 ends, 41 picks | all | 96.6% |
| Sweet Brier Beauty, B (19) | 41 ends, 40 picks | all | 99.1% |
| Tile, A (20) | 42 ends, 41 picks | all | 97.3% |
| Tile, B (20) | 42 ends, 41 picks | all | 99.8% |
| Tile, C (20) | 42 ends, 41 picks | all | 99.2% |

The cells that disagree are scattered single cells, where the scan blurs a float's dashes or a one-thread dot. They show no pattern by row or column.

Transcriptions (shafts, left to right, as printed):

- Sweet Brier Beauty: repeat `4121232123212143`, border `21432143`. Treadling A: border 3-4, 1-4, 1-2, 2-3; figure 3-4 ×1, 1-4 ×1, 1-2 ×3, 2-3 ×2, 1-2 ×2, 2-3 ×2, 1-2 ×3, 1-4 ×1, 3-4 ×1. Treadling B: border 1-4, 3-4, 2-3, 1-2; figure 1-4 ×1, 3-4 ×1, 2-3 ×3, 1-2 ×2, 2-3 ×2, 1-2 ×2, 2-3 ×3, 3-4 ×1, 1-4 ×1.
- Tile: repeat `3434121232123212143432`, border `143214321`. Treadlings A, B and C as printed on page 20.

Notes on reading the book:

- The printed drawdowns are windows: they start partway into the threading and the treadling, and the twill border is drawn two ends wider than the printed border. A comparison has to search for the window rather than assume it starts at end 1 and pick 1.
- On these drafts a twill border shifted by two ends is the exact inverse of the right one. A misaligned border therefore looks like a wrong drawdown, not just a shifted one.

## Outcome

No bugs found, so no fixtures were added. Thrums' drawdown for a liftplan on a sinking shed matches the published drawdowns.
