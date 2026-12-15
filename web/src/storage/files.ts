// Draft files on the device (MOBILE-SPEC section 7): the Origin Private File System,
// falling back to IndexedDB where it is missing.
import * as db from "./db";

const FOLDER = "drafts";

async function folder(): Promise<FileSystemDirectoryHandle | null> {
  try {
    if (!("storage" in navigator) || typeof navigator.storage.getDirectory !== "function")
      return null;
    const root = await navigator.storage.getDirectory();
    const dir = await root.getDirectoryHandle(FOLDER, { create: true });
    // Some browsers have the handle but cannot write from the page (Safari): test once.
    const probe = await dir.getFileHandle(".probe", { create: true });
    if (typeof probe.createWritable !== "function") return null;
    return dir;
  } catch {
    return null;
  }
}

let where: Promise<FileSystemDirectoryHandle | null> | null = null;
const opfs = () => (where ??= folder());

/** "opfs" or "indexeddb": where draft files are kept on this device. */
export async function backend(): Promise<"opfs" | "indexeddb"> {
  return (await opfs()) ? "opfs" : "indexeddb";
}

export async function writeFile(id: string, data: Uint8Array): Promise<void> {
  const dir = await opfs();
  if (!dir) {
    await db.put("files", data, id);
    return;
  }
  const handle = await dir.getFileHandle(id, { create: true });
  const writable = await handle.createWritable();
  await writable.write(data as Uint8Array<ArrayBuffer>);
  await writable.close();
}

export async function readFile(id: string): Promise<Uint8Array | null> {
  const dir = await opfs();
  if (!dir) return (await db.get<Uint8Array>("files", id)) ?? null;
  try {
    const file = await (await dir.getFileHandle(id)).getFile();
    return new Uint8Array(await file.arrayBuffer());
  } catch {
    return null;
  }
}

export async function deleteFile(id: string): Promise<void> {
  const dir = await opfs();
  if (!dir) {
    await db.remove("files", id);
    return;
  }
  try {
    await dir.removeEntry(id);
  } catch {
    // Already gone.
  }
}
