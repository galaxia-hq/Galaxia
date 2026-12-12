// The Apps page's choices, in an app's details (AppsPage.tsx): a row of buttons, the one chosen pressed -- how it opens,
// what "+" does with it -- and each of its own settings (its manifest's [[settings]]: application_layer/server/
// app_settings.py), set as its type says.
import { chooseSetting } from "./store";
import { ChatStyleSetting } from "./ChatStyleSetting";
import type { AppSetting, CatalogApp } from "./types";

/** A choice of a row of buttons, the one chosen pressed. */
export function Choice<V extends string | boolean>({
  label,
  group,
  value,
  options,
  pick,
  className = "",
  note,
}: {
  label: string;
  group: string;
  value: V;
  options: [V, string, string?][];
  pick: (v: V) => void;
  className?: string;
  note?: string;
}) {
  return (
    <div className={`ap-opens${className}`}>
      <span className="ap-opens-l">{label}</span>
      <div className="ap-seg" role="group" aria-label={group}>
        {options.map(([v, words, title]) => (
          <button
            key={String(v)}
            type="button"
            className="ap-seg-b"
            aria-pressed={v === value}
            title={title}
            onClick={() => pick(v)}
          >
            {words}
          </button>
        ))}
      </div>
      {note ? <span className="ap-opens-note">{note}</span> : null}
    </div>
  );
}

/** One of an app's own settings (its manifest's [[settings]]), set here: on or off, one of its choices, or text (a
 * path on this computer) kept as the box is left or Enter is pressed. The app, and its open panels, are told. */
export function Setting({ app: a, setting: x }: { app: CatalogApp; setting: AppSetting }) {
  if (a.name === "chat" && x.name === "chat_style") return <ChatStyleSetting app={a} setting={x} />;
  if (a.name === "chat" && (x.name === "terminal_background_light" || x.name === "terminal_background_dark"))
    return null;
  const pick = (v: unknown) => void chooseSetting(a, x.name, v);
  const note = x.description || undefined;
  if (x.type === "boolean")
    return (
      <Choice
        label={x.label}
        group={`${a.label}: ${x.label}`}
        value={!!x.value}
        options={[
          [true, "On"],
          [false, "Off"],
        ]}
        pick={pick}
        note={note}
      />
    );
  if (x.type === "choice" && x.choices.length <= 5)
    return (
      <Choice
        label={x.label}
        group={`${a.label}: ${x.label}`}
        value={String(x.value ?? "")}
        options={x.choices.map((c) => [c, c])}
        pick={pick}
        note={note}
      />
    );
  return (
    <label className="ap-opens ap-setting">
      <span className="ap-opens-l">{x.label}</span>
      {x.type === "choice" ? (
        <select className="ap-input" value={String(x.value ?? "")} onChange={(e) => pick(e.currentTarget.value)}>
          {x.choices.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      ) : (
        <input
          key={String(x.value ?? "")}
          className={`ap-input${x.type === "path" ? " mono" : ""}`}
          defaultValue={String(x.value ?? "")}
          placeholder={x.type === "path" ? "A path on this computer" : ""}
          spellCheck={false}
          onBlur={(e) => pick(e.currentTarget.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") pick(e.currentTarget.value);
          }}
        />
      )}
      {note ? <span className="ap-opens-note">{note}</span> : null}
    </label>
  );
}
