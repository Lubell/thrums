// A small promise wrapper around IndexedDB: the library's list of drafts and the cached
// views (MOBILE-SPEC sections 7 and 10). No library needed.

const NAME = "thrums";
const VERSION = 1;
export const STORES = ["drafts", "views", "files"] as const;
export type StoreName = (typeof STORES)[number];

let opening: Promise<IDBDatabase> | null = null;

export function openDb(): Promise<IDBDatabase> {
  opening ??= new Promise((resolve, reject) => {
    const request = indexedDB.open(NAME, VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains("drafts"))
        db.createObjectStore("drafts", { keyPath: "id" });
      if (!db.objectStoreNames.contains("views")) db.createObjectStore("views", { keyPath: "key" });
      // Draft files, where the Origin Private File System is missing.
      if (!db.objectStoreNames.contains("files")) db.createObjectStore("files");
    };
    request.onsuccess = () => {
      resolve(request.result);
    };
    request.onerror = () => {
      opening = null;
      reject(request.error ?? new Error("IndexedDB could not open"));
    };
  });
  return opening;
}

function done<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => {
      resolve(request.result);
    };
    request.onerror = () => {
      reject(request.error ?? new Error("IndexedDB request failed"));
    };
  });
}

async function store(name: StoreName, mode: IDBTransactionMode): Promise<IDBObjectStore> {
  return (await openDb()).transaction(name, mode).objectStore(name);
}

export async function get<T>(name: StoreName, key: IDBValidKey): Promise<T | undefined> {
  return (await done((await store(name, "readonly")).get(key))) as T | undefined;
}

export async function getAll<T>(name: StoreName): Promise<T[]> {
  return (await done((await store(name, "readonly")).getAll())) as T[];
}

export async function put(name: StoreName, value: unknown, key?: IDBValidKey): Promise<void> {
  await done((await store(name, "readwrite")).put(value, key));
}

export async function remove(name: StoreName, key: IDBValidKey | IDBKeyRange): Promise<void> {
  await done((await store(name, "readwrite")).delete(key));
}

export async function keys(name: StoreName): Promise<IDBValidKey[]> {
  return done((await store(name, "readonly")).getAllKeys());
}
