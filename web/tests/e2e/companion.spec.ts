// The loom companion (MOBILE-SPEC section 6, stage M3): stepping, wraparound, treadle
// and liftplan drafts, both drafting layouts, keys and pedals, and the remembered place.
import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import {
  KEY_PACE_MS,
  OFFLINE,
  LIFTPLAN_WIF,
  addDraft,
  forgetPaint,
  pacedPress,
  painted,
  toLibrary,
} from "./helpers";
import { DRAFTS } from "./setup";

test.skip(OFFLINE, "skipped: no network (Pyodide's packages were not downloaded)");
// Step keys are pressed at a weaver's pace (see pacedPress), which takes a few seconds.
test.describe.configure({ timeout: 60_000 });

const POINT_TWILL = join(DRAFTS, "Point twill.thrums");
const SINKING_TWILL = join(DRAFTS, "Sinking twill.thrums");

const readout = (page: Page) => page.locator(".readout");
// Enter on the buttons, as a keyboard or pedal would, at a weaver's pace: presses in
// quick succession count as one (see the double tap and bounce tests).
const next = (page: Page) =>
  pacedPress(page, () => page.getByRole("button", { name: /^Next (pick|ends?)$/ }).press("Enter"));
const previous = (page: Page) =>
  pacedPress(page, () =>
    page.getByRole("button", { name: /^Previous (pick|ends?)$/ }).press("Enter"),
  );

async function weave(page: Page, file: string): Promise<void> {
  await addDraft(page, file);
  // The viewer's paint already set the painted marker, so wait for the companion's own.
  await forgetPaint(page);
  // On a phone on its side, Weave is in More.
  if (!(await page.getByRole("button", { name: "Weave at the loom" }).isVisible())) {
    await page.getByRole("button", { name: "More" }).click();
  }
  await page.getByRole("button", { name: "Weave at the loom" }).click();
  await expect(page.getByRole("button", { name: "Next pick" })).toBeVisible();
  await painted(page);
}

/** Point twill: treadles 1, 2, 3, 4 in turn; treadle t lifts shafts t and t+1 (4 and 1). */
const POINT_TWILL_PICKS = [
  ["Treadle 1", "Lift shafts 1 and 2"],
  ["Treadle 2", "Lift shafts 2 and 3"],
  ["Treadle 3", "Lift shafts 3 and 4"],
  ["Treadle 4", "Lift shafts 1 and 4"],
];

test("steps pick by pick, and goes round from the last pick to the first", async ({ page }) => {
  await page.goto("/");
  await weave(page, POINT_TWILL);
  await expect(readout(page)).toContainText("Pick 1 of 64");
  for (let pick = 1; pick <= 8; pick++) {
    const [treadle, shafts] = POINT_TWILL_PICKS[(pick - 1) % 4] ?? [];
    await expect(readout(page)).toContainText(`Pick ${String(pick)} of 64`);
    await expect(page.locator(".readout-big")).toHaveText(treadle ?? "");
    await expect(page.locator(".readout-small")).toHaveText(shafts ?? "");
    await next(page);
  }
  await expect(readout(page)).toContainText("Pick 1 of 4 in the repeat, repeat 3");
  await previous(page);
  await expect(readout(page)).toContainText("Pick 8 of 64");
  // Round the end of the draft, both ways.
  for (let i = 0; i < 8; i++) await previous(page);
  await expect(readout(page)).toContainText("Pick 64 of 64");
  await expect(readout(page)).toContainText("repeat 16");
  await next(page);
  await expect(readout(page)).toContainText("Pick 1 of 64");
});

test("a liftplan draft names the shafts to lift", async ({ page }) => {
  await page.goto("/");
  await weave(page, LIFTPLAN_WIF);
  await expect(page.locator(".readout-big")).toHaveText("Lift shaft 1");
  await expect(page.locator(".readout-small")).toHaveCount(0);
  await next(page);
  await expect(readout(page)).toContainText("Pick 2 of 2");
  await expect(page.locator(".readout-big")).toHaveText("Lift shaft 2");
  await next(page);
  await expect(readout(page)).toContainText("Pick 1 of 2");
});

test("a sinking-shed loom lowers its shafts", async ({ page }) => {
  await page.goto("/");
  await weave(page, SINKING_TWILL);
  await expect(page.locator(".readout-big")).toHaveText(/^Treadle/);
  await expect(page.locator(".readout-small")).toHaveText(/^Lower shafts? /);
});

test("threading names each end's shaft, one end or a group at a time", async ({ page }) => {
  await page.goto("/");
  await weave(page, POINT_TWILL);
  await page.getByRole("button", { name: "Threading", exact: true }).click();
  // Point twill threads 1, 2, 3, 4, 3, 2 and over again.
  const shafts = [1, 2, 3, 4, 3, 2, 1];
  for (let end = 1; end <= 7; end++) {
    await expect(readout(page)).toContainText(`End ${String(end)} of 48`);
    await expect(page.locator(".readout-big")).toHaveText(`Shaft ${String(shafts[end - 1])}`);
    await next(page);
  }
  await page.getByRole("button", { name: "More" }).click();
  await page.getByRole("button", { name: "4 ends" }).click();
  await page.getByRole("button", { name: "Close" }).click();
  // End 8 is in the group of ends 5 to 8.
  await expect(readout(page)).toContainText("Ends 5 to 8 of 48");
  await expect(page.locator(".readout-ends li")).toHaveText([
    "End 5 shaft 3",
    "End 6 shaft 2",
    "End 7 shaft 1",
    "End 8 shaft 2",
  ]);
  await next(page);
  await expect(readout(page)).toContainText("Ends 9 to 12 of 48");
  await previous(page);
  await previous(page);
  await expect(readout(page)).toContainText("Ends 1 to 4 of 48");
  await previous(page);
  await expect(readout(page)).toContainText("Ends 45 to 48 of 48");
  // Weaving keeps its own place.
  await page.getByRole("button", { name: "Weaving", exact: true }).click();
  await expect(readout(page)).toContainText("Pick 1 of 64");
});

test("the same picks and ends in the American and the European layout", async ({
  page,
  context,
}) => {
  test.setTimeout(120_000); // Python starts three times: once per page and layout
  await page.goto("/");
  await addDraft(page, POINT_TWILL);
  await toLibrary(page);
  const seen: string[][] = [];
  for (const layout of ["american", "european"]) {
    // A new page each time: a reload would come back to the companion.
    const p = await context.newPage();
    await p.goto("/");
    await p.evaluate((layout) => {
      localStorage.clear();
      localStorage.setItem("thrums.settings", JSON.stringify({ layout }));
    }, layout);
    await p.reload();
    await p.getByRole("button", { name: 'Weave "Point twill" at the loom' }).click();
    await painted(p);
    const texts: string[] = [];
    for (let i = 0; i < 6; i++) {
      texts.push(await readout(p).innerText());
      await next(p);
    }
    await p.getByRole("button", { name: "Threading", exact: true }).click();
    for (let i = 0; i < 6; i++) {
      texts.push(await readout(p).innerText());
      await next(p);
    }
    seen.push(texts);
    await p.close();
  }
  expect(seen[0]?.[0]).toContain("Pick 1 of 64");
  expect(seen[1]).toEqual(seen[0]);
});

test("keys and pedals step, and new keys can be added", async ({ page }) => {
  await page.goto("/");
  await weave(page, POINT_TWILL);
  // Next has the focus, so Space and Enter (as some pedals send) step forward too.
  await expect(page.getByRole("button", { name: "Next pick" })).toBeFocused();
  for (const key of ["PageDown", "ArrowRight", "ArrowDown", "Space", "Enter"]) {
    await pacedPress(page, () => page.locator("body").press(key));
  }
  await expect(readout(page)).toContainText("Pick 6 of 64");
  for (const key of ["PageUp", "ArrowLeft"]) {
    await pacedPress(page, () => page.locator("body").press(key));
  }
  await expect(readout(page)).toContainText("Pick 4 of 64");
  // With the canvas focused too: its own arrow keys pan, so the step keys win.
  await page.locator(".draft-canvas").focus();
  await pacedPress(page, () => page.keyboard.press("ArrowRight"));
  await expect(readout(page)).toContainText("Pick 5 of 64");
  // A pedal that sends B: added as a Next key in Settings.
  await page.getByRole("button", { name: "More" }).click();
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByRole("button", { name: "Add a key for next" }).click();
  await expect(page.getByText("Press the key or pedal now.")).toBeVisible();
  await page.keyboard.press("b");
  await expect(
    page.getByText("Next: Right arrow, Down arrow, Page Down, Space, Enter, B"),
  ).toBeVisible();
  await page.goBack();
  await painted(page);
  await page.keyboard.press("b");
  await expect(readout(page)).toContainText("Pick 6 of 64");
});

test("the place is remembered: after a reload, a closed tab, and from the library", async ({
  page,
  context,
}) => {
  await page.goto("/");
  await weave(page, POINT_TWILL);
  for (let i = 0; i < 4; i++) await next(page);
  await expect(readout(page)).toContainText("Pick 5 of 64");
  await page.reload();
  await painted(page);
  await expect(readout(page)).toContainText("Pick 5 of 64");
  // Closed at the loom: the draft opens in the companion again, at the same pick.
  await page.close();
  const again = await context.newPage();
  await again.goto("/");
  await again.locator(".entry-open").first().click();
  await painted(again);
  await expect(readout(again)).toContainText("Pick 5 of 64");
  // Left through Draft: it opens in the viewer, and Weave goes back to the same pick.
  await again.getByRole("button", { name: "Draft", exact: true }).click();
  await expect(again.getByRole("button", { name: "Whole draft" })).toBeVisible();
  await toLibrary(again);
  await again.locator(".entry-open").first().click();
  await painted(again);
  await expect(again.getByRole("button", { name: "Whole draft" })).toBeVisible();
  await toLibrary(again);
  await again.getByRole("button", { name: 'Weave "Point twill" at the loom' }).click();
  await painted(again);
  await expect(readout(again)).toContainText("Pick 5 of 64");
  // Start over asks first; Cancel keeps the place.
  await again.getByRole("button", { name: "More" }).click();
  await again.getByRole("button", { name: "Start over" }).click();
  await again.getByRole("button", { name: "Cancel" }).click();
  await expect(readout(again)).toContainText("Pick 5 of 64");
  await again.getByRole("button", { name: "Start over" }).click();
  await again
    .getByRole("group", { name: "More" })
    .getByRole("button", { name: "Start over" })
    .click();
  await expect(readout(again)).toContainText("Pick 1 of 64");
});

test("the screen stays on while the companion is open", async ({ page }) => {
  // Headless Chromium refuses wake locks, so a stand-in records what the app asks for.
  await page.addInitScript(() => {
    const log: string[] = [];
    (window as unknown as { wakeLog: string[] }).wakeLog = log;
    Object.defineProperty(navigator, "wakeLock", {
      value: {
        request: (type: string) => {
          log.push(`request ${type}`);
          const sentinel = new EventTarget() as EventTarget & { release: () => Promise<void> };
          sentinel.release = () => {
            log.push("release");
            sentinel.dispatchEvent(new Event("release"));
            return Promise.resolve();
          };
          (window as unknown as { wakeSentinel: typeof sentinel }).wakeSentinel = sentinel;
          return Promise.resolve(sentinel);
        },
      },
    });
  });
  await page.goto("/");
  await weave(page, POINT_TWILL);
  const log = () => page.evaluate(() => (window as unknown as { wakeLog: string[] }).wakeLog);
  await expect.poll(log).toEqual(["request screen"]);
  await page.getByRole("button", { name: "More" }).click();
  await expect(page.getByRole("group", { name: "More" })).toContainText(
    "The screen stays on while this is open.",
  );
  await page.getByRole("button", { name: "Close" }).click();
  // The browser lets the lock go when the page is hidden; coming back asks again.
  await page.evaluate(async () => {
    const w = window as unknown as { wakeSentinel: { release: () => Promise<void> } };
    await w.wakeSentinel.release();
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await expect.poll(log).toEqual(["request screen", "release", "request screen"]);
  await page.getByRole("button", { name: "Draft", exact: true }).click();
  await expect.poll(log).toEqual(["request screen", "release", "request screen", "release"]);
  await expect
    .poll(() => page.evaluate(() => document.documentElement.dataset.wakeLock ?? ""))
    .toBe("");
});

test("the end of each repeat is signaled when stepping past it", async ({ page }) => {
  await page.goto("/");
  await weave(page, POINT_TWILL);
  const ended = () => page.evaluate(() => document.documentElement.dataset.repeatEnded ?? "0");
  for (let i = 0; i < 3; i++) await next(page);
  expect(await ended()).toBe("0");
  await next(page);
  expect(await ended()).toBe("1");
  await expect(readout(page)).toContainText("Pick 1 of 4 in the repeat, repeat 2");
});

test("a phone on its side keeps the draft, the readout and big step buttons", async ({ page }) => {
  await page.setViewportSize({ width: 839, height: 360 });
  await page.goto("/");
  await weave(page, POINT_TWILL);
  const room = await page.evaluate(() => {
    const box = (s: string) => document.querySelector(s)?.getBoundingClientRect();
    return {
      canvas: box(".draft-canvas")?.height ?? 0,
      next: box(".button.step.primary")?.height ?? 0,
      wide: document.documentElement.scrollWidth - window.innerWidth,
      tall: document.documentElement.scrollHeight - window.innerHeight,
    };
  });
  expect(room.canvas).toBeGreaterThan(200);
  expect(room.next).toBeGreaterThanOrEqual(72);
  expect(room.wide).toBeLessThanOrEqual(0);
  expect(room.tall).toBeLessThanOrEqual(0);
});

test("the phone's back button and turning the phone keep the place", async ({ page }) => {
  await page.goto("/");
  await weave(page, POINT_TWILL);
  for (let i = 0; i < 2; i++) await next(page);
  // Turned on its side and back, mid-task.
  await page.setViewportSize({ width: 839, height: 360 });
  await expect(readout(page)).toContainText("Pick 3 of 64");
  await next(page);
  await page.setViewportSize({ width: 412, height: 839 });
  await expect(readout(page)).toContainText("Pick 4 of 64");
  // Back goes to the draft; Weave at the loom comes back to the same pick.
  await page.goBack();
  await expect(page.getByRole("button", { name: "Whole draft" })).toBeVisible();
  await page.getByRole("button", { name: "Weave at the loom" }).click();
  await expect(readout(page)).toContainText("Pick 4 of 64");
});

test("a shaky double tap on Next steps once, and does not zoom the page", async ({
  page,
  isMobile,
}) => {
  test.skip(!isMobile, "taps are on a phone");
  await page.goto("/");
  await weave(page, POINT_TWILL);
  const nextButton = page.getByRole("button", { name: "Next pick" });
  const previousButton = page.getByRole("button", { name: "Previous pick" });
  await nextButton.tap();
  await nextButton.tap();
  await expect(readout(page)).toContainText("Pick 2 of 64");
  expect(await page.evaluate(() => window.visualViewport?.scale ?? 1)).toBe(1);
  // A slip can be put right at once: Previous straight after Next counts.
  await previousButton.tap();
  await expect(readout(page)).toContainText("Pick 1 of 64");
  // Taps at a weaving pace all count.
  for (let i = 0; i < 3; i++) {
    await page.waitForTimeout(450);
    await nextButton.tap();
  }
  await expect(readout(page)).toContainText("Pick 4 of 64");
});

test("double clicks with a mouse step once", async ({ page, isMobile }) => {
  test.skip(isMobile, "a mouse");
  await page.goto("/");
  await weave(page, POINT_TWILL);
  await page.getByRole("button", { name: "Next pick" }).dblclick();
  await expect(readout(page)).toContainText("Pick 2 of 64");
});

test("a pedal that bounces steps once; presses at a weaving pace all count", async ({ page }) => {
  await page.goto("/");
  await weave(page, POINT_TWILL);
  // A bouncing pedal: the same key two or three times within a quarter of a second.
  const bounce = (key: string) =>
    page.evaluate((key) => {
      for (let i = 0; i < 3; i++) {
        window.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
      }
    }, key);
  await bounce("PageDown");
  await expect(readout(page)).toContainText("Pick 2 of 64");
  // Enter on the focused Next button bounces the same way.
  await page.waitForTimeout(KEY_PACE_MS);
  const nextButton = page.getByRole("button", { name: "Next pick" });
  await expect(nextButton).toBeFocused();
  // Enter and Space press a button with a click whose detail is 0.
  await page.evaluate(() => {
    for (let i = 0; i < 2; i++) {
      document.activeElement?.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 0 }));
    }
  });
  await expect(readout(page)).toContainText("Pick 3 of 64");
  // The other direction straight away counts: a slip put right at once.
  await bounce("PageUp");
  await expect(readout(page)).toContainText("Pick 2 of 64");
  // Presses a weaver makes, a little more than a quarter of a second apart, all count.
  for (let i = 0; i < 3; i++) await pacedPress(page, () => page.keyboard.press("PageDown"));
  await expect(readout(page)).toContainText("Pick 5 of 64");
  // The window is a quarter of a second and no more.
  await page.evaluate(async () => {
    const send = () =>
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "PageDown", bubbles: true }));
    await new Promise((r) => setTimeout(r, 300));
    send();
    await new Promise((r) => setTimeout(r, 270));
    send();
  });
  await expect(readout(page)).toContainText("Pick 7 of 64");
});

test("Settings opened at the loom goes back to the draft, at the same pick", async ({ page }) => {
  await page.goto("/");
  await weave(page, POINT_TWILL);
  await next(page);
  await page.getByRole("button", { name: "More" }).click();
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByRole("button", { name: "Larger", exact: true }).click();
  await page.getByRole("button", { name: "Draft", exact: true }).click();
  await expect(readout(page)).toContainText("Pick 2 of 64");
  // The step buttons' names say what they step.
  await expect(page.getByRole("button", { name: "Next pick" })).toHaveText("Next");
  await page.getByRole("button", { name: "Threading", exact: true }).click();
  await expect(page.getByRole("button", { name: "Previous end" })).toHaveText("Previous");
});

test("Weave floats over the draft standing up, sits in the top bar where there is room, and is in More on its side", async ({
  page,
  isMobile,
}) => {
  await page.goto("/");
  await addDraft(page, POINT_TWILL);
  const weaveButton = page.getByRole("button", { name: "Weave at the loom" });
  await expect(weaveButton).toHaveText("Weave");
  const where = isMobile ? ".weave-float" : "header.top-bar";
  await expect(
    page.locator(where).getByRole("button", { name: "Weave at the loom" }),
  ).toBeVisible();
  // Over the draft, above the overview row and clear of the title.
  if (isMobile) {
    const button = await weaveButton.boundingBox();
    const canvas = await page.locator(".draft-canvas").boundingBox();
    const overview = await page.locator(".overview-row").boundingBox();
    expect(button && canvas && overview).toBeTruthy();
    if (button && canvas && overview) {
      expect(button.y).toBeGreaterThanOrEqual(canvas.y);
      expect(button.y + button.height).toBeLessThanOrEqual(overview.y);
      expect(button.x + button.width).toBeLessThanOrEqual(canvas.x + canvas.width);
    }
  }
  await page.setViewportSize({ width: 839, height: 360 });
  await expect(weaveButton).toHaveCount(0);
  await page.getByRole("button", { name: "More" }).click();
  await weaveButton.click();
  await expect(readout(page)).toContainText("Pick 1 of 64");
});
