"""Reproduce the provisional V9 data split using private archive and prior audit files.
Run from the experiment repository root with scikit-learn installed.
No held-out text or label is written to the public repository by this script."""
import argparse,collections,datetime,hashlib,json,re
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import NearestNeighbors
def main():
    a=argparse.ArgumentParser()
    a.add_argument('--private-input',type=Path,required=True)
    a.add_argument('--private-output',type=Path,required=True)
    args=a.parse_args();P=args.private_input;O=args.private_output
    O.mkdir(parents=True,exist_ok=True)
    A=P/'vk_archive.json';R=P/'holdout_400_first70_annotations.json'
    sha=lambda b:hashlib.sha256(b).hexdigest()
    canon=lambda a:json.dumps(a,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    posts=json.loads(A.read_bytes())['items']
    assert len(posts)==len({p['id'] for p in posts})==4797
    reserve=json.loads(R.read_bytes());exposed=set(reserve['known_exposure_ids'])
    previous_reserve={c['source']['id'] for c in reserve['cases']}
    fixtures=['qwen_dev50_2024','qwen_v62_new40','qwen_v7_new30','qwen_frozen_2025_20','qwen_library_v71','qwen_library_v2','qwen_library_v3','qwen_rag_examples']
    for name in fixtures:
        j=json.loads((Path('tests/fixtures')/(name+'.json')).read_bytes())
        records=j if isinstance(j,list) else j.get('cases',j.get('examples',[]))
        exposed.update(x['id'] for x in records if type(x.get('id')) is int)
        if isinstance(j,dict):exposed.update(x['id'] for x in j.get('quarantine',[]) if type(x.get('id')) is int)
    for sample in json.loads((P/'vk_semantic_iterations16_19_audit.json').read_bytes())['samples']:
        exposed.update(row['id'] for row in sample['rows'])
    exposed.update(row['id'] for row in json.loads((P/'vk_archive_preliminary_audit.json').read_bytes())['target_labels'])
    exposed.update(row['id'] for row in json.loads((P/'vk_archive_iteration_02_report.json').read_bytes())['changed_posts'])
    blocked=exposed|previous_reserve
    norm=lambda t:' '.join(re.findall(r'\w+',t.casefold().replace('ё','е')))
    texts=[norm(p['text']) for p in posts];valid=[i for i,t in enumerate(texts) if t]
    par=list(range(len(posts)))
    def find(i):
        while par[i]!=i:par[i]=par[par[i]];i=par[i]
        return i
    def union(i,j):
        a,b=find(i),find(j)
        if a!=b:par[max(a,b)]=min(a,b)
    seen={}
    for i in valid:
        if texts[i] in seen:union(i,seen[texts[i]])
        else:seen[texts[i]]=i
    X=TfidfVectorizer(analyzer='char',ngram_range=(3,5),min_df=2,sublinear_tf=True).fit_transform([texts[i] for i in valid])
    nn=NearestNeighbors(metric='cosine',algorithm='brute',n_jobs=2).fit(X)
    for start in range(0,len(valid),100):
        for off,neighbors in enumerate(nn.radius_neighbors(X[start:start+100],radius=.18,return_distance=False)):
            i=start+off
            for j in neighbors:
                if j>i:union(valid[i],valid[j])
    clusters=collections.defaultdict(list)
    for i,p in enumerate(posts):clusters[find(i)].append(p)
    blocked_clusters={root for root,ps in clusters.items() if any(p['id'] in blocked for p in ps)}
    def year(p):return datetime.datetime.fromtimestamp(p['date'],datetime.timezone.utc).year
    bands={'development':(2014,2023,400),'validation':(2024,2024,125),'holdout':(2025,2026,400)}
    report={'archive_sha256':sha(A.read_bytes()),'archive_posts':len(posts),'empty_text':sum(not p['text'].strip() for p in posts),'known_exposure_ids':len(exposed),'old_reserve_ids':len(previous_reserve),'clusters':len(clusters),'blocked_clusters':len(blocked_clusters),'method':'char 3-5gram cosine >=.82 transitive clusters; chronological bands; fixed hash-ranked selection; one post per eligible cluster; no labels or model answers used','status':'provisional, incomplete prior exposure registry; near paraphrases may remain; no independent labels','splits':{}}
    for name,(lo,hi,n) in bands.items():
        eligible=[]
        for root,ps in clusters.items():
            if root in blocked_clusters or not all(lo<=year(p)<=hi for p in ps):continue
            chosen=min(ps,key=lambda p:sha(canon(['v9-20261212',p['id']])))
            eligible.append((sha(canon(['v9-20261212',chosen['id']])),root,chosen))
        eligible.sort();selected=eligible[:n]
        cases=[{'id':p['id'],'owner_id':p['owner_id'],'date':p['date'],'edited':p.get('edited',0),'source_sha256':sha(canon(p)),'cluster_sha256':sha(canon(sorted(q['id'] for q in clusters[root]))),'label':None,'source':p} for _,root,p in selected]
        f=O/(name+'.json');f.write_bytes(canon({'split':name,'scope':report['status'],'cases':cases}))
        report['splits'][name]={'requested':n,'eligible_clusters':len(eligible),'selected':len(cases),'empty':sum(not c['source']['text'].strip() for c in cases),'edited':sum(bool(c['edited']) for c in cases),'labels_complete':0,'sha256':sha(f.read_bytes()),'years':[lo,hi]}
    (O/'manifest_summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print(json.dumps(report,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
