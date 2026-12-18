"""Local API and a single-user, in-process CAN demo. No physical vehicle interface."""

import secrets
import sys
import time
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, BackgroundTasks
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel, ConfigDict, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware

import model_client
from agent import Request, Snapshot, run, validate, manual
from storage import audit

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT.parent))
from can_sim.server import Simulation

app = FastAPI(title="座舱助手", version="2.1")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.middleware("http")
async def local_only(request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        if origin and origin != f"{request.url.scheme}://{request.headers.get('host')}":
            return JSONResponse({"error": "仅允许同源调用"}, 403)
        length = request.headers.get("content-length", "")
        if not length.isdecimal() or not 0 < int(length) <= 20000:
            return JSONResponse({"error": "请求长度无效"}, 413)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
@app.exception_handler(ValueError)
@app.exception_handler(TypeError)
@app.exception_handler(KeyError)
@app.exception_handler(RuntimeError)
async def fail(request, exc):
    text = (
        str(exc)
        if type(exc) in (ValueError, RuntimeError) and len(str(exc)) < 90
        else "请求或模型输出格式有误"
    )
    return JSONResponse({"error": text}, 503 if isinstance(exc, RuntimeError) else 422)


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")


@app.get("/health")
def health():
    providers = model_client.catalog()
    return {
        "online": bool(providers),
        "providers": providers,
        "chunks": len(manual.docs),
        "service": "Cabin 2.1",
    }


@app.post("/plan")
def plan(r: Request, tasks: BackgroundTasks):
    result = run("plan", r)
    tasks.add_task(audit, "plan", result["mode"], len(result["actions"]))
    return result


@app.post("/manual")
def ask(r: Request, tasks: BackgroundTasks):
    result = run("manual", r)
    tasks.add_task(audit, "manual", result["mode"], len(result["sources"]))
    return result


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str
    accept: StrictBool


class Demo:
    """One local simulated car. Bind each proposal to a revision and one-use ticket."""

    def __init__(self):
        self.bus = Simulation()
        self.bus.tick()
        self.lock = Lock()
        self.version = 0
        self.token = 0
        self.pending = {}

    def snapshot(self):
        values = self.bus.observed
        return Snapshot(
            driver=values["temperature", 0]["value"] / 10,
            passenger=values["temperature", 1]["value"] / 10,
            fan=values["fan", 0]["value"],
            step=0.1,
            windows=[values["window", i]["value"] for i in range(4)],
        )

    def preview(self, r):
        with self.lock:
            version = self.version
            state = self.snapshot()
        result = run("plan", r.model_copy(update={"state": state}))
        with self.lock:
            if self.version != version:
                raise ValueError("车辆状态已更新，请重新生成")
            if result["actions"]:
                ticket = secrets.token_urlsafe(24)
                while len(self.pending) >= 32:
                    self.pending.pop(next(iter(self.pending)))
                self.pending[ticket] = (version, time.monotonic() + 60, result["actions"])
                result["ticket"] = ticket
            return dict(result, state=state)

    def confirm(self, req):
        with self.lock:
            record = self.pending.pop(req.ticket, None)
            if not record or record[0] != self.version or record[1] < time.monotonic():
                raise ValueError("计划已过期或已使用，请重新生成")
            if not req.accept:
                return {"state": self.snapshot(), "status": "已取消", "frames": []}
            actions = validate({"actions": record[2]}, self.snapshot())["actions"]
            self.version += 1
            tokens = []
            for step in actions:
                self.token += 1
                tokens.append(self.token)
                kind = step["tool"][4:]
                value = round(step["value"] * (10 if kind == "temperature" else 1))
                self.bus.command(dict(kind=kind, area=step["area"], value=value, token=self.token))
            # Accelerated virtual ticks. Report only matching ECU feedback frames.
            for _ in range(21):
                self.bus.tick()
                if all(self.bus.requests[t]["status"] == "success" for t in tokens):
                    break
            results = []
            for t in tokens:
                entry = self.bus.requests[t]
                actual = self.bus.observed[entry["kind"], entry["area"]]["value"]
                results.append(entry["status"] == "success" and actual == entry["value"])
            frames = [
                f
                for f in self.bus.logs
                if f["token"] in tokens and (f["direction"] == "TX" or not f["moving"])
            ]
            unique = {(f["direction"], f["token"]): f for f in frames}
            return {
                "state": self.snapshot(),
                "status": "全部回读确认" if all(results) else "部分结果未确认",
                "confirmed": results,
                "frames": sorted(unique.values(), key=lambda f: f["seq"]),
            }


demo = Demo()


@app.get("/demo/state")
def state():
    with demo.lock:
        return demo.snapshot()


@app.post("/demo/preview")
def preview(r: Request, tasks: BackgroundTasks):
    result = demo.preview(r)
    tasks.add_task(audit, "demo_plan", result["mode"], len(result["actions"]))
    return result


@app.post("/demo/confirm")
def confirm(r: Confirm, tasks: BackgroundTasks):
    result = demo.confirm(r)
    tasks.add_task(
        audit,
        "demo_confirm" if r.accept else "demo_cancel",
        "can",
        sum(result.get("confirmed", [])),
    )
    return result


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8766, access_log=False)
