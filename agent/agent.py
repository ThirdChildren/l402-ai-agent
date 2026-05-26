"""Claude-powered agent with L402 tool loop."""

import asyncio
import json
import os
import sys
from typing import Any

import anthropic

from agent.spending_log import SpendingLog
from agent.tools import TOOLS, handle_call_paid_api
from client.l402_client import L402Client
from client.lnd import DemoPaymentClient, LNDPaymentClient
from client.token_cache import TokenCache

MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT_TEMPLATE = """\
You are an AI assistant with a Lightning Network wallet. You can autonomously pay for and access \
premium API endpoints using L402 micropayments (sats).

Available endpoints:
{endpoints}

When you need data, call the appropriate endpoint using the `call_paid_api` tool. \
The tool handles payment automatically — you never need to manage invoices manually. \
Each call may cost a small number of satoshis (sats), which are deducted from your wallet.

After fetching the data, analyze it and answer the user's question clearly and concisely.
"""


def _build_system_prompt(available_endpoints: list[str]) -> str:
    endpoint_list = "\n".join(f"  - {ep}" for ep in available_endpoints)
    return SYSTEM_PROMPT_TEMPLATE.format(endpoints=endpoint_list)


def _build_lnd_client() -> DemoPaymentClient | LNDPaymentClient:
    demo_mode = os.getenv("DEMO_MODE", "false").lower() == "true"
    if demo_mode:
        return DemoPaymentClient()
    return LNDPaymentClient(
        host=os.environ["CLIENT_LND_HOST"],
        macaroon_hex=os.environ["CLIENT_LND_MACAROON_HEX"],
        tls_cert_path=os.getenv("CLIENT_LND_TLS_CERT_PATH"),
    )


async def run_agent(user_query: str, available_endpoints: list[str]) -> str:
    """
    Run a Claude agent that can autonomously call L402-gated APIs.

    Injects available_endpoints into the system prompt. Runs the standard
    tool_use loop until stop_reason == 'end_turn'. Prints each tool call
    and payment to stdout. Returns the final text response.
    """
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    lnd = _build_lnd_client()
    l402_client = L402Client(lnd=lnd, cache=TokenCache())
    spending_log = SpendingLog()

    messages: list[dict[str, Any]] = [{"role": "user", "content": user_query}]
    system = _build_system_prompt(available_endpoints)

    print(f"\nUser: {user_query}\n")

    while True:
        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=system,
            tools=TOOLS,
            messages=messages,
        )

        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "end_turn":
            final_text = ""
            for block in response.content:
                if hasattr(block, "text"):
                    final_text = block.text
                    break
            spending_log.print_summary()
            return final_text

        if response.stop_reason != "tool_use":
            break

        tool_results: list[dict[str, Any]] = []
        for block in response.content:
            if block.type != "tool_use":
                continue

            tool_input = block.input
            print(f"\n[Tool: {block.name}]")

            if block.name == "call_paid_api":
                result = await handle_call_paid_api(
                    url=tool_input["url"],
                    description=tool_input.get("description", ""),
                    l402_client=l402_client,
                    spending_log=spending_log,
                )
            else:
                result = f"Unknown tool: {block.name}"

            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                }
            )

        messages.append({"role": "user", "content": tool_results})

    spending_log.print_summary()
    return ""


def main() -> None:
    """Entry point for `python -m agent.agent <query>`."""
    from dotenv import load_dotenv

    load_dotenv()

    server_url = os.getenv("L402_SERVER_URL", "http://localhost:8000")
    available_endpoints = [
        f"{server_url}/api/btc/price  — BTC/USD price (1 sat)",
        f"{server_url}/api/btc/fees   — mempool fee estimates (2 sats)",
        f"{server_url}/api/report/summary — market summary report (10 sats)",
    ]

    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else (
        "Fetch the current BTC price and on-chain fee estimates, "
        "then give me a one-paragraph market summary."
    )

    result = asyncio.run(run_agent(query, available_endpoints))
    print("\nAgent:\n")
    print(result)


if __name__ == "__main__":
    main()
