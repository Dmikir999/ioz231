"""Read-only blind sample from the existing official VK connection."""
from datetime import datetime, timezone, timedelta
import json
import re
from scripts.vk_source import fetch_vk_posts, snapshot

LESSON=re.compile(r'\b(?:аудитори\w*|расписани\w*|заняти[еяйю]\w*|пар[уыае]|лекци\w*|практ\w*)\b',re.I)
GROUP=re.compile(r'#(?:[а-яёa-z]{2,}[\s_‐‑–—-]*)\d{2,3}(?!\d)',re.I)
CONTACT=re.compile(r'(?:\+7|(?<!\d)8)[\s(-]*\d{3}[\s)-]*\d[\d\s-]{5,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:телефон|тел\.|телеграм|написать|контактное лицо|мобильный)\b',re.I)
LINK=re.compile(r'https?://\S+|(?:www\.)\S+',re.I)
ACADEMIC_CHANGE=re.compile(r'\b(?:перен[её]с\w*|перенос\w*|изменени\w*|вместо|отмен\w*|назначен\w*|пройд[её]т|пройдут|состои\w*|не будет|расписани\w*)\b',re.I)

KNOWN=[19861, 19869, 19962, 19963, 19965, 20020, 20043, 20081, 20102, 20104, 20105, 20107, 20108, 20109, 20110, 20111, 20119, 20121, 20133, 20135, 20136, 20144, 20145, 20167, 20172, 20177, 20187, 20192, 20202, 20203, 20204, 20205, 20207, 20212, 20213, 20214, 20215, 20217, 20220, 20221, 20222, 20229, 20230, 20235, 20236, 20237, 20239, 20241, 20242, 20248, 20249, 20250, 20252, 20253, 20254, 20255, 20256, 20259, 20262, 20263, 20264, 20267, 20268, 20269, 20271, 20274, 20275, 20277, 20278, 20279, 20283, 20284, 20285, 20286, 20287, 20292, 20294, 20295, 20296, 20298, 20299, 20300, 20301, 20302, 20303, 20307, 20308, 20316, 20318, 20319, 20322, 20323, 20326, 20328, 20329, 20330, 20333, 20338, 20340, 20342, 20343, 20346, 20347, 20349, 20351, 20352, 20355, 20358, 20359, 20362, 20363, 20364, 20366, 20367, 20368, 20373, 20374, 20375, 20379, 20382, 20383, 20384, 20385, 20386, 20387, 20388, 20389, 20392, 20393, 20394, 20395, 20397, 20398, 20399, 20400, 20402, 20404, 20405, 20406, 20407, 20409, 20410, 20411, 20412, 20414, 20415, 20416, 20417, 20422, 20423, 20424, 20425, 20427, 20428, 20429, 20436, 20437, 20440, 20442, 20443, 20444, 20445, 20448, 20450, 20451, 20452, 20453, 20454, 20455, 20457, 20458, 20459, 20460, 20461, 20462, 20463, 20464, 20465, 20466, 20467, 20468, 20469, 20470, 20471, 20473, 20474, 20475, 20476, 20477, 20480, 20481, 20482, 20483, 20486, 20487, 20488, 20491, 20492, 20493, 20497, 20498, 20499]

SINCE=int(datetime(2026,8,2,tzinfo=timezone(timedelta(hours=3))).timestamp())
LIMIT=16

def main():
    now=datetime.now(timezone.utc)
    for attempt in range(3):
        try:
            wall=fetch_vk_posts(since=SINCE,max_pages=25)
            break
        except RuntimeError as err:
            if str(err)!='Стена VK изменилась во время проверки' or attempt==2:
                raise
    rows=[]
    for p in sorted(wall,key=lambda p:(p['date'],p['id']),reverse=True):
        if p['id'] in KNOWN or p['date']<SINCE or p.get('is_deleted') or p.get('is_pinned'):
            continue
        row=snapshot(p)
        original=row.pop('text')
        sanitized=LINK.sub('[ссылка]',original)
        if not (GROUP.search(sanitized) and LESSON.search(sanitized) and ACADEMIC_CHANGE.search(sanitized)):
            continue
        if CONTACT.search(sanitized) or len(sanitized)>3500:
            continue
        row['text']=sanitized
        rows.append(row)
        if len(rows)>=LIMIT:
            break
    print('RELEASE_VK_HOLDOUT '+json.dumps({'collected':now.isoformat(),'wall_size':len(wall),'excluded_ids':len(KNOWN),'posts':rows},ensure_ascii=False,separators=(',',':')))

if __name__=='__main__':
    main()
