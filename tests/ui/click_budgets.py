"""Click budgets for the core tasks (DECISIONS 2026-12-14): the most clicks, key presses
and answers a weaver needs, counted by tests/ui/novice.py. A change that makes a task
longer fails the novice scenarios; lower a budget when a task gets shorter, and raise
one only with the user's agreement.
"""

MOUSE = {
    "open a draft": 4,  # File, Open..., choose the file, Open
    "edit the threading": 1,  # click the cell
    "change a thread color": 3,  # open the Palette section, a color, the thread's color cell
    "save": 2,  # File, Save
    "save a new draft": 4,  # File, Save, type a name, Save
    "make a loom card": 3,  # File, Export Loom Cards..., Save
}

KEYBOARD = {
    "open a draft": 3,  # Ctrl+O, type the name, Enter
    "edit the threading": 3,  # an arrow key places the cursor, Up, Space
    "change a thread color": 5,  # ], then Tab to the warp colors (3), Space
    "save": 1,  # Ctrl+S
    "make a loom card": 3,  # Alt+F, C, Enter
}
