"""General model recognition for diagnosis, not an exact physical SKU selection."""
import re

def norm(text):return re.sub(r'[^a-z0-9가-힣]','',str(text).casefold())

def generic_support(market,kind,label,game,level,pid=None):
    rows=market.catalog.get(kind,{})
    if pid in rows:
        matches=[pid]
    else:
        query=norm(label)
        if not query:return None,False
        matches=[]
        for key,row in rows.items():
            names=[row.get('model',''),row.get('gpu_chip',''),row.get('sku',''),row.get('exact_model','')]
            aliases=set()
            for name in names:
                n=norm(name)
                if not n:continue
                aliases.add(n)
                for prefix in ('intelcore','intel','amdryzen','amd','geforce','radeon'):
                    if n.startswith(prefix):aliases.add(n[len(prefix):])
            # Handle plain i7-8700 / GTX1060 and explicit capacity variants.
            if query in aliases:matches.append(key)
    if not matches:return None,False
    states=[market.support.get((game,level,key),'UNKNOWN') for key in matches]
    # Do not collapse ambiguity into an actual verified product.
    known=[state for state in states if state!='UNKNOWN']
    if not known or len(set(known))>1:return None,False
    synthetic=any(rows[key].get('source_id')=='SRC_EXP_SIM' for key in matches)
    # A mixed official/unknown comparison remains uncertain unless expressly presented as simulation.
    if len(known)!=len(states) and not synthetic:return None,False
    return known[0],synthetic
