// The real catalog and example profile, generated from the engine's own code
// (see gui/README.md, "Tests"), so the GUI is tested against real data.
import catalogJson from "./fixtures/catalog.json";
import profileJson from "./fixtures/profile.json";
import type { Catalog, NodeTypeDef, ProfileJson } from "../lib/types";

export const catalog = catalogJson as unknown as Catalog;
export const profile = profileJson as unknown as ProfileJson;
export const nodeType = (name: string): NodeTypeDef => catalog.node_types.find((t) => t.name === name)!;
