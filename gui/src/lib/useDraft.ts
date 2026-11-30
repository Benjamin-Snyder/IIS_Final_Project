// The profile you're editing, saved automatically.
//
// Edits change a local copy (the "draft") at once, so the panel and the
// callouts update as you type. 400 ms after the last edit the whole profile
// is PUT to the engine, which validates it:
//   - valid: written to disk and hot-reloaded (every key released, nothing fires)
//   - invalid: 422 with {path, message} errors and NOTHING written; the panel
//     shows each error on the field that caused it
// Nothing is sent while a field is obviously unfinished (no keys picked yet,
// a key pressed in a macro and never released): see draft.ts, unfinished().
//
// After a save the engine announces the reload and the GUI refetches the
// profile; that copy replaces the draft only if you haven't edited since.

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { unfinished, type SaveError } from "./draft";
import { useProfile } from "./engine";
import type { ProfileJson } from "./types";

export const SAVE_DELAY_MS = 400;

export type SaveStatus =
  | { state: "idle" }
  | { state: "unfinished"; paths: string[] }
  | { state: "saving" }
  | { state: "saved" }
  | { state: "error"; errors: SaveError[]; sent: ProfileJson };

export interface Draft {
  file: string | null;
  profile: ProfileJson | null;
  loadError: string | null;
  status: SaveStatus;
  /** Change the profile; it saves itself shortly after. */
  update: (change: (p: ProfileJson) => ProfileJson) => void;
}

export function useDraft(activeFile: string | null, version: number): Draft {
  const loaded = useProfile(activeFile, version);
  const [draft, setDraft] = useState<{ file: string; profile: ProfileJson } | null>(null);
  const [status, setStatus] = useState<SaveStatus>({ state: "idle" });
  const current = useRef(draft);
  const edits = useRef(0); // edits made in this file
  const saved = useRef(0); // the edit count the engine has seen
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Take the engine's copy: always when the active file changes, otherwise
  // only if it has seen every edit (so a refetch never undoes your typing).
  useEffect(() => {
    if (!loaded.file || !loaded.profile) return;
    const switched = current.current?.file !== loaded.file;
    if (!switched && edits.current !== saved.current) return;
    if (switched) {
      if (timer.current) clearTimeout(timer.current);
      edits.current = saved.current = 0;
      setStatus({ state: "idle" });
    }
    current.current = { file: loaded.file, profile: loaded.profile };
    setDraft(current.current);
  }, [loaded.file, loaded.profile]);

  const save = useCallback(async () => {
    const d = current.current;
    if (!d) return;
    const pending = d.profile.mappings.flatMap((m) => unfinished(m));
    if (pending.length) {
      setStatus({ state: "unfinished", paths: pending });
      return;
    }
    const sending = edits.current;
    setStatus({ state: "saving" });
    try {
      await api(`/api/profiles/${encodeURIComponent(d.file)}`, { method: "PUT", body: d.profile });
      if (current.current?.file !== d.file) return;
      saved.current = Math.max(saved.current, sending);
      if (edits.current === sending) setStatus({ state: "saved" });
    } catch (e) {
      if (current.current?.file !== d.file || edits.current !== sending) return; // a newer save is on its way
      const errors =
        e instanceof ApiError && e.status === 422 && Array.isArray((e.body as { errors?: unknown })?.errors)
          ? (e.body as { errors: SaveError[] }).errors
          : [{ path: "", message: (e as Error).message }];
      setStatus({ state: "error", errors, sent: d.profile });
    }
  }, []);

  const update = useCallback(
    (change: (p: ProfileJson) => ProfileJson) => {
      const d = current.current;
      if (!d) return;
      current.current = { file: d.file, profile: change(d.profile) };
      edits.current += 1;
      setDraft(current.current);
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => void save(), SAVE_DELAY_MS);
    },
    [save],
  );

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  return {
    file: draft?.file ?? null,
    profile: draft?.profile ?? null,
    loadError: loaded.file === activeFile ? loaded.error : null,
    status,
    update,
  };
}
