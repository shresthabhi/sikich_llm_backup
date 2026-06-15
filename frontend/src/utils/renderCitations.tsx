import { Children, cloneElement, isValidElement, type ReactNode } from "react";

// Perplexity-style multi-cite regex. Captures the body so we can split it on
// commas/semicolons/dashes downstream. Accepts:
//   [1]        single
//   [1,2,3]    comma list
//   [1, 2, 3]  comma list with spaces
//   [1-3]      dash range
//   [1; 2]     semicolon list
// Adjacent brackets like [1][2][3] are still parsed correctly because the regex
// is global and matches each bracket independently.
const CITATION_REGEX = /\[([0-9][0-9,\s\-;]*)\]/g;
const FLASH_DURATION_MS = 1500;

function expandCitationBody(body: string): number[] {
  if (!body) return [];
  const out = new Set<number>();
  for (const raw of body.split(/[,;]/)) {
    const token = raw.trim();
    if (!token) continue;
    if (token.includes("-")) {
      const [aStr, bStr] = token.split("-", 2);
      const a = parseInt(aStr.trim(), 10);
      const b = parseInt(bStr.trim(), 10);
      if (Number.isFinite(a) && Number.isFinite(b) && a <= b) {
        for (let i = a; i <= b; i++) out.add(i);
      } else if (Number.isFinite(a)) {
        out.add(a);
        if (Number.isFinite(b)) out.add(b);
      }
    } else {
      const n = parseInt(token, 10);
      if (Number.isFinite(n) && n > 0) out.add(n);
    }
  }
  return Array.from(out);
}

export interface CitationOpts {
  /** 1-based source indices the LLM actually cited inline. Used to style chips
   *  as "cited" (colored) vs unknown (muted gray). When undefined, every chip
   *  is treated as cited. */
  citedSet?: Set<number>;
  /** Optional click handler; overrides the default scroll behavior. */
  onClick?: (n: number) => void;
  /** Scope identifier (typically the chat message id) used to namespace the
   *  scroll target so citations in different chat messages don't collide on
   *  duplicate `source-N` ids. The default scroll handler looks for an element
   *  with id `source-${scopeId}-${n}`. */
  scopeId?: string;
}

interface ChipProps {
  n: number;
  cited: boolean;
  scopeId?: string;
  onClick?: (n: number) => void;
}

function defaultScrollToSource(n: number, scopeId?: string): void {
  if (typeof document === "undefined") return;
  // Scope the target id by chat message so chips in newer messages don't jump
  // to a sibling message's source-N element (the first one wins in DOM order).
  const targetId = scopeId ? `source-${scopeId}-${n}` : `source-${n}`;
  const el = document.getElementById(targetId);
  if (!el) return;
  el.scrollIntoView({ behavior: "smooth", block: "center" });
  el.classList.add("citation-flash");
  window.setTimeout(
    () => el.classList.remove("citation-flash"),
    FLASH_DURATION_MS,
  );
}

function CitationChip({ n, cited, scopeId, onClick }: ChipProps) {
  const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (onClick) onClick(n);
    else defaultScrollToSource(n, scopeId);
  };
  const base =
    "inline-flex items-center justify-center min-w-[1.25rem] h-[1.1rem] px-1 mx-0.5 " +
    "text-[0.65rem] font-semibold rounded-full cursor-pointer align-super leading-none transition-colors";
  const tone = cited
    ? "bg-blue-100 text-blue-700 hover:bg-blue-200"
    : "bg-gray-100 text-gray-500 hover:bg-gray-200";
  return (
    <button
      type="button"
      onClick={handleClick}
      className={`${base} ${tone}`}
      title={`Jump to source ${n}`}
      aria-label={`Citation source ${n}`}
    >
      {n}
    </button>
  );
}

function splitStringWithCitations(text: string, opts: CitationOpts): ReactNode {
  if (!text || text.indexOf("[") === -1) return text;
  const parts: ReactNode[] = [];
  let lastIdx = 0;
  const { citedSet, onClick, scopeId } = opts;
  // Fresh regex per call so global state can't leak between renders.
  const re = new RegExp(CITATION_REGEX.source, "g");
  let match: RegExpExecArray | null;
  while ((match = re.exec(text)) !== null) {
    const indices = expandCitationBody(match[1]);
    if (indices.length === 0) continue;
    if (match.index > lastIdx) parts.push(text.slice(lastIdx, match.index));
    // Render each index as its own chip so users can scroll to any one of them.
    indices.forEach((n, i) => {
      const cited = citedSet ? citedSet.has(n) : true;
      parts.push(
        <CitationChip
          key={`cite-${match!.index}-${i}-${n}`}
          n={n}
          cited={cited}
          scopeId={scopeId}
          onClick={onClick}
        />,
      );
    });
    lastIdx = match.index + match[0].length;
  }
  if (lastIdx === 0) return text;
  if (lastIdx < text.length) parts.push(text.slice(lastIdx));
  return parts;
}

/** Recursively walks React children, replacing `[N]` substrings inside text
 *  nodes with clickable citation chips. Non-text children (elements, fragments)
 *  are descended into via cloneElement, so markdown-rendered <strong>/<em>/
 *  <code> nesting is preserved. */
export function transformCitations(
  node: ReactNode,
  opts: CitationOpts,
): ReactNode {
  if (node === null || node === undefined || typeof node === "boolean") {
    return node;
  }
  if (typeof node === "string") {
    return splitStringWithCitations(node, opts);
  }
  if (typeof node === "number") {
    return node;
  }
  if (Array.isArray(node)) {
    return node.map((child, i) => (
      <span key={`cite-frag-${i}`}>{transformCitations(child, opts)}</span>
    ));
  }
  if (isValidElement(node)) {
    const childrenProp = (node.props as { children?: ReactNode })?.children;
    if (childrenProp === undefined) return node;
    const transformed = transformCitations(childrenProp, opts);
    return cloneElement(node, undefined, transformed);
  }
  return node;
}

/** Helper for cases where we have a flat children iterable and want one map call. */
export function transformChildrenCitations(
  children: ReactNode,
  opts: CitationOpts,
): ReactNode {
  return Children.map(children, (c) => transformCitations(c, opts));
}
