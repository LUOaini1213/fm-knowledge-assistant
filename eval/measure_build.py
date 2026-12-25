"""How long does `python -m fmka.cli build` take on the processor, how much memory does it use, and how large is the index?

python eval/measure_build.py            builds an index of the official documents beside the real one, without a graphics card,
                                        deletes it again and writes eval/results/build.json
python eval/measure_build.py --start    measures only how long the real index takes to load, and adds that to the file
"""
import datetime
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ["CUDA_VISIBLE_DEVICES"] = "-1"  # before the search model is loaded
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_quotes import RESULTS, commit, write  # noqa: E402

from fmka import index  # noqa: E402


def most_memory():
    """The most memory that this process has used so far, in GB; None where the system does not say it in this way."""
    try:
        import psutil
        return round(psutil.Process().memory_info().peak_wset / 1e9, 1)
    except (ImportError, AttributeError):  # peak_wset is a number of Windows
        return None


LOAD = """import sys, time
started = time.perf_counter()
sys.path.insert(0, "eval")
from measure_build import index, most_memory
from fmka.quote import quote
ix = index.Index()
size = sum(p.numel() * p.element_size() for p in ix.model.parameters())
quote(ix, "How wide must an exit door be?")
print(time.perf_counter() - started, most_memory(), size)"""


def start():
    """What the page needs before its first answer: seconds and memory, in a process of its own; and the size of the downloads."""
    words = subprocess.run([sys.executable, "-c", LOAD], cwd=index.ROOT, capture_output=True, text=True, check=True).stdout.split()
    return {"start_seconds": round(float(words[0])), "start_memory_gb": None if words[1] == "None" else float(words[1]),
            "model_megabytes": round(int(words[2]) / 1e6), "pdf_megabytes": round(sum(p.stat().st_size for p in (index.ROOT / "data" / "raw").glob("*.pdf")) / 1e6)}


def main(argv=()):
    if "--start" in argv:
        saved = json.loads((RESULTS / "build.json").read_text(encoding="utf-8")) | start()
        write(saved, RESULTS / "build.json")
        return print(saved)
    model = index.embedder()
    assert model.device.type == "cpu"
    spent, encode = {"vectors": 0.0}, model.encode

    def timed(*args, **more):
        started = time.perf_counter()
        try:
            return encode(*args, **more)
        finally:
            spent["vectors"] += time.perf_counter() - started
    model.encode = timed
    with tempfile.TemporaryDirectory(prefix="fmka-build-") as folder:
        started = time.perf_counter()
        index.build(db=Path(folder) / "index.duckdb", model=model)
        seconds, size = time.perf_counter() - started, (Path(folder) / "index.duckdb").stat().st_size
        built = index.Index(Path(folder) / "index.duckdb", model=model)
        statements = len(built.statements())
        built.con.close()
    write({"date": datetime.date.today().isoformat(), "commit": commit(), "processor": platform.processor(), "threads": os.cpu_count(),
           "minutes": round(seconds / 60, 1), "minutes_for_vectors": round(spent["vectors"] / 60, 1), "megabytes": round(size / 1e6), "most_memory_gb": most_memory(),
           "statements": statements, **start()}, RESULTS / "build.json")
    print(json.loads((RESULTS / "build.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    main(sys.argv[1:])
