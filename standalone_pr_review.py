#!/usr/bin/env python3

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from pathlib import Path


GITHUB_API = "https://api.github.com"


def github_api(
        token: str,
        path: str,
        accept: str = "application/vnd.github+json",
) -> bytes:
    request = Request(
        f"{GITHUB_API}{path}",
        headers={
            "Accept": accept,
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )

    try:
        with urlopen(request) as response:
            return response.read()
    except HTTPError as error:
        body = error.read().decode("utf-8", errors="ignore")
        raise RuntimeError(
            f"GitHub API request failed ({error.code}): {body}"
        ) from error
    except URLError as error:
        raise RuntimeError(
            f"GitHub API request failed: {error}"
        ) from error


def github_json(token: str, path: str):
    return json.loads(
        github_api(token, path).decode("utf-8", errors="ignore")
    )


def github_diff(token: str, repository: str, pr_number: int) -> str:
    return github_api(
        token,
        f"/repos/{repository}/pulls/{pr_number}",
        accept="application/vnd.github.v3.diff",
    ).decode("utf-8", errors="ignore")


def run_python_script(
        script: Path,
        cwd: Path,
        *args: str,
):
    command = [sys.executable, str(script), *args]

    print(
        f"Running: {' '.join(command)}",
        file=sys.stderr,
    )

    result = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=True,
    )

    if result.stdout:
        print(
            result.stdout,
            file=sys.stderr,
            end="",
        )

    if result.stderr:
        print(
            result.stderr,
            file=sys.stderr,
            end="",
        )

    if result.returncode != 0:
        raise RuntimeError(
            f"{script.name} failed with exit code {result.returncode}"
        )


def run_shell_script(
        script: Path,
        cwd: Path,
        *args: str,
):
    command = ["bash", str(script), *args]

    print(
        f"Running: {' '.join(command)}",
        file=sys.stderr,
    )

    result = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=True,
    )

    if result.stdout:
        print(
            result.stdout,
            file=sys.stderr,
            end="",
        )

    if result.stderr:
        print(
            result.stderr,
            file=sys.stderr,
            end="",
        )

    if result.returncode != 0:
        raise RuntimeError(
            f"{script.name} failed with exit code {result.returncode}"
        )


def require_file(path: Path):
    if not path.exists():
        raise RuntimeError(
            f"Required file does not exist: {path}"
        )


def load_metadata(path: Path) -> dict:
    require_file(path)

    return json.loads(
        path.read_text(
            encoding="utf-8",
            errors="ignore",
        )
    )


def build_token_usage_markdown(
        metadata_files: list[tuple[str, Path]],
) -> str:
    rows = []

    total_input_tokens = 0
    total_output_tokens = 0
    total_tokens = 0

    for name, path in metadata_files:
        metadata = load_metadata(path)

        usage = metadata.get("usage", {})

        input_tokens = usage.get("prompt_tokens") or 0
        output_tokens = usage.get("completion_tokens") or 0
        tokens = usage.get("total_tokens")

        if tokens is None:
            tokens = input_tokens + output_tokens

        total_input_tokens += input_tokens
        total_output_tokens += output_tokens
        total_tokens += tokens

        rows.append(
            (
                name,
                input_tokens,
                output_tokens,
                tokens,
            )
        )

    lines = [
        "## Token Usage",
        "",
        "| Stage | Input Tokens | Output Tokens | Total Tokens |",
        "| --- | ---: | ---: | ---: |",
    ]

    for (
            name,
            input_tokens,
            output_tokens,
            tokens,
    ) in rows:
        lines.append(
            f"| {name} | "
            f"{input_tokens:,} | "
            f"{output_tokens:,} | "
            f"{tokens:,} |"
        )

    lines.extend([
        "",
        f"**Total Input Tokens:** {total_input_tokens:,}",
        "",
        f"**Total Output Tokens:** {total_output_tokens:,}",
        "",
        f"**Total Tokens:** {total_tokens:,}",
        "",
    ])

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Run the Scala AI PR review locally."
    )

    parser.add_argument(
        "--repository",
        required=True,
        help="GitHub repository, e.g. owner/repository.",
    )
    parser.add_argument(
        "--pr",
        type=int,
        required=True,
        help="Pull request number.",
    )
    parser.add_argument(
        "--github-token",
        required=True,
        help="GitHub API token.",
    )
    parser.add_argument(
        "--api-key",
        required=True,
        help="API key for the selected AI provider.",
    )
    parser.add_argument(
        "--base-url",
        default="https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
        help="OpenAI-compatible API base URL.",
    )
    parser.add_argument(
        "--model",
        required=True,
        help="AI model identifier.",
    )
    parser.add_argument(
        "--reasoning-effort",
        default="",
        help="Reasoning effort, if supported by the model.",
    )
    parser.add_argument(
        "--temperature",
        default="0.2",
        help="Model temperature. Defaults to 0.2.",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=40000,
        help="Maximum tokens for the AI model. Defaults to 40000.",
    )
    parser.add_argument(
        "--source-root",
        type=Path,
        default=Path("."),
        help="Root of the shared-workflows checkout.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("review-runs"),
        help="Directory containing individual review runs.",
    )

    args = parser.parse_args()

    source_root = args.source_root.resolve()
    output_root = args.output_root.resolve()

    prepare_scripts = (
            source_root
            / "actions"
            / "scala-ai-review-prepare"
            / "scripts"
    )

    code_scripts = (
            source_root
            / "actions"
            / "scala-ai-review"
            / "scripts"
    )

    test_scripts = (
            source_root
            / "actions"
            / "scala-ai-test-review"
            / "scripts"
    )

    frontend_scripts = (
            source_root
            / "actions"
            / "scala-ai-frontend-review"
            / "scripts"
    )

    cleanup_scripts = (
            source_root
            / "actions"
            / "scala-ai-review-cleanup"
            / "scripts"
    )

    required_files = [
        prepare_scripts / "core_review_prompt.md",
        prepare_scripts / "read_changed_files.sh",
        prepare_scripts / "read_additional_files.sh",
        code_scripts / "build_review_context.py",
        code_scripts / "run_ai_review.py",
        test_scripts / "build_test_review_context.py",
        test_scripts / "run_ai_test_review.py",
        frontend_scripts / "build_frontend_review_context.py",
        frontend_scripts / "run_ai_frontend_review.py",
        cleanup_scripts / "cleanup_prompt.md",
        cleanup_scripts / "run_ai_cleanup_review.py",
        ]

    for path in required_files:
        require_file(path)

    print(
        f"Getting PR #{args.pr} information...",
        file=sys.stderr,
    )

    pr = github_json(
        args.github_token,
        f"/repos/{args.repository}/pulls/{args.pr}",
    )

    base_sha = pr["base"]["sha"]
    head_sha = pr["head"]["sha"]

    print(
        f"Base SHA: {base_sha}",
        file=sys.stderr,
    )

    print(
        f"Head SHA: {head_sha}",
        file=sys.stderr,
    )

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%d-%H%M%S"
    )

    output_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    run_name = f"pr-{args.pr}-{args.model}"

    if args.reasoning_effort:
        run_name += f"-{args.reasoning_effort}"

    run_dir = output_root / f"{run_name}-{timestamp}"

    suffix = 1

    while run_dir.exists():
        run_name = f"pr-{args.pr}-{args.model}"

        if args.reasoning_effort:
            run_name += f"-{args.reasoning_effort}"

        run_dir = output_root / f"{run_name}-{timestamp}-{suffix}"

        suffix += 1

    run_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    print(
        f"Run directory: {run_dir}",
        file=sys.stderr,
    )

    (run_dir / "pr.json").write_text(
        json.dumps(
            pr,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(
        "Getting PR files...",
        file=sys.stderr,
    )

    pr_files = github_json(
        args.github_token,
        f"/repos/{args.repository}/pulls/{args.pr}/files?per_page=100",
    )

    (run_dir / "pr-files.json").write_text(
        json.dumps(
            pr_files,
            indent=2,
        ),
        encoding="utf-8",
    )

    changed_files = [
        item["filename"]
        for item in pr_files
    ]

    (run_dir / "changed-files.txt").write_text(
        "\n".join(changed_files) + "\n",
        encoding="utf-8",
        )

    core_prompt_source = (
            prepare_scripts
            / "core_review_prompt.md"
    )

    core_prompt_target = (
            run_dir
            / "review-context"
            / "core_review_prompt.md"
    )

    core_prompt_target.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    core_prompt_target.write_text(
        core_prompt_source.read_text(
            encoding="utf-8",
            errors="ignore",
        ),
        encoding="utf-8",
    )

    require_file(core_prompt_target)

    print(
        "Getting complete PR diff...",
        file=sys.stderr,
    )

    diff = github_diff(
        args.github_token,
        args.repository,
        args.pr,
    )

    (
            run_dir
            / "review-context"
            / "pr.diff"
    ).write_text(
        diff,
        encoding="utf-8",
    )

    run_shell_script(
        prepare_scripts / "read_changed_files.sh",
        run_dir,
        "--repository",
        args.repository,
        "--base-sha",
        base_sha,
        "--head-sha",
        head_sha,
        "--context-dir",
        "review-context",
        "--github-token",
        args.github_token,
        )

    run_shell_script(
        prepare_scripts / "read_additional_files.sh",
        run_dir,
        "--repository",
        args.repository,
        "--head-sha",
        head_sha,
        "--context-dir",
        "review-context",
        "--github-token",
        args.github_token,
        )

    run_python_script(
        code_scripts / "build_review_context.py",
        run_dir,
        "review-context/context-code-review.md",
        )

    run_python_script(
        test_scripts / "build_test_review_context.py",
        run_dir,
        "review-context/context-test-review.md",
        )

    run_python_script(
        frontend_scripts / "build_frontend_review_context.py",
        run_dir,
        "review-context/context-frontend-review.md",
        )

    run_python_script(
        code_scripts / "run_ai_review.py",
        run_dir,
        "--model",
        args.model,
        "--base-url",
        args.base_url,
        "--reasoning-effort",
        args.reasoning_effort,
        "--temperature",
        str(args.temperature),
        "--api-key",
        args.api_key,
        "--max-tokens",
        str(args.max_tokens),
        )

    run_python_script(
        test_scripts / "run_ai_test_review.py",
        run_dir,
        "--model",
        args.model,
        "--base-url",
        args.base_url,
        "--reasoning-effort",
        args.reasoning_effort,
        "--temperature",
        str(args.temperature),
        "--api-key",
        args.api_key,
        "--max-tokens",
        str(args.max_tokens),
        )

    run_python_script(
        frontend_scripts / "run_ai_frontend_review.py",
        run_dir,
        "--model",
        args.model,
        "--base-url",
        args.base_url,
        "--reasoning-effort",
        args.reasoning_effort,
        "--temperature",
        str(args.temperature),
        "--api-key",
        args.api_key,
        "--max-tokens",
        str(args.max_tokens),
        )

    cleanup_jobs = [
        {
            "review_file": "review.json",
            "output_file": "review-final.json",
            "log_file": "review-log.json",
            "context_file": "context-code-review.md",
        },
        {
            "review_file": "review-test.json",
            "output_file": "review-test-final.json",
            "log_file": "review-test-log.json",
            "context_file": "context-test-review.md",
        },
        {
            "review_file": "review-frontend.json",
            "output_file": "review-frontend-final.json",
            "log_file": "review-frontend-log.json",
            "context_file": "context-frontend-review.md",
        },
    ]

    for job in cleanup_jobs:
        run_python_script(
            cleanup_scripts / "run_ai_cleanup_review.py",
            run_dir,
            "--review-file",
            job["review_file"],
            "--output-file",
            job["output_file"],
            "--log-file",
            job["log_file"],
            "--context-file",
            job["context_file"],
            "--model",
            args.model,
            "--base-url",
            args.base_url,
            "--reasoning-effort",
            args.reasoning_effort,
            "--temperature",
            str(args.temperature),
            "--api-key",
            args.api_key,
            "--max-tokens",
            str(args.max_tokens),
            )

    final_files = {
        "code": (
                run_dir
                / "review-context"
                / "review-final.json"
        ),
        "test": (
                run_dir
                / "review-context"
                / "review-test-final.json"
        ),
        "frontend": (
                run_dir
                / "review-context"
                / "review-frontend-final.json"
        ),
    }

    final_reviews = {}

    for name, path in final_files.items():
        require_file(path)

        final_reviews[name] = json.loads(
            path.read_text(
                encoding="utf-8"
            )
        )

    result = {
        "repository": args.repository,
        "pull_request": args.pr,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "run_directory": str(run_dir),
        "reviews": final_reviews,
    }

    result_file = run_dir / "review-result.json"

    result_file.write_text(
        json.dumps(
            result,
            indent=2,
        ),
        encoding="utf-8",
    )

    metadata_files = [
        (
            "Code Review",
            run_dir
            / "review-context"
            / "review-metadata.json",
        ),
        (
            "Test Review",
            run_dir
            / "review-context"
            / "review-test-metadata.json",
        ),
        (
            "Frontend Review",
            run_dir
            / "review-context"
            / "review-frontend-metadata.json",
        ),
        (
            "Cleanup",
            run_dir
            / "review-context"
            / "review-cleanup-metadata.json",
        ),
    ]

    markdown = build_review_markdown(
        args.repository,
        args.pr,
        final_reviews,
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        metadata_files=metadata_files,
    )

    markdown_file = run_dir / "review-result.md"

    markdown_file.write_text(
        markdown,
        encoding="utf-8",
    )

    print(
        f"\nMarkdown review: {markdown_file}"
    )


def review_to_markdown(
        title: str,
        review: dict,
) -> str:
    lines = [
        f"# {title}",
        "",
    ]

    summary = review.get("summary")
    risk = review.get("risk")

    if risk is not None:
        lines.extend([
            f"**Risk:** `{risk}`",
            "",
        ])

    if summary:
        lines.extend([
            "## Summary",
            "",
            str(summary),
            "",
        ])

    findings = review.get(
        "findings",
        [],
    )

    lines.extend([
        f"## Findings ({len(findings)})",
        "",
    ])

    if not findings:
        lines.extend([
            "No findings.",
            "",
        ])
        return "\n".join(lines)

    for index, finding in enumerate(
            findings,
            start=1,
    ):
        severity = finding.get(
            "severity",
            "MEDIUM",
        )

        finding_title = finding.get(
            "title",
            "Code review finding",
        )

        file = finding.get("file")
        line = finding.get("line")
        body = finding.get(
            "body",
            "",
        )

        location = ""

        if file:
            location = f"`{file}"

            if line:
                location += f":{line}"

            location += "`"

        lines.extend([
            f"### {index}. {severity} — {finding_title}",
            "",
        ])

        if location:
            lines.extend([
                f"**Location:** {location}",
                "",
            ])

        if body:
            lines.extend([
                body,
                "",
            ])

    return "\n".join(lines)


def build_review_markdown(
        repository: str,
        pull_request: int,
        reviews: dict[str, dict],
        model: str | None = None,
        reasoning_effort: str | None = None,
        temperature: str | float | None = None,
        max_tokens: int | str | None = None,
        metadata_files: list[tuple[str, Path]] | None = None,
) -> str:
    metadata = [
        f"**Repository:** `{repository}`",
        f"**Pull Request:** `#{pull_request}`",
    ]

    if model is not None:
        metadata.append(
            f"**Model:** `{model}`"
        )

    if reasoning_effort is not None:
        metadata.append(
            f"**Reasoning Effort:** `{reasoning_effort}`"
        )

    if temperature is not None:
        metadata.append(
            f"**Temperature:** `{temperature}`"
        )

    if max_tokens is not None:
        metadata.append(
            f"**Max Tokens:** `{max_tokens}`"
        )

    metadata_lines = (
            [
                f"{item}  "
                for item in metadata[:-1]
            ]
            + [metadata[-1]]
    )

    lines = [
        "# Scala AI Pull Request Review",
        "",
        *metadata_lines,
        "",
        "---",
        "",
    ]

    sections = [
        ("Code Review", "code"),
        ("Test Review", "test"),
        ("Frontend Review", "frontend"),
    ]

    for title, key in sections:
        lines.append(
            review_to_markdown(
                title,
                reviews[key],
            )
        )

        lines.extend([
            "---",
            "",
        ])

    if metadata_files:
        lines.append(
            build_token_usage_markdown(
                metadata_files
            )
        )

    return "\n".join(lines)


if __name__ == "__main__":
    main()
