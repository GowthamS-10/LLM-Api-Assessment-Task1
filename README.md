# SDK calls and streaming

Run in PowerShell from this folder with Python 3.12. The first tiktoken run may download its vocabulary.

    py -3.12 -m venv .venv
    $py = '.venv\Scripts\python.exe'
    & $py -m pip install -r requirements.txt
    & $py demo.py

The demo checks both SDKs using simulated HTTP replies, delays and usage in a temporary database. Run the offline server with the following command.

    & $py -m uvicorn demo:app --port 8000

In another PowerShell window run

    '{"prompt":"Explain SSE briefly."}' | curl.exe -N -H "Content-Type: application/json" --data-binary '@-' http://127.0.0.1:8000/chat/stream
    curl.exe http://127.0.0.1:8000/usage

Stop the demo with Ctrl+C. For live calls copy .env.example to .env and fill in both API keys locally. Alternatively set LLM_ENV to a dotenv file path. File values override shell values. Live calls may incur charges.

    & $py llm.py
    & $py -m uvicorn api:app --port 8000

Repeat the curl commands. Keep this unauthenticated assessment server on localhost. Import ask_openai(prompt) or ask_claude(prompt, system) from llm for individual calls. The CLI times the same OpenAI prompt twice from SDK invocation to full reply or first nonempty text delta. A delta can contain several tokens. One pair is illustrative.

## Accounting

MAX_INPUT_TOKENS defaults to 4096. The o200k_base estimate includes message framing and is approximate, especially for Claude. Output is capped at 256 tokens. SSE sends JSON delta strings followed by done with usage, or error on interruption. Over-limit requests return 413 before provider access.

The calls table in usage.sqlite3 logs attempts without prompts or keys. UTC totals use provider usage and integer nanodollars. Failed or interrupted attempts without final usage appear as unknown_usage_calls and may leave costs understated. Refusals cost zero. Standard USD rates per million input/output tokens are [GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini) $0.40/$1.60 ($0.10 cached input) and [Claude Haiku 4.5](https://platform.claude.com/docs/en/models/haiku-4-5/overview) $1/$5 without prompt caching. Update RATES when pricing changes.

## Verification

Offline SDK checks passed with 60 tokens and $0.0000488 across five simulated calls. Separate curl -N output included two delta events and done, then GET /usage returned 12 tokens and $0.0000072. The live attempt returned OpenAI insufficient_quota and the Claude key was empty. No live timing was obtained.
