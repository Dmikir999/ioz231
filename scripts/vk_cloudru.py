"""Read-only Cloud.ru verification of current public ИОЗ-231 notices."""
import hashlib
import json
import os
import logging
import re
import sys
from datetime import date
from http.client import HTTPSConnection, HTTPException
from pathlib import Path

from scripts.vk_ai import CHECK, CONTACT, TYPES, verify_rules
from scripts.vk_language import TEACHER, BARE_TEACHER, parse_post
from scripts.vk_meter import Meter, REVISION, load_state
from scripts.vk_source import active_posts

MODEL = "GigaChat/GigaChat-4-708B-A41"
HOST = "foundation-models.api.cloud.ru"
CACHE = Path(".vk-cloud/status.json")


SENSITIVE = re.compile(
    r"(?i)@[\w.]+|\b(?:vk\.com|vk\.ru|t\.me|www\.)\S*|\[(?:club|public)\d+\|[^\]]*\]"
    r"|\b(?:id|club|public|user)\d+\b|(?:\b[\w-]+\.)+(?:ru|com|org|net|рф)\b\S*|(?:\+?\d[ ().-]*){10,}|[A-Za-z0-9_=-]{32,}")
INITIALS = re.compile(r"(?:[А-ЯЁ]\.\s*){1,2}([А-ЯЁ][а-яё-]+)")
POSTFIX = re.compile(r"\b([А-ЯЁ][а-яё-]+)\s+(?:[А-ЯЁ]\.\s*){1,2}")
PERSON = re.compile(r"\b[А-ЯЁ][а-яё-]+\s+[А-ЯЁ][а-яё-]+\b")


def mask(text, ops):
    if re.search(r"\bT\d+\b", text):
        return None
    if re.search(r"(?i)\b(?:bearer|password|api[_-]?key|токен|пароль)\b", text):
        return None
    text = SENSITIVE.sub("[контакт]", CONTACT.sub("[контакт]", text))
    names = {name for op in ops for name in op["teachers"]}
    for pattern in (TEACHER, BARE_TEACHER, INITIALS, POSTFIX):
        names.update(m[1] for m in pattern.finditer(text))
    ordered = sorted(names, key=lambda n: (text.find(n), -len(n), n))
    tags = {name: f"T{i}" for i, name in enumerate(ordered, 1)}
    for name in sorted(tags, key=len, reverse=True):
        text = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", tags[name], text, flags=re.I)
    text = re.sub(r"(?:[А-ЯЁ]\.\s*){1,2}(?=T\d)", "", text)
    text = re.sub(r"(?<=\d)\s+(?:[А-ЯЁ]\.\s*){1,2}(?=\s|$)", " ", text)
    # Single untagged surnames and attached initials can survive rank parsing.
    if re.search(r'\b[А-ЯЁ][а-яё-]{2,}(?:ова|ева|ина|ов|ев|ский|ская|енко|ович|евна|овна)\b'
                 r'|(?<!\w)[А-ЯЁ]\.[А-ЯЁ]\.|(?:\b[а-яёa-z0-9._-]+)\s*@\s*[\w-]+[.]', text):
        return None
    if PERSON.search(text) or any(re.search(r"(?<!\w)"+re.escape(n)+r"(?!\w)", text, re.I) for n in names):
        return None
    return text, tags


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


class CloudReader:
    provider = "cloudru:" + MODEL

    def __init__(self, meter=None):
        self.meter = meter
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
            if self.meter:
                self.last = "budget"
                self.meter.reserve(body, max_tokens)
            self.calls += 1
            self.last = "connection"
            conn.request("POST", "/v1/chat/completions", body, {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.key,
            })
            resp = conn.getresponse()
            self.last = "HTTP_" + str(resp.status)
            if resp.status == 429 and self.meter:
                self.meter.throttle(resp.getheader("Retry-After"))
            if resp.status != 200:
                raise OSError("Cloud request failed")
            self.last = "invalid_response"
            response = json.loads(resp.read(131072), object_pairs_hook=unique_object)
            if self.meter:
                self.meter.settle(response.get("usage"))
            if len(response["choices"]) != 1:
                raise ValueError("choices")
            choice = response["choices"][0]
            if choice.get("finish_reason") != "stop":
                self.last = "incomplete_response"
                raise ValueError("Incomplete answer")
            self.last = "content"
            text = choice["message"]["content"].strip()
            answer = json.loads(text.removeprefix("```json").removesuffix("```").strip(), object_pairs_hook=unique_object)
            self.last = "ok"
            return answer
        finally:
            conn.close()


def prepare(post):
    if (post.get("is_deleted") or post.get("is_pinned") or post.get("attachments") or post.get("copy_history")
            or post.get("state", "active") != "active" or len(post["text"]) > 2200):
        return None
    parsed = parse_post(post)
    ops = parsed["operations"]
    if parsed["unparsed"] or not ops or any(op["type"] not in TYPES for op in ops):
        return None
    prepared = mask(post["text"], ops)
    if not prepared:
        return None
    text, aliases = prepared
    masked = [dict(op, teachers=[aliases[n] for n in op["teachers"]]) for op in ops]
    return dict(post, text=text), masked


def run(posts, reader, cache, max_calls=12):
    budget = [max_calls]
    for post in sorted(posts, key=lambda p: p["date"], reverse=True):
        prepared = prepare(post)
        if not prepared:
            continue
        masked, ops = prepared
        revision = [REVISION, reader.provider, CHECK, post["id"], post["date"], post.get("edited"), masked["text"], ops]
        key = hashlib.sha256(json.dumps(revision, sort_keys=True).encode()).hexdigest()
        if cache.get(key) in ("checked", "review"):
            print("VK", post["id"], "cached", cache[key])
            continue
        if getattr(reader, 'meter', None) and reader.calls + 2 > reader.meter.limits[0]:
            break
        try:
            result = verify_rules(masked, ops, reader, {}, budget)
        except HTTPException:
            print("Cloud.ru error transport")
            return 1
        status = result["status"]
        if status == "unavailable":
            if reader.last == "budget":
                print("DEFER budget")
                return 0
            print("Cloud.ru error", reader.last)
            return 1
        if status == "deferred":
            break
        cache[key] = status
        if getattr(reader, 'meter', None):
            reader.meter.save()
        print("VK", post["id"], status)
    return 0


def main():
    periods = [(date.fromisoformat(a), date.fromisoformat(b))
               for a, b in json.loads(Path("semester.json").read_text())["periods"]]
    posts = active_posts(json.loads(Path("data/posts.json").read_text())["items"], periods)
    logging.basicConfig(level=logging.INFO)
    cache = load_state(CACHE)
    if cache is None or os.getenv("VK_HYBRID_DISABLED") == "1":
        return 0
    reader = CloudReader(Meter("control", cache, CACHE))
    code = run(posts, reader, cache)
    reader.meter.save()
    print("Cloud.ru requests", reader.calls, cache.get("_usage", {}))
    return code


if __name__ == "__main__":
    sys.exit(main())
