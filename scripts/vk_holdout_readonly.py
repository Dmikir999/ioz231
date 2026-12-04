"""Read-only blind sample from the existing official VK connection."""
from datetime import datetime, timezone, timedelta
from collections import Counter
import json
from pathlib import Path
import re
from scripts.vk_source import fetch_vk_posts, fetch_known_posts, OWNER, snapshot
from scripts.vk_gap_watch import compare, PUBLIC_SNAPSHOT
from urllib.request import urlopen

START=int(datetime(2026,11,29,tzinfo=timezone(timedelta(hours=3))).timestamp())
LESSON=re.compile(r'\b(?:аудитори\w*|расписани\w*|заняти[еяйю]\w*|пар[уыае]|лекци\w*|практ\w*)\b',re.I)
GROUP=re.compile(r'#(?:[а-яёa-z]{2,}[\s_‐‑–—-]*)\d{2,3}(?!\d)',re.I)
CONTACT=re.compile(r'(?:\+7|(?<!\d)8)[\s(-]*\d{3}[\s)-]*\d[\d\s-]{5,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:телефон|тел\.|телеграм|написать|контактное лицо|мобильный)\b',re.I)
LINK=re.compile(r'https?://\S+|(?:www\.)\S+',re.I)
ACADEMIC_CHANGE=re.compile(r'\b(?:перен[её]с\w*|перенос\w*|изменени\w*|вместо|отмен\w*|назначен\w*|пройд[её]т|пройдут|состои\w*|не будет|расписани\w*)\b',re.I)

def main():
    now=datetime.now(timezone.utc)
    wall=fetch_vk_posts(since=START,max_pages=12)
    fresh=[p for p in wall if not p.get('is_deleted') and not p.get('is_pinned') and p['date']>=START]
    edited=[p['id'] for p in wall if not p.get('is_deleted') and p['date']<START and (p.get('edited') or 0)>=START]
    ids=[20383,20384,20417,20465]
    known={p['id']:p for p in fetch_known_posts(ids)}
    with urlopen(PUBLIC_SNAPSHOT,timeout=20) as reply:
        public=json.load(reply)
    baseline=json.loads(Path('data/base.json').read_text(encoding='utf-8'))
    registry={row['post_id']:row for row in public['change_registry']}
    rows=[]
    for p in sorted(fresh,key=lambda p:(p['date'],p['id'])):
        row=snapshot(p)
        original=row.pop('text')
        sanitized=LINK.sub('[ссылка]',original)
        academic=bool(GROUP.search(sanitized) and LESSON.search(sanitized) and ACADEMIC_CHANGE.search(sanitized))
        row['academic_text_available']=bool(academic and not CONTACT.search(sanitized))
        if row['academic_text_available']:
            row['text']=sanitized[:3500]
            row['text_truncated']=len(sanitized)>3500
        # Public logs never include posts unrelated to the timetable,
        # contact details, attachment contents or any API credential.
        rows.append(row)
    result={'collected':now.isoformat(),'source_window_since':START,'posts':rows,
            'edited_old_ids_seen':edited,
            'checked_known_posts':[{'id':i,'presence':'deleted' if known.get(i,{}).get('is_deleted') else 'present' if i in known else 'not_returned',
                                    'vk_edited':known.get(i,{}).get('edited') or 0,'published_status':registry.get(i,{}).get('status'),
                                    'published_edited':registry.get(i,{}).get('edited_at')} for i in ids],
            'attachments':dict(Counter(a['type'] for p in rows for a in p['attachments'])),
            'live_vk_checked_at':public.get('vk_checked_at'),'live_excel_checked_at':public.get('excel_checked_at'),
            'live_vk_ok':public.get('vk_ok'),'baseline_imported_at':baseline.get('imported_at'),
            'live_differences':compare(fresh,public,now)}
    print('FRESH_VK_HOLDOUT '+json.dumps(result,ensure_ascii=False,separators=(',',':')))

if __name__=='__main__':
    main()
