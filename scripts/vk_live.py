"""Production approval of literal, locally derived transfers for ИОЗ-231."""
import hashlib
import json
import logging
import os
from http.client import HTTPException

from scripts.group_context import DEFAULT_CONTEXT
from scripts.vk_cloudru import CloudReader, MODEL
from scripts.vk_hybrid import PROMPT, prepare, validate
from scripts.vk_language import HYBRID_REQUIRED, parse_post

PROMPTS = (
    PROMPT + " Слово «соответственно» сопоставляет списки по порядку. "
    "Прошедший день недели считай строго назад от day. У каждого переноса одна исходная и одна новая дата.",
    PROMPT + " Проверь календарь по дате публикации и порядок перечислений. "
    "Раздели переносы по датам, сохрани соответствующие им аудитории. Не додумывай исходные пары.",
)
LOG = logging.getLogger('ioz231')


def fingerprint(post, operations):
    fields = [post.get(k) for k in ('owner_id', 'id', 'date', 'edited', 'text')]
    payload = ['live-1', MODEL, PROMPTS, fields, operations]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def approvals(posts, cache, reader=None):
    """Only store a verdict for the exact revision. Never store generated fields."""
    accepted = []
    offline = False
    for post in sorted(posts, key=lambda p: p['date'], reverse=True):
        if (post.get('state', 'active') != 'active' or post.get('is_deleted')
                or post.get('is_pinned') or post.get('attachments') or post.get('copy_history')
                or not DEFAULT_CONTEXT.mentions(post.get('text', ''))):
            continue
        try:
            parsed = parse_post(post)
            ops = parsed['operations']
            if (not ops or parsed['unparsed'] or any(
                    op['text_issues'] != [HYBRID_REQUIRED] or op['groups'] != [DEFAULT_CONTEXT.group]
                    or not set(op['destination_pairs']) <= DEFAULT_CONTEXT.slots.keys()
                    for op in ops)):
                continue
            key = fingerprint(post, ops)
            if key not in cache:
                if offline:
                    continue
                if reader is None:
                    if not os.getenv('CLOUD_RU_API_KEY', '').strip():
                        continue
                    reader = CloudReader()
                if reader.calls + 2 > 4:
                    continue
                facts, base, _, partial, _ = prepare(post)
                if partial or len(base) != len(ops) or any(t in facts['text'] for op in ops for t in op['teachers']):
                    continue
                cache[key] = all(validate(reader.complete(prompt, facts, 640)['rows']) == base
                                 for prompt in PROMPTS)
                LOG.info("VK hybrid %d agreement=%s", post['id'], cache[key])
            if cache[key] is True:
                accepted.append(key)
        except (HTTPException, OSError, ValueError, KeyError, TypeError, IndexError,
                AttributeError, OverflowError, RecursionError) as error:
            LOG.warning("VK hybrid %s fallback=%s", post.get('id'), type(error).__name__)
            if isinstance(error, (HTTPException, OSError)) and reader is not None:
                offline = True
    return tuple(accepted)
