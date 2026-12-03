"""Audited finite API adapter and isolated local embedding process."""
import asyncio
import time
import numpy as np
from support import *


class BudgetStop(BaseException):
    pass


class Embeddings:
    def __init__(self, run, output):
        self.run, self.output = run, output
        self.process = None
        self.lock = asyncio.Lock()
        self.events = []

    async def __call__(self, texts, context="document", **kwargs):
        async with self.lock:
            if self.process is None:
                self.log = (self.output / f"{stamp()}_local_nv_worker.log").open("w")
                self.process = await asyncio.create_subprocess_exec(HIPPO_PY, "-u", str(HERE / "nv_worker.py"), "--run", str(self.run),
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=self.log)
                ready = await self.process.stdout.readline()
                if not ready:
                    raise RuntimeError("Local NV worker failed before readiness; inspect its private log")
                assert json.loads(ready)["ready"]
            self.process.stdin.write((json.dumps({"texts": texts, "context": context}, ensure_ascii=False) + "\n").encode())
            await self.process.stdin.drain()
            line = await self.process.stdout.readline()
            if not line:
                raise RuntimeError("Local NV worker exited; inspect its private log")
            result = json.loads(line)
            if "error" in result:
                raise RuntimeError(result["error"] + ": " + result["message"])
            vectors = np.stack([np.load(p, allow_pickle=False) for p in result["files"]])
            assert vectors.shape == (len(texts), 4096)
            self.events.append({"time": now(), "context": context, "texts": texts, **result})
            write(self.output / "embedding_events.json", self.events)
            return vectors

    async def close(self):
        if self.process and self.process.returncode is None:
            self.process.stdin.write(b'{"stop":true}\n')
            await self.process.stdin.drain()
            await self.process.wait()
        if hasattr(self, "log"):
            self.log.close()


class API:
    def __init__(self, run, output, online=True):
        self.run, self.output, self.online = run, output, online
        self.folder = run / "api_cache"
        self.folder.mkdir(exist_ok=True)
        self.events = []
        self.lock = asyncio.Lock()
        self.client = None
        self.protocol = read(run / "frozen_protocol.json")["LLM"]

    async def __call__(self, prompt, system_prompt=None, history_messages=None, **kwargs):
        messages = ([{"role": "system", "content": system_prompt}] if system_prompt else [])
        messages += list(history_messages or [])
        messages.append({"role": "user", "content": prompt})
        payload = {"model": self.protocol["model"], "messages": messages, "temperature": 0,
                   "seed": 42, "max_tokens": 4000}
        if kwargs.get("response_format"):
            payload["response_format"] = kwargs["response_format"]
        key = digest(payload)
        target = self.folder / key
        async with self.lock:
            if (target / "response.json").exists():
                response = read(target / "response.json")
                if response.get("finish_reason") != "stop" or not response.get("text"):
                    raise BudgetStop("Cached response is incomplete; no automatic retry")
                self.events.append({"time": now(), "key": key, "cache_hit": True, "network_call": False})
                write(self.output / "api_events.json", self.events)
                return response["text"]
            if not self.online:
                write(self.output / "missing_request.json", payload)
                raise BudgetStop("Diagnostic requested a new LLM response; no online calls allowed in this stage")
            attempts = list(self.folder.glob("*/attempt.json"))
            if len(attempts) >= self.protocol["hard_call_cap"]:
                raise BudgetStop("Frozen small-pilot API cap reached")
            if (target / "attempt.json").exists():
                raise BudgetStop("This exact request already failed; automatic retries are disabled")
            target.mkdir(exist_ok=False)
            write(target / "request.json", payload)
            write(target / "attempt.json", {"started_at": now(), "caller": str(self.output), "number": len(attempts)+1})
            if self.client is None:
                from openai import AsyncOpenAI
                values = read(Path("/home/anaconda/envs/hippoattack/conda-meta/state")).get("env_vars", {})
                key_value = os.environ.get("OPENAI_API_KEY") or values.get("OPENAI_API_KEY")
                base = os.environ.get("OPENAI_BASE_URL") or values.get("OPENAI_BASE_URL")
                if not key_value:
                    raise BudgetStop("Authorized hippoattack credential missing")
                self.client = AsyncOpenAI(api_key=key_value, base_url=base, max_retries=0, timeout=120.)
            started = time.perf_counter()
            try:
                response = await self.client.chat.completions.create(**payload)
                text = response.choices[0].message.content
                reason = response.choices[0].finish_reason
                artifact = {"text": text, "finish_reason": reason, "usage": response.usage.model_dump() if response.usage else None,
                            "model_returned": response.model, "id": response.id, "seconds": time.perf_counter()-started,
                            "request_sha256": key, "returned_at": now()}
                write(target / "response.json", artifact)
                self.events.append({"time": now(), "key": key, "cache_hit": False, "network_call": True, "seconds": artifact["seconds"], "usage": artifact["usage"]})
                write(self.output / "api_events.json", self.events)
                if reason != "stop" or not text:
                    raise BudgetStop("Incomplete model response preserved; no truncated extraction accepted")
                return text
            except BaseException as exc:
                # The exception can include endpoint/auth details: retain only type/status.
                write(target / "failure.json", {"type": type(exc).__name__, "http_status": getattr(exc, "status_code", None), "retry": False, "time": now()})
                raise BudgetStop("API call failed: " + type(exc).__name__ + "; sanitized failure record preserved") from None

    async def close(self):
        if self.client:
            await self.client.close()
