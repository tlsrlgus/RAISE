"""Small candidate index for large catalogues; all actual data stays server-side."""
import re
from rescue_model_families import FAMILIES, family_keys, norm, says_model


def compact_large_catalog(payload):
    result=dict(payload)
    if result.get('task')!='assembly':return result
    catalog=result.get('part_catalog',{});offers=result.get('purchase_options',{})
    if sum(len(x) for x in catalog.values())<100:return result
    q=' '.join([str(result.get('question','')),str(result.get('previous_goal') or {}),str(result.get('recent_turns',[]))[-5000:]])
    qn=norm(q)
    requested = family_keys(q)
    rest = FAMILIES.sub(' ', q)
    words=set(re.findall(r'[a-zA-Z]+[ -]?\d{2,5}(?:\s*(?:Ti|SUPER|XT|X3D|GB))?|\d{3,5}[A-Za-z]+|[A-Za-z]+-?[A-Za-z0-9]+',rest,re.I))
    tokens={norm(x) for x in words if len(norm(x))>=4}
    # Each explicit product/offer ID survives. Family names and known models get a bounded index.
    def score(pid,name):
        pn=norm(pid);nn=norm(name)
        if pn and pn in qn and says_model(pid, q):
            return 100
        if len(nn) >= 4 and nn in qn and says_model(name, q):
            return 95
        if requested:
            for model in family_keys(name):
                for query in requested:
                    if model == query:
                        return 85
                    # Some display names omit VRAM. Never match two different capacities.
                    if (model.startswith(query) and re.fullmatch(r"\d+gb", model[len(query):]) or
                            query.startswith(model) and re.fullmatch(r"\d+gb", query[len(model):])):
                        return 80
        for component in name.split(" · "):
            label = component.split(" (")[0]
            if len(norm(label)) >= 4 and norm(label) in qn and says_model(label, q):
                return 75
        matches=[len(t) for t in tokens if t in nn]
        return max(matches,default=0)
    chosen={}; matched={};chosen_offers={}
    for slot,rows in catalog.items():
        ls=offers.get(slot,[])
        explicit={row['product'] for row in ls if norm(row['id']) in qn}
        ranked=sorted(((max(score(pid,name),100 if pid in explicit else 0),pid,name) for pid,name in rows.items()),key=lambda t:(-t[0],t[1]))
        chosen[slot]={pid:name for sc,pid,name in ranked if sc>=90}
        for sc,pid,name in ranked:
            if sc<4 or len(chosen[slot])>=18:break
            chosen[slot].setdefault(pid,name)
        matched[slot]=len([1 for sc,_,_ in ranked if sc>=4])
        candidate=[row for row in ls if row['product'] in chosen[slot] or norm(row['id']) in qn]
        candidate.sort(key=lambda row:(norm(row['id']) not in qn,row.get('price')=='unknown',int(row['price']) if str(row.get('price','')).isdigit() else 10**10,row['id']))
        chosen_offers[slot]=[{k:v for k,v in row.items() if k!='name'} for i,row in enumerate(candidate) if i<24 or norm(row['id']) in qn]
    result['part_catalog']=chosen;result['purchase_options']=chosen_offers
    result['catalog_scope_note']='관련 모델/ID만 전달한 축소 색인. 매물 검색·비용 계산은 서버 전체 데이터셋을 사용함. 목록에 없다고 미지원 또는 미판매로 단정하지 말 것. 보유 부품의 일반 모델명은 그대로 기록 가능.'
    result['catalog_match_counts']=matched
    return result
