import { useEffect, useRef } from "react";

/** Direct-DOM streaming for the active streaming bubble.
 *
 *  React reconciliation per token is fast but not free; on 120Hz displays it
 *  drops below the 8.33ms frame budget once token rate climbs. We instead
 *  attach a ref to a container element and write the streaming content to its
 *  `textContent` whenever the prop changes. Browsers paint text-node mutations
 *  at display refresh rate (120Hz where available) with zero React work.
 *
 *  When `isStreaming` flips to false the ref clears so React's normal render
 *  path (markdown + citation chips) takes over without conflict.
 */
export function useStreamingText(content: string, isStreaming: boolean) {
  const ref = useRef<HTMLDivElement | null>(null);
  // Track what we've written so subsequent updates only need to append.
  const writtenRef = useRef<string>("");

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (!isStreaming) {
      // Hand over to React; clear so React owns the children again.
      writtenRef.current = "";
      el.textContent = "";
      return;
    }
    const written = writtenRef.current;
    if (content === written) return;
    if (content.startsWith(written)) {
      // Common case: tokens appended. Mutate via appendData on the existing
      // text node so we don't allocate a new node per frame.
      const delta = content.slice(written.length);
      const lastChild = el.lastChild;
      if (lastChild && lastChild.nodeType === Node.TEXT_NODE) {
        (lastChild as Text).appendData(delta);
      } else {
        el.appendChild(document.createTextNode(delta));
      }
    } else {
      // Edge case: content was rewritten (e.g. answer_patch in anonymized mode).
      el.textContent = content;
    }
    writtenRef.current = content;
  }, [content, isStreaming]);

  // On unmount, drop the cached state so future remounts start clean.
  useEffect(() => {
    return () => {
      writtenRef.current = "";
    };
  }, []);

  return ref;
}
