// The viewer on a phone: the part buttons say which part is in focus, and only while it is.
import { expect, test } from "@playwright/test";
import { join } from "node:path";
import { OFFLINE, addDraft, DRAFT_V4, painted, toLibrary } from "./helpers";
import { DRAFTS } from "./setup";

test.skip(OFFLINE, "skipped: no network (Pyodide's packages were not downloaded)");

test("no part stays chosen once the view moves away from it", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "the part buttons are for phone portrait");
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  const parts = page.getByRole("group", { name: "Part of the draft" });
  const chosen = parts.locator('button[aria-pressed="true"]');
  await expect(chosen).toHaveText("Cloth");

  await parts.getByRole("button", { name: "Threading" }).click();
  await expect(chosen).toHaveText("Threading");
  await page.getByRole("button", { name: "Whole draft" }).click();
  await expect(chosen).toHaveCount(0);

  await parts.getByRole("button", { name: "Threading" }).click();
  await expect(chosen).toHaveText("Threading");
  // A drag on the draft moves away from the part too.
  const box = await page.locator(".draft-canvas").boundingBox();
  if (!box) throw new Error("no canvas");
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 60, box.y + box.height / 2 + 60, { steps: 5 });
  await page.mouse.up();
  await expect(chosen).toHaveCount(0);
});

// As the desktop's sidebar rule: growing the text never squeezes out what the screen is
// for. In portrait the draft (the main view, not counting the overview strip) keeps at
// least 60% of the screen height at every text size, also with the notation label.
const MIN_DRAFT_SHARE = 0.6;
const SINKING = join(DRAFTS, "Sinking twill.thrums");

for (const textSize of ["normal", "large", "larger"]) {
  test(`the draft keeps ${String(MIN_DRAFT_SHARE * 100)}% of the screen at ${textSize} text`, async ({
    page,
  }, info) => {
    test.skip(info.project.name !== "phone", "the rule is for phone portrait");
    await page.goto("/");
    await page.evaluate((textSize) => {
      localStorage.setItem("thrums.settings", JSON.stringify({ textSize }));
    }, textSize);
    await page.reload();
    for (const file of [DRAFT_V4, SINKING]) {
      await addDraft(page, file);
      const share = await page.evaluate(() => {
        const canvas = document.querySelector(".draft-canvas");
        if (!canvas) return 0;
        return canvas.getBoundingClientRect().height / window.innerHeight;
      });
      expect(share, `share of the screen for ${file} at ${textSize} text`).toBeGreaterThanOrEqual(
        MIN_DRAFT_SHARE,
      );
      // Nothing is pushed below the bottom edge.
      const overflow = await page.evaluate(
        () => document.documentElement.scrollHeight - window.innerHeight,
      );
      expect(overflow).toBeLessThanOrEqual(0);
      await toLibrary(page);
    }
  });
}

// A phone on its side: one bar, at the bottom, so the draft keeps the screen's height.
const LANDSCAPE = { width: 839, height: 360 };

for (const textSize of ["normal", "large", "larger"]) {
  test(`on its side, the draft keeps ${String(MIN_DRAFT_SHARE * 100)}% of the screen at ${textSize} text`, async ({
    page,
  }) => {
    await page.setViewportSize(LANDSCAPE);
    await page.goto("/");
    await page.evaluate((textSize) => {
      localStorage.setItem("thrums.settings", JSON.stringify({ textSize }));
    }, textSize);
    await page.reload();
    for (const file of [DRAFT_V4, SINKING]) {
      await addDraft(page, file);
      const room = await page.evaluate(() => {
        const canvas = document.querySelector(".draft-canvas")?.getBoundingClientRect();
        const bar = document.querySelector(".viewer-bar")?.getBoundingClientRect();
        const title = document.querySelector(".viewer-bar .title")?.getBoundingClientRect();
        const actions = document.querySelector(".viewer-bar .actions")?.getBoundingClientRect();
        return {
          share: (canvas?.height ?? 0) / window.innerHeight,
          header: document.querySelector("header") !== null,
          barBottom: bar?.bottom ?? 0,
          titleRight: title?.right ?? 0,
          actionsLeft: actions?.left ?? 0,
          wide: document.documentElement.scrollWidth - window.innerWidth,
          tall: document.documentElement.scrollHeight - window.innerHeight,
        };
      });
      expect(
        room.share,
        `share of the screen for ${file} at ${textSize} text`,
      ).toBeGreaterThanOrEqual(MIN_DRAFT_SHARE);
      expect(room.header, "no bar at the top").toBe(false);
      expect(room.barBottom).toBeCloseTo(LANDSCAPE.height, 0);
      // The title never runs under the buttons, and nothing runs off the screen.
      expect(room.titleRight).toBeLessThanOrEqual(room.actionsLeft);
      expect(room.wide).toBeLessThanOrEqual(0);
      expect(room.tall).toBeLessThanOrEqual(0);
      await toLibrary(page);
    }
  });
}

test("the title is centered between Library and More, which sit as far from the edges", async ({
  page,
}) => {
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  const place = await page.evaluate(() => {
    const box = (selector: string) => document.querySelector(selector)?.getBoundingClientRect();
    const buttons = [...document.querySelectorAll("header .button")].map((b) =>
      b.getBoundingClientRect(),
    );
    const title = box("header .title");
    const range = document.createRange();
    const h1 = document.querySelector("header .title");
    if (h1) range.selectNodeContents(h1);
    const text = range.getBoundingClientRect();
    return {
      width: document.documentElement.clientWidth,
      library: buttons[0]?.left ?? -1,
      more: buttons[buttons.length - 1]?.right ?? -1,
      // Each button as wide as its label, not stretched to fill its side.
      stretched: [...document.querySelectorAll<HTMLElement>("header .button")].some((b) => {
        const width = b.getBoundingClientRect().width;
        const own = b.cloneNode(true) as HTMLElement;
        own.style.position = "absolute";
        document.body.append(own);
        const natural = own.getBoundingClientRect().width;
        own.remove();
        return width > natural + 1;
      }),
      textMiddle: text.left + text.width / 2,
      fits: (title?.width ?? 0) >= text.width,
    };
  });
  expect(place.library).toBeCloseTo(place.width - place.more, 0);
  expect(place.stretched).toBe(false);
  expect(place.fits).toBe(true);
  expect(Math.abs(place.textMiddle - place.width / 2)).toBeLessThanOrEqual(1);
});

test("the part buttons fit across a phone, with no scroll bar over them", async ({
  page,
}, info) => {
  test.skip(info.project.name !== "phone", "the part buttons are for phone portrait");
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  const tabs = await page.evaluate(() => {
    const row = document.querySelector(".tabs");
    if (!(row instanceof HTMLElement)) return null;
    return {
      overflow: row.scrollWidth - row.clientWidth,
      scrollbar: getComputedStyle(row).scrollbarWidth,
    };
  });
  expect(tabs).toEqual({ overflow: 0, scrollbar: "none" });
});

test("a draft with colors noted opens in Color; one in the starting colors, as last chosen", async ({
  page,
}) => {
  const pressed = (name: string) =>
    expect(page.getByRole("button", { name, exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.goto("/");
  await addDraft(page, join(DRAFTS, "Point twill.thrums"));
  await pressed("Color");
  await page.getByRole("button", { name: "Black and white", exact: true }).click();
  await toLibrary(page);
  // The format fixture is in the starting colors: the last choice.
  await addDraft(page, DRAFT_V4);
  await pressed("Black and white");
  await page.getByRole("button", { name: "Thread", exact: true }).click();
  await toLibrary(page);
  await page.locator(".entry-open").filter({ hasText: "Point twill" }).click();
  await painted(page);
  await pressed("Color");
  await toLibrary(page);
  await page.locator(".entry-open").filter({ hasText: "Format fixture" }).click();
  await painted(page);
  await pressed("Thread");
});

test("More has Settings, and back comes back to the draft", async ({ page }) => {
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  await page.getByRole("button", { name: "More" }).click();
  await page.getByRole("group", { name: "More" }).getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("button", { name: "Larger" })).toBeVisible();
  await page.goBack();
  await painted(page);
  await expect(page.getByRole("heading", { name: "Format fixture" })).toBeVisible();
});

for (const textSize of ["normal", "larger"]) {
  test(`on its side at ${textSize} text, the drawdown choices are three buttons where they fit, one with a menu where they don't`, async ({
    page,
  }) => {
    await page.setViewportSize(LANDSCAPE);
    await page.goto("/");
    await page.evaluate((textSize) => {
      localStorage.setItem("thrums.settings", JSON.stringify({ textSize }));
    }, textSize);
    await page.reload();
    await addDraft(page, DRAFT_V4);
    const bar = page.locator(".viewer-bar");
    const one = bar.getByRole("button", { name: /^Drawdown: / });
    if (textSize === "normal") {
      await expect(one).toHaveCount(0);
      await expect(bar.getByRole("button", { name: "Thread", exact: true })).toBeVisible();
    } else {
      await expect(one).toHaveText("Black and white");
      await one.click();
      await page
        .getByRole("group", { name: "Drawdown" })
        .getByRole("button", { name: "Thread" })
        .click();
      await expect(one).toHaveText("Thread");
      await expect(one).toHaveAttribute("aria-expanded", "false");
      await expect(page.locator("#viewer-style")).toHaveCount(0);
    }
    // Nothing is cut off at the edges of the bar.
    const overflow = await page.evaluate(() => {
      const actions = document.querySelector(".viewer-bar .actions:not(.measure)");
      return actions ? actions.scrollWidth - actions.clientWidth : -1;
    });
    expect(overflow).toBe(0);
  });
}

test("in Evening, Black and white shows raised warp dark, as Color does in the starting colors", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  await addDraft(page, DRAFT_V4);
  // Whether each pixel of the canvas is dark, after two frames for the paint to land.
  // The first picture stays in the page, and only the counts come back.
  const darkness = async (mode: string, compare: boolean) => {
    await page.getByRole("button", { name: mode, exact: true }).click();
    return page.evaluate(async (compare) => {
      for (let i = 0; i < 2; i++) await new Promise((r) => requestAnimationFrame(r));
      const canvas = document.querySelector<HTMLCanvasElement>(".draft-canvas");
      const ctx = canvas?.getContext("2d");
      if (!canvas || !ctx) return { pixels: 0, flipped: 0 };
      const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
      const middle = 3 * 128;
      const dark = new Uint8Array(data.length / 4);
      for (let i = 0; i < dark.length; i++) {
        dark[i] =
          (data[i * 4] ?? 0) + (data[i * 4 + 1] ?? 0) + (data[i * 4 + 2] ?? 0) < middle ? 1 : 0;
      }
      const w = window as unknown as { firstDark?: Uint8Array };
      let flipped = 0;
      if (compare && w.firstDark) {
        for (let i = 0; i < dark.length; i++) if (dark[i] !== w.firstDark[i]) flipped++;
      } else w.firstDark = dark;
      return { pixels: dark.length, flipped };
    }, compare);
  };
  const ink = await darkness("Black and white", false);
  const color = await darkness("Color", true);
  // Light stays light and dark stays dark: only rules differ, not whole cells (with the
  // cloth in the theme's cream ink, every cell of the cloth would turn over).
  expect(ink.pixels).toBeGreaterThan(0);
  expect(color.pixels).toBe(ink.pixels);
  const flipped = color.flipped;
  const total = ink.pixels;
  expect(flipped / total).toBeLessThan(0.005);
});
