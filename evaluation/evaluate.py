"""Evaluate JSONL annotations without claiming results from the provisional fixture dataset.

Usage: python -m evaluation.evaluate --records path/to/records.jsonl
Each record must contain reference_transcript, predicted_transcript, gold_symptoms,
predicted_symptoms, gold_disagreement and predicted_disagreement.
"""

import argparse
import json
from pathlib import Path

from .metrics import evaluate_records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, required=True)
    args = parser.parse_args()
    records = [json.loads(line) for line in args.records.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(json.dumps(evaluate_records(records).__dict__, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
