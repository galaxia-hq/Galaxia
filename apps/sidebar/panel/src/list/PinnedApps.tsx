import { Html } from "../page/PageNode";
import type { ListHost } from "./host";
import { PageMenu } from "./Menus";

export function PinAppsButton({ host }: { host: ListHost }) {
  if (host.snapshot || !host.pinMenu()) return null;
  return (
    <PageMenu
      host={host}
      trigger={{ className: "section-add", "data-pop": "pin-apps", title: "Pin apps", "aria-label": "Pin apps" }}
      menu={host.pinMenu}
      opening={host.closePops}
    >
      <Html node={host.icon("pin", 15)} />
    </PageMenu>
  );
}

export function PinnedApps({
  host,
}: {
  host: Pick<ListHost, "snapshot" | "pinnedApps" | "openPinnedApp" | "launcherMark">;
}) {
  if (host.snapshot) return null;
  const apps = host.pinnedApps();
  if (!apps.length) return null;
  return (
    <div className="pinned-apps" role="group" aria-label="Pinned apps">
      {apps.map(({ app, open }) => (
        <button
          key={app.name}
          className="pinned-app"
          type="button"
          title={app.label}
          aria-label={`Open ${app.label}`}
          data-open={open || undefined}
          onClick={(ev) => host.openPinnedApp(app, ev)}
        >
          <Html node={host.launcherMark(app)} />
        </button>
      ))}
    </div>
  );
}
