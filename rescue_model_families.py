"""General model recognition for diagnosis, not an exact physical SKU selection."""
import re
import unicodedata

# Separators can vary in chat. Keep digits, capacity, suffixes and '+' intact.
SEP = r"[ \t._/·‐‑‒–—−－-]*"
CPU_PATTERN = (rf"(?:i[3579]{SEP}\d{{3,5}}(?:{SEP}(?:KF|KS|F|K|T|S|U|H|X|XE))?"
               rf"|(?:Ryzen|라이젠){SEP}[3579]{SEP}\d{{4}}(?:{SEP}(?:X3D2?|X|G|GE|XT|F))?)")
GPU_PATTERN = (rf"(?:(?:GTX|RTX|GT|RX){SEP}\d{{3,4}}|Arc{SEP}[AB]{SEP}\d{{3}})"
               rf"(?:{SEP}(?:Ti{SEP}Super|Ti|Super|XTX|XT|GRE))?(?:{SEP}\d+(?:\.\d+)?{SEP}(?:GB|기가))?")
FAMILIES = re.compile(rf"(?<![a-z0-9])(?:{CPU_PATTERN}|{GPU_PATTERN})(?![a-z0-9])", re.I)


def folded_label(text):
    # NFKC expands the trademark sign to literal "TM", splitting otherwise
    # identical model identifiers in publisher data and user input.
    text = str(text).replace("™", "").replace("®", "")
    return unicodedata.normalize("NFKC", text).casefold()


def norm(text):
    value = folded_label(text)
    return re.sub(r'[^a-z0-9가-힣+]', '', value).replace('라이젠', 'ryzen').replace('기가', 'gb')


def says_model(alias, text):
    """Match a complete identifier, including when a separator moves or disappears."""
    key = norm(alias)
    if not key or key not in norm(text):
        return False
    text = folded_label(text).replace('라이젠', 'ryzen').replace('기가', 'gb')
    # Escape each character, but don't let an alias span two separate list items.
    text = re.sub(r"[()]", " ", text)
    model = SEP.join(map(re.escape, key))
    suffix = r"[a-z0-9+]|[ \t‐‑‒–—−-]+(?:ti|super|xtx|xt|gre|x3d2?|kf|ks|k|f|x|g|ge|xe)(?![a-z0-9])"
    return bool(re.search(rf"(?<![a-z0-9]){model}(?!{suffix})", text))


def family_keys(text):
    return {norm(hit.group()) for hit in FAMILIES.finditer(text)}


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
                if kind == "gpu" and row.get("vram_gb") and name == row.get("gpu_chip"):
                    aliases.add(norm(name.removeprefix("GeForce ").removeprefix("Radeon ")) + str(row["vram_gb"]) + "gb")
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
