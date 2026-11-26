// The contribution points as the page draws them (protocol 1.4): what is offered at a menu point for what it is on --
// each app's [[menus]] entries there whose `when` holds of its facts -- the palette's commands, an actor's badges, the
// top bar's items; and a command the user picked, run (commands.run: the app's own process runs it, given only what it
// was picked on), its refusal said.
import { holds } from "@galaxia/protocol";
import { galaxia, layout } from "../../core/features";
import type { BadgeShown, Offered } from "../../core/features/contributions";
import { said } from "./said";
import { contributed } from "./store";

/** A command picked: run by its app, given `target`; a refusal said (the app's words) -> what it answered, or null. */
export async function run(app: string, command: string, target: Record<string, unknown>): Promise<unknown> {
  try {
    return await galaxia.system.commands.run(app, command, target as never);
  } catch (e) {
    const label = contributed().commands.find((c) => c.app === app)?.label || app;
    said(`${label}: ${String((e as Error).message || e)}`);
    return null;
  }
}

/** The commands offered at menu point `point` for what it is on (module doc). */
export function offeredAt(
  point: string,
  facts: (app: string) => Record<string, unknown>,
  target: Record<string, unknown>,
): Offered[] {
  const c = contributed();
  const out: Offered[] = [];
  for (const m of c.menus) {
    if (m.on !== point) continue;
    const cmd = c.commands.find((x) => x.app === m.app && x.name === m.command);
    if (!cmd || !holds(m.when, facts(m.app))) continue;
    out.push({
      app: cmd.app,
      label: cmd.label,
      command: cmd.name,
      title: cmd.title,
      icon: cmd.icon,
      run: () => run(cmd.app, cmd.name, { ...target, point }),
    });
  }
  return out;
}

/** Every command the palette lists (its manifest's `palette`), by its title -- and the page's own: the overlay's app
 * opened (1.4's slots: the layout's slots.ts). */
export function paletteCommands(): Offered[] {
  const over = layout.overlayApp?.();
  const own: Offered[] = over
    ? [
        {
          app: over.name,
          label: over.label,
          command: "",
          title: `Open ${over.label}`,
          icon: "",
          run: () => Promise.resolve(layout.openOverlay()),
        },
      ]
    : [];
  return own.concat(apps());
}
function apps(): Offered[] {
  return contributed()
    .commands.filter((c) => c.palette)
    .map((c) => ({
      app: c.app,
      label: c.label,
      command: c.name,
      title: c.title,
      icon: c.icon,
      run: () => run(c.app, c.name, { point: "palette" }),
    }));
}

/** The badges apps set on an actor. */
export function badgesOf(group: string, channel: string): BadgeShown[] {
  return contributed()
    .badges.filter((b) => b.group === group && b.channel === channel)
    .map(({ app, label, badge, title, icon, value, tip }) => ({ app, label, badge, title, icon, value, tip }));
}
