import { useEffect, useLayoutEffect, useRef } from "react";
import { useChatStore } from "@/stores/chatStore";
import MessageBubble from "./MessageBubble";

// Threshold (px) under which we consider the user to be "near the bottom" and
// therefore want auto-stick-to-bottom behavior. Above the threshold we leave
// the scroll position alone so the user can scroll up to read earlier content
// without being yanked back down on every token.
const NEAR_BOTTOM_PX = 80;

function isNearBottom(el: HTMLElement | null): boolean {
  if (!el) return true;
  const remaining = el.scrollHeight - el.scrollTop - el.clientHeight;
  return remaining < NEAR_BOTTOM_PX;
}

export default function MessageList() {
  const { messages, isLoading } = useChatStore();
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottomRef = useRef<boolean>(true);
  // Track the streaming bubble's content length so we trigger an auto-scroll
  // on token bursts without animating a smooth scroll per render.
  const streamingLen =
    isLoading && messages.length > 0
      ? messages[messages.length - 1].content.length
      : 0;

  // Detect user-initiated scroll: if they scroll up past the near-bottom band
  // we disable auto-stick until they come back to the bottom.
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const onScroll = () => {
      stickToBottomRef.current = isNearBottom(el);
    };
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => el.removeEventListener("scroll", onScroll);
  }, []);

  // Use a layout effect so scroll happens before the browser paints, avoiding
  // a visible jump. Direct scrollTop write skips the scroll-animation queue
  // entirely (vs. scrollIntoView which can queue smooth animation work even
  // when called with behavior:"auto" — different browsers differ here).
  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    if (!stickToBottomRef.current) return;
    el.scrollTop = el.scrollHeight;
  }, [messages.length, streamingLen, isLoading]);

  if (messages.length === 0 && !isLoading) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-5 text-center">
        <img
          src="/sikich-text-logo.svg"
          alt="Sikich"
          className="h-10 opacity-80"
        />
        <div>
          <h3 className="text-sm font-medium text-gray-900">
            Welcome to Sikich Compass
          </h3>
          <p className="mt-1 text-sm text-gray-500">
            Ask a question about your documents to get started
          </p>
        </div>
      </div>
    );
  }

  const lastIdx = messages.length - 1;

  return (
    <div
      ref={scrollRef}
      className="flex-1 overflow-y-auto px-4 py-6 space-y-4 message-list-scroll"
    >
      {messages.map((m, idx) => {
        // Find the most recent user message before this assistant message for highlighting
        let userQuery: string | undefined;
        if (m.role === "assistant") {
          for (let i = idx - 1; i >= 0; i--) {
            if (messages[i].role === "user") {
              userQuery = messages[i].content;
              break;
            }
          }
        }
        return (
          <MessageBubble
            key={m.id}
            message={m}
            isStreaming={isLoading && idx === lastIdx && m.role === "assistant"}
            userQuery={userQuery}
          />
        );
      })}
    </div>
  );
}
