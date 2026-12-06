// The panel's unit tests' `galaxia`: @galaxia/kit/testing's FakeGalaxia as Settings' own -- its manifest's capabilities
// (../../app.toml's), first party, bound to its instance of group g -- each call answered by `answers` (a value, or
// fn(args) -> it; thrown: refused) or the fake's default, and kept (`fake.made(call)`).
import { FakeGalaxia } from "@galaxia/kit/testing";
import { setGalaxia, type PanelGalaxia } from "./galaxia";

export const CAPABILITIES = {
  config: true,
  manage_apps: true,
  machines: true,
  notifications: true,
  home: true,
  organize: true,
  layout: true,
  chat: true,
};

export function fakeGalaxia(answers: Record<string, unknown> = {}): FakeGalaxia {
  const fake = new FakeGalaxia({
    manifest: { name: "settings", label: "Settings", capabilities: CAPABILITIES },
    firstParty: true,
    instance: { app: "settings", label: "Settings", group: "", id: "s0000000000000001", title: "", folder: null },
    answers: answers as Record<string, unknown>,
  });
  setGalaxia(fake.galaxia as unknown as PanelGalaxia);
  return fake;
}
