// The library (MOBILE-SPEC section 7): the drafts on this device, newest opened first,
// with a small picture of the cloth. Add a .thrums or .wif file; open; delete.
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import type { Download } from "../bridge/client";
import type { DraftEntry, Library } from "../library";
import type { Convention } from "../library";
import { GettingReady } from "./GettingReady";

export interface Notice {
  text: string;
  problem: boolean;
}

export interface LibraryScreenProps {
  library: Library;
  convention: Convention;
  pythonReady: boolean;
  /** The first visit's download, while it lasts. */
  download: Download | null;
  notice: Notice | null;
  onNotice: (notice: Notice | null) => void;
  onOpen: (entry: DraftEntry) => void;
  /** Straight to the loom companion. */
  onWeave: (entry: DraftEntry) => void;
  onSettings: () => void;
}

function openedWhen(time: number): string {
  const days = Math.floor((Date.now() - time) / 86_400_000);
  if (days <= 0) return "Opened today";
  if (days === 1) return "Opened yesterday";
  return `Opened ${new Date(time).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}`;
}

function Thumbnail({ blob }: { blob: Blob | null }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!blob) return;
    const made = URL.createObjectURL(blob);
    setUrl(made);
    return () => {
      URL.revokeObjectURL(made);
    };
  }, [blob]);
  return url ? <img src={url} alt="" /> : <span class="no-thumbnail" aria-hidden="true" />;
}

export function LibraryScreen(props: LibraryScreenProps) {
  const {
    library,
    convention,
    pythonReady,
    download,
    notice,
    onNotice,
    onOpen,
    onWeave,
    onSettings,
  } = props;
  const [entries, setEntries] = useState<DraftEntry[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<DraftEntry | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);

  const refresh = async () => {
    setEntries(await library.list());
  };

  // For the performance budgets: when the library first shows its list.
  useEffect(() => {
    if (entries && performance.getEntriesByName("thrums:library-shown").length === 0) {
      performance.mark("thrums:library-shown");
    }
  }, [entries]);

  useEffect(() => {
    void refresh();
  }, [library]);

  // A layout effect, so the question is up in the same frame as the tap.
  useLayoutEffect(() => {
    if (deleting) dialog.current?.showModal();
    else dialog.current?.close();
  }, [deleting]);

  const add = async (file: File) => {
    performance.mark("thrums:add-started");
    onNotice(null);
    setBusy(
      pythonReady
        ? `Adding ${file.name}.`
        : `Adding ${file.name}. The first time, Thrums needs a moment to get ready.`,
    );
    const data = new Uint8Array(await file.arrayBuffer());
    const result = await library.importFile(file.name, data, convention);
    setBusy(null);
    if (!result.ok) {
      // The bridge's messages may start with the file's name; it is said once.
      const reason = result.message.startsWith(`${file.name}: `)
        ? result.message.slice(file.name.length + 2)
        : result.message;
      onNotice({ text: `Could not add ${file.name}. ${reason}`, problem: true });
      return;
    }
    const { entry, already } = result.value;
    onNotice({
      text: already
        ? `"${entry.title}" is already in the library.`
        : `Added "${entry.title}" to the library.`,
      problem: false,
    });
    // Adding a draft is for looking at it: it opens straight away.
    onOpen(entry);
  };

  const confirmDelete = async () => {
    const entry = deleting;
    setDeleting(null);
    if (!entry) return;
    await library.delete(entry);
    onNotice({ text: `Deleted "${entry.title}" from this device.`, problem: false });
    await refresh();
  };

  return (
    <div class="screen">
      <header class="top-bar">
        <h1 class="title">Thrums</h1>
        <button class="button" type="button" onClick={onSettings}>
          Settings
        </button>
      </header>
      <main class="content">
        {download && <GettingReady download={download} />}
        {notice && (
          <div
            class={notice.problem ? "notice problem" : "notice"}
            role={notice.problem ? "alert" : "status"}
          >
            <p>{notice.text}</p>
            <button
              class="button"
              type="button"
              onClick={() => {
                onNotice(null);
              }}
            >
              OK
            </button>
          </div>
        )}
        {busy && (
          <p role="status" class="secondary">
            {busy}
          </p>
        )}
        {entries?.length === 0 && (
          <p>No drafts yet. Add a .thrums or .wif file, and it is kept here on this device.</p>
        )}
        {entries && entries.length > 0 && (
          <ul class="entries" aria-label="Drafts on this device">
            {entries.map((entry) => (
              <li class="entry" key={entry.id}>
                <button
                  class="entry-open"
                  type="button"
                  onClick={() => {
                    onOpen(entry);
                  }}
                >
                  <Thumbnail blob={entry.thumbnail} />
                  <span class="entry-text">
                    <strong>{entry.title}</strong>
                    <span class="secondary">{entry.loom}</span>
                    <span class="secondary">
                      {`${String(entry.ends)} ends, ${String(entry.picks)} picks. ${openedWhen(entry.opened)}`}
                    </span>
                  </span>
                </button>
                <div class="entry-actions">
                  <button
                    class="button"
                    type="button"
                    aria-label={`Weave "${entry.title}" at the loom`}
                    onClick={() => {
                      onWeave(entry);
                    }}
                  >
                    Weave
                  </button>
                  <button
                    class="button danger"
                    type="button"
                    aria-label={`Delete "${entry.title}"`}
                    onClick={() => {
                      setDeleting(entry);
                    }}
                  >
                    Delete
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </main>
      <footer class="bottom-bar">
        <input
          ref={input}
          class="visually-hidden"
          type="file"
          accept=".thrums,.wif"
          aria-label="Choose a draft file"
          tabIndex={-1}
          onChange={(event) => {
            const file = event.currentTarget.files?.[0];
            event.currentTarget.value = "";
            if (file) void add(file);
          }}
        />
        <button
          class="button primary"
          type="button"
          disabled={busy !== null}
          onClick={() => input.current?.click()}
        >
          Add a draft
        </button>
      </footer>
      <dialog
        ref={dialog}
        aria-labelledby="delete-title"
        onClose={() => {
          setDeleting(null);
        }}
      >
        <h2 id="delete-title">Delete "{deleting?.title}"?</h2>
        <p>
          This removes it from Thrums on this device. Copies of the file elsewhere are not changed.
        </p>
        <div class="choices">
          <button
            class="button"
            type="button"
            onClick={() => {
              setDeleting(null);
            }}
          >
            Keep it
          </button>
          <button class="button danger" type="button" onClick={() => void confirmDelete()}>
            Delete
          </button>
        </div>
      </dialog>
    </div>
  );
}
