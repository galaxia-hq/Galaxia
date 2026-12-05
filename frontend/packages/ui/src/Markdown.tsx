// Markdown as the page draws a message (md.ts's markdown(), which the old page calls): the same HTML in the same boxes
// (.md; a harness's reply block as a .proposed-plan card), a code block folded by a click before drawn folded again.
// Its code blocks' buttons work by the page's one listener (highlight/fence.ts's codeClick, on the document). Its math
// typeset once KaTeX loads (tex.ts): each box drawn again then. Its links to actors drawn as the actors are now
// (actor-links.ts): again each time they change. Its pictures of files and paths drawn from the agent's machine
// (file-refs.ts); its diagrams -- drawn in text, kept whole; in Mermaid, drawn -- by diagrams.ts. An agent's reply to
// the user (`live`): its ```html blocks drawn as live pages (html-blocks.ts), each kept as the reply is drawn again.
import { useLayoutEffect, useRef, useSyncExternalStore } from "react";
import { actorsVersion, linkActors, onActors } from "./actor-links";
import { drawDiagrams } from "./diagrams";
import { drawFiles } from "./file-refs";
import { drawHtmlBlocks, setKeeping, type LiveOptions } from "./html-blocks";
import { foldKept } from "./highlight/fence";
import { markdownHtml, splitReply } from "./md";
import { onTexLoaded, texLoaded } from "./tex";

export interface MarkdownProps {
  text: string;
  /** each line break kept, for text written as lines rather than as markdown (a subagent's report) */
  breaks?: boolean;
  /** an agent's reply to the user: its ```html blocks drawn as live pages (html-blocks.ts) -- nowhere else; with
   * options, what is done with their errors (one object for as long as the box is drawn: a new one draws it again) */
  live?: boolean | LiveOptions;
}

export function Markdown({ text, breaks = false, live = false }: MarkdownProps) {
  // the harnesses' reply blocks are read from the store's home as it is now: they change only with harness_kit
  const reply = splitReply(text);
  if (!reply) return <MarkdownBox text={text} breaks={breaks} live={live} />;
  return (
    <div className="md">
      {reply.before ? <Markdown text={reply.before} breaks={breaks} live={live} /> : null}
      <div className="proposed-plan">
        <div className="pp-head">{reply.title}</div>
        <Markdown text={reply.inner} breaks={breaks} live={live} />
      </div>
      {reply.after ? <Markdown text={reply.after} breaks={breaks} live={live} /> : null}
    </div>
  );
}

function MarkdownBox({ text, breaks, live: asked }: Required<MarkdownProps>) {
  const live = !!asked,
    options = typeof asked === "object" ? asked : undefined;
  useSyncExternalStore(onTexLoaded, texLoaded); // drawn again once KaTeX loads, its math typeset
  const actors = useSyncExternalStore(onActors, actorsVersion); // its links to actors drawn again as they change
  const html = markdownHtml(text, breaks);
  const ref = useRef<HTMLDivElement>(null);
  // A live box's HTML set here, not by React, each page drawn in it kept (setKeeping) -- first, before what follows
  // draws in it.
  useLayoutEffect(() => {
    if (live && ref.current && html !== null) setKeeping(ref.current, html);
  }, [html, live]);
  // Its HTML is set again only when it changes, so a block folded or opened since stays so; when it does change, the
  // blocks folded before are folded again.
  useLayoutEffect(() => {
    if (ref.current) foldKept(ref.current);
  }, [html]);
  useLayoutEffect(() => {
    if (ref.current) linkActors(ref.current);
  }, [html, actors]);
  useLayoutEffect(() => {
    if (ref.current) drawFiles(ref.current);
  }, [html]);
  useLayoutEffect(() => {
    if (ref.current) drawDiagrams(ref.current);
  }, [html]);
  useLayoutEffect(() => {
    if (live && ref.current) drawHtmlBlocks(ref.current, options);
  }, [html, live, options]);
  if (html === null)
    return (
      <div className="md" style={{ whiteSpace: "pre-wrap" }}>
        {text}
      </div>
    );
  // sanitized by DOMPurify, raw HTML escaped before it (md.ts); a live box's set above
  if (live) return <div ref={ref} className="md" />;
  return <div ref={ref} className="md" dangerouslySetInnerHTML={{ __html: html }} />;
}
