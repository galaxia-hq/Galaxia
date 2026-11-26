// (1.4) What apps add to an actor's row (the contribution point actor.row; the interface's README, "Contributions"),
// until the Sidebar is an app that draws it: "⋯", the commands they offer in its menu -- each run by its app, given the
// actor (its channel and group) alone -- and the badges they set on it, beside its face.
import * as Menu from "@radix-ui/react-dropdown-menu";
import { useState, type ReactNode } from "react";
import type { Offered } from "../../core/features/contributions";
import { Html } from "../../core/ui/PageNode";
import type { ListHost } from "./host";
import type { Actor, Gatherer } from "./types";

const stop = (ev: { stopPropagation(): void }) => ev.stopPropagation();

/** (1.4) "⋯": what apps offer in an actor's menu (the contribution point actor.row) -- none, no button. Each item the
 * app's command, run by its app, given the actor (its channel and group) alone. */
export function offeredButton(host: ListHost, g: Gatherer, a: Actor, status: string): ReactNode {
  const items = host.contributed(g, a, status);
  return items.length ? <OfferedMenu key="offered" host={host} items={items} name={a.channel} /> : null;
}
function OfferedMenu({ host, items, name }: { host: ListHost; items: Offered[]; name: string }) {
  const [open, setOpen] = useState(false);
  return (
    <Menu.Root modal={false} open={open} onOpenChange={setOpen}>
      <Menu.Trigger asChild>
        <button className="row-more" type="button" title="Apps' commands" aria-label="Apps' commands" onClick={stop}>
          <Html node={host.icon("more", 14)} />
        </button>
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content
          className="br-menu row-menu"
          aria-label={`Apps' commands for ${name}`}
          side="bottom"
          align="end"
          sideOffset={4}
          collisionPadding={8}
          style={{ position: "relative" }}
          onClick={stop}
          onContextMenu={stop}
          onDoubleClick={stop}
          onEscapeKeyDown={stop}
        >
          {items.map((it) => (
            <Menu.Item key={`${it.app} ${it.command}`} asChild onSelect={() => void it.run()}>
              <button type="button" data-app={it.app} data-command={it.command}>
                {host.contributionIcon(it.icon, 16) ? (
                  <Html node={host.contributionIcon(it.icon, 16)!} />
                ) : (
                  <span className="c-none" aria-hidden="true" />
                )}
                <span className="nm">{it.title}</span>
                <span className="at">{it.label}</span>
              </button>
            </Menu.Item>
          ))}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}
/** (1.4) The badges apps set on an actor, beside its face: each its value, what it is and its app on a pointer. */
export function Badges({ host, g, a }: { host: ListHost; g: Gatherer; a: Actor }) {
  const bs = host.badges(g, a);
  if (!bs.length) return null;
  return (
    <span className="c-badges">
      {bs.map((b) => (
        <span
          key={`${b.app} ${b.badge}`}
          className="c-badge"
          data-app={b.app}
          data-badge={b.badge}
          title={`${b.label} · ${b.title}${b.tip ? `\n${b.tip}` : ""}`}
        >
          {host.contributionIcon(b.icon, 11) ? <Html node={host.contributionIcon(b.icon, 11)!} /> : null}
          {b.value}
        </span>
      ))}
    </span>
  );
}
