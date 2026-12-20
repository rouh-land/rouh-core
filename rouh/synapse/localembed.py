"""voyage-4-nano on this machine: Synapse's vectors with no Voyage key (Petar, 20 December 2026).

Petar, asking for it: "There is one real benefit - people don't have to signup for stuff and add
keys. So it is not about cost only." So a Rouh with no Voyage key makes its vectors itself, with
voyage-4-nano, the open member of Voyage's fourth family (Apache 2.0; `MongoDB/voyage-4-nano` on
Hugging Face). Its vectors are in the same space as hosted voyage-4's, as the model card says, so
a dataset's vectors stay `voyage-4`'s (`ai.SPACES`): a question embedded here finds passages Voyage
embedded, and the other way round, and adding or removing a key never needs everything embedded
again. How well the two mix on a real memory is measured per installation, on its own data, and a
dataset that does better with Voyage for its questions or passages says so in Tune
(`embed_queries_with`, `embed_documents_with`).

**What runs.** The model's own weights, exported to ONNX by Hugging Face's ONNX community
(`onnx-community/voyage-4-nano-ONNX`), run by ONNX Runtime in Rouh's own process, with the model's
own tokenizer. Measured on 20 December 2026 against the official model in PyTorch: the full
precision copy gives the same vectors (cosine 1.0000 on English, Bulgarian, short and 1,500-token
texts), the int8 copy at least 0.9994. The 4-bit copy (0.956) is not offered. Each vector is the
mean of the last layer's 2,048 numbers over every token, prompt included, cut to its first 1,024
(the model is trained so its first numbers stand alone: Matryoshka) and made unit length, the way
the model card says; the prompts are the model's own, the same words Voyage puts before a `query`
and a `document`.

**Where it comes from.** Nothing of it is in the base image or the repository. The first time it
is needed it is put in place once, by itself:

- its three libraries (`LIBRARIES`) into the extra environment, with the protected core's
  `rouh-extra-pip`, the one place a gene's library goes (`deploy/container/README.md`), as the
  first video puts ffmpeg there (`rouh/video_assembly.py`);
- its files (`FILES`) from Hugging Face, each at a pinned revision and checked against its
  SHA-256 before it is used, into `<data dir>/models/voyage-4-nano/`, which stays.

A question asked while it is still being put in place is answered by words alone and says why,
as one with no key always was; stored passages wait for it.

**What it costs the machine.** The full precision copy is 1.4 GB on disk and about 1.6 GB in
memory once loaded (1.4 to 2.4 GB measured), and about 1 GB more while it reads, given back after:
it reads at most 2,048 tokens at once (`WINDOW`), with no memory pool of ONNX Runtime's own,
because a reading's memory grows with the square of its length and the pool kept the largest.
The int8 copy is 0.4 GB (`ROUH_LOCAL_EMBED_VARIANT`), which on a processor without int8 dot-product instructions (a Ryzen 7 3700X) is slower, not faster.
On that Ryzen, busy with other work, a question took 50 to 95 ms with four threads (133 ms at the
90th percentile), and stored passages went at about 550 tokens a second. One
embedding uses at most `ROUH_LOCAL_EMBED_THREADS` threads (half the processors, at most four, when
unset), its threads sleep rather than spin between requests, one batch runs at a time, and a
question goes before stored passages waiting their turn, so a memory gather never waits behind a
night's backfill for more than one small batch.

**Written down like every model call.** It is asked through an HTTP client of the call log's
(`llmlog.local_embed_client`) whose transport is this module, never the network, so every request
is a row of `llm_requests`, provider `local`, priced at nothing, with the tokens it read.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib
import json
import logging
import os
import shutil
import site
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

from ..config import config

log = logging.getLogger("rouh.synapse.localembed")

MODEL = "voyage-4-nano"
#: The prompts the model was trained with (its `config_sentence_transformers.json`): the same words
#: Voyage's API puts before a query and a document.
PROMPTS = {"query": "Represent the query for retrieving supporting documents: ",
           "document": "Represent the document for retrieval: "}
#: `<|endoftext|>`, the model's padding.
PAD = 151643
#: The longest input the model reads; Synapse cuts a text at 24,000 characters before it gets here.
MAX_TOKENS = 32000
#: A batch holds at most this many tokens (padding counted), so a question waits behind one batch
#: of stored passages for a second or two at most.
BATCH_TOKENS = 4096
BATCH_MOST = 32
#: The longest piece the model reads at once (`embed`): 2,048 tokens took about 1.1 GB above the
#: loaded model and gave it back afterwards, measured on 20 December 2026; 4,096 took 2.6 GB, and
#: it grows with the square of the length.
WINDOW = 2048
#: A batch at least this wide gives its memory back as soon as it is read.
TRIM_FROM = 1024

HUB = "https://huggingface.co"
#: The libraries, held to the base's own pins by `rouh-extra-pip`.
LIBRARIES = ("onnxruntime==1.32.0", "tokenizers==0.22.2", "numpy==2.5.5")
#: (repository, revision, path, bytes, sha256), pinned: a file that does not match is never used.
TOKENIZER = ("MongoDB/voyage-4-nano", "587d8d6dcaec029a9779c2098d6af020e4a07c01", "tokenizer.json", 7031645,
             "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539")
_ONNX = ("onnx-community/voyage-4-nano-ONNX", "fb6f32cceb63b6eac92e1fdc08e00d03c41cdf5a")
FILES = {
    "fp32": (TOKENIZER,
             (*_ONNX, "onnx/model.onnx", 227302, "71197bbd7550b266ebe3d38be66bb3f96493bf4a4f8ef1337f46489db45f5d24"),
             (*_ONNX, "onnx/model.onnx_data", 1406767104,
              "637c07c9e7bdca172af40b203822d3c247826954af9138f2f6a363bc67595e13")),
    "int8": (TOKENIZER,
             (*_ONNX, "onnx/model_quantized.onnx", 268076,
              "e2999ae63b575e34b7bef6a513f48c7f7701cebfb1bfffcb9db23ab0db324157"),
             (*_ONNX, "onnx/model_quantized.onnx_data", 421625856,
              "db94fc1655db1a1b55f67f7019ebbd803142f54e1bd83cfd1c2d6faadd6a648c")),
}
#: How long after a failed attempt to put it in place another is made.
RETRY_AFTER = 600
#: How long stored passages wait for it to be put in place before their job tries again later.
DOCUMENT_WAIT = 1800


class NotReady(RuntimeError):
    """voyage-4-nano is not in place on this machine yet, or could not be put in place."""


# --- where it stands ---------------------------------------------------------------------------

def enabled() -> bool:
    return bool(getattr(config, "local_embed", True))


def variant() -> str:
    v = str(getattr(config, "local_embed_variant", "") or "fp32").strip().lower()
    return v if v in FILES else "fp32"


def threads() -> int:
    n = int(getattr(config, "local_embed_threads", 0) or 0)
    return n if n > 0 else max(1, min(4, (os.cpu_count() or 2) // 2))


def folder() -> Path:
    return Path(config.data_dir) / "models" / MODEL


def _path(f: tuple) -> Path:
    repo, rev, path = f[0], f[1], f[2]
    return folder() / repo.replace("/", "--") / rev[:12] / path


_lock = threading.Lock()            # putting it in place, once at a time
_state: dict = {"engine": None, "preparing": False, "error": "", "failed_at": 0.0, "ready_at": 0.0,
                "load_s": None, "where": ""}
_test_engine = None


def state() -> dict:
    """What a page or a check says about it: on, ready, being put in place, or why not."""
    return {"model": MODEL, "on": enabled(), "variant": variant(), "threads": threads(),
            "ready": _test_engine is not None or _state["engine"] is not None,
            "preparing": bool(_state["preparing"]), "error": _state["error"], "folder": str(folder()),
            "files_here": all(_path(f).is_file() for f in FILES[variant()]), "load_seconds": _state["load_s"]}


def ready() -> bool:
    return _test_engine is not None or _state["engine"] is not None


# --- putting it in place -----------------------------------------------------------------------

def _extra_site() -> str:
    py = f"python{sys.version_info[0]}.{sys.version_info[1]}"
    return os.path.join(os.environ.get("ROUH_EXTRA", "/extra"), py, "lib", py, "site-packages")


def _installer() -> str:
    for one in (os.environ.get("ROUH_EXTRA_PIP", ""),
                os.path.join(os.environ.get("ROUH_GUARD_BIN", "/opt/rouh-guard/bin"), "rouh-extra-pip"),
                shutil.which("rouh-extra-pip") or ""):
        if one and os.path.isfile(one) and os.access(one, os.X_OK):
            return one
    return ""


def _have_libraries() -> bool:
    importlib.invalidate_caches()
    try:
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
    except Exception:  # noqa: BLE001 - any failure to import is "not here"
        return False
    return True


def _install_libraries() -> None:
    if _have_libraries():
        return
    tool = _installer()
    if not tool:
        raise NotReady("ONNX Runtime is not installed here and there is no rouh-extra-pip to install it with: "
                       "install " + " ".join(LIBRARIES) + ".")
    log.info("installing %s into the extra environment for voyage-4-nano", " ".join(LIBRARIES))
    r = subprocess.run([tool, "install", *LIBRARIES], capture_output=True, text=True, timeout=1800)
    if r.returncode:
        said = (r.stderr or r.stdout or "").strip().splitlines()
        raise NotReady("the libraries voyage-4-nano needs could not be installed"
                       + (f": {said[-1][:200]}" if said else "."))
    where = _extra_site()
    if os.path.isdir(where) and where not in sys.path:
        site.addsitedir(where)
    if not _have_libraries():
        raise NotReady("the libraries voyage-4-nano needs were installed and still do not import; Rouh's next "
                       "start will find them.")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _fetch(f: tuple) -> None:
    """One file, from its pinned revision, checked before it is kept."""
    repo, rev, path, size, sha = f
    dest = _path(f)
    if dest.is_file() and dest.stat().st_size == size:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    url = f"{HUB}/{repo}/resolve/{rev}/{path}"
    log.info("fetching %s (%d MB) for voyage-4-nano", url, size // 1_000_000)
    with httpx.stream("GET", url, follow_redirects=True, timeout=httpx.Timeout(60.0, connect=20.0)) as r:
        if r.status_code != 200:
            raise NotReady(f"Hugging Face answered {r.status_code} for {repo}/{path}")
        with open(part, "wb") as out:
            for block in r.iter_bytes(1 << 20):
                out.write(block)
    got = _sha256(part)
    if got != sha:
        part.unlink(missing_ok=True)
        raise NotReady(f"{repo}/{path} from Hugging Face is not the file Rouh pinned (sha256 {got[:12]}, "
                       f"wanted {sha[:12]}): not used")
    os.replace(part, dest)


class Engine:
    """The model, loaded: its tokenizer and an ONNX Runtime session."""

    def __init__(self, files: tuple, n_threads: int) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tok = Tokenizer.from_file(str(_path(files[0])))
        self.tok.no_padding()
        self.tok.enable_truncation(MAX_TOKENS)
        so = ort.SessionOptions()
        so.intra_op_num_threads = n_threads
        so.inter_op_num_threads = 1
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        # No memory pool of ONNX Runtime's own, and no memory plan kept for every shape of input:
        # with them the server kept the most the longest text ever needed (3.8 GB after one 4,096
        # token passage, 15 to 23 GB on 20 December 2026), and without them it is back to the
        # loaded model after each one (0.8 GB). A few per cent slower.
        so.enable_cpu_mem_arena = False
        so.enable_mem_pattern = False
        # Its threads sleep between requests rather than spin: this machine runs everything else too.
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        so.add_session_config_entry("session.inter_op.allow_spinning", "0")
        self.session = ort.InferenceSession(str(_path(files[1])), so, providers=["CPUExecutionProvider"])

    def tokenize(self, texts: list[str]) -> list[list[int]]:
        return [list(e.ids) for e in self.tok.encode_batch(texts)]

    def forward(self, batch: list[list[int]], dims: int) -> list[list[float]]:
        import numpy as np

        width = max(len(ids) for ids in batch)
        ids = np.full((len(batch), width), PAD, dtype=np.int64)
        mask = np.zeros((len(batch), width), dtype=np.int64)
        for i, one in enumerate(batch):
            ids[i, :len(one)] = one
            mask[i, :len(one)] = 1
        hidden = self.session.run(["last_hidden_state"], {"input_ids": ids, "attention_mask": mask})[0]
        m = mask[..., None].astype(hidden.dtype)
        pooled = (hidden * m).sum(axis=1) / np.maximum(m.sum(axis=1), 1.0)
        return pooled[:, :dims].astype(np.float64).tolist()


def prepare(*, wait: bool = True, timeout: float = DOCUMENT_WAIT) -> bool:
    """Put it in place now (libraries, files, loaded), or wait for the one doing it. True once ready.
    With `wait` False it starts in the background, if it is not already under way, and says whether it
    is ready now."""
    if ready():
        return True
    if not enabled():
        raise NotReady("voyage-4-nano is turned off on this machine (ROUH_LOCAL_EMBED=off)")
    if not wait:
        prepare_soon()
        return ready()
    began = time.time()
    while not _lock.acquire(timeout=5):
        if time.time() - began > timeout:
            raise NotReady("voyage-4-nano is still being put in place on this machine")
    try:
        if _state["engine"] is not None:
            return True
        if _state["error"] and time.time() - _state["failed_at"] < RETRY_AFTER:
            raise NotReady(_state["error"])
        _state["preparing"] = True
        try:
            _install_libraries()
            files = FILES[variant()]
            for f in files:
                _fetch(f)
            t = time.time()
            _state["engine"] = Engine(files, threads())
            _state["load_s"] = round(time.time() - t, 1)
            _state.update(error="", ready_at=time.time(), where=str(_path(files[1])))
            log.info("voyage-4-nano is ready (%s, %d threads, loaded in %.1f s)", variant(), threads(),
                     _state["load_s"])
            return True
        except NotReady as exc:
            _state.update(error=str(exc), failed_at=time.time())
            raise
        except Exception as exc:  # noqa: BLE001 - said, and tried again later
            _state.update(error=f"{type(exc).__name__}: {exc}"[:300], failed_at=time.time())
            raise NotReady(_state["error"]) from exc
        finally:
            _state["preparing"] = False
    finally:
        _lock.release()


def prepare_soon() -> None:
    """Start putting it in place in the background, once, so the first question finds it ready."""
    if ready() or not enabled() or _state["preparing"] or _lock.locked():
        return
    if _state["error"] and time.time() - _state["failed_at"] < RETRY_AFTER:
        return

    def go():
        with contextlib.suppress(NotReady):
            prepare(wait=True)

    threading.Thread(target=go, name="voyage-4-nano-prepare", daemon=True).start()


@contextlib.contextmanager
def using(engine):
    """A stand-in engine (`tokenize`, `forward`) for a check, in place of the real one."""
    global _test_engine
    was, _test_engine = _test_engine, engine
    try:
        yield engine
    finally:
        _test_engine = was


# --- embedding ---------------------------------------------------------------------------------

_turn = threading.Lock()            # one batch at a time
_waiting = threading.Condition()
_questions = 0


@contextlib.contextmanager
def _go(question: bool):
    """One batch's turn: questions go first, stored passages wait while any question waits."""
    global _questions
    if question:
        with _waiting:
            _questions += 1
    try:
        if not question:
            with _waiting:
                _waiting.wait_for(lambda: _questions == 0, timeout=30)
        with _turn:
            yield
    finally:
        if question:
            with _waiting:
                _questions -= 1
                _waiting.notify_all()


def _unit(v: list[float]) -> list[float]:
    n = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / n for x in v]


def _windows(ids: list[int], prompt: list[int]) -> list[list[int]]:
    """One text's tokens as the pieces the model reads, each at most `WINDOW` long: the whole of it
    when it fits, otherwise its first `WINDOW` tokens and then the rest in pieces, each after the
    model's prompt again so every piece is read as what it is."""
    if len(ids) <= WINDOW:
        return [ids]
    out, step = [ids[:WINDOW]], max(1, WINDOW - len(prompt))
    for at in range(WINDOW, len(ids), step):
        out.append(prompt + ids[at:at + step])
    return out


def embed(texts: list[str], input_type: str, dims: int) -> tuple[list[list[float]], int]:
    """Vectors for these texts and the tokens read, in their order. A question never waits for the
    model to be put in place (`NotReady`); stored passages do.

    A text longer than `WINDOW` tokens is read in pieces and its vector is the mean of every token
    over all of them, as one reading would make it, only without each token looking at the ones in
    the other pieces. That keeps the memory one reading takes to about a gigabyte, however long the
    text: on 20 December 2026 whole passages of up to 32,000 tokens went through in one reading,
    and the attention of one such reading grows with the square of its length, so the server held
    15 to 23 GB and the machine killed it ten times that afternoon."""
    if input_type not in PROMPTS:
        raise ValueError("input_type is query or document")
    engine = _test_engine or _state["engine"]
    if engine is None:
        if input_type == "query":
            prepare(wait=False)
            raise NotReady("voyage-4-nano is being put in place on this machine")
        prepare(wait=True)
        engine = _state["engine"]
    ids = engine.tokenize([PROMPTS[input_type] + (t or " ") for t in texts])
    ids = [one[:MAX_TOKENS] for one in ids]
    prompt: list[int] = []
    if any(len(one) > WINDOW for one in ids):
        prompt = engine.tokenize([PROMPTS[input_type]])[0]
    pieces = [(k, w) for k, one in enumerate(ids) for w in _windows(one, prompt)]
    order = sorted(range(len(pieces)), key=lambda i: len(pieces[i][1]))
    sums: list[list[float] | None] = [None] * len(ids)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and j - i < BATCH_MOST:
            width, n = len(pieces[order[j]][1]), j - i + 1
            # Padding counted, and the attention's own size (pieces times width squared) kept to one
            # full window's, so two long pieces are never read at once.
            if n * width > BATCH_TOKENS or n * width * width > WINDOW * WINDOW:
                break
            j += 1
        take = order[i:j]
        with _go(input_type == "query"):
            got = engine.forward([pieces[k][1] for k in take], dims)
        for k, v in zip(take, got):
            text, weight = pieces[k][0], len(pieces[k][1])
            v = [x * weight for x in list(v)[:dims]]
            sums[text] = v if sums[text] is None else [a + b for a, b in zip(sums[text], v)]
        if len(pieces[take[-1]][1]) >= TRIM_FROM and _test_engine is None:
            # What a long reading used goes back to the machine now, not at the next two-minute trim.
            with contextlib.suppress(Exception):
                from .. import memtrim
                memtrim.trim()
        i = j
    return [_unit(v) if v else [] for v in sums], sum(len(w) for _, w in pieces)


# --- asked like a model over HTTP, so the call log writes it down ------------------------------

class Transport(httpx.AsyncBaseTransport):
    """Voyage's embeddings API, answered here: `POST .../v1/embeddings` with `input`, `input_type` and
    `output_dimension`, in a thread so Synapse's event loop never waits on the processor."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        import asyncio

        if request.method != "POST" or not request.url.path.rstrip("/").endswith("/embeddings"):
            return httpx.Response(404, json={"detail": "only /v1/embeddings is here"})
        try:
            body = json.loads(await request.aread() or b"{}")
            texts = [str(t) for t in body.get("input") or []]
            dims = int(body.get("output_dimension") or 1024)
            kind = str(body.get("input_type") or "document")
        except (ValueError, TypeError):
            return httpx.Response(400, json={"detail": "the request is not Voyage's shape"})
        try:
            vectors, tokens = await asyncio.to_thread(embed, texts, kind, dims)
        except NotReady as exc:
            return httpx.Response(503, json={"detail": str(exc)[:300]})
        return httpx.Response(200, json={
            "object": "list", "model": MODEL,
            "data": [{"object": "embedding", "index": i, "embedding": v} for i, v in enumerate(vectors)],
            "usage": {"total_tokens": tokens}})


URL = "http://voyage-4-nano.local/v1/embeddings"
