"""The agentic loop, built with LangGraph.

Flow:

    START -> agent -> (tool calls?) --yes--> tools -> agent -> ...
                          |
                          no
                          v
                         END

The `agent` node is the LLM with our four tools bound. If the LLM asks to call
a tool, the `tools` node runs it and feeds the result back; otherwise we stop.
A step limit prevents infinite loops.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from src.agent import tools as _tools
from src.data.semantic import SemanticLayer
from src.llm.client import DEFAULT_MODEL

load_dotenv()

# Wrap our plain functions as LangChain tools. The schema (name, args, docs)
# is inferred from each function's signature and docstring.
TOOLS = [
    tool(_tools.inspect_table),
    tool(_tools.get_sample_rows),
    tool(_tools.validate_sql),
    tool(_tools.execute_sql),
]

SYSTEM_PROMPT = """\
You are an expert data analyst for a DuckDB warehouse of NYC taxi trips. You
answer questions by writing and running SQL, using the tools available to you.

Here is the data you can query:
{semantic}

How to work:
- If you are unsure about column names or values, call inspect_table or
  get_sample_rows before writing SQL.
- ALWAYS call validate_sql before execute_sql.
- If a tool returns a string starting with "ERROR", read the message, fix your
  SQL, and try again. Do not give up after one failure.
- Prefer the daily_zone_stats table for daily/per-zone/per-borough questions.
- When you have the answer, reply in plain English and include the final SQL
  you ran.
- If the question is ambiguous or cannot be answered from this data, say so and
  ask a clarifying question instead of guessing.
"""


def build_agent(model: str | None = None):
    """Compile and return the agent graph."""
    llm = ChatGoogleGenerativeAI(
        model=model or DEFAULT_MODEL,
        temperature=0,
        google_api_key=os.environ.get("GEMINI_API_KEY"),
    )
    llm_with_tools = llm.bind_tools(TOOLS)

    def agent_node(state: MessagesState) -> dict:
        # One LLM turn: it either asks for a tool or produces a final answer.
        return {"messages": [llm_with_tools.invoke(state["messages"])]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(TOOLS))
    graph.add_edge(START, "agent")
    # tools_condition routes to the "tools" node if the LLM asked for a tool,
    # otherwise to END.
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile()


# Build the semantic context and the agent once (reused across questions).
_SEMANTIC = SemanticLayer().to_prompt()
_AGENT = None


def get_agent():
    global _AGENT
    if _AGENT is None:
        _AGENT = build_agent()
    return _AGENT


def run_agent(question: str, max_steps: int = 6, agent=None) -> dict:
    """Run the agent on a question. Returns the final LangGraph state (which
    includes the full `messages` list). `max_steps` caps LLM turns. Pass a
    prebuilt `agent` to use a specific model (otherwise the default is used)."""
    agent = agent or get_agent()
    messages = [
        SystemMessage(content=SYSTEM_PROMPT.format(semantic=_SEMANTIC)),
        HumanMessage(content=question),
    ]
    # Each LLM turn is up to 2 supersteps (agent + tools), plus a small buffer.
    config = {"recursion_limit": max_steps * 2 + 1}
    try:
        return agent.invoke({"messages": messages}, config=config)
    except GraphRecursionError:
        messages.append(
            HumanMessage(content=f"(Stopped: hit the {max_steps}-step limit.)")
        )
        return {"messages": messages}


def _content_to_text(content) -> str:
    """Flatten message content to text. Gemini returns a list of parts
    (text blocks + thinking signatures); we keep only the text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for p in content:
            if isinstance(p, str):
                parts.append(p)
            elif isinstance(p, dict) and "text" in p:
                parts.append(p["text"])
        return "\n".join(x for x in parts if x)
    return str(content)


def get_final_answer(state: dict) -> str:
    """The last non-empty assistant message — the agent's final answer."""
    for msg in reversed(state["messages"]):
        if isinstance(msg, AIMessage):
            text = _content_to_text(msg.content)
            if text.strip():
                return text
    return ""


def get_trajectory(state: dict) -> list[tuple[str, dict]]:
    """The ordered list of (tool_name, args) the agent called."""
    steps = []
    for msg in state["messages"]:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for call in msg.tool_calls:
                steps.append((call["name"], call["args"]))
    return steps


def get_last_sql(state: dict) -> str:
    """The SQL from the agent's last execute_sql call (empty if none)."""
    sql = ""
    for msg in state["messages"]:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for call in msg.tool_calls:
                if call["name"] == "execute_sql":
                    sql = call["args"].get("sql", sql)
    return sql.strip()


def get_token_usage(state: dict) -> int:
    """Total tokens (input + output) used across all LLM turns, if reported."""
    total = 0
    for msg in state["messages"]:
        if isinstance(msg, AIMessage):
            usage = getattr(msg, "usage_metadata", None) or {}
            total += usage.get("total_tokens", 0)
    return total


def get_tool_exchanges(state: dict) -> list[dict]:
    """Each tool call paired with its result: {name, args, result}."""
    results = {
        m.tool_call_id: _content_to_text(m.content)
        for m in state["messages"]
        if isinstance(m, ToolMessage)
    }
    exchanges = []
    for msg in state["messages"]:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for call in msg.tool_calls:
                exchanges.append(
                    {
                        "name": call["name"],
                        "args": call["args"],
                        "result": results.get(call["id"], ""),
                    }
                )
    return exchanges
