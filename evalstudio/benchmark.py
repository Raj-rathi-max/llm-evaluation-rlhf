"""Run the deterministic benchmark and write a reproducible JSON report."""
import argparse
import json
from pathlib import Path
from .evaluator import load_cases, benchmark

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = benchmark(load_cases())
    raw = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(raw + "\n", encoding="utf-8")
    print(raw)

if __name__ == "__main__":
    main()
