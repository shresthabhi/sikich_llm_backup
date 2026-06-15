"""LangGraph-based RAG Agent with multi-step reasoning"""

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
               anonymized_only: bool = False) -> tuple[str, List[Dict[str, Any]]]:
        """
        Execute the agent with a user query and conversation context.

        Args:
            query: User's question
            chat_history: Optional list of previous messages in Streamlit format
                         [{"role": "user"|"assistant", "content": "..."}]

        Returns:
            Tuple of (answer, sources)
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

        # Append anonymized mode rules to prompt if needed
        if anonymized_only:
            self._current_prompt = self._current_prompt + ANONYMIZED_MODE_RULES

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
            return f"I encountered an error while processing your request: {str(e)}", []
        finally:
            set_anonymized_mode(False, invocation_id=inv_id)
            # Always restore defaults so the next invocation starts clean
            self._current_llm_with_tools = self.llm_with_tools
            self._current_prompt = AGENT_SYSTEM_PROMPT

        # Extract the final response and sources
        answer, sources = self._extract_response(final_state)

        self.logger.info(f"Agent completed. Response length: {len(answer)}, Sources: {len(sources)}")

        return answer, sources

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
        result_holder: dict = {"answer": None, "sources": None, "error": None}

        # Append anonymized mode rules to prompt if needed
        if anonymized_only:
            self._current_prompt = self._current_prompt + ANONYMIZED_MODE_RULES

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
                answer, sources = self._extract_response(final_state)
                result_holder["answer"] = answer
                result_holder["sources"] = sources
            except Exception as e:
                result_holder["error"] = e
            finally:
                set_anonymized_mode(False, invocation_id=inv_id)
                self._current_llm_with_tools = self.llm_with_tools
                self._current_prompt = AGENT_SYSTEM_PROMPT
                q.put(("done", None))

        # Run graph in background thread, yield events from queue
        thread = threading.Thread(target=run_graph, daemon=True)
        thread.start()

        while True:
            event_type, data = q.get()
            if event_type == "done":
                break
            elif event_type == "step":
                self.logger.info(f"[Step] {data.type}: {data.tool_name or data.categories}")
                yield data
            elif event_type == "token":
                yield ("token", data)

        thread.join()

        # Yield error step if the graph failed
        if result_holder["error"]:
            yield AgentStep(type="error", error_message=str(result_holder["error"]))

        # Always yield sources at the end
        yield ("sources", result_holder.get("sources") or [])

        self.logger.info("Agent invoke_with_steps completed")

    def _extract_response(self, final_state: Dict[str, Any]) -> tuple[str, List[Dict[str, Any]]]:
        """
        Extract the final response and sources from the agent state.

        Args:
            final_state: Final state after graph execution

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

                    # Extract sources from various tool results
                    if isinstance(result, dict):
                        # From search_documents
                        if 'results' in result:
                            for r in result['results']:
                                if r.get('filename') and r.get('file_hash'):
                                    sources.append({
                                        'filename': r.get('filename', 'Unknown'),
                                        'page': r.get('page', 'N/A'),
                                        'snippet': r.get('content', '')[:200] + '...' if len(r.get('content', '')) > 200 else r.get('content', ''),
                                        'file_hash': r.get('file_hash', ''),
                                        'view_url': r.get('view_url')
                                    })

                        # From compare_documents
                        if 'sources' in result:
                            for s in result['sources']:
                                sources.append({
                                    'filename': s.get('filename', 'Unknown'),
                                    'page': s.get('page', 'N/A'),
                                    'snippet': s.get('snippet', ''),
                                    'file_hash': s.get('file_hash', ''),
                                    'view_url': s.get('view_url')
                                })

                        # From summarize_document or get_file_info
                        if 'view_url' in result and 'filename' in result:
                            # Check if this source is already added
                            existing = [s for s in sources if s.get('file_hash') == result.get('file_hash')]
                            if not existing:
                                sources.append({
                                    'filename': result.get('filename', 'Unknown'),
                                    'page': 'N/A',
                                    'snippet': result.get('summary', '')[:200] if result.get('summary') else '',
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

        return answer, unique_sources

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
