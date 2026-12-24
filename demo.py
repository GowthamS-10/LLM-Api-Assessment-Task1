"""Offline demo using real SDK parsers with synthetic HTTP responses."""
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import httpx
from openai import OpenAI
from anthropic import Anthropic
import llm
from api import app

folder = tempfile.TemporaryDirectory()
llm.DB = Path(folder.name) / "demo.sqlite3"


def respond(request):
    body = json.loads(request.content)
    if body["model"] == llm.CLAUDE:
        assert body["system"] == "Be brief"
        return httpx.Response(200, json=dict(id="msg_demo", type="message",
            role="assistant", model=llm.CLAUDE, content=[dict(type="text", text="Hello!")],
            usage=dict(input_tokens=10, output_tokens=2)))
    result = dict(id="resp_demo", object="response", status="completed", model=llm.GPT,
        output=[dict(type="message", role="assistant", content=[
            dict(type="output_text", text="Hello!")])],
        usage=dict(input_tokens=10, input_tokens_details=dict(cached_tokens=0),
                   output_tokens=2, total_tokens=12))
    if not body.get("stream"):
        time.sleep(.3)
        return httpx.Response(200, json=result)

    def chunks():
        for delta in ["Hello", "!"]:
            time.sleep(.1)
            yield ('data: ' + json.dumps(dict(type="response.output_text.delta",
                                              delta=delta)) + '\n\n').encode()
        time.sleep(.1)
        yield ('data: ' + json.dumps(dict(type="response.completed",
                                          response=result)) + '\n\n').encode()
    return httpx.Response(200, headers={"content-type":"text/event-stream"}, content=chunks())


def offline(cls):
    def create(**kwargs):
        return cls(api_key="offline", http_client=httpx.Client(
            transport=httpx.MockTransport(respond)), **kwargs)
    return create


patch.object(llm.openai, "OpenAI", offline(OpenAI)).start()
patch.object(llm.anthropic, "Anthropic", offline(Anthropic)).start()

if __name__ == "__main__":
    from fastapi.testclient import TestClient
    print("SIMULATED responses, usage and delays")
    assert llm.ask_openai("Hi") == "Hello!"
    assert llm.ask_claude("Hi", "Be brief") == "Hello!"
    a, b = {}, {}
    llm.display("Hi", timing=a)
    llm.display("Hi", stream=True, timing=b)
    print(f"Non-streaming: first output after {a['first']:.3f} s | "
          f"Streaming: first token after {b['first']:.3f} s")
    with TestClient(app) as client:
        r = client.post("/chat/stream", json={"prompt":"Hi"})
        assert r.text.count("event: delta") == 2 and "event: done" in r.text
        assert client.post("/chat/stream", json={"prompt":" hi"*llm.LIMIT}).status_code == 413
        totals = client.get("/usage").json()
        print(totals)
        assert totals["total_tokens"] == 60 and totals["cost_usd"] == .0000488
        assert llm.query("SELECT count(*) FROM calls WHERE status='refused'")[0] == 1
        llm.query("UPDATE calls SET stamp=datetime('now','-1 day')")
        assert llm.today()["total_tokens"] == 0
        print("All checks passed")
