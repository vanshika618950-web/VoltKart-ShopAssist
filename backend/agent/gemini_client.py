"""Google Gemini API native function-calling loop using google-genai."""

from dataclasses import dataclass, field
import logging
from typing import Any

from google import genai
from google.genai import types

from backend.config import settings
from backend.tools.registry import TOOL_DECLARATIONS, ToolContext, execute_tool

logger = logging.getLogger(__name__)


@dataclass
class AgentTurnOutput:
    reply: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    escalated: bool = False
    ticket_id: int | None = None
    low_confidence: bool = False
    llm_mode: str = "gemini"


def _build_gemini_tools() -> list[types.Tool]:
    declarations = []
    for decl in TOOL_DECLARATIONS:
        declarations.append(
            types.FunctionDeclaration(
                name=decl["name"],
                description=decl["description"],
                parameters=decl["parameters"],
            )
        )
    return [types.Tool(function_declarations=declarations)]


def run_gemini_turn(
    ctx: ToolContext,
    system_prompt: str,
    chat_history: list[dict[str, str]],
    user_message: str,
    max_iterations: int = 6,
) -> AgentTurnOutput:
    """Execute a multi-turn Gemini tool-calling loop."""
    client = genai.Client(api_key=settings.gemini_api_key)
    tools = _build_gemini_tools()

    contents: list[types.Content] = []
    for item in chat_history[-12:]:
        role = "user" if item["role"] == "customer" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=item["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        tools=tools,
        temperature=0.2,
    )

    recorded_tool_calls: list[dict[str, Any]] = []
    escalated = False
    ticket_id = None

    for _ in range(max_iterations):
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=contents,
            config=config,
        )

        candidate = response.candidates[0] if response.candidates else None
        if not candidate or not candidate.content or not candidate.content.parts:
            break

        contents.append(candidate.content)
        fn_calls = [part.function_call for part in candidate.content.parts if part.function_call]

        if not fn_calls:
            text_parts = [part.text for part in candidate.content.parts if part.text]
            reply_text = "\n".join(text_parts).strip()
            return AgentTurnOutput(
                reply=reply_text or "I've completed checking your account. How else can I help?",
                tool_calls=recorded_tool_calls,
                escalated=escalated,
                ticket_id=ticket_id,
                llm_mode=f"gemini:{settings.gemini_model}",
            )

        response_parts: list[types.Part] = []
        for fc in fn_calls:
            fn_name = fc.name
            fn_args = dict(fc.args) if fc.args else {}
            result = execute_tool(ctx, fn_name, fn_args)
            recorded_tool_calls.append({
                "tool_name": fn_name,
                "arguments": fn_args,
                "result": result,
            })
            if fn_name == "escalate_to_human" and result.get("ok"):
                escalated = True
                ticket_id = result.get("ticket_id")
            if fn_name in {"create_ticket", "request_cancellation", "initiate_return_request"} and result.get("ticket_id"):
                ticket_id = result.get("ticket_id")
            if fn_name == "create_ticket" and result.get("ok"):
                ticket_id = result["ticket"]["id"]

            response_parts.append(
                types.Part.from_function_response(
                    name=fn_name,
                    response=result,
                )
            )

        contents.append(types.Content(role="user", parts=response_parts))

    return AgentTurnOutput(
        reply="I could not complete that request cleanly. Let me connect you with a human specialist to assist.",
        tool_calls=recorded_tool_calls,
        escalated=escalated,
        ticket_id=ticket_id,
        low_confidence=True,
        llm_mode=f"gemini:{settings.gemini_model}",
    )
