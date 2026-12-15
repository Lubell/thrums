// A memory snapshot of the Python interpreter, kept on the device (MOBILE-SPEC section
// 10, startup without Python). The first start saves the interpreter just after it is
// set up, before any package is loaded; later starts restore it instead of setting it
// up again, which is most of Pyodide's own start.
//
// The snapshot depends only on Pyodide's version, not on Thrums: Pyodide refuses one
// from another build, and a snapshot that cannot be restored is deleted and made again.
// Pyodide marks this interface as private: it is pinned with Pyodide's version, and
// tests/pyodide/snapshot.test.ts checks it whenever that changes.

const NAME = "thrums-python";
const STORE = "snapshots";

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(NAME, 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore(STORE);
    };
    request.onsuccess = () => {
      resolve(request.result);
    };
    request.onerror = () => {
      reject(request.error ?? new Error("IndexedDB could not open"));
    };
  });
}

function run<T>(mode: IDBTransactionMode, act: (store: IDBObjectStore) => IDBRequest): Promise<T> {
  return open().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const tx = db.transaction(STORE, mode);
        const request = act(tx.objectStore(STORE));
        tx.oncomplete = () => {
          db.close();
          resolve(request.result as T);
        };
        tx.onerror = tx.onabort = () => {
          db.close();
          reject(tx.error ?? new Error("IndexedDB transaction failed"));
        };
      }),
  );
}

/** The saved snapshot for this Pyodide version, or null (also when storage fails). */
export async function readSnapshot(version: string): Promise<Uint8Array | null> {
  try {
    const value = await run<unknown>("readonly", (s) => s.get(version));
    return value instanceof Blob ? new Uint8Array(await value.arrayBuffer()) : null;
  } catch {
    return null;
  }
}

export async function writeSnapshot(version: string, snapshot: Uint8Array): Promise<void> {
  try {
    // Only this version's snapshot is kept. A Blob, so IndexedDB stores it as a file
    // instead of copying 30 MB through the worker (which would hold up its calls).
    await run("readwrite", (s) => s.clear());
    const blob = new Blob([snapshot as Uint8Array<ArrayBuffer>]);
    await run("readwrite", (s) => s.put(blob, version));
  } catch {
    // No room, or no IndexedDB: the next start sets the interpreter up again.
  }
}

export async function deleteSnapshots(): Promise<void> {
  try {
    await run("readwrite", (s) => s.clear());
  } catch {
    // Nothing to delete.
  }
}
