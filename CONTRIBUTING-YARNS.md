# Contributing yarns

Thrums ships a small, generic yarn library: each built-in yarn is defined by its count (8/2 cotton, 16/2 linen, Nm 20/2 wool, ...), so its grist is computed rather than copied. The built-ins give no wraps per inch (WPI) or setts, because Thrums never invents figures.

The aim is to grow a yarn library weavers can rely on, starting with your own measurements and perhaps becoming a shared, community resource. Every yarn you save in Thrums is already in the shareable format.

## The one rule: say where each figure comes from

WPI and suggested setts must carry a `source`:

- your own measurement ("measured by J. Weaver, 2026-12, average of 5 wraps"),
- the yarn's label or ball band, or
- a supplier's published chart (put the URL in `source`).

If you do not know a figure, leave it out (`null`). Thrums refuses to load a yarn file that gives WPI or setts without a source. A count is a definition, not a measurement, so it needs no source, but please check it against the label.

## Measuring WPI

Wind the yarn around a ruler for one inch (2.54 cm), strands side by side without gaps, overlaps or stretching, and count the wraps. Measure in a few places and take the average. The yarn editor shows the result per cm too.

## Steps

1. In Thrums, open the yarn in the yarn editor (Yarns > Edit..., or New...), fill in what you know, set **Source**, and click **Save to My Yarns**. The file goes to `~/.config/thrums/yarns/`. A built-in yarn you measure keeps its id, so your copy replaces the built-in one on your machine.

2. Or export yarns from the command line:

   ```
   thrums yarn export --mine -o my-yarns.json
   thrums yarn export generic/linen-16-2 my-yarns/cottolin -o two-yarns.json
   ```

3. Check a file:

   ```
   thrums yarn validate my-yarns.json
   ```

4. Add someone else's file to your library:

   ```
   thrums yarn import their-yarns.json
   ```

5. To contribute, attach the file to an issue or a pull request, and say how you measured. A maintainer checks the entries and adds them to the library. Shared entries use an id like `brand-slug/yarn-slug` for branded yarns; `generic/...` is only for brand-neutral definitions.

## Fields

| Field | Notes |
|---|---|
| `id` | `group-slug/yarn-slug`, lowercase letters, digits and hyphens. Stable once shared. |
| `name` | What weavers call it: "8/2 unmercerized cotton". |
| `brand` | The maker, or `null` for generic yarns. |
| `fiber` | `COTTON`, `LINEN`, `WOOL`, `SILK`, `HEMP`, `ALPACA`, `BAMBOO_VISCOSE`, `SYNTHETIC`, `BLEND`, or `OTHER`. |
| `fiber_detail` | For blends: "60% cotton, 40% linen". |
| `count` | `system` (`COTTON`, `LINEN`, `WORSTED`, `METRIC`, `TEX`, `DENIER`, `DIRECT`), `singles` (8 in 8/2), and `ply`; or for `DIRECT`, the length per weight in `singles` with `direct_unit` (`m_per_100g`, `yd_per_lb`, `m_per_kg`). Worsted counts are written ply/count on labels ("2/18"): store `singles: 18, ply: 2`. |
| `wpi` | Measured wraps per inch. Needs `source`. |
| `suggested_sett_epcm` | `[open, balanced, dense]` in ends per cm. Needs `source`. |
| `colors` | Colors the yarn comes in, each `{r, g, b, name}`. |
| `mercerized` | `true`, `false`, or `null` if unknown. |
| `notes` | Anything a weaver should know. |
| `source` | Where the WPI and setts came from (see above). |
| `contributed_by` | Your name or handle, if you want credit. |
| `link` | A web page for the yarn, such as its Ravelry page (`https://...`). Optional; schema version 2. |
| `put_up` | One ball, skein or cone: `{"grams": 50, "length": 150, "unit": "m"}` (`unit` is `m` or `yd`), as the label gives it. Without a count, Thrums works out the grist from it exactly. Optional; schema version 2. |
| `weight_class` | A named weight such as "Fingering" or "DK". Optional; schema version 2. |

The schema is `thrums/resources/schemas/yarn.schema.json`. Files of schema version 1 still load; Thrums writes version 2.
