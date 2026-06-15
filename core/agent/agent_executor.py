"""LangGraph-based RAG Agent with multi-step reasoning"""

import re
import time
import threading
from dataclasses import dataclass, field
from queue import Queue
from typing import TypedDict, Annotated, List, Dict, Any, Sequence, Generator

import operator
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, ToolMessage, SystemMessage
from langchain_openai import AzureChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode

import uuid
from .tools import ALL_TOOLS, set_orchestrator, TOOL_GROUPS, set_anonymized_mode, bind_invocation_to_thread
from .prompts import AGENT_SYSTEM_PROMPT, ANONYMIZED_MODE_RULES, build_prompt
from .query_classifier import classify_query
from ..utils.logger import setup_logger


# =============================================================================
# Redaction Helpers (used in anonymized mode — zero LLM calls)
# =============================================================================

CITATION_INDEX_PATTERN = re.compile(r"\[([0-9][0-9,\s\-;]*)\]")
# Bracket bodies for the [filename] / [filename, filename2] form. Outer regex
# captures the body so we can split on commas/semicolons. Filenames typically
# contain dots/underscores/hyphens — we allow anything except brackets.
FILENAME_BRACKET_PATTERN = re.compile(r"\[([^\[\]\n]+)\]")


def _expand_index_body(body: str) -> set:
    """Same expansion logic as QueryService._expand_citation_body — duplicated to
    avoid importing the service layer from the agent layer."""
    if not body:
        return set()
    out: set = set()
    for raw in re.split(r"[,;]", body):
        token = raw.strip()
        if not token:
            continue
        if "-" in token:
            try:
                a_str, b_str = token.split("-", 1)
                a, b = int(a_str.strip()), int(b_str.strip())
                if a <= b:
                    out.update(range(a, b + 1))
                else:
                    out.add(a)
                    out.add(b)
            except ValueError:
                continue
        else:
            try:
                out.add(int(token))
            except ValueError:
                continue
    return out


def _normalize_citations(
    answer: str, unique_sources: list[dict]
) -> tuple[str, list[int]]:
    """Replace [filename] markers with [N] markers aligned to source_index, then
    return the sorted list of 1-based indices the LLM actually cited.

    Accepted citation forms in the LLM output:
      [acme.pdf]                    single filename
      [acme.pdf, finance.pdf]       comma list of filenames
      [acme.pdf][finance.pdf]       repeated brackets
      [1]   [1, 2]   [1-3]          numeric forms (passed through)

    Strategy:
      1. Build filename -> source_index map from unique_sources.
      2. For each [body] match: if body splits into known filenames, rewrite to
         [i,j] using their indices. If body is numeric, leave it alone. Unknown
         filenames are left in place so we never invent a number.
      3. Re-parse the normalized answer for numeric indices to derive cited_indices.
    """
    if not answer or not unique_sources:
        return answer, []

    filename_to_idx: dict[str, int] = {}
    for src in unique_sources:
        fname = (src.get("filename") or "").strip()
        idx = src.get("source_index")
        if fname and isinstance(idx, int) and idx > 0 and fname not in filename_to_idx:
            filename_to_idx[fname] = idx

    def _replace(match: re.Match) -> str:
        body = match.group(1)
        # Pass numeric bodies through unchanged — they'll be picked up by the
        # numeric parser below. (Lets the LLM mix styles in one answer.)
        if re.fullmatch(r"[0-9][0-9,\s\-;]*", body):
            return match.group(0)
        # Try to interpret as one-or-more comma/semicolon-separated filenames.
        parts = [p.strip() for p in re.split(r"[,;]", body)]
        indices: list[int] = []
        for part in parts:
            if not part:
                continue
            if part in filename_to_idx:
                indices.append(filename_to_idx[part])
            else:
                # Unknown token in this body — bail and leave the original bracket
                # untouched so it doesn't masquerade as a real citation.
                return match.group(0)
        if not indices:
            return match.group(0)
        # Dedupe while preserving order
        seen: set = set()
        ordered: list[int] = []
        for i in indices:
            if i not in seen:
                seen.add(i)
                ordered.append(i)
        return "[" + ",".join(str(i) for i in ordered) + "]"

    answer = FILENAME_BRACKET_PATTERN.sub(_replace, answer)

    max_idx = len(unique_sources)
    found: set = set()
    for body in CITATION_INDEX_PATTERN.findall(answer):
        found |= _expand_index_body(body)
    cited = sorted(i for i in found if 1 <= i <= max_idx)
    return answer, cited


def _build_redaction_map(approved_names: list[dict]) -> dict[str, str]:
    """Map real_name → consistent placeholder (Client A, Person B…).

    Sorts longest-first so that substrings don't escape redaction
    (e.g. "Smith" won't bypass a match for "John Smith").
    """
    counters: dict[str, int] = {}
    result: dict[str, str] = {}
    for entry in sorted(approved_names, key=lambda x: len(x.get("name", "")), reverse=True):
        name = entry.get("name", "").strip()
        if not name:
            continue
        prefix = "Person" if entry.get("label", "ORG") in ("PER", "PERSON") else "Client"
        n = counters.get(prefix, 0) + 1
        counters[prefix] = n
        placeholder = f"{prefix} {chr(64 + n)}" if n <= 26 else f"{prefix} {n}"
        result[name] = placeholder
    return result


def _apply_redaction(text: str, redaction_map: dict[str, str]) -> str:
    """Case-insensitive regex replace for all known real names, then money.

    Runs in microseconds on typical answer lengths. Zero LLM calls.
    """
    for real, placeholder in redaction_map.items():
        text = re.sub(re.escape(real), placeholder, text, flags=re.IGNORECASE)
    # Catch dollar amounts the LLM may have copied verbatim from chunks
    text = re.sub(
        r'\$[\d,]+(?:\.\d{1,2})?(?:\s*(?:million|billion|thousand|[kmb]))?',
        '[AMOUNT REDACTED]',
        text,
        flags=re.IGNORECASE,
    )
    return text


def _extend_redaction_map_from_text(
    redaction_map: dict[str, str],
    text: str,
    entity_pipeline,
    logger=None,
) -> dict[str, str]:
    """Detect ORG/PER entities in `text` and merge into `redaction_map`.

    Approved-list placeholders win on collision so they stay consistent across
    sessions. Detected names get new placeholders continuing the existing
    Client/Person counters.

    Safe no-op if entity_pipeline is None or detection fails — the caller
    falls back to the existing redaction_map (worst case: empty map ⇒ raw
    names leak, which is exactly the bug we already had).
    """
    if not entity_pipeline or not text:
        return redaction_map

    try:
        entities = entity_pipeline.detect(text)
    except Exception as e:
        if logger:
            logger.warning(f"Entity detection failed during chat redaction: {e}")
        return redaction_map

    # Continue existing counters
    person_count = sum(1 for v in redaction_map.values() if v.startswith("Person"))
    client_count = sum(1 for v in redaction_map.values() if v.startswith("Client"))

    # Case-insensitive existing keys for collision check
    existing_lower = {k.lower() for k in redaction_map.keys()}

    # Longest first → prevents substring escape
    for ent in sorted(entities, key=lambda e: -len(e.text)):
        name = (ent.text or "").strip()
        if len(name) < 3:
            continue
        if name.lower() in existing_lower:
            continue
        label = (ent.label or "ORG").upper()
        if label in ("PER", "PERSON"):
            person_count += 1
            n = person_count
            prefix = "Person"
        elif label == "ORG":
            client_count += 1
            n = client_count
            prefix = "Client"
        else:
            continue  # skip EMAIL/PHONE/DATE/etc — handled elsewhere or not PII names
        placeholder = f"{prefix} {chr(64 + n)}" if n <= 26 else f"{prefix} {n}"
        redaction_map[name] = placeholder
        existing_lower.add(name.lower())

    return redaction_map


# =============================================================================
# Agent Step Data Model
# =============================================================================

@dataclass
class AgentStep:
    """Represents a single observable step during agent execution."""
    type: str  # "classification" | "tool_call" | "tool_result" | "thinking" | "error"
    timestamp: float = field(default_factory=time.time)
    categories: list = field(default_factory=list)
    tools_selected: list = field(default_factory=list)
    tool_name: str | None = None
    tool_args: dict | None = None
    tool_call_index: int | None = None
    result_summary: str | None = None
    result_full: str | None = None
    duration_ms: int | None = None
    thinking_text: str | None = None
    error_message: str | None = None

    def to_dict(self, trace_level: str = "full") -> dict:
        """Serialize, filtering fields by trace_level."""
        d: dict = {"type": self.type, "timestamp": self.timestamp}
        if self.type == "classification":
            d["categories"] = self.categories
            if trace_level == "full":
                d["tools_selected"] = self.tools_selected
        elif self.type == "tool_call":
            d["tool_name"] = self.tool_name
            d["tool_call_index"] = self.tool_call_index
            if trace_level == "full":
                d["tool_args"] = self.tool_args
        elif self.type == "tool_result":
            d["tool_name"] = self.tool_name
            d["result_summary"] = self.result_summary
            d["duration_ms"] = self.duration_ms
            if trace_level == "full":
                d["result_full"] = self.result_full
        elif self.type == "thinking":
            d["thinking_text"] = self.thinking_text
        elif self.type == "error":
            d["error_message"] = self.error_message
        return d


# =============================================================================
# Agent Stream Callback Handler
# =============================================================================

class AgentStreamHandler(BaseCallbackHandler):
    """Pushes LLM tokens and tool events to a Queue for real-time streaming."""

    def __init__(self, queue: Queue, trace_level: str):
        self.queue = queue
        self.trace_level = trace_level
        self.tool_call_counter = 0
        self._tool_start_times: dict[str, float] = {}

    def on_llm_new_token(self, token: str, **kwargs) -> None:
        """Real token from LLM — push immediately."""
        if token:
            self.queue.put(("token", token))

    def on_tool_start(self, serialized: dict, input_str: str, **kwargs) -> None:
        self.tool_call_counter += 1
        tool_name = serialized.get("name", "unknown")
        self._tool_start_times[tool_name] = time.time()
        if self.trace_level != "none":
            step = AgentStep(
                type="tool_call",
                tool_name=tool_name,
                tool_args=kwargs.get("inputs") if self.trace_level == "full" else None,
                tool_call_index=self.tool_call_counter,
            )
            self.queue.put(("step", step))

    def on_tool_end(self, output, **kwargs) -> None:
        tool_name = kwargs.get("name", "unknown")
        start = self._tool_start_times.pop(tool_name, None)
        duration = int((time.time() - start) * 1000) if start else None
        output_str = str(output)[:5000]
        if self.trace_level != "none":
            step = AgentStep(
                type="tool_result",
                tool_name=tool_name,
                result_summary=output_str[:200] + ("..." if len(output_str) > 200 else ""),
                result_full=output_str if self.trace_level == "full" else None,
                duration_ms=duration,
            )
            self.queue.put(("step", step))


# =============================================================================
# Agent State Definition
# =============================================================================

class AgentState(TypedDict):
    """State for the RAG agent"""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    tool_calls_count: int
    sources: List[Dict[str, Any]]


# =============================================================================
# RAG Agent Class
# =============================================================================

class RAGAgent:
    """
    LangGraph-based RAG Agent with multi-step reasoning and tool usage.

    Features:
    - Multi-step reasoning for complex queries
    - Tool calling for search, list, compare, and summarize operations
    - Self-correction and verification
    - Source tracking and attribution
    - Loop prevention (max 5 tool calls)
    """

    MAX_TOOL_CALLS = 5  # class default, overridden by settings.max_tool_calls

    def __init__(self, llm: AzureChatOpenAI, orchestrator):
        """
        Initialize the RAG Agent.

        Args:
            llm: Azure OpenAI chat model
            orchestrator: EnhancedAzureRAGOrchestrator instance
        """
        self.logger = setup_logger("rag_agent")
        self.logger.info("Initializing RAG Agent")

        # Override max tool calls from settings if available
        if hasattr(orchestrator, 'settings') and hasattr(orchestrator.settings, 'max_tool_calls'):
            self.MAX_TOOL_CALLS = orchestrator.settings.max_tool_calls
            self.logger.info(f"MAX_TOOL_CALLS set to {self.MAX_TOOL_CALLS} from settings")

        self.llm = llm
        self.orchestrator = orchestrator

        # Set orchestrator for tools to use
        set_orchestrator(orchestrator)

        # Bind tools to LLM (default: all tools)
        self.llm_with_tools = llm.bind_tools(ALL_TOOLS)

        # Per-invocation overrides (swapped in invoke(), restored in finally)
        self._current_llm_with_tools = self.llm_with_tools
        self._current_prompt = AGENT_SYSTEM_PROMPT

        # Build the agent graph
        self.graph = self._build_graph()

        self.logger.info("RAG Agent initialized successfully")

    def _build_graph_with_wrapper(self, wrap_tool_call=None):
        """Build a compiled graph with an optional wrap_tool_call interceptor."""
        workflow = StateGraph(AgentState)
        workflow.add_node("agent", self._agent_node)
        workflow.add_node("tools", ToolNode(ALL_TOOLS, wrap_tool_call=wrap_tool_call))
        workflow.set_entry_point("agent")
        workflow.add_conditional_edges("agent", self._should_continue, {"continue": "tools", "end": END})
        workflow.add_edge("tools", "agent")
        return workflow.compile()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow"""
        self.logger.debug("Building agent graph")

        # Create the graph
        workflow = StateGraph(AgentState)

        # Add nodes
        workflow.add_node("agent", self._agent_node)
        workflow.add_node("tools", ToolNode(ALL_TOOLS))

        # Set entry point
        workflow.set_entry_point("agent")

        # Add conditional edges
        workflow.add_conditional_edges(
            "agent",
            self._should_continue,
            {
                "continue": "tools",
                "end": END
            }
        )

        # Add edge from tools back to agent
        workflow.add_edge("tools", "agent")

        # Compile the graph
        compiled = workflow.compile()
        self.logger.debug("Agent graph compiled successfully")

        return compiled

    def _agent_node(self, state: AgentState, config=None) -> Dict[str, Any]:
        """
        Agent node that decides whether to use tools or respond.

        Args:
            state: Current agent state
            config: Optional RunnableConfig (carries callbacks for streaming)

        Returns:
            Updated state with new messages
        """
        messages = state["messages"]
        tool_calls_count = state.get("tool_calls_count", 0)

        self.logger.debug(f"Agent node invoked. Tool calls so far: {tool_calls_count}")

        # Add system message if this is the first call
        if not any(isinstance(m, SystemMessage) for m in messages):
            messages = [SystemMessage(content=self._current_prompt)] + list(messages)

        # Invoke LLM with tools (may be a subset via dynamic selection)
        # Pass config to propagate callbacks (enables real token streaming)
        response = self._current_llm_with_tools.invoke(messages, config=config)

        self.logger.debug(f"LLM response: has_tool_calls={bool(response.tool_calls)}")

        return {"messages": [response]}

    def _should_continue(self, state: AgentState) -> str:
        """
        Determine if the agent should continue with tool execution or end.

        Args:
            state: Current agent state

        Returns:
            "continue" to execute tools, "end" to finish
        """
        messages = state["messages"]
        tool_calls_count = state.get("tool_calls_count", 0)
        last_message = messages[-1]

        # Check if we've hit the tool call limit
        if tool_calls_count >= self.MAX_TOOL_CALLS:
            self.logger.warning(f"Hit max tool calls limit ({self.MAX_TOOL_CALLS})")
            return "end"

        # Check if the last message has tool calls
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            self.logger.debug(f"Continuing with {len(last_message.tool_calls)} tool call(s)")
            return "continue"

        self.logger.debug("No tool calls, ending")
        return "end"

    def invoke(self, query: str, chat_history: List[Dict[str, Any]] = None,
               anonymized_only: bool = False) -> tuple[str, List[Dict[str, Any]], List[int]]:
        """
        Execute the agent with a user query and conversation context.

        Args:
            query: User's question
            chat_history: Optional list of previous messages in Streamlit format
                         [{"role": "user"|"assistant", "content": "..."}]

        Returns:
            Tuple of (answer, sources, cited_indices)
            - answer: final answer text with [N] citation markers (in normal mode)
            - sources: deduped source list, each with 1-based source_index
            - cited_indices: subset of source_index values the LLM cited inline
        """
        self.logger.info(f"Agent invoked with query: {query[:100]}...")

        # --- Dynamic tool selection ---
        try:
            categories = classify_query(query)
            self.logger.info(f"Query classified as: {categories}")

            # Union tool sets for all matched categories (deduplicated, order-preserving)
            selected_tools: list = []
            seen_tool_ids: set = set()
            for cat in categories:
                for t in TOOL_GROUPS.get(cat, TOOL_GROUPS["search"]):
                    if id(t) not in seen_tool_ids:
                        seen_tool_ids.add(id(t))
                        selected_tools.append(t)

            tool_names = [t.name for t in selected_tools]
            self.logger.info(
                f"Dynamic tool selection: {len(selected_tools)} tools "
                f"({', '.join(tool_names)})"
            )

            self._current_prompt = build_prompt(categories, tool_names)
            self._current_llm_with_tools = self.llm.bind_tools(selected_tools)
        except Exception as e:
            # Fallback: full tool set + full prompt — never worse than before
            self.logger.warning(
                f"Dynamic tool selection failed, falling back to all tools: {e}"
            )
            self._current_prompt = AGENT_SYSTEM_PROMPT
            self._current_llm_with_tools = self.llm_with_tools

        # Build messages with conversation history for context
        messages = []

        # Add chat history (convert from Streamlit format to LangChain format)
        # Use last 10 messages to provide context without overwhelming the model
        if chat_history:
            recent_history = chat_history[-10:]
            self.logger.debug(f"Including {len(recent_history)} messages from chat history")
            for msg in recent_history:
                if msg.get("role") == "user":
                    messages.append(HumanMessage(content=msg.get("content", "")))
                elif msg.get("role") == "assistant":
                    messages.append(AIMessage(content=msg.get("content", "")))

        # Add current query
        messages.append(HumanMessage(content=query))

        # Initialize state
        initial_state = {
            "messages": messages,
            "tool_calls_count": 0,
            "sources": []
        }

        # Build redaction map BEFORE the LLM runs so placeholders are injected
        # into the prompt — zero extra LLM calls, one cheap Table read.
        redaction_map: dict[str, str] = {}
        if anonymized_only:
            try:
                from .tools import get_orchestrator as _get_orch
                _orch = _get_orch()
                if hasattr(_orch, "name_list_service") and _orch.name_list_service:
                    approved = _orch.name_list_service.get_approved_names_with_labels()
                    redaction_map = _build_redaction_map(approved)
                    self.logger.debug(f"Redaction map built: {len(redaction_map)} entries")
            except Exception as _e:
                self.logger.warning(f"Could not build redaction map: {_e}")

        # Append anonymized mode rules + placeholder reference to prompt
        if anonymized_only:
            anon_suffix = ANONYMIZED_MODE_RULES
            if redaction_map:
                placeholder_lines = "\n".join(f"  - {v}" for v in redaction_map.values())
                anon_suffix += (
                    f"\n\nPLACEHOLDER REFERENCE — use ONLY these labels, never original names:\n"
                    f"{placeholder_lines}\n"
                )
            self._current_prompt = self._current_prompt + anon_suffix

        # Run the graph with anonymized mode bound to this invocation
        inv_id = str(uuid.uuid4())
        set_anonymized_mode(anonymized_only, invocation_id=inv_id)
        bind_invocation_to_thread(inv_id)

        # Build graph with wrap_tool_call to bind invocation to ToolNode's executor threads
        def _wrap_tool(request, execute):
            bind_invocation_to_thread(inv_id)
            return execute(request)

        graph = self._build_graph_with_wrapper(_wrap_tool)

        try:
            final_state = graph.invoke(initial_state)
        except Exception as e:
            self.logger.error(f"Agent execution failed: {str(e)}", exc_info=True)
            return f"I encountered an error while processing your request: {str(e)}", [], []
        finally:
            set_anonymized_mode(False, invocation_id=inv_id)
            # Always restore defaults so the next invocation starts clean
            self._current_llm_with_tools = self.llm_with_tools
            self._current_prompt = AGENT_SYSTEM_PROMPT

        # Extract the final response, sources, and cited indices; post-process redaction
        answer, sources, cited_indices = self._extract_response(
            final_state,
            anonymized_only=anonymized_only,
            redaction_map=redaction_map,
        )

        self.logger.info(
            f"Agent completed. Response length: {len(answer)}, "
            f"Sources: {len(sources)}, Cited: {len(cited_indices)}"
        )

        return answer, sources, cited_indices

    def invoke_with_steps(
        self, query: str, chat_history: List[Dict[str, Any]] = None, trace_level: str = "full",
        anonymized_only: bool = False,
    ) -> Generator:
        """Execute agent, yielding AgentStep and token events in real-time.

        Yields:
            AgentStep instances, ("token", str) tuples, or ("sources", list) tuples.
        """
        self.logger.info(f"Agent invoke_with_steps started for: {query[:100]}...")

        # --- Dynamic tool selection (same logic as invoke()) ---
        categories = []
        tool_names = []
        try:
            categories = classify_query(query)
            self.logger.info(f"Query classified as: {categories}")

            selected_tools: list = []
            seen_tool_ids: set = set()
            for cat in categories:
                for t in TOOL_GROUPS.get(cat, TOOL_GROUPS["search"]):
                    if id(t) not in seen_tool_ids:
                        seen_tool_ids.add(id(t))
                        selected_tools.append(t)

            tool_names = [t.name for t in selected_tools]
            self.logger.info(
                f"Dynamic tool selection: {len(selected_tools)} tools "
                f"({', '.join(tool_names)})"
            )

            self._current_prompt = build_prompt(categories, tool_names)
            self._current_llm_with_tools = self.llm.bind_tools(selected_tools)
        except Exception as e:
            self.logger.warning(
                f"Dynamic tool selection failed, falling back to all tools: {e}"
            )
            self._current_prompt = AGENT_SYSTEM_PROMPT
            self._current_llm_with_tools = self.llm_with_tools

        # Yield classification step
        if trace_level != "none":
            yield AgentStep(
                type="classification",
                categories=categories,
                tools_selected=tool_names,
            )

        # Build messages with conversation history (same as invoke())
        messages = []
        if chat_history:
            recent_history = chat_history[-10:]
            for msg in recent_history:
                if msg.get("role") == "user":
                    messages.append(HumanMessage(content=msg.get("content", "")))
                elif msg.get("role") == "assistant":
                    messages.append(AIMessage(content=msg.get("content", "")))
        messages.append(HumanMessage(content=query))

        initial_state = {
            "messages": messages,
            "tool_calls_count": 0,
            "sources": [],
        }

        # Set up Queue + callback handler
        q: Queue = Queue()
        handler = AgentStreamHandler(q, trace_level)
        result_holder: dict = {
            "answer": None,
            "sources": None,
            "cited_indices": None,
            "error": None,
        }

        # Build redaction map BEFORE the LLM runs (zero extra LLM calls)
        redaction_map: dict[str, str] = {}
        if anonymized_only:
            try:
                from .tools import get_orchestrator as _get_orch
                _orch = _get_orch()
                if hasattr(_orch, "name_list_service") and _orch.name_list_service:
                    approved = _orch.name_list_service.get_approved_names_with_labels()
                    redaction_map = _build_redaction_map(approved)
                    self.logger.debug(f"Redaction map built: {len(redaction_map)} entries")
            except Exception as _e:
                self.logger.warning(f"Could not build redaction map: {_e}")

        # Append anonymized mode rules + placeholder reference to prompt
        if anonymized_only:
            anon_suffix = ANONYMIZED_MODE_RULES
            if redaction_map:
                placeholder_lines = "\n".join(f"  - {v}" for v in redaction_map.values())
                anon_suffix += (
                    f"\n\nPLACEHOLDER REFERENCE — use ONLY these labels, never original names:\n"
                    f"{placeholder_lines}\n"
                )
            self._current_prompt = self._current_prompt + anon_suffix

        # Create a unique invocation ID for this request
        inv_id = str(uuid.uuid4())
        set_anonymized_mode(anonymized_only, invocation_id=inv_id)

        # Build a graph with wrap_tool_call that binds the invocation ID
        # to whichever thread ToolNode's executor uses to run the tool.
        def _wrap_tool(request, execute):
            bind_invocation_to_thread(inv_id)
            return execute(request)

        anon_tool_node = ToolNode(ALL_TOOLS, wrap_tool_call=_wrap_tool)
        # Build a temporary graph with this tool node
        _workflow = StateGraph(AgentState)
        _workflow.add_node("agent", self._agent_node)
        _workflow.add_node("tools", anon_tool_node)
        _workflow.set_entry_point("agent")
        _workflow.add_conditional_edges("agent", self._should_continue, {"continue": "tools", "end": END})
        _workflow.add_edge("tools", "agent")
        _graph = _workflow.compile()

        def run_graph():
            bind_invocation_to_thread(inv_id)
            try:
                final_state = _graph.invoke(
                    initial_state, config={"callbacks": [handler]}
                )
                answer, sources, cited_indices = self._extract_response(
                    final_state,
                    anonymized_only=anonymized_only,
                    redaction_map=redaction_map,
                )
                result_holder["answer"] = answer
                result_holder["sources"] = sources
                result_holder["cited_indices"] = cited_indices
            except Exception as e:
                result_holder["error"] = e
            finally:
                set_anonymized_mode(False, invocation_id=inv_id)
                self._current_llm_with_tools = self.llm_with_tools
                self._current_prompt = AGENT_SYSTEM_PROMPT
                q.put(("done", None))

        # Run graph in background thread, yield events from queue.
        # Tokens stream in real-time; answer_patch replaces the streamed text
        # once the full redacted answer is ready — no buffering, no latency.
        thread = threading.Thread(target=run_graph, daemon=True)
        thread.start()

        while True:
            event_type, data = q.get()
            if event_type == "done":
                break
            elif event_type == "step":
                self.logger.info(f"[Step] {data.type}: {data.tool_name or data.categories}")
                # SECURITY: in anonymized mode, raw tool output may contain
                # unredacted PII (entity detector won't catch every variant).
                # Strip the full/summary fields entirely — UI still sees the
                # step name + duration, just not raw chunk text.
                if anonymized_only and data.type == "tool_result":
                    data.result_summary = "[content hidden in anonymized mode]"
                    data.result_full = None
                yield data
            elif event_type == "token":
                # SECURITY: in anonymized mode we cannot stream raw tokens —
                # names span multiple tokens and a flash of real PII would be
                # visible before the answer_patch swap. Buffer server-side
                # and emit only the final redacted answer_patch.
                if not anonymized_only:
                    yield ("token", data)

        thread.join()

        # Yield error step if the graph failed
        if result_holder["error"]:
            yield AgentStep(type="error", error_message=str(result_holder["error"]))

        # Always yield sources at the end
        yield ("sources", result_holder.get("sources") or [])

        # Always yield the final answer text so the frontend can swap streamed
        # tokens (which contain raw [filename] markers) for the normalized
        # [N]-marker version produced by _extract_response → _normalize_citations.
        # In anonymized mode this also carries the redacted text.
        final_answer = result_holder.get("answer")
        if final_answer:
            yield ("answer_patch", final_answer)

        # Emit cited indices (subset of source_index values referenced in [N] markers).
        yield ("cited_indices", result_holder.get("cited_indices") or [])

        self.logger.info("Agent invoke_with_steps completed")

    def _extract_response(
        self,
        final_state: Dict[str, Any],
        anonymized_only: bool = False,
        redaction_map: dict | None = None,
    ) -> tuple[str, List[Dict[str, Any]], List[int]]:
        """Extract the final response and sources from the agent state.

        When anonymized_only=True, applies deterministic regex redaction to the
        answer text and all source filenames using the pre-built redaction_map.
        No additional LLM calls. Latency overhead: ~1ms.

        Args:
            final_state: Final state after graph execution
            anonymized_only: Whether to apply PII redaction to output
            redaction_map: Dict mapping real names → placeholders (Client A, …)

        Returns:
            Tuple of (answer, sources)
        """
        messages = final_state.get("messages", [])
        sources = []

        # Get the last AI message as the answer
        answer = ""
        for message in reversed(messages):
            if isinstance(message, AIMessage) and message.content:
                answer = message.content
                break

        # Extract sources from tool messages
        for message in messages:
            if isinstance(message, ToolMessage):
                try:
                    # Parse the tool result
                    result = message.content
                    if isinstance(result, str):
                        import json
                        try:
                            result = json.loads(result)
                        except json.JSONDecodeError:
                            continue

                    # Extract sources from every tool result we recognise.
                    # ANY tool that returns a file_hash + filename should register
                    # the chunk so the LLM can cite it. Otherwise, when the agent
                    # answers from list_files / get_file_info / get_precomputed_summary
                    # there are no sources for the citation post-processor to map.
                    if isinstance(result, dict):
                        # 1) Search-style results: results: [{file_hash, filename, page, content}]
                        if 'results' in result and isinstance(result['results'], list):
                            for r in result['results']:
                                if r.get('filename') and r.get('file_hash'):
                                    snippet_src = r.get('content', r.get('snippet', '')) or ''
                                    sources.append({
                                        'filename': r.get('filename', 'Unknown'),
                                        'page': r.get('page', 'N/A'),
                                        'snippet': snippet_src[:200] + ('...' if len(snippet_src) > 200 else ''),
                                        'file_hash': r.get('file_hash', ''),
                                        'view_url': r.get('view_url')
                                    })

                        # 2) compare_documents-style: sources: [{...}]
                        if 'sources' in result and isinstance(result['sources'], list):
                            for s in result['sources']:
                                if s.get('filename') and s.get('file_hash'):
                                    sources.append({
                                        'filename': s.get('filename', 'Unknown'),
                                        'page': s.get('page', 'N/A'),
                                        'snippet': s.get('snippet', ''),
                                        'file_hash': s.get('file_hash', ''),
                                        'view_url': s.get('view_url')
                                    })

                        # 3) list_files: files: [{file_hash, original_filename / filename, ...}]
                        if 'files' in result and isinstance(result['files'], list):
                            for f in result['files']:
                                fname = f.get('filename') or f.get('original_filename')
                                fhash = f.get('file_hash')
                                if fname and fhash:
                                    sources.append({
                                        'filename': fname,
                                        'page': 'N/A',
                                        'snippet': (f.get('short_summary') or '')[:200],
                                        'file_hash': fhash,
                                        'view_url': f.get('view_url')
                                    })

                        # 4) summarize_document / get_file_info / get_precomputed_summary:
                        #    flat dict with file_hash + filename at the top level.
                        if result.get('filename') and result.get('file_hash'):
                            snippet_src = (
                                result.get('summary')
                                or result.get('short_summary')
                                or result.get('long_summary')
                                or ''
                            )
                            sources.append({
                                'filename': result.get('filename', 'Unknown'),
                                'page': result.get('page', 'N/A'),
                                'snippet': str(snippet_src)[:200],
                                'file_hash': result.get('file_hash', ''),
                                'view_url': result.get('view_url')
                            })

                        # From get_client_overview or find_similar_projects
                        if 'documents' in result and isinstance(result['documents'], list):
                            for d in result['documents']:
                                if isinstance(d, dict) and d.get('filename') and d.get('file_hash'):
                                    existing = [s for s in sources if s.get('file_hash') == d.get('file_hash')]
                                    if not existing:
                                        sources.append({
                                            'filename': d.get('filename', 'Unknown'),
                                            'page': 'N/A',
                                            'snippet': '',
                                            'file_hash': d.get('file_hash', ''),
                                            'view_url': d.get('view_url')
                                        })

                except Exception as e:
                    self.logger.warning(f"Error extracting sources from tool message: {e}")
                    continue

        # Deduplicate sources by file_hash and page
        unique_sources = []
        seen = set()
        for s in sources:
            key = (s.get('file_hash', ''), s.get('page', ''))
            if key not in seen and s.get('file_hash'):
                seen.add(key)
                unique_sources.append(s)

        # --- Anonymized mode post-processing ---
        # Step 1: extend redaction map with entities detected at runtime in
        #   (a) all tool message content (retrieved chunks),
        #   (b) the LLM's final answer text.
        # Catches names that were never approved in name_list_service (the
        # main reason Fresenius Kabi / Honeywell were leaking).
        # Step 2: regex pass over answer + filenames.
        if anonymized_only:
            try:
                from .tools import get_orchestrator as _get_orch
                orch = _get_orch()
                entity_pipeline = getattr(orch, "entity_pipeline", None) if orch else None
            except Exception:
                entity_pipeline = None

            if redaction_map is None:
                redaction_map = {}

            if entity_pipeline is not None:
                # Gather all retrieved text from tool messages (chunks the LLM saw)
                tool_text_parts: list[str] = []
                for m in messages:
                    if isinstance(m, ToolMessage) and isinstance(m.content, str):
                        tool_text_parts.append(m.content)
                tool_text_parts.append(answer)  # answer too — LLM may have invented names
                combined = "\n".join(tool_text_parts)[:50000]  # cap detector work
                _extend_redaction_map_from_text(
                    redaction_map, combined, entity_pipeline, logger=self.logger
                )

            if redaction_map:
                answer = _apply_redaction(answer, redaction_map)
                for s in unique_sources:
                    if s.get("filename"):
                        s["filename"] = _apply_redaction(s["filename"], redaction_map)
                    # Never expose view URLs in anonymized mode (blob name could leak)
                    s.pop("view_url", None)

        # Assign 1-based source_index aligned with the dedup order so that the
        # citation post-processing can map [filename] -> [N] consistently.
        for i, s in enumerate(unique_sources, start=1):
            s["source_index"] = i

        if anonymized_only:
            # Citations are suppressed entirely in anonymized mode
            cited_indices: list[int] = []
        else:
            answer, cited_indices = _normalize_citations(answer, unique_sources)

        return answer, unique_sources, cited_indices

    def stream(self, query: str):
        """
        Stream the agent execution (for future use with streaming UI).

        Args:
            query: User's question

        Yields:
            State updates during execution
        """
        self.logger.info(f"Agent streaming started for query: {query[:100]}...")

        initial_state = {
            "messages": [HumanMessage(content=query)],
            "tool_calls_count": 0,
            "sources": []
        }

        for event in self.graph.stream(initial_state):
            yield event
