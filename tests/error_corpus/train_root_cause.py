#!/usr/bin/env python3
"""Small root-cause baseline trained on the generated fault corpus."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FEATURES = HERE / "collected" / "generated_features.jsonl"


def feature_dict(row: dict) -> dict[str, float]:
    result: dict[str, float] = {}
    files = row.get("broken_files") or []
    identity = (files[0].get("identity") if files else {}) or {}
    result[f"mismatch:{bool(identity.get('mismatch'))}"] = 1.0
    result[f"extension:{identity.get('extension_language')}"] = 1.0
    result[f"detected:{identity.get('detected_language')}"] = 1.0
    result[f"language:{row.get('language')}"] = 1.0
    result[f"vscode:{row.get('vscode_language_id')}"] = 1.0
    result["confidence"] = float(identity.get("confidence") or 0.0)
    probes = identity.get("probes") or {}
    for key in ("json", "jsonc", "html", "python", "javascript", "verilog", "xdc", "cpp", "bom"):
        if probes.get(key):
            result[f"probe:{key}"] = 1.0
    issues = ((row.get("workspace") or {}).get("issues") or [])
    for issue in issues:
        rule = issue.get("rule_id")
        if rule:
            result[f"rule:{rule}"] = 1.0
    result["issue_count"] = float(len(issues))
    result["no_workspace_issue"] = 1.0 if not issues else 0.0
    return result


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def split_of(row: dict) -> str:
    variant = int(row.get("variant") or 0)
    if variant <= 20:
        return "train"
    if variant <= 23:
        return "val"
    return "test"


def build_matrix(rows: list[dict]) -> tuple[np.ndarray, list[str]]:
    vocab = sorted({key for row in rows for key in feature_dict(row)})
    index = {key: i for i, key in enumerate(vocab)}
    matrix = np.zeros((len(rows), len(vocab)), dtype=np.float64)
    for row_index, row in enumerate(rows):
        for key, value in feature_dict(row).items():
            matrix[row_index, index[key]] = value
    return matrix, vocab


def softmax(logits: np.ndarray) -> np.ndarray:
    logits = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(logits)
    return exp / exp.sum(axis=1, keepdims=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--features", default=str(FEATURES))
    parser.add_argument("--output", default=str(HERE / "collected" / "root_cause_model.json"))
    parser.add_argument("--epochs", type=int, default=800)
    parser.add_argument("--lr", type=float, default=0.12)
    args = parser.parse_args()
    rows = load_rows(Path(args.features))
    classes = sorted({row["expected_root_cause"] for row in rows})
    label_index = {label: i for i, label in enumerate(classes)}
    matrix, vocab = build_matrix(rows)
    labels = np.array([label_index[row["expected_root_cause"]] for row in rows], dtype=np.int64)
    train_mask = np.array([split_of(row) == "train" for row in rows])
    val_mask = np.array([split_of(row) == "val" for row in rows])
    test_mask = np.array([split_of(row) == "test" for row in rows])
    x_train, y_train = matrix[train_mask], labels[train_mask]
    weights = np.zeros((len(classes), len(vocab)), dtype=np.float64)
    bias = np.zeros(len(classes), dtype=np.float64)
    for epoch in range(args.epochs):
        probs = softmax(x_train @ weights.T + bias)
        onehot = np.eye(len(classes))[y_train]
        error = probs - onehot
        weights -= args.lr * (error.T @ x_train) / max(1, len(x_train)) + 1e-4 * weights
        bias -= args.lr * error.mean(axis=0)
    metrics = {}
    for name, mask in [("train", train_mask), ("val", val_mask), ("test", test_mask)]:
        x, y = matrix[mask], labels[mask]
        predicted = np.argmax(x @ weights.T + bias, axis=1)
        accuracy = float((predicted == y).mean()) if len(y) else 0.0
        seen = [classes[index] for index in sorted(set(y_train))]
        seen_mask = np.array([classes[index] in seen for index in y])
        seen_accuracy = float((predicted[seen_mask] == y[seen_mask]).mean()) if seen_mask.any() else 0.0
        metrics[name] = {
            "cases": int(len(y)),
            "accuracy": round(accuracy, 4),
            "accuracy_on_classes_seen_in_train": round(seen_accuracy, 4),
        }
    predicted = np.argmax(matrix[test_mask] @ weights.T + bias, axis=1)
    test_rows = [row for row, in_test in zip(rows, test_mask) if in_test]
    counts = Counter(
        (row["expected_root_cause"], classes[index])
        for row, index in zip(test_rows, predicted)
    )
    payload = {
        "feature_names": vocab,
        "classes": classes,
        "weights": weights.round(6).tolist(),
        "bias": bias.round(6).tolist(),
        "metrics": metrics,
        "test_confusion": [
            {"expected": expected, "predicted": predicted_label, "count": count}
            for (expected, predicted_label), count in counts.most_common()
        ],
        "data": {
            "cases": len(rows),
            "features": len(vocab),
            "classes": len(classes),
            "split": "variant 1-20 train / 21-23 val / 24-25 test, within every base case",
        },
    }
    Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"cases": len(rows), "features": len(vocab), "classes": len(classes), "metrics": metrics}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
