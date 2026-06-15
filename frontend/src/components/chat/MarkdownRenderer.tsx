import { useMemo, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Components } from "react-markdown";
import { transformChildrenCitations } from "@/utils/renderCitations";

interface BuildOpts {
  citedSet?: Set<number>;
  onCitationClick?: (n: number) => void;
  scopeId?: string;
}

/** Wrap text-bearing markdown children with citation chips. We override the
 *  block- and inline-text components rather than registering a remark/rehype
 *  plugin so the rest of the markdown tree (lists, tables, code) is unchanged. */
function buildComponents({ citedSet, onCitationClick, scopeId }: BuildOpts): Components {
  const wrap = (children: ReactNode): ReactNode =>
    transformChildrenCitations(children, { citedSet, onClick: onCitationClick, scopeId });

  return {
    h1: ({ children }) => (
      <h1 className="text-xl font-bold mt-4 mb-2">{wrap(children)}</h1>
    ),
    h2: ({ children }) => (
      <h2 className="text-lg font-semibold mt-3 mb-1.5">{wrap(children)}</h2>
    ),
    h3: ({ children }) => (
      <h3 className="text-base font-semibold mt-2 mb-1">{wrap(children)}</h3>
    ),
    p: ({ children }) => <p className="mb-2 last:mb-0">{wrap(children)}</p>,
    ul: ({ children }) => (
      <ul className="list-disc pl-5 mb-2 space-y-0.5">{children}</ul>
    ),
    ol: ({ children }) => (
      <ol className="list-decimal pl-5 mb-2 space-y-0.5">{children}</ol>
    ),
    li: ({ children }) => <li>{wrap(children)}</li>,
    code: ({ className, children }) => {
      const isBlock = className?.includes("language-");
      // Code spans should render verbatim — do NOT transform [N] inside code.
      if (isBlock) {
        return <code className="block text-sm">{children}</code>;
      }
      return (
        <code className="rounded bg-gray-200 px-1 py-0.5 text-sm">
          {children}
        </code>
      );
    },
    pre: ({ children }) => (
      <pre className="rounded-lg bg-gray-100 p-3 my-2 overflow-x-auto text-sm">
        {children}
      </pre>
    ),
    table: ({ children }) => (
      <div className="overflow-x-auto my-2">
        <table className="min-w-full border-collapse border border-gray-300 text-sm">
          {children}
        </table>
      </div>
    ),
    thead: ({ children }) => <thead className="bg-gray-100">{children}</thead>,
    th: ({ children }) => (
      <th className="border border-gray-300 px-3 py-1.5 text-left font-semibold">
        {wrap(children)}
      </th>
    ),
    td: ({ children }) => (
      <td className="border border-gray-300 px-3 py-1.5">{wrap(children)}</td>
    ),
    a: ({ href, children }) => (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className="text-blue-600 hover:underline"
      >
        {wrap(children)}
      </a>
    ),
    blockquote: ({ children }) => (
      <blockquote className="border-l-4 border-gray-300 pl-3 my-2 italic text-gray-600">
        {wrap(children)}
      </blockquote>
    ),
    hr: () => <hr className="my-3 border-gray-200" />,
    strong: ({ children }) => (
      <strong className="font-semibold">{wrap(children)}</strong>
    ),
    em: ({ children }) => <em className="italic">{wrap(children)}</em>,
  };
}

interface MarkdownRendererProps {
  content: string;
  isStreaming?: boolean;
  /** 1-based source indices the LLM cited inline. Chips with a matching N
   *  render as "cited" (blue); chips without are rendered as muted gray. */
  citedIndices?: number[];
  /** Optional callback when a citation chip is clicked; defaults to scrolling
   *  to `#source-${scopeId}-${n}` and flashing the SourceCard. */
  onCitationClick?: (n: number) => void;
  /** Scope id (typically the chat message id) used to namespace the citation
   *  chip scroll target so [N] in message K only resolves to message K's
   *  SourceCard, not the first matching one in the DOM. */
  scopeId?: string;
}

export default function MarkdownRenderer({
  content,
  isStreaming = false,
  citedIndices,
  onCitationClick,
  scopeId,
}: MarkdownRendererProps) {
  const components = useMemo(
    () =>
      buildComponents({
        citedSet: citedIndices ? new Set(citedIndices) : undefined,
        onCitationClick,
        scopeId,
      }),
    [citedIndices, onCitationClick, scopeId],
  );

  return (
    <div className="text-sm leading-relaxed break-words">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
      {isStreaming && <span className="inline-block animate-pulse">|</span>}
    </div>
  );
}
