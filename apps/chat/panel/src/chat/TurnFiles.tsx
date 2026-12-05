// A turn's files and commands, shown in the conversation itself (files.py's `files`, fetched for the turn on demand:
// files.ts): its files under its message, as one tree, once a click on the message shows them -- the kinds of file
// switched in their legend, a file clicked opening it beside the conversation; its commands among its messages, each a
// line saying how it went (the switch "Commands" on top of the conversation), opened to the files it touched, its call
// and its output. The latest turn's are the files feed's own (fetched again as the turns move on); an earlier turn's
// fetched once, when first shown: it is over.
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { full, plural } from "@galaxia/ui/format";
import { StrokeIcon } from "@galaxia/ui/Icon";
import { useChat } from "./context";
import { filesClient, filesKey, keptFiles, loadFiles, type FilesOf } from "./files";
import { CallLabel, CallView } from "./side/CallView";
import { Changed, FILE_KINDS, GitMark, KindMark } from "./side/marks";
import { shownFiles } from "./side/Side";
import { useSideOf } from "./side/store";
import { Tree } from "./side/Tree";
import { foldsOf } from "./store";
import type { ChatFeed, Command, FilesData, Reply } from "./types";
import { turnsOf } from "./view";

/** Which files are turn `n`'s: the latest's the files feed's (`turn` null), an earlier one's by its number and row. */
export function filesOfTurn(feed: Pick<ChatFeed, "key" | "gatherer" | "cwd" | "view" | "data">, n: number): FilesOf {
  const turns = turnsOf(feed as ChatFeed),
    latest = n >= turns.length - 1;
  return {
    gatherer: feed.gatherer,
    channel: feed.key.slice(feed.gatherer.length + 1),
    turn: latest ? null : n,
    row: latest ? null : (turns[n]?.row_id ?? null),
    cwd: feed.cwd,
  };
}

/** Turn `n`'s files and commands, as kept -- the latest's, the page's until they are (as ChatMain.tsx's useFiles) --
 * fetched once `on` if none are (drawn again as they come); and whether that fetch failed. */
export function useTurnFiles(feed: ChatFeed, n: number | null, on: boolean): { d: FilesData | null; failed: boolean } {
  const which = n === null ? null : filesOfTurn(feed, n);
  const id = which ? filesKey(which) : (["files", "none"] as const);
  const d =
    useQuery<FilesData | null>(
      {
        queryKey: id,
        queryFn: () => (which ? (keptFiles(which) ?? null) : null),
        enabled: false, // fetched below, as files.ts's loadFiles says: this reads what it kept
      },
      filesClient,
    ).data ?? null;
  const page = which && which.turn === null && feed.picked === null ? feed.data : null;
  const [failed, setFailed] = useState<string | null>(null);
  const key = id.join("\u0000");
  useEffect(() => {
    if (!on || !which || keptFiles(which) || page) return;
    let gone = false;
    loadFiles(which).then(
      () => (gone ? undefined : setFailed(null)),
      () => (gone ? undefined : setFailed(key)),
    );
    return () => {
      gone = true;
    };
    // (`which` is made anew each draw: its key says when it is another)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [on, key, !page]);
  return { d: d ?? page, failed: failed === key };
}

/** A turn's files, under its message: their count, the kinds of file switched on and off, the files in temporary
 * folders and git's shown or not; the files as a tree, one clicked opened beside the conversation (again: closed); a
 * button folding them away. */
export function TurnFiles({ n, d, failed, live }: { n: number; d: FilesData | null; failed: boolean; live: boolean }) {
  const { feed, folds, host } = useChat();
  const side = useSideOf(feed.key);
  const { hiddenKinds, showTmp, showGit, switchKind, setTmp, setGit } = side;
  const close = (
    <button
      type="button"
      className="fl-files-x"
      title="Fold this turn's files"
      aria-label="Fold this turn's files"
      onClick={() => foldsOf(feed.key).getState().showFiles(n, false)}
    >
      <StrokeIcon d={host.icons.x} size={13} />
    </button>
  );
  if (!d)
    return (
      <div className="fl-files" id={`fl-files-${n}`}>
        <div className="fl-files-h">
          <span className="fv-note">{failed ? "Couldn't load this turn's files." : "Loading files…"}</span>
          {close}
        </div>
      </div>
    );
  const cwd = (feed.info.cwd || "").replace(/\/$/, ""),
    home = (d.home || "").replace(/\/$/, "");
  const { files, kindHidden, gitHidden, tmpFiles, gitFiles } = shownFiles(d.files, hiddenKinds, showTmp, showGit);
  const sel = folds.sel && folds.sel.n === n ? (files.find((f) => f.path === folds.sel!.path) ?? null) : null;
  const pick = (path: string | null) =>
    foldsOf(feed.key)
      .getState()
      .pick(path === null ? null : { n, path });
  return (
    <div className="fl-files" id={`fl-files-${n}`}>
      <div className="fl-files-h">
        <span className="n">{files.length ? plural(files.length, "file") : "No files"}</span>
        {/* the kinds' switches, for files to switch: none for a turn that touched none */}
        {d.files.length ? (
          <span className="fl-legend fl-kinds">
            {Object.entries(FILE_KINDS).map(([k, [name]]) => {
              const on = !hiddenKinds.has(k);
              return (
                <button
                  key={k}
                  type="button"
                  className={"kind" + (on ? "" : " off")}
                  aria-pressed={on ? "true" : "false"}
                  title={`${on ? "Hide" : "Show"} ${name} files`}
                  onClick={() => switchKind(k)}
                >
                  <KindMark kind={k} size={12} title="" />
                  {name}
                </button>
              );
            })}
            {gitFiles ? (
              <button
                type="button"
                className={"kind" + (showGit ? "" : " off")}
                aria-pressed={showGit ? "true" : "false"}
                title={`${showGit ? "Hide" : "Show"} ${plural(gitFiles, "file")} changed by git (pulls, merges, checkouts)`}
                onClick={() => setGit(!showGit)}
              >
                <KindMark kind="git" size={12} title="" />
                {`by git (${full(gitFiles)})`}
              </button>
            ) : null}
            {tmpFiles ? (
              <label className="tmp" title="Show files in temporary folders (/tmp, $TMPDIR)">
                <input type="checkbox" checked={showTmp} onChange={(ev) => setTmp(ev.currentTarget.checked)} />
                {`tmp (${tmpFiles})`}
              </label>
            ) : null}
          </span>
        ) : null}
        {close}
      </div>
      {files.length ? (
        <div className="fl-files-tree" data-keep={`files-tree-${n}`}>
          <Tree
            files={files}
            cwd={cwd}
            home={home}
            sel={sel}
            showGit={showGit}
            folded={folds.dirs}
            harnesses={feed.home?.harness_info || {}}
            pick={pick}
            fold={(p) => foldsOf(feed.key).getState().foldDir(p)}
          />
        </div>
      ) : (
        <div className="fv-note">
          {kindHidden
            ? `Only ${plural(kindHidden, "file")} of the kinds turned off above.`
            : gitHidden
              ? `Only ${plural(gitHidden, "file")} git changed.`
              : tmpFiles
                ? `Only ${plural(tmpFiles, "file")} in temporary folders.`
                : live
                  ? "No files yet in this turn."
                  : "The agent touched no files in this turn."}
        </div>
      )}
    </div>
  );
}

/** A step of a turn, in the order it came: one of its replies (by its index among them), or one of its commands. */
export type Step = { r: Reply; i: number } | { c: Command; ci: number };

/** A turn's replies shown, among its commands: each reply after as many commands as its `after` says, the commands
 * after the last reply at the end. `cmds` null: no commands among them. */
export function stepsOf(replies: [Reply, number][], cmds: readonly Command[] | null): Step[] {
  const out: Step[] = [];
  let ci = 0;
  for (const [r, i] of replies) {
    if (cmds) {
      const upto = Math.min(typeof r.after === "number" ? r.after : ci, cmds.length);
      while (ci < upto) out.push({ c: cmds[ci], ci: ci++ });
    }
    out.push({ r, i });
  }
  if (cmds) while (ci < cmds.length) out.push({ c: cmds[ci], ci: ci++ });
  return out;
}

/** A command among a turn's messages: how it went and what it was, as the turn's latest call is drawn (Reply.tsx's
 * LastCall); opened, the files it touched (a click opens one beside the conversation), its call and its output. */
export function CommandStep({ c, ci, n, running }: { c: Command; ci: number; n: number; running: boolean }) {
  const { feed } = useChat();
  const { showGit } = useSideOf(feed.key);
  const [cls, word] = c.error ? ["err", "Failed:"] : c.running && running ? ["run", "Running:"] : ["ok", "Ran:"];
  // the files it touched -- those only git changed as it ran, when shown
  const touched = (c.files || []).filter((f) => showGit || (c.did || {})[f] || !(c.git || {})[f]);
  const cwd = (feed.info.cwd || "").replace(/\/$/, "");
  const rel = (p: string) => (cwd && p.startsWith(cwd + "/") ? p.slice(cwd.length + 1) : p);
  return (
    <details className="fl-reply call fl-step" id={`fl-cmd-${n}-${ci}`}>
      <summary title="Show or fold the command, the files it touched and its output">
        <span className={"dot " + cls}>●</span>
        <span className={"lbl " + cls}>{word}</span>
        <span className="first">
          <CallLabel c={c} n={200} />
        </span>
        <Changed ch={c.changed} />
      </summary>
      {touched.length ? (
        <div className="fl-cmd-files">
          {touched.map((f) => (
            <button key={f} type="button" title={f} onClick={() => foldsOf(feed.key).getState().pick({ n, path: f })}>
              {((c.did || {})[f] || []).map((k, j) => (
                <KindMark key={j} kind={k} size={11} />
              ))}
              {showGit && (c.git || {})[f] ? <GitMark kinds={c.git![f]} size={11} /> : null}
              {rel(f).split("/").pop()}
            </button>
          ))}
        </div>
      ) : null}
      <CallView call={c.call} ran={c} />
    </details>
  );
}
