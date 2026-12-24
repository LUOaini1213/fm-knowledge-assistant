"""How long does `python -m fmka.cli build` take on the processor, and how large is the index?

python eval/measure_build.py     builds an index of the official documents beside the real one, without a graphics card,
                                 deletes it again and writes eval/results/build.json
"""
import datetime
import json
import os
import platform
import sys
import tempfile
import time
from pathlib import Path

os.environ["CUDA_VISIBLE_DEVICES"] = "-1"  # before the search model is loaded
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_quotes import RESULTS, commit, write  # noqa: E402

from fmka import index  # noqa: E402


def main():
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
           "minutes": round(seconds / 60, 1), "minutes_for_vectors": round(spent["vectors"] / 60, 1), "megabytes": round(size / 1e6),
           "statements": statements}, RESULTS / "build.json")
    print(json.loads((RESULTS / "build.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
