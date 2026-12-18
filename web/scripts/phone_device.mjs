// A phone for scripts/persona_walkthrough.py --target phone: the built web app (vite
// preview) in Chromium as a Pixel 7, driven by touch. It reads one JSON command per line
// on stdin and answers each with one JSON line on stdout. Pixels are CSS pixels, the
// same in screenshots and in gestures.
//
//   {"cmd": "start", "file": "/path/to/draft.thrums"}   the draft the phone's file
//                                                       picker offers
//   {"cmd": "screenshot", "path": "...", "blur": 2.2}   blur > 1 shrinks, then enlarges
//   {"cmd": "tap" | "double_tap" | "long_press", "x": 0, "y": 0}
//   {"cmd": "swipe", "x": 0, "y": 0, "dx": 0, "dy": -300}   one finger
//   {"cmd": "pinch", "x": 0, "y": 0, "scale": 2}            two fingers, apart or together
//   {"cmd": "back"} | {"cmd": "rotate"} | {"cmd": "type", "text": "..."}
//   {"cmd": "state"} | {"cmd": "stop"}
//
// Run `npx vite build` first. Not part of check-web.
import { spawn } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { basename } from "node:path";
import { createInterface } from "node:readline";
import { chromium, devices } from "@playwright/test";

const PORT = 4191;
const ORIGIN = `http://127.0.0.1:${String(PORT)}`;
const PHONE = devices["Pixel 7"];

let server;
let browser;
let context;
let page;
let cdp;
let offered = "";
let picked = "";

async function waitForServer() {
  for (let i = 0; i < 60; i++) {
    try {
      await fetch(ORIGIN);
      return;
    } catch {
      await new Promise((r) => setTimeout(r, 500));
    }
  }
  throw new Error("the preview server did not start");
}

async function settle() {
  await page.waitForTimeout(150);
  await page.evaluate(
    () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  );
  await page.waitForTimeout(250);
}

async function touch(type, points) {
  await cdp.send("Input.dispatchTouchEvent", {
    type,
    touchPoints: points.map(([x, y], id) => ({ x, y, id })),
  });
}

async function gesture(from, to, steps = 10) {
  await touch("touchStart", from);
  for (let i = 1; i <= steps; i++) {
    const at = from.map(([x, y], k) => [
      x + ((to[k][0] - x) * i) / steps,
      y + ((to[k][1] - y) * i) / steps,
    ]);
    await touch("touchMove", at);
    await page.waitForTimeout(16);
  }
  await touch("touchEnd", []);
}

async function screenshot({ path, blur }) {
  const png = await page.screenshot({ scale: "css" });
  if (!(blur > 1)) {
    writeFileSync(path, png);
    return {};
  }
  // What small text looks like without the right glasses: shrink, then enlarge.
  const blurred = await page.evaluate(
    async ([data, factor]) => {
      const image = new Image();
      image.src = `data:image/png;base64,${data}`;
      await image.decode();
      const small = new OffscreenCanvas(
        Math.round(image.width / factor),
        Math.round(image.height / factor),
      );
      small.getContext("2d").drawImage(image, 0, 0, small.width, small.height);
      const big = new OffscreenCanvas(image.width, image.height);
      const g = big.getContext("2d");
      g.imageSmoothingQuality = "high";
      g.drawImage(small, 0, 0, big.width, big.height);
      const blob = await big.convertToBlob({ type: "image/png" });
      const bytes = new Uint8Array(await blob.arrayBuffer());
      let text = "";
      for (const b of bytes) text += String.fromCharCode(b);
      return btoa(text);
    },
    [png.toString("base64"), blur],
  );
  writeFileSync(path, Buffer.from(blurred, "base64"));
  return {};
}

async function state() {
  return page.evaluate(async () => {
    const titles = await new Promise((resolve) => {
      const open = indexedDB.open("thrums");
      open.onerror = () => resolve([]);
      open.onsuccess = () => {
        const db = open.result;
        if (!db.objectStoreNames.contains("drafts")) {
          db.close();
          resolve([]);
          return;
        }
        const all = db.transaction("drafts").objectStore("drafts").getAll();
        all.onsuccess = () => {
          db.close();
          resolve(all.result.map((d) => d.title));
        };
        all.onerror = () => resolve([]);
      };
    });
    const pressed = [...document.querySelectorAll('button[aria-pressed="true"]')].map(
      (b) => b.textContent?.trim() ?? "",
    );
    return {
      screen: history.state?.screen ?? "library",
      library: titles,
      settings: JSON.parse(localStorage.getItem("thrums.settings") ?? "{}"),
      pressed,
      heading: document.querySelector("h1")?.textContent?.trim() ?? "",
      dialog: document.querySelector("dialog[open]")?.textContent?.trim() ?? "",
      alert: document.querySelector('[role="alert"]')?.textContent?.trim() ?? "",
    };
  });
}

async function start({ file }) {
  offered = file;
  server = spawn(
    "node_modules/.bin/vite",
    ["preview", "--port", String(PORT), "--strictPort", "--host", "127.0.0.1"],
    { stdio: "ignore" },
  );
  await waitForServer();
  browser = await chromium.launch();
  context = await browser.newContext({ ...PHONE });
  page = await context.newPage();
  cdp = await context.newCDPSession(page);
  // The phone's file picker: the person picks the draft they were sent.
  page.on("filechooser", (chooser) => {
    picked = basename(offered);
    void chooser.setFiles({
      name: basename(offered),
      mimeType: "application/octet-stream",
      buffer: readFileSync(offered),
    });
  });
  await page.goto(ORIGIN);
  await page.waitForFunction(() => document.documentElement.dataset.python?.startsWith("ready"), {
    timeout: 120_000,
  });
  await settle();
  return {};
}

async function run(command) {
  picked = "";
  const { cmd } = command;
  if (cmd === "start") return start(command);
  if (cmd === "screenshot") return screenshot(command);
  if (cmd === "state") return state();
  if (cmd === "stop") {
    await browser?.close();
    server?.kill();
    return {};
  }
  const { x = 0, y = 0 } = command;
  if (cmd === "tap") await page.touchscreen.tap(x, y);
  else if (cmd === "double_tap") {
    await page.touchscreen.tap(x, y);
    await page.waitForTimeout(80);
    await page.touchscreen.tap(x, y);
  } else if (cmd === "long_press") {
    await touch("touchStart", [[x, y]]);
    await page.waitForTimeout(800);
    await touch("touchEnd", []);
  } else if (cmd === "swipe") {
    await gesture([[x, y]], [[x + (command.dx ?? 0), y + (command.dy ?? 0)]]);
  } else if (cmd === "pinch") {
    const r = 40;
    const s = Math.max(0.2, Math.min(5, command.scale ?? 2));
    await gesture(
      [
        [x - r, y],
        [x + r, y],
      ],
      [
        [x - r * s, y],
        [x + r * s, y],
      ],
    );
  } else if (cmd === "back") await page.goBack({ waitUntil: "commit" }).catch(() => undefined);
  else if (cmd === "rotate") {
    const { width, height } = page.viewportSize() ?? { width: 412, height: 839 };
    await page.setViewportSize({ width: height, height: width });
  } else if (cmd === "type") await page.keyboard.type(String(command.text ?? ""));
  else throw new Error(`unknown command ${String(cmd)}`);
  // Adding a draft runs Python; wait for it to finish before the next look.
  await page.waitForTimeout(picked ? 1500 : 0);
  if (picked) {
    await page
      .waitForFunction(
        () =>
          document.documentElement.dataset.draftPainted !== undefined ||
          document.querySelector('[role="alert"]') !== null,
        null,
        { timeout: 60_000 },
      )
      .catch(() => undefined);
  }
  await settle();
  return picked ? { picked } : {};
}

const lines = createInterface({ input: process.stdin });
for await (const line of lines) {
  if (!line.trim()) continue;
  let answer;
  try {
    answer = { ok: true, ...(await run(JSON.parse(line))) };
  } catch (error) {
    answer = { ok: false, error: String(error) };
  }
  process.stdout.write(`${JSON.stringify(answer)}\n`);
  if (JSON.parse(line).cmd === "stop") break;
}
process.exit(0);
