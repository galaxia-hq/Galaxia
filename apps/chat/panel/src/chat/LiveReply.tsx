import { Markdown } from "@galaxia/ui/Markdown";
import { create } from "zustand";
import { FaceDot, faceOf } from "./Bubble";
import { useChat } from "./context";
import { msgKind, useShown } from "./shown";
import type { Turn } from "./types";

interface Preview {
  part: string;
  text: string;
  saved?: number;
  message_type?: string;
}

const useLiveReplies = create(() => new Map<string, Preview>());

export function takeLiveReply(actor: string, preview: unknown): void {
  const old = useLiveReplies.getState();
  const next = new Map(old);
  const p = preview as Partial<Preview> | null | undefined;
  if (typeof p?.part === "string" && typeof p.text === "string")
    next.set(actor, {
      part: p.part,
      text: p.text,
      saved: typeof p.saved === "number" ? p.saved : undefined,
      message_type: typeof p.message_type === "string" ? p.message_type : undefined,
    });
  else if (!next.delete(actor)) return;
  useLiveReplies.setState(next, true);
}

export function LiveReply({ turn }: { turn?: Turn }) {
  const { feed } = useChat();
  const current = useLiveReplies((replies) => replies.get(feed.key));
  const messages = useShown((s) => s.on.messages);
  const hidden = useShown((s) => s.hiddenMsgs);
  if (!messages || !current?.text.trim() || hidden.has(msgKind(current))) return null;
  if (turn?.replies?.some((r) => r.preview === current.part)) return null;
  if (current.saved && Number(feed.view?.version?.[0]) >= current.saved) return null;
  return (
    <div className="fl-reply main fl-live-reply">
      <div className="fl-live-face" aria-hidden="true">
        <FaceDot src={faceOf(feed.info)} />
      </div>
      <Markdown text={current.text} />
    </div>
  );
}
