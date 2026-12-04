"""Offline diagnostic replay. Never fetches, writes or publishes schedule data.

Usage: python -m scripts.vk_bulk_audit data/base.json archived-posts.json
Archived posts: original VK objects with id, owner_id, date, and text.
Counterfactuals swap one group per replay; they are not historical changes.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
from datetime import date
import json
from pathlib import Path
import re

from scripts import domain
from scripts.vk_language import parse_post
from scripts.vk_production import apply_verified_changes
from scripts.vk_source import OWNER, in_semester, post_url


# Preserve course numbers, subgroup qualifiers, and every neighbouring group.
# Prefer explicit group spellings; never add a tag to otherwise unscoped text.
GROUP_TOKEN = re.compile(
    r'(?<![А-ЯЁA-Z0-9])(?P<family>[А-ЯЁA-Z]{2,})'
    r'(?P<sep>[ _‐‑–—−-]?)(?P<number>[0-9]{3})'
    r'(?=(?:\.\d+)?[мз]?(?!\w))', re.I)
TARGET_KEY = ('ИОЗ', '231')
PAIR_TYPES = {'transfer', 'cancel', 'room', 'room_from', 'scheduled',
              'restriction', 'field_replacement', 'teacher_replacement', 'subject_replacement'}


def group_tokens(text):
    for match in GROUP_TOKEN.finditer(text):
        # A run-together non-target word is only a group if explicitly tagged.
        if match['sep'] or match['family'].upper() == 'ИОЗ' or text[:match.start()].endswith('#'):
            yield match, (match['family'].upper(), match['number'])


def group_variants(post):
    text = post['text']
    tokens = list(group_tokens(text))
    for group in sorted({key for _,key in tokens} - {TARGET_KEY}):
        replacements = []
        for match,key in tokens:
            replacement = TARGET_KEY if key == group else group if key == TARGET_KEY else None
            if replacement:
                replacements.append((match.start(), match.end(), replacement[0]+(match['sep'] or '_')+replacement[1]))
        remapped = text
        for start,end,value in reversed(replacements):
            remapped = remapped[:start]+value+remapped[end:]
        yield '-'.join(group), dict(post,text=remapped)


def replay(entries, post, periods, *, previous_schedule=()):
    if not domain._target(post['text']):
        return {'status': 'out_of_scope'}
    if not in_semester(post, periods):
        return {'status': 'out_of_period'}
    journal, outcomes = [], {}
    result, notices, applied = apply_verified_changes(
        entries, [post], periods, journal=journal, outcomes=outcomes, previous_schedule=previous_schedule)
    url = post_url(post)
    if applied:
        if sorted(e['id'] for e in result) != sorted(e['id'] for e in entries):
            raise ValueError('Replay changed lesson identities')
        return {'status': 'applied', 'lesson_ids': [event['lesson_id'] for event in journal]}
    if journal or sorted(result,key=lambda e:e['id']) != sorted(entries,key=lambda e:e['id']):
        raise ValueError('Unconfirmed post mutated the schedule')
    if notices:
        return {'status': outcomes.get(url,'review'), 'reason': notices[0]['reason']}
    return {'status': outcomes.get(url,'missed')}


def language(parsed):
    return {'operations': len(parsed['operations']),
            'types': sorted({op['type'] for op in parsed['operations']}),
            'text_issues': sorted({flag for op in parsed['operations'] for flag in op['text_issues']}),
            'unparsed': sorted({item['reason'] for item in parsed['unparsed']})}


def evaluate(base, posts, *, previous_schedule=()):
    periods = [(date.fromisoformat(a),date.fromisoformat(b)) for a,b in base['semester']['periods']]
    entries = base['entries']
    before = copy.deepcopy(entries)
    rows=[]
    latest={}
    for post in posts:
        if post.get('owner_id') != OWNER:
            raise ValueError('Post does not belong to the verified VK wall')
        if type(post.get('id')) is not int or type(post.get('date')) is not int or not isinstance(post.get('text'),str):
            raise ValueError('Post identifiers, dates and text must be validated')
        if post.get('forwarded'):
            post=dict(post,copy_history=True)
        if post['id'] not in latest or post.get('edited',0) >= latest[post['id']].get('edited',0):
            latest[post['id']]=post
    for post in sorted(latest.values(),key=lambda p:p['id']):
        parsed=parse_post(post)
        variants=[]
        for original_group,remapped in group_variants(post):
            scoped=parse_post(remapped)
            variants.append({'original_group':original_group,
                             'target_operations':sum(domain.GROUP in op['groups'] for op in scoped['operations']),
                             **replay(entries,remapped,periods)})
        rows.append({'id':post['id'],'url':post_url(post),'language':language(parsed),
                     'original':replay(entries,post,periods,previous_schedule=previous_schedule),'variants':variants})
    if entries != before:
        raise ValueError('Original Excel entries were mutated')
    return {'posts':len(rows),
            'posts_with_structured_lesson_evidence':sum(bool(set(row['language']['types'])&PAIR_TYPES) for row in rows),
            'posts_with_counterfactuals':sum(bool(row['variants']) for row in rows),
            'original_statuses':dict(Counter(row['original']['status'] for row in rows)),
            'counterfactual_statuses':dict(Counter(case['status'] for row in rows for case in row['variants'])),
            'rows':rows}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base',type=Path)
    parser.add_argument('posts',type=Path)
    parser.add_argument('--previous-schedule',type=Path,help='Verified publication, used only for original posts')
    args=parser.parse_args()
    base=json.loads(args.base.read_text(encoding='utf-8'))
    posts=json.loads(args.posts.read_text(encoding='utf-8'))
    if isinstance(posts,dict):
        posts=posts['items']
    previous=()
    if args.previous_schedule:
        previous=json.loads(args.previous_schedule.read_text(encoding='utf-8'))['entries']
    print(json.dumps(evaluate(base,posts,previous_schedule=previous),ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
