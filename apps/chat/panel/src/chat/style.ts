import { chatStyle } from "@galaxia/ui/chat-style";
import { create } from "zustand";
import { useShown } from "./shown";

export const useChatStyle = create(() => ({ style: chatStyle("Galaxia") }));

export function setChatStyle(value: unknown): boolean {
  const style = chatStyle(value);
  if (JSON.stringify(useChatStyle.getState().style) === JSON.stringify(style)) return false;
  useShown.getState().transcript(style.layout === "transcript");
  useChatStyle.setState({ style });
  return true;
}
