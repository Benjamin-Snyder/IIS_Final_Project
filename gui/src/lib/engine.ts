// React hooks that connect the GUI to the engine's local server.
//
// HOW THE GUI GETS THE CATALOG: GET /api/catalog returns every node type,
// control (label, symbol, kind), kind (range, unit, how it's mapped) and key
// name. It's fetched again after every resync (a snapshot), because settings
// such as default deadzones can change while the GUI is open. Nothing about
// nodes or keys is hardcoded in the GUI.

import { useEffect, useState } from "react";
import { api } from "./api";
import { EngineSocket } from "./socket";
import { store as defaultStore, type GridStore } from "./store";
import type { Catalog, ProfileJson } from "./types";

/** Open the live stream for the lifetime of the app. */
export function useEngineConnection(store: GridStore = defaultStore) {
  useEffect(() => {
    const socket = new EngineSocket(
      (ev) => store.apply(ev),
      (status) => store.setSocket(status),
    );
    socket.start();
    return () => socket.stop();
  }, [store]);
}

/** The catalog, refetched whenever `version` changes (every snapshot). */
export function useCatalog(version: number, store: GridStore = defaultStore): Catalog | null {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  useEffect(() => {
    if (version === 0) return;
    let cancelled = false;
    api<Catalog>("/api/catalog")
      .then((c) => {
        if (cancelled) return;
        store.setCatalog(c);
        setCatalog(c);
      })
      .catch(() => {
        /* the socket will reconnect and bump the version again */
      });
    return () => {
      cancelled = true;
    };
  }, [version, store]);
  return catalog;
}

export interface LoadedProfile {
  file: string | null; // the file this is (or failed to be) loaded from
  profile: ProfileJson | null;
  error: string | null;
}

/** The active profile's JSON, refetched when it's switched or saved. If it
 *  can't be read, `error` says why (shown on the stage). */
export function useProfile(file: string | null, version: number): LoadedProfile {
  const [state, setState] = useState<LoadedProfile>({ file: null, profile: null, error: null });
  useEffect(() => {
    if (!file) return;
    let cancelled = false;
    api<{ data: ProfileJson }>(`/api/profiles/${encodeURIComponent(file)}`)
      .then((r) => {
        if (!cancelled) setState({ file, profile: r.data, error: null });
      })
      .catch((e) => {
        if (!cancelled) setState({ file, profile: null, error: `Couldn't load ${file}: ${(e as Error).message}` });
      });
    return () => {
      cancelled = true;
    };
  }, [file, version]);
  return state;
}
