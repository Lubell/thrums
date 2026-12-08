# Contributing loom presets

Thrums ships a small library of loom presets so weavers can pick their loom instead of typing in its numbers. No public database of loom specifications exists, so the library is built from contributions. Thank you for adding yours.

## The one rule: cite a source

Every value in a named-model preset must come from the manufacturer or a dealer. Put the page you used in `source_url`. If you cannot find a published figure (for example, heddles per shaft), leave that field `null`. Never estimate or fill in a value from memory.

New presets are merged with `"verified": false`. A maintainer sets it to `true` only after checking the figures against the source, or against a loom they own.

## Steps

1. Start from an existing preset in `thrums/resources/presets/looms/`, or export one of your own looms:

   ```
   thrums loom export "My loom" -o my-loom.json
   ```

2. Edit the file. Fields:

   | Field | Notes |
   |---|---|
   | `id` | `manufacturer-slug/model-slug[-details]`, lowercase letters, digits, and hyphens, for example `example-co/standard-8s-10t`. Stable once published. |
   | `display_name` | What users see, for example "Example Co Standard, 8 shafts, 100 cm". |
   | `manufacturer`, `model` | As the maker writes them. Use `Generic` only for the built-in generic presets. |
   | `loom_type` | `FLOOR_JACK`, `FLOOR_COUNTERBALANCE`, `FLOOR_COUNTERMARCH`, `TABLE`, `DOBBY_MECHANICAL`, `DOBBY_COMPUTER`, or `CUSTOM`. The type sets the control mode (treadling or liftplan). `CUSTOM` presets must also give `control_mode`. |
   | `shed_type` | `RISING` or `SINKING`. Counterbalance looms are listed as `RISING` by convention. |
   | `num_shafts` | 2 to 64. |
   | `num_treadles` | Treadle looms only; `null` for table and dobby looms. |
   | `max_treadles_per_pick` | How many treadles can be pressed at once (usually 2, one per foot). |
   | `max_dobby_bars` | Mechanical dobby looms only: bars that come with the loom, if published. |
   | `weaving_width_cm` | Maximum weaving width in centimeters. Convert from inches with 1 in = 2.54 cm. |
   | `heddles_per_shaft` | A list with one number per shaft, or `null`. |
   | `variants` | Other widths or shaft counts of the same model. Each needs a `suffix` (for example "120 cm") and lists only the fields that differ. Each variant becomes its own preset, with id `<id>-<suffix-slug>`. |
   | `upgradable_to` | Optional: shaft or treadle counts the maker sells upgrades to. |
   | `source_url` | Required for named models. |
   | `verified` | Leave `false`. |
   | `contributed_by` | Your name or handle, if you want credit. |
   | `notes`, `discontinued` | Anything a weaver should know; `true` if no longer made. |

3. Check it:

   ```
   thrums loom validate my-loom.json
   ```

4. Try it locally by copying the file to `~/.config/thrums/looms/`. It then appears in `thrums loom list`. A file there with the same `id` as a built-in preset replaces the built-in one, on your machine only.

5. Open a pull request that adds the file to `thrums/resources/presets/looms/`. In the description, say where each figure came from if the source page does not make it obvious.

The schema is in `thrums/resources/schemas/loom-preset.schema.json`.
