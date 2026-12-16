# A tour of the window

**Bigger text first.** If anything here is hard to read, choose **View > Text Size > Large** or **View > Text Size > Larger** (125% or 150%). The menus, the sidebar, the status bar and every window get bigger text, and Thrums remembers your choice next time. **View > Text Size > Normal** goes back.

![The Thrums window with numbered parts, explained below](images/tour.png)

1. **The menus.** Every command in Thrums is in one of these menus: **File**, **Edit**, **Draft**, **Transform**, **Tools**, **View** and **Help**. If you cannot find something, look here first.
2. **The threading.** Which shaft each warp end goes through. Each column is one end; each row is one shaft. The numbers above count the ends; the numbers on the left are the shafts.
3. **The tie-up.** Which shafts each treadle lifts. The numbers above are the treadles.
4. **The treadling.** Which treadle you press for each pick. Each row is one pick; the numbers on the right count the picks.
5. **The drawdown.** A picture of the cloth. Thrums draws it for you from the threading, tie-up and treadling. To change it, change those.
6. **The warp colors.** One small oval per warp end. Click them to paint the warp.
7. **The weft colors.** One small oval per pick. Click them to paint the weft.
8. **The sidebar.** Information about your draft, your loom, your colors and yarns, and any warnings or notes Thrums has for you. Click a heading to open or close its section.
9. **The tools.** The pencil (draw), the eraser, the eyedropper (pick up a color from the draft), and the dotted square (select an area). Below them: undo, redo, and the help button.

At the very bottom, the **status bar** shows your loom, the size of the draft, and the zoom. When Thrums cannot make a change you clicked in the grids, the square flashes and the status bar says why. When a menu command cannot do what you asked, a message titled **Nothing Was Changed** explains why, and your draft stays as it was.

## Which shafts does a filled square mean?

In the tie-up (or the liftplan), a filled square normally means what your loom does: on a rising-shed loom the shaft rises, on a sinking-shed loom it sinks. If you choose a drafting layout that speaks of the other motion, for example the American layout on a sinking-shed loom, Thrums shows a small label by the tie-up, such as **Filled = shaft rises**. Read it before you tie up your loom from the screen: on a sinking-shed loom, tie the shafts that are **not** filled.

## Moving around and zooming

| To do this | Do this |
|---|---|
| Zoom in or out | Hold **Ctrl** and turn the mouse wheel, or **View > Zoom In** and **Zoom Out** |
| See the whole draft | **View > Fit Draft in Window** (Ctrl+9) |
| Move around a big draft | Use the scroll bars, or hold the mouse wheel down and drag |

## The sidebar sections

**Draft** and **Loom** are open when Thrums starts. Click any heading to open or close its section. A closed **Draft** section still shows the title, such as **Draft - Point twill towel**.

- **Draft**: the title and the size of the draft, whether it uses a treadling or a liftplan, whether you are editing threads or drawing the cloth, and **File**: whether the draft is saved (for example *Saved as towel.thrums*, or *towel.thrums, with unsaved changes*). The size is underlined, like a link on a web page: click it (for example **36 ends, 30 picks**) to make the draft bigger or smaller.
- **Loom**: the loom this draft is for. **Change...** picks a different loom; **Edit...** adjusts this one. See **[Your loom](your-loom.md)**.
- **Cloth**: the sett (ends per centimeter or inch) and picks per centimeter or inch.
- **Yarns**: the yarns in this draft.
- **Quantities**: how much warp and weft yarn you need.
- **Palette**: the colors in this draft. See **[Colors](colors.md)**.
- **Analysis**: long floats and other things worth checking before you weave.
- **Warnings**: things Thrums noticed, such as a draft wider than your loom. The number in brackets tells you how many there are, for example **Warnings (2)**. When there is only advice, such as a shaft the threading never uses, the heading reads **Notes (1)** instead. Neither is an error: you can still save and weave the draft. **View > Show Warnings** (Ctrl+Shift+W) turns on or off the marks on the squares they are about.

To hide or show the whole sidebar, choose **View > Sidebar** (Ctrl+B).

## Make the draft bigger or smaller

Click the size in the **Draft** section of the sidebar, or choose **Draft > Resize Draft...** (Ctrl+R). Type the number of **Ends** and **Picks** you want. New ends and picks are added at the end of the draft.

When the draft grows, Thrums asks **What goes in the new ends and picks?**

- **Continue the pattern** (the usual choice): the threading, treadling and colors carry on as they repeat, so a twill stays a twill all the way across.
- **Leave them empty**: the new ends and picks are blank, ready for you to fill in.

One **Ctrl+Z** puts the draft back as it was.

## Repeat a pattern to the edge

**Transform > Fill to Edge...** copies one repeat of the threading (or treadling) across the rest of the draft. It opens with the repeat it found already filled in. Choose **Ends** or **Picks** under **Repeat**, check **First end** and **Last end** (or pick), and read the line below them, for example *Repeats ends 1 to 4 across the rest of the draft, so ends 5 to 12 become copies of them.* Then click **Fill**. If there is nothing to fill, the window says why instead, for example when the repeat already reaches the last end.

## Four ways to see the cloth

Choose one under **View > Drawdown**:

![The same draft shown three ways: black and white in dark and light, Color in the real yarn colors, and Thread with each thread drawn over and under](images/drawdown-modes.png)

- **Black and White Drawdown**: dark where the warp is on top, light where the weft is. Clearest for seeing the structure.
- **Color Drawdown** (Ctrl+K): the real warp and weft colors.
- **Thread Drawdown** (Ctrl+Shift+K): each thread drawn as a thread, going over and under.
- **Fabric Simulation** (Ctrl+Alt+K): like Thread, but with each thread as thick as its yarn, if you have chosen yarns and a sett.

## Day or evening

**View > Theme > Evening** gives a darker screen that is easier on the eyes at night. **View > Theme > Light** switches back.

## Every keyboard shortcut

Press **F1** (or the **?** button at the bottom left) to see them all, or choose **Help > Keyboard Shortcuts**. If the list is taller than the window, the arrow keys and the mouse wheel scroll it. Any other key closes it.

![The keyboard shortcuts list](images/shortcuts.png)
