"""Private review queue (JSONL). Append-only, deduplicated. Never posts anywhere."""
import json
import os


def existing_keys(path):
    keys = set()
    if not os.path.exists(path):
        return keys
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            k = rec.get("dedupe_key")
            if k:
                keys.add(k)
    return keys


def append_dedup(path, records):
    """Append records whose dedupe_key is not already in the queue. Returns (written, duplicates)."""
    keys = existing_keys(path)
    written, dup = [], 0
    new_lines = []
    for r in records:
        k = r.get("dedupe_key")
        if k and k in keys:
            dup += 1
            continue
        if k:
            keys.add(k)
        new_lines.append(json.dumps(r, sort_keys=True, ensure_ascii=True))
        written.append(r)
    if new_lines:
        d = os.path.dirname(os.path.abspath(path))
        os.makedirs(d, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            for ln in new_lines:
                f.write(ln + "\n")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return written, dup
