"""How ONE agent works: the think -> use a tool -> read the result -> repeat loop.

    messages = [system prompt, task]
    loop (at most max_steps times):
        ask the model                         -> it answers with tool calls
        if it called `submit`                 -> check the answer against the Pydantic shape, return it
        else run each tool it asked for       -> add the results to the conversation, go again
    out of steps                              -> ask once more, this time it MUST submit

`submit` is a fake tool whose arguments ARE the answer (e.g. SpecialistReport). This works with
every provider that supports tool calling, and gives us a checked object instead of free text.
If the arguments do not fit the shape, the model is told what was wrong and tries again (once).
"""
import json
import re

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables.config import merge_configs
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import ValidationError

from agents import llm
from agents.prompts import system_prompt
from logs import log


class AgentError(Exception):
    pass


def run_agent(agent, task, schema, ctx, tools=(), max_steps=8, parent=None):
    """Run one agent to completion. Returns an instance of `schema`.

    ctx:    {"cfg": AIConfig, "budget": Budget, "scan_id": str}
    parent: the LangGraph node's config. Passing it on keeps every AI and tool call linked to
            its step, so the trace (and Langfuse) show a proper tree, and tags calls with the agent name.
    """
    cfg, budget = ctx["cfg"], ctx["budget"]
    config = merge_configs(parent or {}, {"metadata": {"agent": agent, "scan_id": ctx.get("scan_id")},
                                          "tags": [agent]})
    by_name = {t.name: t for t in tools}
    model = llm.chat_model(cfg).bind_tools([*tools, schema_tool(schema)])
    forced = llm.chat_model(cfg).bind_tools([schema_tool(schema)], tool_choice="submit")
    messages = [SystemMessage(system_prompt(agent)), HumanMessage(task)]
    repaired = False
    for step in range(max_steps + 1):
        last = step == max_steps
        answer = llm.call(forced if last else model, messages, cfg, budget, agent, config)
        messages.append(answer)
        calls = getattr(answer, "tool_calls", None) or []
        if not calls:
            parsed = parse_text_answer(answer, schema)
            if parsed is not None:
                return parsed
            messages.append(HumanMessage("Call the `submit` tool now with your answer."))
            continue
        for call in calls:                    # every tool call must get an answer, even after a bad submit
            if call["name"] == "submit":
                try:
                    return schema.model_validate(call["args"])
                except ValidationError as error:
                    if repaired:
                        raise AgentError(f"{agent}: the model's answer did not fit the expected shape.") from None
                    repaired = True
                    log("agent").info("%s answer did not fit the shape; asking for a fix", agent)
                    messages.append(ToolMessage(f"Your submit arguments were invalid: {short_validation(error)}. "
                                                "Call submit again with valid arguments.", tool_call_id=call["id"]))
                    continue
            tool = by_name.get(call["name"])
            if not tool:
                messages.append(ToolMessage(f"Unknown tool {call['name']}.", tool_call_id=call["id"]))
                continue
            try:
                result = tool.invoke(call, config=config)          # returns a ToolMessage, fires trace callbacks
            except Exception as error:
                result = ToolMessage(f"Tool error: {error}", tool_call_id=call["id"])
            log("tool").info("%s %s(%s) -> %d chars", agent, call["name"], brief_args(call["args"]),
                             len(str(result.content)))
            messages.append(result)
    raise AgentError(f"{agent}: no answer after {max_steps} steps.")


def schema_tool(schema):
    """Turn a Pydantic model into the `submit` tool definition."""
    tool = convert_to_openai_tool(schema)          # resolves nested $defs, which some providers cannot read
    tool["function"]["name"] = "submit"
    tool["function"]["description"] = (schema.__doc__ or "Submit your answer.").strip()
    return tool


def parse_text_answer(answer, schema):
    """Some models answer with JSON text instead of calling submit. Accept it if it fits."""
    text = answer.content if isinstance(answer, AIMessage) else ""
    if isinstance(text, list):
        text = " ".join(b.get("text", "") for b in text if isinstance(b, dict))
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return None
    try:
        return schema.model_validate(json.loads(match.group()))
    except (ValueError, ValidationError):
        return None


def short_validation(error):
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:5])


def brief_args(args):
    return ", ".join(f"{k}={str(v)[:60]}" for k, v in (args or {}).items())
