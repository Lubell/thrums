# Windows and macOS: known test failures

Thrums is released for Linux only. The Tests workflow (`.github/workflows/tests.yml`) also runs the Python tests on Windows and macOS, as "not yet supported" jobs that report failures without failing the workflow (DECISIONS 2026-12-15, M0). This is the list to work through when Windows and Mac support starts. Tick a line when its test passes there, and add any new failure the workflow reports.

Recorded from the run on `mobile-m0-groundwork` at commit 3f06d5b (2026-12-15): Windows 9 failures, macOS 14, out of about 1,500 tests.

## Both systems

- [ ] `tests/test_desktop.py::test_install_script`: `scripts/install-desktop.sh` is a Linux script (Windows: "not a valid Win32 application"; macOS: exit status 71).
- [ ] `tests/ui/test_novice_scenarios.py::test_the_scenarios_at_200_percent_scale`: the novice scenarios fail at 200% scale.

## Windows

- [ ] `tests/ui/test_interface_rules.py::test_click_targets_are_large_enough`: a checkbox is 23 px tall (the minimum is 24).
- [ ] `tests/ui/test_interface_rules.py::test_dialog_text_and_targets_are_large_enough[New Draft]`: a checkbox is 23 px tall.
- [ ] `tests/ui/test_interface_rules.py::test_dialog_text_and_targets_are_large_enough[Resize]`: a radio button is 23 px tall.
- [ ] `tests/ui/test_interface_rules.py::test_dialog_text_and_targets_are_large_enough[Export Image]`: a checkbox is 23 px tall.
- [ ] `tests/ui/test_interface_rules.py::test_dialog_text_and_targets_are_large_enough[Color Sequence]`: a radio button is 23 px tall.
- [ ] `tests/ui/test_interface_rules.py::test_dialog_text_and_targets_are_large_enough[New Yarn]`: a checkbox is 23 px tall.
- [ ] `tests/ui/test_persona_fixes.py::test_export_cards_shows_where_they_went`: the export note shows the path with forward slashes (`C:/Users/...`) instead of Windows backslashes.

## macOS

- [ ] `tests/ui/test_interface_rules.py::test_the_keyboard_alone_reaches_a_menu_item`: the keyboard does not reach a menu item (probably the Mac's own menu bar).
- [ ] `tests/ui/test_novice_scenarios.py::test_core_tasks_with_the_keyboard_alone`: the same, in the novice scenarios.
- [ ] `tests/ui/test_render.py::test_snapshot[twill-light-1x]`: 0.43% of pixels differ (0.20% allowed), probably font smoothing.
- [ ] `tests/ui/test_render.py::test_snapshot[twill-light-2x]`: 0.26% of pixels differ.
- [ ] `tests/ui/test_render.py::test_snapshot[twill-dark-1x]`: 0.40% of pixels differ.
- [ ] `tests/ui/test_render.py::test_snapshot[twill-dark-2x]`: 0.26% of pixels differ.
- [ ] `tests/ui/test_render.py::test_snapshot[twill-european-light-1x]`: 0.43% of pixels differ.
- [ ] `tests/ui/test_render.py::test_snapshot[fixture-liftplan-dark-1x]`: 0.22% of pixels differ.
- [ ] `tests/ui/test_render.py::test_snapshot[fixture-sinking-light-1x]`: 0.23% of pixels differ.
- [ ] `tests/ui/test_render.py::test_snapshot[styles-light-1x]`: 0.33% of pixels differ.
- [ ] `tests/ui/test_render.py::test_snapshot[color-light-1x]`: 0.47% of pixels differ.
- [ ] `tests/ui/test_render.py::test_snapshot[thread-light-1x]`: 0.47% of pixels differ.
