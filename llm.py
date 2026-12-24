import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from time import perf_counter

import anthropic
import openai
import tiktoken
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(os.getenv("LLM_ENV", ROOT / ".env"), override=True)
DB = ROOT / "usage.sqlite3"
GPT = "gpt-4.1-mini"
CLAUDE = "claude-haiku-4-5-20251001"
LIMIT = int(os.getenv("MAX_INPUT_TOKENS", "4096"))
# Nanodollars per token, ordered as regular input, cached input, output.
RATES = {GPT: (400, 100, 1600), CLAUDE: (1000, 100, 5000)}
encoding = tiktoken.get_encoding("o200k_base")


class TooLong(ValueError):
    pass


def count_tokens(messages):
    return 3 + sum(3 + sum(len(encoding.encode_ordinary(s)) for s in
                           (m["role"], m["content"])) for m in messages)


def query(sql, params=()):
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS calls (
            stamp TEXT DEFAULT CURRENT_TIMESTAMP, model TEXT, streaming INTEGER,
            status TEXT, input INTEGER, cached INTEGER, output INTEGER, nano INTEGER)""")
        return db.execute(sql, params).fetchone()


def today():
    tokens, nano, unknown = query("""SELECT coalesce(sum(input+output),0),
        coalesce(sum(nano),0), count(*) FILTER (WHERE status='unknown')
        FROM calls WHERE stamp >= date('now')""")
    return dict(total_tokens=tokens, cost_usd=nano / 1e9, unknown_usage_calls=unknown)


@contextmanager
def call(model, messages, streaming=False):
    data = {"model": model}
    status = "unknown"
    try:
        if count_tokens(messages) > LIMIT:
            status = "refused"
            raise TooLong(f"Input exceeds {LIMIT} estimated tokens")
        yield data
        status = "ok"
    finally:
        i, c, o = (data.get(k, 0) for k in ("input", "cached", "output"))
        a, b, d = RATES[model]
        nano = (i-c)*a + c*b + o*d
        data.update(cost_usd=nano / 1e9, total_tokens=i+o)
        query("""INSERT INTO calls(model,streaming,status,input,cached,output,nano)
                 VALUES(?,?,?,?,?,?,?)""", (data["model"], streaming, status, i, c, o, nano))


def generate(prompt, system=None, stream=False, timing=None):
    messages = [{"role": "user", "content": prompt}]
    if system is not None:
        with call(CLAUDE, [{"role":"system","content":system}] + messages) as data:
            with anthropic.Anthropic(max_retries=0, timeout=30) as client:
                r = client.messages.create(model=CLAUDE, system=system,
                                           messages=messages, max_tokens=256)
                u = r.usage
                data.update(model=r.model, input=u.input_tokens, cached=0, output=u.output_tokens)
                yield "".join(part.text for part in r.content if part.type == "text")
    else:
        with call(GPT, messages, stream) as data:
            with openai.OpenAI(max_retries=0, timeout=30) as client:
                args = dict(model=GPT, input=messages, max_output_tokens=256, store=False)
                start = perf_counter()
                if stream:
                    r = None
                    with client.responses.create(**args, stream=True) as events:
                        for e in events:
                            if e.type == "response.output_text.delta" and e.delta:
                                if timing is not None:
                                    timing.setdefault("first", perf_counter()-start)
                                yield e.delta
                            elif e.type in ("response.completed", "response.incomplete"):
                                r = e.response
                    if r is None:
                        raise RuntimeError("Missing final response")
                else:
                    r = client.responses.create(**args)
                    if timing is not None:
                        timing["first"] = perf_counter()-start
                    yield r.output_text
                u = r.usage
                data.update(model=r.model, input=u.input_tokens, output=u.output_tokens,
                            cached=u.input_tokens_details.cached_tokens)
    yield data


def display(*args, **kwargs):
    answer = []
    for item in generate(*args, **kwargs):
        if isinstance(item, str):
            print(item, end="", flush=True)
            answer.append(item)
        else:
            print("\n", item)
    return "".join(answer)


def ask_openai(prompt):
    return display(prompt)


def ask_claude(prompt, system):
    return display(prompt, system)


if __name__ == "__main__":
    prompt = "Explain server-sent events in two sentences."
    normal, live = {}, {}
    try:
        display(prompt, timing=normal)
        display(prompt, stream=True, timing=live)
        if "first" in live:
            print(f"Non-streaming: first output after {normal['first']:.3f} s | "
                  f"Streaming: first token after {live['first']:.3f} s")
    except Exception as exc:
        print("OpenAI failed", type(exc).__name__, getattr(exc, "code", ""))
    if os.getenv("ANTHROPIC_API_KEY"):
        try:
            ask_claude(prompt, "Answer concisely.")
        except Exception as exc:
            print("Claude failed", type(exc).__name__)
    else:
        print("Claude skipped: ANTHROPIC_API_KEY missing")
