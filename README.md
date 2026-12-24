# LLM API Assessment Task 1

OpenAI and Claude SDK calls with token limits, cost logging and an OpenAI SSE endpoint. The input limit defaults to 4,096 tokens and uses a tiktoken estimate. SQLite records provider-reported usage and estimated cost for UTC daily totals.

## Run in PowerShell

```powershell
py -3.12 -m venv .venv
$py = '.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
& $py demo.py
& $py -m uvicorn demo:app --port 8000
```

In another terminal, test streaming and usage.

```powershell
'{"prompt":"Explain SSE briefly."}' | curl.exe -N -H "Content-Type: application/json" --data-binary '@-' http://127.0.0.1:8000/chat/stream
curl.exe http://127.0.0.1:8000/usage
```

The offline demo simulates provider replies, usage and delays. For live calls, copy `.env.example` to `.env`, add both API keys, then run `& $py llm.py` for the timing comparison or `& $py -m uvicorn api:app --port 8000` for the live API.
