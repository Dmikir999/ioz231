"""V9 rich-event metric; separate from old legacy projection.
This evaluates a structured prediction, not application effects. No automatic application.
Private labeled manifests must be supplied externally, never committed to public GitHub."""
import argparse,collections,hashlib,json,math
from pathlib import Path
from scripts.qwen_benchmark_v9 import interval
CATEGORIES={'concrete','negative','notice','unavailable'}
CERTAINTY={'text_only','ambiguous','unavailable'}
TYPES={'room','appointment','scheduled_or_room','scheduled_or_update','mode','mode_confirmation','cancel','restriction','transfer','notice','start_recurrence','teacher_or_appointment','teacher_replacement','end_recurrence','pending','field_replacement'}
EVENT_KEYS={'type','groups','teachers','source','destination','kind','subject','compensatory','restore','room_reference','mapping','scope','subgroups','condition','exceptions','instead','effective_from','effective_until'}
SELECTOR_KEYS={'dates','pairs','rooms','date_range','start_date','end_date','month','year','weekday','week','recurrence','scope','mode','platform','same_slots','same_time','same_place','times','time_range','teachers','groups','subgroups','subject','kind','exceptions'}
UNORDERED={'groups','teachers','dates','pairs','rooms','subgroups','exceptions'}
def normalize(v,key=''):
    if isinstance(v,dict):
        return {k:normalize(x,k) for k,x in sorted(v.items())}
    if isinstance(v,list):
        a=[normalize(x) for x in v]
        if key in UNORDERED:
            a=sorted(a,key=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True))
            if len({json.dumps(x,ensure_ascii=False,sort_keys=True) for x in a})!=len(a):raise ValueError('duplicate selector values')
        return a
    if isinstance(v,str):return ' '.join(v.casefold().replace('ё','е').split())
    if v is None or type(v) in (int,bool,float):return v
    raise ValueError('unsupported value')
def signature(events):
    if not isinstance(events,list):raise ValueError('events must be list')
    out=collections.Counter()
    for e in events:
        if type(e) is not dict or set(e)-EVENT_KEYS or e.get('type') not in TYPES:raise ValueError('bad event')
        for role in ('source','destination'):
            if role in e and (type(e[role]) is not dict or set(e[role])-SELECTOR_KEYS):raise ValueError('bad selector')
        out[json.dumps(normalize(e),sort_keys=True,ensure_ascii=False)]+=1
    return out
def compare(label,pred):
    if label.get('certainty')!='text_only':return False
    if pred is None or pred.get('abstain') or pred.get('category')!=label['category']:return False
    try:return signature(label['events'])==signature(pred['events'])
    except (ValueError,TypeError,KeyError):return False
def evaluate(cases,predictions,require_human=False):
    if len({c['id'] for c in cases})!=len(cases):raise ValueError('duplicate IDs')
    if set(predictions)-{c['id'] for c in cases}:raise ValueError('extra prediction IDs')
    rows=[]
    for c in cases:
        l=c.get('label')
        if not isinstance(l,dict) or l.get('category') not in CATEGORIES or l.get('certainty') not in CERTAINTY:raise ValueError('unlabeled or invalid case')
        if l['certainty']!='unavailable':signature(l['events'])
        if require_human and (l.get('review')!='independent_human_verified' or not l.get('original_revision_verified')):raise ValueError('independent label/revision missing')
        p=predictions.get(c['id']);exact=compare(l,p)
        rows.append({'id':c['id'],'category':l['category'],'certainty':l['certainty'],'exact':exact,'abstained':p is None or bool(p.get('abstain')),'source_sha256':c.get('source_sha256')})
    def rate(a):
        k=sum(x['exact'] for x in a);n=len(a)
        return {'correct':k,'total':n,'rate':k/n if n else None,'wilson95':interval(k,n)}
    concrete=[r for r in rows if r['category']=='concrete'];clear=[r for r in concrete if r['certainty']=='text_only']
    return {'scope':'rich semantic evaluation; no application effects; text-only unless independently reviewed','all_conservative':rate(rows),'concrete_conservative':rate(concrete),'concrete_text_only':rate(clear),'negative':rate([r for r in rows if r['category']=='negative']),'ambiguous':sum(r['certainty']=='ambiguous' for r in rows),'unavailable':sum(r['certainty']=='unavailable' for r in rows),'abstentions':sum(r['abstained'] for r in rows),'application_precision':None,'rows':rows}
def main():
    p=argparse.ArgumentParser();p.add_argument('--labels',type=Path,required=True);p.add_argument('--predictions',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--require-human',action='store_true');a=p.parse_args()
    j=json.loads(a.labels.read_bytes());pred=json.loads(a.predictions.read_bytes())
    if len({r['id'] for r in pred})!=len(pred):raise ValueError('duplicate prediction')
    report=evaluate(j['cases'],{r['id']:r['prediction'] for r in pred},a.require_human)
    report['labels_sha256']=hashlib.sha256(a.labels.read_bytes()).hexdigest();report['predictions_sha256']=hashlib.sha256(a.predictions.read_bytes()).hexdigest()
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
