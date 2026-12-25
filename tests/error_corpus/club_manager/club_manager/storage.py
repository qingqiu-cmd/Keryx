import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MEMBERS_FILE = DATA_DIR / "members.json"
EVENTS_FILE = DATA_DIR / "events.json"


def load_members():
    with open(MEMBERS_FILE) as f:
        return json.load(f)


def save_members(members):
    with open(MEMBERS_FILE, "w") as f:
        json.dump(members, f, ensure_ascii=False)


def load_events():
    try:
        with open(EVENTS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        pass


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f)
