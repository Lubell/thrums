# Your loom

Every draft in Thrums belongs to a loom. Thrums uses it to make sure the draft can really be woven: it will not let you use more shafts or treadles than your loom has, and it warns you about things that would be awkward on it.

## Choose a loom for a new draft

**File > New Draft** shows a list of looms. Click the one closest to yours. Use **Maker**, **Type** and **Shafts** at the top of the list to narrow it down.

![The New Draft window with the list of looms](images/new-draft-dialog.png)

The list starts with **generic** looms (for example *Generic jack loom, 4 shafts, 6 treadles*). These describe a typical loom of each kind. If your loom is not in the list, a generic one with the same number of shafts and treadles works well.

Thrums remembers the loom you chose last and uses it for your next new draft.

## Change the loom of a draft you already have

Choose **Draft > Change Loom...** (Ctrl+L), pick a loom, and click **Use This Loom**. You can also open the **Loom** section of the sidebar (click its heading) and click **Change...**.

![The Change Loom window with the list of looms and a description of the selected one](images/change-loom-dialog.png)

If the draft does not fit the new loom (for example, it uses 8 shafts and the new loom has 4), Thrums tells you exactly what does not fit before anything changes. You can always undo with **Ctrl+Z**.

## Set up your own loom

If none of the looms match, describe yours:

1. In **File > New Draft**, click **Custom Loom...**. (For an existing draft: **Draft > Edit Loom...**.)
2. Fill in what you know:
   - **Name**: anything you like, for example *My Glimåkra*.
   - **Type**: jack, counterbalance, countermarch, table loom, or dobby.
   - **Control**: **Treadles and tie-up** for a floor loom with treadles; **Liftplan** for a table loom or dobby, where you choose the shafts for each pick directly.
   - **Shed**: **Rising** if pressing a treadle lifts shafts (most jack looms); **Sinking** if it lowers them. In the tie-up, filled squares normally show what your loom does. If your drafting layout shows the other motion, Thrums labels the tie-up, for example **Filled = shaft rises** (see **[Which shafts does a filled square mean?](the-screen.md#which-shafts-does-a-filled-square-mean)**).
   - **Shafts** and **Treadles**: how many your loom has.
   - **Treadles per pick**: how many treadles you press at once. Most people use 1 or 2 (two feet).
   - **Weaving width**: optional, but if you fill it in, Thrums warns you when a draft is too wide for the loom.
3. Click **Save to My Looms** to keep this loom for future drafts, then **Use This Loom**.

Your saved looms appear in the loom list next time, under the name you gave them.

## Treadles or liftplan?

- A **floor loom** with treadles uses a **tie-up and treadling**: you tie shafts to treadles, then press treadles.
- A **table loom** (with levers) or a **dobby** uses a **liftplan**: for each pick, you choose the shafts directly. In Thrums, the liftplan grid takes the place of the treadling, and there is no tie-up.

Thrums can convert between the two when you change the loom.
