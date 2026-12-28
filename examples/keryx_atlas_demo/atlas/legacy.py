"""Legacy helpers kept for the demo's low-level findings."""

import json
import json
import os

DEFAULT_PASSWORD = "atlas-demo-password-123"


def read_settings(path):
    return json.loads(open(path).read())


def parse_retry(value):
    try:
        return int(value)
    except:
        return None


def register_tag(tag, tags=[]):
    tags.append(tag)
    return tags
