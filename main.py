import asyncio
import json
import logging
from queue import Empty, Queue
from threading import Thread

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config import STATIC_DIR
from orchestrator.engine import Orchestrator
from schemas.models import Citation, TraceEvent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Research Assistant")
orchestrator = Orchestrator()
sessions: dict[str, dict] = {}


class ChatRequest(BaseModel):
    session_id: str = ""
    message: str


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    citations: list[Citation] = []
    trace: list[TraceEvent] = []


def _build_chat_response(sid: str, state, session: dict) -> ChatResponse:
    reply = state.synthesis.answer if state.synthesis else "处理完成，但未生成回答。"
    citations = state.synthesis.citations if state.synthesis else []

    session["conversation"].append({"role": "assistant", "content": reply})
    session["state"] = state.model_dump()
    session["trace"] = [t.model_dump() for t in state.trace]
    session["citations"] = [c.model_dump() for c in citations]

    return ChatResponse(
        session_id=sid,
        reply=reply,
        citations=citations,
        trace=state.trace,
    )


def _run_orchestrator(
    sid: str,
    message: str,
    conversation: list[dict],
    progress_queue: Queue | None = None,
):
    def on_progress(event: TraceEvent) -> None:
        if progress_queue is not None:
            progress_queue.put({"type": "trace", "event": event.model_dump()})

    return orchestrator.run(sid, message, conversation, on_progress=on_progress)


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="消息不能为空")

    sid = req.session_id or Orchestrator.new_session_id()
    if sid not in sessions:
        sessions[sid] = {"conversation": []}

    session = sessions[sid]
    session["conversation"].append({"role": "user", "content": req.message})

    try:
        state = await asyncio.to_thread(
            _run_orchestrator, sid, req.message, session["conversation"], None,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except Exception as e:
        logger.exception("调研流程异常")
        raise HTTPException(status_code=500, detail=f"调研流程异常: {type(e).__name__}: {e}")

    return _build_chat_response(sid, state, session)


@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="消息不能为空")

    sid = req.session_id or Orchestrator.new_session_id()
    if sid not in sessions:
        sessions[sid] = {"conversation": []}

    session = sessions[sid]
    session["conversation"].append({"role": "user", "content": req.message})

    progress_queue: Queue = Queue()
    result_holder: dict = {}
    error_holder: dict = {}

    def worker() -> None:
        try:
            result_holder["state"] = _run_orchestrator(
                sid, req.message, session["conversation"], progress_queue,
            )
        except Exception as e:
            error_holder["error"] = e
        finally:
            progress_queue.put({"type": "_done"})

    thread = Thread(target=worker, daemon=True)
    thread.start()

    async def event_generator():
        yield f"data: {json.dumps({'type': 'start', 'session_id': sid}, ensure_ascii=False)}\n\n"

        while True:
            try:
                item = await asyncio.to_thread(progress_queue.get, True, 1.0)
            except Empty:
                yield f"data: {json.dumps({'type': 'ping'}, ensure_ascii=False)}\n\n"
                continue

            if item.get("type") == "_done":
                break
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"

        thread.join(timeout=5)

        if "error" in error_holder:
            err = error_holder["error"]
            logger.exception("调研流程异常")
            detail = str(err) if isinstance(err, (RuntimeError, ValueError)) else f"{type(err).__name__}: {err}"
            yield f"data: {json.dumps({'type': 'error', 'detail': detail}, ensure_ascii=False)}\n\n"
            return

        state = result_holder.get("state")
        if not state:
            yield f"data: {json.dumps({'type': 'error', 'detail': '未知错误'}, ensure_ascii=False)}\n\n"
            return

        response = _build_chat_response(sid, state, session)
        yield f"data: {json.dumps({'type': 'done', 'data': response.model_dump()}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/sessions/{session_id}/trace")
async def get_trace(session_id: str):
    session = sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"session_id": session_id, "trace": session.get("trace", [])}


@app.get("/api/sessions/{session_id}/sources")
async def get_sources(session_id: str):
    session = sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"session_id": session_id, "citations": session.get("citations", [])}


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8099, reload=True)
