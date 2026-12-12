"""Read-only Cloud.ru verification of current public ИОЗ-231 notices."""
import hashlib
import json
import os
import re
import sys
from datetime import date
from http.client import HTTPSConnection
from pathlib import Path

from scripts.vk_ai import CHECK, CONTACT, TYPES, verify_rules
from scripts.vk_language import parse_post
from scripts.vk_source import active_posts

MODEL = "GigaChat/GigaChat-4-708B-A41"
HOST = "foundation-models.api.cloud.ru"
CACHE = Path(".vk-cloud/status.json")


class CloudReader:
    provider = "cloudru:" + MODEL

    def __init__(self):
        self.key = os.environ.get("CLOUD_RU_API_KEY", "").strip()
        if not self.key:
            raise SystemExit("CLOUD_RU_API_KEY missing")
        self.calls = 0
        self.last = "connection"

    def __call__(self, instruction, facts):
        if instruction != CHECK:
            raise ValueError("Verification only")
        answer = self.complete(instruction + " T1, T2 и т.д. обозначают преподавателей. Верни только JSON.", facts, 256)
        if not isinstance(answer, dict) or set(answer) != {"valid"} or type(answer["valid"]) is not bool:
            self.last = "invalid_response"
            raise ValueError("Expected boolean")
        return answer

    def complete(self, prompt, facts, max_tokens):
        self.calls += 1
        self.last = "connection"
        # Fixed origin, no redirects, no fallback model, no raw API logs.
        conn = HTTPSConnection(HOST, timeout=60)
        try:
            body = json.dumps({
                "model": MODEL, "max_tokens": max_tokens, "temperature": 0.01,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": json.dumps(facts, ensure_ascii=False)},
                ],
            }, ensure_ascii=False).encode()
            conn.request("POST", "/v1/chat/completions", body, {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.key,
            })
            resp = conn.getresponse()
            self.last = "HTTP_" + str(resp.status)
            if resp.status != 200:
                raise OSError("Cloud request failed")
            self.last = "invalid_response"
            response = json.loads(resp.read(131072))
            choice = response["choices"][0]
            if choice.get("finish_reason") != "stop":
                self.last = "incomplete_response"
                raise ValueError("Incomplete answer")
            text = choice["message"]["content"].strip()
            answer = json.loads(text.removeprefix("```json").removesuffix("```").strip())
            self.last = "ok"
            return answer
        finally:
            conn.close()


def prepare(post):
    if (post.get("attachments") or post.get("copy_history")
            or post.get("state", "active") != "active" or len(post["text"]) > 2200):
        return None
    parsed = parse_post(post)
    ops = parsed["operations"]
    if parsed["unparsed"] or not ops or any(op["type"] not in TYPES for op in ops):
        return None
    text = CONTACT.sub("[контакт]", post["text"])
    names = sorted({n for op in ops for n in op["teachers"]}, key=lambda n: (-len(n), n))
    aliases = {name: f"T{i}" for i, name in enumerate(names, 1)}
    for name in names:
        text = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", aliases[name], text, flags=re.I)
    masked = [dict(op, teachers=[aliases[n] for n in op["teachers"]]) for op in ops]
    return dict(post, text=text), masked


def run(posts, reader, cache, max_calls=12):
    budget = [max_calls]
    for post in sorted(posts, key=lambda p: p["date"], reverse=True):
        prepared = prepare(post)
        if not prepared:
            continue
        masked, ops = prepared
        revision = [reader.provider, CHECK, post["id"], post["date"], post.get("edited"), masked["text"], ops]
        key = hashlib.sha256(json.dumps(revision, sort_keys=True).encode()).hexdigest()
        if key in cache:
            print("VK", post["id"], "cached", cache[key])
            continue
        result = verify_rules(masked, ops, reader, {}, budget)
        status = result["status"]
        if status == "unavailable":
            print("Cloud.ru error", reader.last)
            return 1
        if status == "deferred":
            break
        cache[key] = status
        print("VK", post["id"], status)
    return 0


def main():
    periods = [(date.fromisoformat(a), date.fromisoformat(b))
               for a, b in json.loads(Path("semester.json").read_text())["periods"]]
    posts = active_posts(json.loads(Path("data/posts.json").read_text())["items"], periods)
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    reader = CloudReader()
    code = run(posts, reader, cache)
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(dict(list(cache.items())[-256:])))
    print("Cloud.ru requests", reader.calls)
    return code


if __name__ == "__main__":
    sys.exit(main())
