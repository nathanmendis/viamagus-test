"""Entry point for the internal project dashboard solution.

Usage:
    python -m src.solution serve [--port 8080]
    python -m src.solution metrics
    python -m src.solution ask "How many hours were booked on NMB-2025 in October 2026?"
    python -m src.solution eval [--no-llm]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import agent, server
from src.config import OFFICIAL_QUESTION_TEXT, OFFICIAL_QUESTIONS
from src.data import load_dataset


def _cmd_serve(args: argparse.Namespace) -> int:
    server.main(host=args.host, port=args.port)
    return 0


def _cmd_metrics(_: argparse.Namespace) -> int:
    payload = agent.build_metrics(load_dataset())
    print(json.dumps(payload, indent=2, default=str))
    return 0


def _cmd_ask(args: argparse.Namespace) -> int:
    question = " ".join(args.question)
    result = agent.ask(question, load_dataset(), use_llm=not args.no_llm)
    print(json.dumps(result, indent=2, default=str))
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    ds = load_dataset()
    official = agent.build_metrics(ds)

    print("question\ttrace_id\tstatus\tmetrics_value\task_value\tanswer")
    for metric_key, question in OFFICIAL_QUESTION_TEXT.items():
        question_id = OFFICIAL_QUESTIONS[metric_key]["id"]
        result = agent.ask(
            question,
            ds,
            question_id=question_id,
            use_llm=not args.no_llm,
        )
        print(
            "\t".join(
                [
                    question_id,
                    str(result.get("trace_id")),
                    str(result.get("status")),
                    str(official["metrics"].get(metric_key)),
                    str(result.get("value")),
                    str(result.get("answer") or result.get("note")),
                ]
            )
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0].startswith("-"):
        argv = ["serve"] + argv

    parser = argparse.ArgumentParser(description="Internal project dashboard")
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", help="run the HTTP server")
    p_serve.add_argument("--host", default="0.0.0.0")
    p_serve.add_argument("--port", type=int, default=None)
    p_serve.set_defaults(func=_cmd_serve)

    p_metrics = sub.add_parser("metrics", help="print the six official metrics")
    p_metrics.set_defaults(func=_cmd_metrics)

    p_ask = sub.add_parser("ask", help="ask one question")
    p_ask.add_argument("question", nargs="+")
    p_ask.add_argument("--no-llm", action="store_true", help="use the keyword router only")
    p_ask.set_defaults(func=_cmd_ask)

    p_eval = sub.add_parser("eval", help="run the six official questions")
    p_eval.add_argument("--no-llm", action="store_true", help="use the keyword router only")
    p_eval.set_defaults(func=_cmd_eval)

    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
