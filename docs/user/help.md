# When something goes wrong

## "I clicked something by mistake"

Press **Ctrl+Z** (or click the curved arrow on the left side of the window). Press it again to go back further. Everything can be undone, including changing the loom, resizing the draft and changing colors.

Changed your mind about undoing? **Ctrl+Shift+Z** (or the arrow below it) does it again.

## "Thrums won't let me click there"

When Thrums refuses a change you clicked, the square flashes and the status bar at the bottom of the window says why. When a menu command cannot do what you asked, a message titled **Nothing Was Changed** says why. Either way your draft stays as it was. Usually the draft would no longer fit your loom, for example:

- you clicked a shaft or treadle your loom does not have, or
- you tried to press more treadles at once than your loom allows.

If your loom really does have more shafts or treadles, update it with **Draft > Edit Loom...** (see **[Your loom](your-loom.md)**).

## "Nothing happens when I click the drawdown"

The drawdown is drawn for you from the threading, tie-up and treadling, so you change it by changing those. If you would rather draw the cloth directly and let Thrums work out the threading and treadling, choose **Draft > Draw Cloth**. **Draft > Edit Threads** switches back.

## "The cloth looks inside out"

Some drafts are written for looms where the treadles **lower** shafts (a sinking shed), others for looms where they **lift** them (a rising shed). The **Shed** line in the **Loom** section of the sidebar says which yours is. If the draft you are copying was written for the other kind, choose **Draft > Flip Shed**: the tie-up stays the same, and the loom switches between rising and sinking. To change your loom itself, use **Draft > Edit Loom...**.

If you see a label such as **Filled = shaft rises** by the tie-up, the filled squares do not mean what your loom does. See **[Which shafts does a filled square mean?](the-screen.md#which-shafts-does-a-filled-square-mean)**.

If the draft looks mirrored or upside down compared with a book, the book probably uses a different layout. Try **View > Drafting Layout > European** (or **American**). This changes only how the draft is shown.

## "I can't see the whole draft"

**View > Fit Draft in Window** (Ctrl+9). To make the draft bigger, hold **Ctrl** and turn the mouse wheel.

## "The text is too small to read"

Choose **View > Text Size > Large** or **View > Text Size > Larger**. Thrums remembers your choice.

## "There's a number next to Warnings"

Thrums noticed something worth checking, for example a long float or a draft wider than your loom. Click **Warnings** in the sidebar to read them. When there is only advice, such as a shaft the threading never uses, the heading says **Notes** instead. Neither stops you: you can still save and weave the draft.

## "Thrums closed and I lost my work"

Open Thrums again. If it had unsaved work, it offers to **Restore** it. See **[Saving, opening and sharing](files.md#if-thrums-or-your-computer-closes-unexpectedly)**.

If you saved but want the version from before your last save, look next to your draft for the same name ending in `.bak`.

## "Thrums won't start"

See the end of **[Install Thrums](install.md#if-something-goes-wrong)**.

## Getting help

Choose **Help > Send Feedback...**. Your email program opens a new email to the person who makes Thrums, already filled in with three questions (what you were trying to do, what happened, and what you expected) and with your Thrums version and Linux distribution. Answer the questions, read it over, and send it. Thrums itself sends nothing. If no email program opens, write to **jlubell@posteo.net**.

If you have a GitHub account, you can also open an issue at **[github.com/Lubell/thrums/issues](https://github.com/Lubell/thrums/issues)** (you need a free GitHub account). Please include:

- what you were trying to do,
- what happened instead,
- if Thrums showed a message, its exact words (a screenshot is perfect),
- if you can, the draft file.

If Thrums ever shows a message about an unexpected problem, it also writes a log file and tells you where it is. Attach that file; it helps a lot.
