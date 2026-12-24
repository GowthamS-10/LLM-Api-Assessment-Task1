import json
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from llm import generate, today, TooLong

app = FastAPI()
app.get("/usage")(today)


class Request(BaseModel):
    prompt: str = Field(min_length=1)


def event(name, value):
    return f"event: {name}\ndata: {json.dumps(value)}\n\n"


@app.post("/chat/stream")
def stream(body: Request):
    tokens = generate(body.prompt, stream=True)
    # Check for refusals before sending HTTP headers.
    try:
        first = next(tokens)
    except TooLong as exc:
        raise HTTPException(413, str(exc)) from None
    except Exception:
        raise HTTPException(502, "Provider unavailable") from None

    def events():
        try:
            item = first
            while isinstance(item, str):
                yield event("delta", item)
                item = next(tokens)
            yield event("done", item)
        except Exception:
            yield event("error", "Stream interrupted")
        finally:
            tokens.close()

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control":"no-cache", "X-Accel-Buffering":"no"})
