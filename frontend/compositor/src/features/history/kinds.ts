// What the History view asks the Gatherer's model for, and how it reads what the model made: each kind of record --
// its name, and the system message its call has (the history's own text, then what to make of it) -- what the reader
// asks of it after, and the model's memories checked (a JSON list, each a slug-named fact). As
// application_layer/server/extracts.py had them (its KINDS, `start`'s request, `memories`), which the old route still
// uses until step 4c removes it: the view runs the model itself now, through the system tier's history.complete.
import type { Extract } from "../../core/api/types";

/** the longest the reader's own instructions may be */
export const MAX_ASK = 4000;

/** What every kind's system message begins with: what the model is given. */
const HISTORY =
  "You are given part of the history of one or more coding-agent sessions: what the user asked, what the agent said and did -- its tool calls and their output, clipped -- in order, by session, task and turn.";

/** kind -> [its name, the system message its call has]. */
export const KINDS: Readonly<Record<string, readonly [name: string, system: string]>> = {
  summary: [
    "Summary",
    HISTORY +
      "\n\nWrite a summary of it for the user, in Markdown. Lead with what was asked and where it ended up. Then, as far as the history shows them: what was done and how; the decisions made, and why; what was found or learned; the files, commands and systems involved, by name; what is unfinished or failed, and the open questions. Be specific -- names, numbers, paths -- and brief. Say only what the history supports; never invent.",
  ],
  memory: [
    "Memory",
    HISTORY +
      '\n\nFrom it, write MEMORIES for future agent sessions -- each one fact a new agent needs to work the way this user wants, without this history. Keep only what outlives the work shown:\n- `user`: who the user is -- their role, what they know, how they like to work;\n- `feedback`: how the user wants things done or not done -- corrections, and approaches they confirmed;\n- `project`: facts about the project and its environment that the code does not show -- goals, constraints, decisions and why, where things are, which commands and tools work;\n- `reference`: pointers to outside resources -- a URL, a dashboard, a ticket, a document.\nLeave out what was done once and is finished, what the code or its git history already records, and what only this work needed. One fact per memory; several facts, several memories. Fewer, sharper memories beat many: none at all when the history establishes nothing worth remembering.\n\nReturn ONLY a JSON array, no prose and no code fence -- [] when there is nothing:\n\n[{"name": "<a short slug: lowercase words joined by hyphens>",\n  "title": "<a few words naming it>",\n  "description": "<one line: what it is and when it matters -- what decides whether a future agent reads it>",\n  "type": "user" | "feedback" | "project" | "reference",\n  "body": "<the fact, in Markdown, stated plainly; for feedback and project, followed by a **Why:** line (the reason the history gives) and a **How to apply:** line>"}]\n\nSay only what the history supports; never invent.',
  ],
  agents: [
    "AGENTS.md",
    HISTORY +
      '\n\nFrom it, write an AGENTS.md: the standing instructions coding agents (Claude Code, Codex, ...) read at the start of EVERY session in this project -- so every line costs every session, and must earn its place. Keep only what outlives the work shown and applies again and again:\n- how to build, run and test, with the exact commands that worked;\n- the project\'s conventions: layout, naming, style, the tools and libraries to use;\n- rules the user set: what to always do, what never to do, and how they want to work;\n- pitfalls to avoid, each with what to do instead.\nLeave out what was done once and is finished, what only this work needed, and anything an agent can see at a glance from the code.\n\nReturn ONLY the file\'s Markdown: short sections by topic (`## Commands`, `## Conventions`, ...), each instruction one bullet, written as an instruction ("Run tests with `make test`", "Never edit generated files in `dist/`"), with its reason where the history gives one. No title, no preamble, no closing remarks. Say only what the history supports; when it establishes nothing worth keeping, say so in one line.',
  ],
  skill: [
    "Skill",
    HISTORY +
      "\n\nFrom it, write an Agent Skill: the reusable procedure the history shows -- how the work was done, made general enough to do again -- so that an agent that loads the skill can do it without this history. Return ONLY the content of its SKILL.md, starting with its front matter:\n\n---\nname: <lowercase words joined by hyphens, at most 64 characters>\ndescription: <what the skill does and when to use it -- the requests and situations that should bring it in -- at most 1024 characters>\n---\n\n# <Title>\n\nand then its body, in Markdown: when to use it; what to have or check first; the steps, in order, with the exact commands, files and settings that worked; how to tell it worked; and the pitfalls the history ran into, with what fixed them. Keep what generalizes, and drop this occasion's particulars unless they are the point (a fixed path, a required flag). Say only what the history supports.",
  ],
};

/** What the call asks before the history: the record its system message says, and what the reader asks of it. */
export function requestFor(kind: string, ask: string): string {
  const name = KINDS[kind][0];
  return (
    `Make the ${kind === "agents" ? name : name.toLowerCase()} the system message asks for, from the history below.` +
    (ask ? `\n\nWhat the user asks of it -- follow it where it differs from the system message:\n\n${ask}` : "")
  );
}

/** A memory, as the model's answer is checked into one. */
export type Memory = NonNullable<Extract["memories"]>[number];

const MEMORY_TYPES = ["user", "feedback", "project", "reference"];

const words = (text: string) => text.split(/\s+/).filter(Boolean).join(" ");
const slug = (text: string, most = 64) =>
  (text.toLowerCase().match(/[a-z0-9]+/g) || [])
    .join("-")
    .slice(0, most)
    .replace(/^-+|-+$/g, "");
const said = (v: unknown) => (v === null || v === undefined || v === "" || v === false || v === 0 ? "" : String(v));

/** The model's memories (KINDS.memory), checked: each named by a slug, once; one with no body left out. Thrown when the
 * answer is not that list. */
export function memories(output: string): Memory[] {
  const text = (output || "").trim();
  const fenced = /^```[a-z]*\n([\s\S]*)\n```$/.exec(text);
  let got: unknown;
  try {
    got = JSON.parse(fenced ? fenced[1] : text);
  } catch {
    got = null;
  }
  if (!Array.isArray(got)) throw new Error("the model didn't return a list of memories. Try again.");
  const out: Memory[] = [],
    names = new Set<string>();
  for (const m of got as Record<string, unknown>[]) {
    if (!m || typeof m !== "object" || Array.isArray(m) || !said(m.body).trim()) continue;
    const title = words(said(m.title) || said(m.name) || "memory").slice(0, 80);
    let name = slug(said(m.name)) || slug(title) || "memory";
    for (let n = 2, base = name; names.has(name); n++) name = `${base}-${n}`;
    names.add(name);
    const type = said(m.type).trim().toLowerCase();
    out.push({
      name,
      title,
      description: words(said(m.description) || title),
      type: MEMORY_TYPES.includes(type) ? type : "project",
      body: said(m.body).trim(),
    });
  }
  return out;
}
