"""Exact bounded search over large virtual catalogues without Cartesian materialization.

Only fully determined compatibility relations may prune. UNKNOWN is never a PASS.
"""
from math import prod
from time import monotonic
from collections import Counter
from bisect import insort
from rescue_games import BENCHMARK_DEPS, PART_DEPS

# Relations refer to the actual server's checks, not an LLM judgement.
BASE_DEPS = {
    '가상 판매 상태': (), '기본 구성 부팅 가정': (), 'CPU 소켓': ('cpu','board'),
    'RAM 규격': ('board','ram'), 'RAM 슬롯': ('board','ram'), 'RAM 용량 한도': ('board','ram'),
    '메인보드 장착': ('board','case'), 'GPU 길이': ('gpu','case'), 'GPU 높이': ('gpu','case'),
    'GPU 두께': ('gpu','case'), '파워 규격': ('psu','case'), '파워 깊이': ('psu','case'),
    '파워 정격 출력': ('gpu','psu'), 'GPU 전원 커넥터': ('gpu','psu'), 'CPU 보조 전원': ('psu',),
    'NVMe 장착': ('board','storage'), 'SATA 포트': ('board','storage'),
    'SATA 전원': ('psu','storage'), 'SATA 베이': ('case','storage'), 'SSD 인터페이스': ('storage',),
    '게임 CPU 근거': ('cpu',), '게임 GPU 근거': ('gpu',), '게임 RAM': ('ram',),
    '게임 VRAM': ('gpu',), '게임 저장장치': ('storage',), 'DirectX': ('gpu',), 'CPU 명령어': ('cpu',),
    '운영체제': (), 'Windows 빌드': (), 'TPM 활성화': (), 'TPM 버전': (), '보안 부팅': (),
}

def search(domains, order, relation_checks, full_checks, price, identity, owned, budget, deadline, *, limit=35, base=0):
    """Return exact cheapest verified rows and cheapest unresolved sample.

    Unknown rows more expensive than an established minimum may be pruned after the
    requested verified results are found; they cannot invalidate that minimum.
    Counts describe Cartesian leaves, including mathematically pruned subtrees.
    """
    order=tuple(order)
    groups=[sorted(domains[k],key=lambda x:(price(k,x), not owned(k,x),identity(k,x))) for k in order]
    count=prod(map(len,groups)); suffix=[1]*(len(order)+1); mincost=[0]*(len(order)+1)
    for i in range(len(order)-1,-1,-1):
        suffix[i]=suffix[i+1]*len(groups[i]);mincost[i]=mincost[i+1]+(price(order[i],groups[i][0]) if groups[i] else 0)
    best=[]; unknown=[]; failure=Counter(); evaluated=pruned=tied=0; selection={}; best_min=None
    # Cached only on the fully bound inputs of a check. Bounded by queried pairs,
    # never by number of complete Cartesian combinations.
    cache={}; step=0
    def rank(total):return (total,sum(not owned(k,v) for k,v in selection.items()),tuple(identity(k,selection[k]) for k in domains))
    def add_result(target,key,values,checks,cap):
        # The tie breaker is a unique identity tuple, so dict values never compare.
        insort(target,(key,dict(values),dict(checks)))
        if len(target)>cap:target.pop()
    def can_prune(cost,has_unknown):
        if budget is not None and cost>budget:return True
        if has_unknown:
            if best_min is not None and cost>best_min:return True
            return len(unknown)>=10 and cost>unknown[-1][0][0]
        if len(best)>=limit and cost>best[-1][0][0] and best_min is not None and cost>best_min:return True
        return False
    def visit(i,total,has_unknown):
        nonlocal evaluated,pruned,tied,best_min,step
        step+=1
        if step%128==1 and monotonic()>=deadline:raise TimeoutError
        lower=total+mincost[i]
        if can_prune(lower,has_unknown):pruned+=suffix[i];return
        if i==len(order):
            evaluated+=1; checks=full_checks(selection);vals=checks.values();key=rank(total)
            if 'FAIL' in vals:
                for name,v in checks.items():
                    if v=='FAIL':failure[name]+=1
                return
            if 'UNKNOWN' in vals:
                if best_min is None or total<=best_min:add_result(unknown,key,selection,checks,10)
                return
            if best_min is None or total<best_min:best_min=total;tied=1
            elif total==best_min:tied+=1
            add_result(best,key,selection,checks,limit);return
        slot=order[i]
        for j,item in enumerate(groups[i]):
            value=total+price(slot,item)
            if can_prune(value+mincost[i+1],has_unknown):
                pruned+=(len(groups[i])-j)*suffix[i+1];break
            selection[slot]=item
            # Each group returned consists of checks whose dependencies have just
            # become bound. Reuse across different irrelevant selections.
            checks=relation_checks(slot,selection,cache)
            bad=[k for k,v in checks.items() if v=='FAIL']
            if bad:
                pruned+=suffix[i+1]
                for k in bad:failure[k]+=suffix[i+1]
            else:visit(i+1,value,has_unknown or 'UNKNOWN' in checks.values())
            del selection[slot]
    if count:
        constant=relation_checks(None,{},cache)
        bad=[k for k,v in constant.items() if v=='FAIL']
        if bad:
            pruned=count
            for k in bad:failure[k]+=count
        else:visit(0,base,'UNKNOWN' in constant.values())
    if evaluated+pruned!=count:raise AssertionError('search accounting mismatch')
    return dict(best=best,unknown=unknown,failures=dict(failure),evaluated=evaluated,pruned=pruned,count=count,tied_count=tied)


def relation_reader(deps, order, check, key_for):
    """Group checks by their exact inputs, memoizing unary/pair evaluations."""
    order=tuple(order); bound=set(order); groups={None:{}}
    for name,fields in deps.items():
        active=frozenset(fields)&bound
        last=max(active,key=order.index) if active else None
        groups.setdefault(last,{}).setdefault(active,[]).append(name)
    def read(slot,selection,cache):
        result={}
        for active,names in groups.get(slot,{}).items():
            key=tuple((k,key_for(k,selection[k])) for k in sorted(active))
            if key not in cache:cache[key]=check({k:selection[k] for k in active})
            known=cache[key]
            result.update({n:known[n] for n in names if n in known})
        return result
    return read


def assembly_optimize(market, options, goal, rules, deadline, slots, labels, relations):
    order = ('bundle', 'gpu', 'ram', 'storage', 'case', 'psu') if goal.get("game_targets") else (
        'bundle', 'gpu', 'case', 'psu', 'ram', 'storage')
    deps={name:tuple('bundle' if k in ('cpu','board') else k for k in fields)
          for name,fields in BASE_DEPS.items() if name not in ('가상 판매 상태','기본 구성 부팅 가정')}
    deps.update(relations)
    for target in goal.get("game_targets", []):
        pid = target["profile_id"]
        p = market.games.profiles[pid]
        label = market.games.label(pid)
        fields = ({name: fields for name, fields in deps.items() if name in BASE_DEPS}
                  if market.games.games[p["game_id"]].get("legacy") else PART_DEPS)
        if p.get("benchmark"):
            fields = {**fields, **BENCHMARK_DEPS}
        deps.update({f"{label} · {name}": slots for name, slots in fields.items()})
        deps.update({f"{label} · {name}": () for name in p.get("remaining_checks", [])})
    if goal.get("game_targets"):
        deps["게임 합계 저장장치 용량"] = ("storage",)
        deps["게임 합계 설치 여유 공간"] = ("storage",)
    # The old RELATIONS entry for CPU power used bundle+PSU. Actual check depends on PSU only;
    # keeping the conservative superset is safe. Per-option availability and price never improve later.
    deps.update({labels[k]+' 판매 상태':(k,) for k in slots})
    deps.update({labels[k]+' 구매 상태':(k,) for k in slots})
    def check(selection):return market.build_checks(selection,goal,rules)
    def ident(k,v):return v['ref']
    def cost(k,v):return v['price'] if v['price'] is not None else 0
    def is_owned(k,v):return v['owned']
    game_deps = {name: fields for name, fields in deps.items() if " · " in name or name.startswith("게임 합계")}
    hardware_deps = {name: fields for name, fields in deps.items() if name not in game_deps}
    def key_for(slot, row):
        return row["product"], row["owned"], row["availability"], row["condition"]
    if game_deps:
        hardware_goal = {**goal, "game_id": None, "game_targets": []}
        hardware_reader = relation_reader(hardware_deps, order,
                                          lambda selection: market.build_checks(selection, hardware_goal, rules), key_for)
        game_reader = relation_reader(game_deps, order, lambda selection: market.assembly_game_checks(selection, goal, rules),
                                      lambda slot, row: (row["product"], row["owned"]))
    else:
        hardware_reader = relation_reader(deps, order, check, key_for)
    game_cache = {}
    def relation(slot, selection, cache):
        out = hardware_reader(slot, selection, cache)
        if game_deps:
            out.update(game_reader(slot, selection, game_cache))
        if slot is not None and selection[slot]["price"] is None:
            out["가격 확인"] = "UNKNOWN"
        return out
    reference_floor = None
    if any(market.games.profiles[t["profile_id"]].get("benchmark") for t in goal.get("game_targets", ())):
        per_slot_min = []
        for slot, rows in options.items():
            reference_keys = {f"{market.games.label(t['profile_id'])} · {name}"
                              for t in goal.get("game_targets", ())
                              if market.games.profiles[t["profile_id"]].get("benchmark")
                              for name, dependencies in BENCHMARK_DEPS.items() if dependencies == (slot,)}
            prices = []
            for row in rows.values():
                if not reference_keys:
                    prices.append(cost(slot, row))
                    continue
                states = game_reader(slot, {slot: row}, game_cache)
                if all(states.get(k) != "FAIL" for k in reference_keys):
                    prices.append(cost(slot, row))
            if prices:
                per_slot_min.append(min(prices))
        if len(per_slot_min) == len(slots):
            reference_floor = sum(per_slot_min)
    result=search({k:list(options[k].values()) for k in slots},order,relation,check,cost,ident,is_owned,goal['budget_krw'],deadline)
    rows=[market.build_report({k:sel[k] for k in slots},goal,rules) for _,sel,_ in result['best']]
    unknown=[dict(pc_id=' · '.join(sel[k]['ref'] for k in slots),total=key[0],reasons=[k for k,v in checks.items() if v=='UNKNOWN']) for key,sel,checks in result['unknown'] if not rows or key[0]<=rows[0]['total']]
    cost_lower_bound = sum(min((v["price"] or 0) for v in options[k].values()) for k in slots) if all(
        options[k] for k in slots) else None
    status='NEEDS_INFO' if unknown else 'VERIFIED' if rows else 'INFEASIBLE'
    runtime=goal.get('runtime_profile')
    os_basis=('시연에서는 Windows 10 22H2(64비트)가 설치된 것으로 가정했어요.' if runtime is None else '말씀하신 운영체제로 확인했어요. '+runtime.get('os','버전 미확인'))
    if goal.get("game_targets"):
        os_basis += " 신규 SSD는 표시 용량의 90%에서 시스템용 64GB를 뺀 공간을 시연에 적용했어요. 보유 SSD의 실제 남은 용량은 확인이 필요해요."
    return dict(status=status,rows=rows,unknown=unknown,failure_counts=result['failures'],missing_slots=[labels[k] for k in slots if not options[k]],count=result['count'],evaluated=result['evaluated'],pruned=result['pruned'],complete=True,tied_count=result['tied_count'],os_scenario=os_basis,cost_lower_bound=cost_lower_bound,reference_floor=reference_floor)


def legacy_optimize(market,candidates,goal,rules,deadline,replace,parts):
    catalog=market.replacements(goal);best=[];unknown=[];failures=[];evaluated=pruned=0
    for candidate in candidates:
        if monotonic()>=deadline:raise TimeoutError
        pc_id=candidate['pc_id'];pc=market.pcs[pc_id]
        domains={k:sorted(set(catalog.get(k,{}))|{pc[k+'_id']}) for k in replace}
        # All fixed original hardware stays present, while undecided replacement slots are unknown.
        def checks(selection):
            ids={k:pc[k+'_id'] if k not in replace else selection.get(k,'unknown') for k in parts}
            return market.checks(pc,ids,goal,rules)
        reader=relation_reader(BASE_DEPS,replace,checks,lambda k,v:v)
        result=search(domains,replace,reader,checks,lambda k,v:market.cost(pc,k,v),lambda k,v:v,
                      lambda k,v:v==pc[k+'_id'],goal['budget_krw'],deadline,limit=1,base=candidate['base'])
        evaluated+=result['evaluated'];pruned+=result['pruned']
        if result['best']:
            _,sel,_=result['best'][0];plan={k:v for k,v in sel.items() if v!=pc[k+'_id']};best.append(market.report(pc_id,plan,goal,rules))
        if result['unknown']:
            key,_,cs=result['unknown'][0];unknown.append(dict(pc_id=pc_id,total=key[0],reasons=[k for k,v in cs.items() if v=='UNKNOWN']))
        if not result['best'] and result['failures']:failures.append(dict(pc_id=pc_id,reasons=list(result['failures'])))
    best.sort(key=lambda row:(row['total'],len(row['plan']),row['pc_id']));unknown.sort(key=lambda row:(row['total'],row['pc_id']))
    pending=bool(unknown and (not best or unknown[0]['total']<=best[0]['total']))
    return dict(status='NEEDS_INFO' if pending else 'VERIFIED' if best else 'INFEASIBLE',rows=best,unknown=unknown,failures=failures,evaluated=evaluated,pruned=pruned,count=len(candidates),complete=True)
