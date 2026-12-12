import { act } from "@testing-library/react";
import { loadVendored } from "@galaxia/ui/testing";
import { beforeAll, describe, expect, it } from "vitest";
import { replyOf } from "../core/api/testing";
import { takeLiveReply } from "./LiveReply";
import { setChatStyle } from "./style";
import { chatView, now, showEveryKind, testPage, turn } from "./testing";

beforeAll(() => loadVendored());

describe("live replies", () => {
  it("grows across a theme switch, then displays only the saved copy", () => {
    showEveryKind();
    const turns = [turn(0, { end: null, replies: [] })];
    const current = now(turns, "working");
    const { page } = testPage(turns, { running: true, view: chatView(turns, { current }) });
    const node = page.draw();
    const part = "answer:0";
    try {
      act(() => takeLiveReply(page.feed.key, { part, text: "First" }));
      expect(node.querySelector(".fl-live-reply .md")?.textContent?.trim()).toBe("First");
      act(() => setChatStyle("Codex-inspired"));
      expect(page.draw()).toBe(node);
      expect(node.querySelector(".fl-live-reply .md")?.textContent?.trim()).toBe("First");
      act(() => takeLiveReply(page.feed.key, { part, text: "First **second**" }));
      expect(node.querySelector(".fl-live-reply strong")?.textContent).toBe("second");

      const complete = [
        turn(0, { end: null, replies: [{ ...replyOf({ kind: "text", text: "First **second**" }), preview: part }] }),
      ];
      page.draw({ view: chatView(complete, { current }) });
      expect(node.querySelector(".fl-live-reply")).toBeNull();
      expect(node.querySelectorAll(".fl-reply strong")).toHaveLength(1);
    } finally {
      act(() => {
        takeLiveReply(page.feed.key, null);
        setChatStyle("Galaxia");
      });
    }
  });
});
