// Serves the built app (dist/) over the reference profile's network (MOBILE-SPEC section
// 10): every response waits the profile's latency, and all responses share its download
// bandwidth, like one phone on one connection.
//
// Chrome's own network throttling does not reach the Python worker's fetches, so the
// throttling happens here, for every request.
//
//   node tests/perf/serve.mjs PORT
import { readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = fileURLToPath(new URL(".", import.meta.url));
const ROOT = resolve(HERE, "../../dist");
const { network } = JSON.parse(
  readFileSync(resolve(HERE, "../../perf.config.json"), "utf8"),
).profile;
const PORT = Number(process.argv[2] ?? "4180");

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".mjs": "text/javascript",
  ".css": "text/css",
  ".json": "application/json",
  ".wasm": "application/wasm",
  ".woff2": "font/woff2",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".txt": "text/plain; charset=utf-8",
  ".map": "application/json",
};

// One shared link: a queue of chunks sent at the profile's download rate.
const CHUNK = 16 * 1024;
const queue = [];
let sending = false;
function send(write, done) {
  queue.push({ write, done });
  if (!sending) void pump();
}
async function pump() {
  sending = true;
  while (queue.length > 0) {
    const item = queue.shift();
    const chunk = item.write();
    if (chunk === null) {
      item.done();
      continue;
    }
    await new Promise((r) => setTimeout(r, (chunk / network.downloadBytesPerSecond) * 1000));
    queue.push(item);
  }
  sending = false;
}

function etagOf(stat) {
  return `"${stat.size.toString(16)}-${Math.floor(stat.mtimeMs).toString(16)}"`;
}

createServer((request, response) => {
  setTimeout(() => {
    const url = new URL(request.url ?? "/", "http://localhost");
    let path = normalize(join(ROOT, decodeURIComponent(url.pathname)));
    if (!path.startsWith(ROOT)) {
      response.writeHead(403).end();
      return;
    }
    let stat;
    try {
      stat = statSync(path);
      if (stat.isDirectory()) {
        path = join(path, "index.html");
        stat = statSync(path);
      }
    } catch {
      response.writeHead(404).end();
      return;
    }
    const etag = etagOf(stat);
    if (process.env.PERF_LOG)
      console.error(
        `${request.url ?? ""} inm=${request.headers["if-none-match"] ?? "-"} cc=${request.headers["cache-control"] ?? "-"}`,
      );
    // Built files with a content hash in their names never change; others are checked.
    const hashed = /[-.][A-Za-z0-9_-]{8,}\.(js|css|wasm|woff2|png)$/.test(path);
    const headers = {
      "Content-Type": TYPES[extname(path)] ?? "application/octet-stream",
      "Cache-Control": hashed ? "public, max-age=31536000, immutable" : "no-cache",
      ETag: etag,
    };
    if (request.headers["if-none-match"] === etag) {
      response.writeHead(304, headers).end();
      return;
    }
    response.writeHead(200, { ...headers, "Content-Length": String(stat.size) });
    if (request.method === "HEAD") {
      response.end();
      return;
    }
    const body = readFileSync(path);
    let offset = 0;
    send(
      () => {
        if (offset >= body.length) return null;
        const chunk = body.subarray(offset, offset + CHUNK);
        offset += chunk.length;
        response.write(chunk);
        return chunk.length;
      },
      () => response.end(),
    );
  }, network.latencyMs);
}).listen(PORT, "127.0.0.1", () => {
  console.log(`perf server on http://127.0.0.1:${String(PORT)} (${network.name})`);
});
