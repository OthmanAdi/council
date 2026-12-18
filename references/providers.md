# Text reviewers

Follow the [runner guide](runner.md) to choose each reviewer’s job, provider and exact model. These seats read the supplied text. For browser measurements, running tests or inspecting a local checkout, use [host subagents](hosts.md).

| Provider | Endpoint | Setting |
|---|---|---|
| `ollama` | [Chat completions](https://docs.ollama.com/api/openai-compatibility) on loopback | `OLLAMA_HOST` defaults to `http://127.0.0.1:11434` |
| `openai` | [Responses](https://developers.openai.com/api/docs/guides/text) on `api.openai.com`, with `store` set to false | `OPENAI_API_KEY` |
| `gemini` | [Generate content](https://ai.google.dev/api/generate-content) on `generativelanguage.googleapis.com` | `GEMINI_API_KEY` and a model ID without the `models/` prefix |
| `anthropic` | [Messages](https://platform.claude.com/docs/en/api/messages/create) on `api.anthropic.com` | `ANTHROPIC_API_KEY` |

## What goes out

Each selected service receives its model ID, the full seat prompt including any evidence you put in it, and generation settings. Review that text before granting access. For example, append `--allow-remote openai --allow-remote gemini` to `python scripts/council.py run` to allow those two providers. Each cloud API gets only its own key, in a request header. Keep keys out of briefs and run files. Provider billing and retention policies apply.

The adapter reads no CLI logins or project files, follows no redirects and ignores proxy variables. It never picks a different model or provider on failure.

## Local Ollama

Use your own trusted Ollama server with [cloud features disabled](https://docs.ollama.com/faq) (`OLLAMA_NO_CLOUD=1` on the server). Use HTTP on `127.0.0.1`, `localhost` (sent to `127.0.0.1`) or `[::1]`. Before sending the prompt, the adapter rejects names containing `cloud` and checks [model details](https://docs.ollama.com/api-reference/show-model-details) for a local format and no remote backing. A local proxy can misrepresent those details. Choose a model already installed on the server. Ollama requests use temperature 0.7 with no fixed seed.

For the structured review workflow the runner also supplies an [Ollama JSON schema](https://docs.ollama.com/capabilities/structured-outputs) for valid fields, recheck IDs and statuses. The matched benchmark uses the same plain-text classification task on both sides. Every workflow still validates what came back.

## If a seat fails

The JSON request must fit in 512 KiB and the response in 1 MiB. Check the model’s own context window too. Each call requests at most 4,096 output tokens. If an answer is cut short, narrow the review or shorten the evidence. Check the key and model ID for authorization or model errors.

The timeout applies to blocking socket operations. Ollama deducts the time spent checking the model before sending the prompt. A timeout does not guarantee that the server stopped generating. The adapter marks timeouts, connection failures, HTTP 408, 429 and server errors as retryable. Retrying may incur a second charge. Errors omit response bodies and request secrets.
