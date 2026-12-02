// WHAT THE PAGE'S ONE REACT ROOT DRAWS (App.tsx draws it, and starts the page once it is drawn): the theme's provider
// (Theme.tsx), what it draws into the page's own parts (Live.tsx: the logo's title and menu; the parts themselves the
// build drew into index.html, Chrome.tsx), every panel's frame in its place (core/ui/FrameHost.tsx) and each mount a
// feature opened (core/ui/mounts.tsx).
import { FrameHost } from "../core/ui/FrameHost";
import { Mounts } from "../core/ui/mounts";
import { Live } from "./Live";
import { Theme } from "./Theme";

export function Page() {
  return (
    <Theme>
      <Live />
      <FrameHost />
      <Mounts />
    </Theme>
  );
}
