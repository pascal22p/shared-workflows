# Shared Workflows

Reusable GitHub Actions for AI code review of Scala projects, using any OpenAI-compatible API.

Pull request code and diffs are sent to the configured model provider. Check that this is acceptable before enabling it on a private repository.

## What it does

The [`AIreview.yml`](.github/workflows/AIreview.yml) workflow:

1. Gathers the diff and the changed files.
2. Writes a summary of the changes in the pull request description.
3. Runs three reviews in parallel (code, tests and frontend), each followed by a cleanup pass.
4. Removes duplicate findings, including ones already posted, and publishes the rest as individual review comments.

Deduplication is done by the model, so it can occasionally miss a duplicate or drop a distinct finding.

## Usage

```yaml
name: AI review

on:
  pull_request:

permissions:
  contents: read
  pull-requests: write
  actions: read

jobs:
  review:
    uses: pascal22p/shared-workflows/.github/workflows/AIreview.yml@main
    with:
      run_id: ${{ github.run_id }}
      model: "chosen-model-name"
    secrets:
      OPEN_AI_KEY: ${{ secrets.OPEN_AI_KEY }}
```

Pull requests from forks are not supported by this example, as they do not receive secrets.

If the review is triggered by `workflow_run` after your CI, pass `${{ github.event.workflow_run.id }}` as `run_id`.

## Configuration

| Name | Kind | Required | Default | Description |
|------|------|----------|---------|-------------|
| `run_id` | input | Yes | | Workflow run used to find the pull request |
| `model` | input | Yes | | Model name |
| `base_url` | input | No | `https://oai.endpoints.kepler.ai.cloud.ovh.net/v1` | API base URL (OVH AI Endpoints) |
| `reasoning_effort` | input | No | empty | For example `low`, `medium` or `high`, if the model supports it |
| `temperature` | input | No | `0.2` | Model temperature |
| `max_tokens` | input | No | `60000` | Maximum output tokens |
| `OPEN_AI_KEY` | secret | Yes | | API key for the provider at `base_url` |

## Running locally

`standalone_pr_review.py` reviews a pull request and writes the result to files under `review-runs/`. It does not post anything to GitHub. Run it from the root of this repository. It needs Python 3, Bash, the GitHub CLI (`gh`) and `jq`.

```bash
pip install openai

python3 standalone_pr_review.py \
  --repository owner/repository \
  --pr 123 \
  --github-token "$GITHUB_TOKEN" \
  --api-key "$OPEN_AI_KEY" \
  --model "chosen-model-name"
```

Run with `--help` for the other options. The default `--max-tokens` is `40000`.

## Actions

| Action | Purpose |
|--------|---------|
| `scala-ai-review-prepare` | Gathers the review context |
| `scala-ai-review-describe` | Summarises the changes in the description |
| `scala-ai-review` | Reviews the implementation |
| `scala-ai-test-review` | Reviews the tests |
| `scala-ai-frontend-review` | Reviews frontend files |
| `scala-ai-review-cleanup` | Filters one review's findings |
| `scala-ai-review-publish` | Deduplicates and publishes findings |

## Tests

```bash
pip install pytest openai
python3 -m pytest actions/scala-ai-review/tests
```

## Use of AI

AI was used to write the code in this repository.

## License

This project is released into the public domain under the [Unlicense](LICENSE).