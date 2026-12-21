"""Build the v2 index (M4b). Usage: my_env/Scripts/python.exe scripts/build_index_v2.py [--rebuild]
Writes eval_runs/m4/index_v2.json. Touches only collections/indexes named *_v2."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.embedder import Embedder
from pipelines.retrieval_v2.index import build_index_v2

ap = argparse.ArgumentParser()
ap.add_argument("--rebuild", action="store_true", help="delete and recreate the *_v2 collection and index")
report = build_index_v2(Embedder(), rebuild=ap.parse_args().rebuild)
out = Path("eval_runs/m4/index_v2.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in report.items() if k != "over_limit_detail"}))
