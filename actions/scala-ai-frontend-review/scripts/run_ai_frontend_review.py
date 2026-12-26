import argparse
import json
import sys
import time

from datetime import datetime, timezone
from pathlib import Path

from openai import OpenAI


SCRIPT_DIR = Path(__file__).resolve().parent


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_review(
        context_dir: Path,
        model: str,
        reasoning_effort: str,
        temperature: float,
        base_url: str,
        api_key: str,
        max_tokens: int
) -> dict:
    started_at = utc_now()
    start_time = time.perf_counter()

    core_prompt = Path(
        context_dir / "core_review_prompt.md"
    ).read_text(
        encoding="utf-8",
        errors="ignore",
    )

    review_prompt = (
            SCRIPT_DIR / "frontend_system_prompt.md"
    ).read_text(
        encoding="utf-8",
        errors="ignore",
    )

    system_prompt = review_prompt.replace(
        "{{CORE_PROMPT}}",
        core_prompt,
    )

    context = Path(
        context_dir / "context-frontend-review.md"
    ).read_text(
        encoding="utf-8",
        errors="ignore",
    )

    client = OpenAI(
        base_url=base_url,
        api_key=api_key,
        timeout=1800.0,
        max_retries=0,
    )

    try:
        request = dict(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": context,
                },
            ],
            temperature=temperature,
            response_format={"type": "json_object"},
            max_tokens=max_tokens,
            timeout=1800.0,
        )

        if reasoning_effort:
            request["reasoning_effort"] = reasoning_effort

        response = client.chat.completions.create(**request)

    except Exception as exc:
        duration_seconds = time.perf_counter() - start_time

        metadata = {
            "status": "error",
            "started_at": started_at,
            "completed_at": utc_now(),
            "duration_seconds": round(duration_seconds, 3),
            "request": {
                "model": model,
                "temperature": temperature,
                "reasoning_effort": reasoning_effort,
                "max_tokens": max_tokens,
                "response_format": "json_object",
            },
            "input": {
                "core_prompt_chars": len(core_prompt),
                "system_prompt_chars": len(system_prompt),
                "context_chars": len(context),
            },
            "error": {
                "type": type(exc).__name__,
                "message": str(exc),
            },
        }

        context_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        (context_dir / "review-frontend-metadata.json").write_text(
            json.dumps(
                metadata,
                indent=2,
            ),
            encoding="utf-8",
        )

        raise

    duration_seconds = time.perf_counter() - start_time

    choice = response.choices[0]
    usage = response.usage

    completion_tokens_details = getattr(
        usage,
        "completion_tokens_details",
        None,
    )

    prompt_tokens_details = getattr(
        usage,
        "prompt_tokens_details",
        None,
    )

    metadata = {
        "status": "success",
        "started_at": started_at,
        "completed_at": utc_now(),
        "duration_seconds": round(duration_seconds, 3),

        "request": {
            "model": model,
            "temperature": temperature,
            "reasoning_effort": reasoning_effort,
            "max_tokens": max_tokens,
            "response_format": "json_object",
        },

        "response": {
            "id": response.id,
            "model": response.model,
            "finish_reason": choice.finish_reason,
            "response_length_chars": len(
                choice.message.content or ""
            ),
        },

        "usage": {
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
            "prompt_tokens_details": (
                prompt_tokens_details.model_dump()
                if prompt_tokens_details is not None
                else None
            ),
            "completion_tokens_details": (
                completion_tokens_details.model_dump()
                if completion_tokens_details is not None
                else None
            ),
        },

        "input": {
            "core_prompt_chars": len(core_prompt),
            "system_prompt_chars": len(system_prompt),
            "context_chars": len(context),
        },
    }

    print(
        f"finish_reason: {choice.finish_reason}",
        file=sys.stderr,
    )

    print(
        f"duration: {duration_seconds:.3f}s",
        file=sys.stderr,
    )

    print(
        f"usage: {usage}",
        file=sys.stderr,
    )

    print(
        "=== MODEL PARAMETERS ===",
        file=sys.stderr,
    )

    print(
        "temperature: "
        f"{temperature}, "
        "reasoning_effort: "
        f"{reasoning_effort}, "
        "model: "
        f"{model}, "
        "max_tokens: "
        f"{max_tokens}",
        file=sys.stderr,
    )

    raw = choice.message.content or ""

    print(
        f"response length: {len(raw)}",
        file=sys.stderr,
    )

    if choice.finish_reason == "length":
        metadata["status"] = "error"
        metadata["error"] = {
            "type": "RuntimeError",
            "message": (
                "model response was truncated because it reached "
                "the output token limit"
            ),
        }

        context_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        (context_dir / "review-frontend-metadata.json").write_text(
            json.dumps(
                metadata,
                indent=2,
            ),
            encoding="utf-8",
        )

        raise RuntimeError(
            "model response was truncated because it reached "
            "the output token limit"
        )

    try:
        review = json.loads(raw)
    except json.JSONDecodeError:
        print(
            "=== RAW MODEL RESPONSE START ===",
            file=sys.stderr,
        )
        print(
            raw,
            file=sys.stderr,
        )
        print(
            "=== RAW MODEL RESPONSE END ===",
            file=sys.stderr,
        )

        metadata["status"] = "error"
        metadata["error"] = {
            "type": "JSONDecodeError",
            "message": "Model response was not valid JSON",
        }

        context_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        (context_dir / "review-frontend-metadata.json").write_text(
            json.dumps(
                metadata,
                indent=2,
            ),
            encoding="utf-8",
        )

        raise

    context_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    (context_dir / "review-frontend.json").write_text(
        json.dumps(
            review,
            indent=2,
        ),
        encoding="utf-8",
    )

    (context_dir / "review-frontend-metadata.json").write_text(
        json.dumps(
            metadata,
            indent=2,
        ),
        encoding="utf-8",
    )

    return review


def main():
    parser = argparse.ArgumentParser(
        description="Run the AI frontend review."
    )

    parser.add_argument(
        "--context-dir",
        type=Path,
        default=Path("review-context"),
        help=(
            "Directory containing "
            "core_review_prompt.md and "
            "context-frontend-review.md. "
            "Defaults to review-context."
        ),
    )

    parser.add_argument(
        "--model",
        type=str,
        required=True,
        help="The model name.",
    )

    parser.add_argument(
        "--reasoning-effort",
        type=str,
        default="",
        help="Reasoning depth.",
    )

    parser.add_argument(
        "--base-url",
        type=str,
        default="https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
        help="OpenAI-compatible API base URL.",
    )

    parser.add_argument(
        "--temperature",
        type=float,
        default=0.2,
        help="Temperature for the AI model. Defaults to 0.2.",
    )

    parser.add_argument(
        "--api-key",
        type=str,
        required=True,
        help="AI Endpoints API key.",
    )

    parser.add_argument(
        "--max-tokens",
        type=int,
        required=True,
        help="Maximum number of tokens to use.",
    )

    args = parser.parse_args()

    review = run_review(
        context_dir=args.context_dir,
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        temperature=args.temperature,
        base_url=args.base_url,
        api_key=args.api_key,
        max_tokens=args.max_tokens,
    )

    print(
        json.dumps(
            review,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
