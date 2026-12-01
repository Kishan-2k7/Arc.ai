"""ReAct orchestration loop integrating LLM, browser automation, and system control."""

import asyncio
import json
import os
import sys
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from datetime import datetime

import ollama

# Import our tool layers
from scripts.browser_automation import BROWSER_TOOLS, execute_browser_tool
from scripts.system_control import TOOLS as SYSTEM_TOOLS, execute_tool


@dataclass
class Step:
    """Single step in the execution trace."""
    step_number: int
    thought: str
    action: Optional[str] = None
    action_input: Optional[Dict[str, Any]] = None
    observation: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class AgentState:
    """Maintains state across the ReAct loop."""
    user_query: str
    steps: List[Step] = field(default_factory=list)
    completed_actions: List[str] = field(default_factory=list)
    max_steps: int = 15
    current_step: int = 0
    finished: bool = False
    final_answer: Optional[str] = None
    error_count: int = 0
    max_errors: int = 3


class AgentLoop:
    """
    ReAct (Reasoning + Acting) loop with Ollama function calling.

    Integrates:
    - Browser automation (Playwright + YouTube)
    - System control (PowerShell + Windows)
    - LLM reasoning (Ollama qwen3:32b)
    """

    def __init__(self, model: str = "qwen3:32b", max_steps: int = 15, temperature: float = 0.1):
        self.model = model
        self.max_steps = max_steps
        self.temperature = temperature
        self.client = ollama.Client(host=os.environ.get("OLLAMA_HOST", "http://localhost:11434"))

        # Combine all tools for function calling
        self.all_tools = {**SYSTEM_TOOLS, **BROWSER_TOOLS}
        self.tool_functions = {
            **{name: execute_tool for name in SYSTEM_TOOLS},
            **{name: execute_browser_tool for name in BROWSER_TOOLS},
        }

    def _build_system_prompt(self) -> str:
        """Build the system prompt with tool descriptions."""
        tool_descriptions = []
        for name, schema in self.all_tools.items():
            params = schema.get("parameters", {})
            required = params.get("required", [])
            props = params.get("properties", {})
            param_str = ", ".join([
                f"{k} ({v.get('type', 'any')}){' [required]' if k in required else ''}"
                for k, v in props.items()
            ])
            tool_descriptions.append(f"- {name}: {schema['description']}({param_str})")

        tools_text = "\n".join(tool_descriptions)

        return f"""You are ARC_ai, a local AI agent with full system automation capabilities on Windows.

You have access to the following tools:

{tools_text}

Operating principles:
1. Think step-by-step using the ReAct pattern: Thought → Action → Observation
2. Prefer native Windows tools (PowerShell/netsh) for system tasks
3. Use Playwright browser automation for web tasks (YouTube, etc.)
4. Chain multiple actions when needed for complex workflows
5. Always verify results after critical operations
6. Keep responses concise - focus on the next action

Response format (JSON only):
{{
  "thought": "Your reasoning about what to do next",
  "action": "tool_name",  // or null if finished
  "action_input": {{...}},  // arguments for the tool
  "final_answer": "Response to user if finished"  // or null
}}

If finished, set action=null and provide final_answer.
If continuing, set action to the tool name and provide action_input."""

    async def _call_llm(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        """Call Ollama with function calling support."""
        try:
            response = self.client.chat(
                model=self.model,
                messages=messages,
                options={"temperature": self.temperature},
                tools=list(self.all_tools.values()) if self.all_tools else None
            )

            message = response.get("message", {})

            # Handle native tool calls from Ollama
            if message.get("tool_calls"):
                tool_call = message["tool_calls"][0]
                return {
                    "thought": message.get("content", "") or "Executing tool",
                    "action": tool_call["function"]["name"],
                    "action_input": tool_call["function"]["arguments"],
                    "final_answer": None
                }

            # Handle text response (try to parse as JSON)
            content = message.get("content", "").strip()
            try:
                parsed = json.loads(content)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass

            # Fallback: treat as final answer
            return {
                "thought": "Providing final answer",
                "action": None,
                "action_input": None,
                "final_answer": content
            }

        except Exception as e:
            return {
                "thought": f"LLM error: {str(e)}",
                "action": None,
                "action_input": None,
                "final_answer": f"Error communicating with LLM: {str(e)}"
            }

    async def _execute_action(self, action: str, action_input: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool action."""
        if action not in self.tool_functions:
            return {"success": False, "error": f"Unknown tool: {action}"}

        func = self.tool_functions[action]

        try:
            # Browser tools are async, system tools are sync
            if action in BROWSER_TOOLS:
                result = await func(action, action_input)
            else:
                result = func(action, action_input)
            return result
        except Exception as e:
            return {"success": False, "error": f"Tool execution failed: {str(e)}"}

    def _format_observation(self, result: Dict[str, Any]) -> str:
        """Format tool result as observation for the LLM."""
        if result.get("success"):
            # Extract key info, avoid huge outputs
            keys_to_show = ["message", "url", "title", "stdout", "content", "files", "processes", "verify"]
            parts = []
            for k in keys_to_show:
                if k in result and result[k]:
                    val = str(result[k])
                    if len(val) > 500:
                        val = val[:500] + "..."
                    parts.append(f"{k}: {val}")
            return " | ".join(parts) if parts else "Success"
        else:
            return f"Error: {result.get('error', 'Unknown error')}"

    async def run(self, user_query: str) -> AgentState:
        """Run the ReAct loop for a user query."""
        state = AgentState(user_query=user_query, max_steps=self.max_steps)

        messages = [
            {"role": "system", "content": self._build_system_prompt()},
            {"role": "user", "content": user_query}
        ]

        while not state.finished and state.current_step < state.max_steps and state.error_count < state.max_errors:
            state.current_step += 1

            # Get LLM decision
            llm_response = await self._call_llm(messages)
            thought = llm_response.get("thought", "")
            action = llm_response.get("action")
            action_input = llm_response.get("action_input")
            final_answer = llm_response.get("final_answer")

            step = Step(
                step_number=state.current_step,
                thought=thought,
                action=action,
                action_input=action_input
            )

            if action is None:
                # Finished
                state.finished = True
                state.final_answer = final_answer or "Task completed."
                step.observation = "Task finished"
                state.steps.append(step)
                break

            # Execute action
            result = await self._execute_action(action, action_input)
            observation = self._format_observation(result)
            step.observation = observation

            if not result.get("success"):
                state.error_count += 1
                if state.error_count >= state.max_errors:
                    state.finished = True
                    state.final_answer = f"Too many errors. Last error: {observation}"

            state.steps.append(step)
            state.completed_actions.append(action)

            # Add to conversation history
            messages.append({"role": "assistant", "content": json.dumps({
                "thought": thought,
                "action": action,
                "action_input": action_input
            })})
            messages.append({"role": "user", "content": f"Observation: {observation}"})

        if not state.finished:
            state.final_answer = "Max steps reached. Task may be incomplete."
            state.finished = True

        return state


async def main():
    """CLI entry point for testing."""
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.agent_loop \"your query here\"")
        print("Example: python -m scripts.agent_loop \"connect to wifi named MyWiFi password 12345\"")
        print("Example: python -m scripts.agent_loop \"open chrome and go to youtube\"")
        return

    query = " ".join(sys.argv[1:])
    print(f"🤖 ARC_ai: {query}\n")

    agent = AgentLoop()
    state = await agent.run(query)

    print("\n" + "="*50)
    print("EXECUTION TRACE:")
    print("="*50)
    for step in state.steps:
        print(f"\nStep {step.step_number}:")
        print(f"  Thought: {step.thought}")
        if step.action:
            print(f"  Action: {step.action}({json.dumps(step.action_input)})")
        print(f"  Observation: {step.observation}")

    print("\n" + "="*50)
    print(f"FINAL ANSWER: {state.final_answer}")
    print("="*50)


if __name__ == "__main__":
    asyncio.run(main())