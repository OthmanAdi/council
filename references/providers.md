# Choosing reviewers

The usual [host review](hosts.md) uses the agents already available in your session. No second CLI or provider key is needed. The [runner](runner.md) is optional. Its reviewers receive your selected evidence in fresh requests and cannot run tests or browse the project. Give them test results or use the host review for hands-on work.

## Use existing subscriptions

From the skill folder, preview a panel using Claude Code as the active host and Codex as a guest.

```sh
python scripts/council.py run .council/design --brief review.txt --host claude --mix --show-prompts
```

Substitute `--host codex` to reverse roles. Drop `--mix` to stay with one CLI. When the guest is missing or signed out, the runner says so and keeps the selected host for all seats. If the active CLI is unavailable, use your session's native reviewers. Once a review starts, a failed call stays visible for retry. The runner never silently replaces a failed reviewer.

Append `--execute` after inspecting the prompts and destinations. With `--mix` this permits sharing the brief and selected attachments with **both** vendors. Existing subscriptions still have usage limits. For a custom roster, name each destination explicitly, for example `--allow-remote claude-cli --allow-remote codex`. Repeat permission on subsequent calls. A roster entry can use one of the model IDs supported by your CLI or `default` for the CLI's fresh-session default.

| Roster provider | Login used |
|---|---|
| `claude-cli` | [Claude Code](https://code.claude.com/docs/en/cli-reference) signed in through Claude.ai |
| `codex` | [Codex CLI](https://developers.openai.com/codex/cli/reference/) signed in through ChatGPT |

The runner checks the chosen CLI’s login status locally. It passes the prompt on standard input and disables agent tools and session history. It runs in a fresh temporary folder, without the calling project's settings or API keys from your shell. The CLI manages its own login, including normal refresh. Council does not copy, link or edit your login files. Vendor service policies and managed settings still apply. Use a recent native or standard npm installation on a trusted PATH and a temporary directory outside any Git working tree. Update the CLI if it rejects an isolation flag.

## Local and direct API seats

| Roster provider | Endpoint | Setting |
|---|---|---|
| `ollama` | [Chat completions](https://docs.ollama.com/api/openai-compatibility) on loopback | `OLLAMA_HOST` defaults to `http://127.0.0.1:11434` |
| `openai` | [Responses](https://developers.openai.com/api/docs/guides/text) on `api.openai.com`, with `store` set to false | `OPENAI_API_KEY` |
| `gemini` | [Generate content](https://ai.google.dev/gemini-api/docs/generate-content) on `generativelanguage.googleapis.com` | `GEMINI_API_KEY` and a model ID without a `models/` prefix |
| `anthropic` | [Messages](https://platform.claude.com/docs/en/api/messages/create) on `api.anthropic.com` | `ANTHROPIC_API_KEY` |

An API key alone enables nothing. Add `--allow-remote` for every approved cloud service. Each API receives only its own key in a request header, the model ID, the seat's full prompt, any images and generation settings. The HTTP adapters ignore proxy settings and refuse redirects. Provider billing and retention policies apply.

Use your own trusted Ollama server with [cloud features disabled](https://docs.ollama.com/faq) (`OLLAMA_NO_CLOUD=1` on the server). Use HTTP on `127.0.0.1`, `localhost` (sent to `127.0.0.1`) or `[::1]`. Before sending the prompt, the adapter rejects names containing `cloud` and checks [model details](https://docs.ollama.com/api-reference/show-model-details) for a local format and no remote backing. A local proxy can misrepresent those details. Choose a model already installed on the server. Ollama requests use temperature 0.7 with no fixed seed. The structured review workflow also supplies an [Ollama JSON schema](https://docs.ollama.com/capabilities/structured-outputs).

## Screenshots and limits

Attach up to four screenshots with repeated `--image` flags, 10 MiB combined. Prefer still PNG or JPEG files and a vision-capable model. WebP is also accepted. Use only a single-frame GIF on OpenAI or Claude. For Claude keep each image within 5 MiB. Ollama must report vision support. An unsupported attachment fails the seat instead of silently resending a text-only request.

The API adapters and Claude Code send inline image bytes. Codex receives temporary image files with generated names that are removed when the client returns. Original screenshots and prompts may contain sensitive details. Check the images and the context preview before sending. Run folders retain local copies for resuming reviews.

The text request limit is 512 KiB, excluding base64 image bytes, and the response limit is 1 MiB. Check the model's own context window too. Direct HTTP calls request at most 4,096 output tokens. If an answer is cut short, narrow the review or shorten the evidence.

The timeout applies to blocking HTTP socket operations or the CLI invocation including login checks. A timeout does not guarantee that the server stopped generating. Transient errors can be retried if enabled. A retry can incur a second charge. Error messages omit raw provider diagnostics and request secrets.
