"""Small helper to write JSONL benchmark results consistently."""
import json


def write_jsonl(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def append_jsonl(path, obj):
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(obj) + "\n")
