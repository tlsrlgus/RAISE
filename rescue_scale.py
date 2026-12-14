"""Exact bounded search over large virtual catalogues without Cartesian materialization.

Only fully determined compatibility relations may prune. UNKNOWN is never a PASS.
"""
from math import prod
from time import monotonic
from collections import Counter
from bisect import insort
from rescue_games import BENCHMARK_DEPS, PART_DEPS, hardware_requirements, RUNTIME_CHECKS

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

def search(domains, order, relation_checks, full_checks, price, identity, owned, budget, deadline, *, limit=35, base=0, unary=None, forward=None, probe_budget=False):
    """Return exact cheapest verified rows and cheapest unresolved sample.

    Unknown rows more expensive than an established minimum may be pruned after the
    requested verified results are found; they cannot invalidate that minimum.
    Counts describe Cartesian leaves, including mathematically pruned subtrees.
    """
    order=tuple(order)
    # Reject only conclusive single-part failures. Keep unresolved parts for
    # the lower-price proof, but do not use them to bound the cheapest PASS.
    count = prod(len(domains[k]) for k in order)
    failure = Counter()
    groups = []
    verified_floor = [0] * (len(order) + 1)
    remaining = count
    blockers = []
    for i, k in enumerate(order):
        viable, known = [], []
        unresolved, rejected = set(), set()
        if remaining and monotonic() >= deadline:
            raise TimeoutError
        for item in domains[k]:
            checks = unary(k, item) if unary and remaining else {}
            bad = [name for name, state in checks.items() if state == "FAIL"]
            if bad:
                rejected.update(bad)
                for name in bad:
                    failure[name] += remaining // len(domains[k])
                continue
            viable.append(item)
            if "UNKNOWN" not in checks.values():
                known.append(price(k, item))
            else:
                unresolved.update(name for name, state in checks.items() if state == "UNKNOWN")
        if remaining and viable and not known:
            blockers.append(dict(slot=k, checks=sorted(unresolved), status="UNKNOWN"))
        if remaining and not viable:
            blockers.append(dict(slot=k, checks=sorted(rejected), status="FAIL"))
        if remaining:
            remaining = remaining // len(domains[k]) * len(viable)
        groups.append(sorted(viable, key=lambda x: (price(k,x), not owned(k,x), identity(k,x))))
        verified_floor[i] = min(known, default=float("inf"))
    suffix=[1]*(len(order)+1); mincost=[0]*(len(order)+1)
    for i in range(len(order)-1,-1,-1):
        suffix[i]=suffix[i+1]*len(groups[i]);mincost[i]=mincost[i+1]+(price(order[i],groups[i][0]) if groups[i] else 0)
        verified_floor[i] += verified_floor[i+1]
    best=[]; unknown=[]; evaluated=tied=0; pruned=count-remaining; selection={}; best_min=None
    over_budget = comparison = None
    # Cached only on the fully bound inputs of a check. Bounded by queried pairs,
    # never by number of complete Cartesian combinations.
    cache={}; step=0
    future = dict(zip(order, groups, strict=True))
    dead_ends = {}
    def rank(total):return (total,sum(not owned(k,v) for k,v in selection.items()),tuple(identity(k,selection[k]) for k in domains))
    def add_result(target,key,values,checks,cap):
        # The tie breaker is a unique identity tuple, so dict values never compare.
        insort(target,(key,dict(values),dict(checks)))
        if len(target)>cap:target.pop()
    def can_prune(i, total, has_unknown):
        # Only discard a subtree when it cannot improve either result set.
        # A fully checked over-budget cost is a comparison, never a quote.
        lower = total + mincost[i]
        if not has_unknown:
            floor = total + verified_floor[i]
            if floor != float("inf"):
                if budget is None or floor <= budget:
                    if len(best) < limit or floor <= best[-1][0][0]:
                        return False
                elif probe_budget and not best and (over_budget is None or floor < over_budget):
                    return False
        return ((budget is not None and lower > budget)
                or (best_min is not None and lower > best_min)
                or (len(unknown) >= 10 and lower > unknown[-1][0][0]))
    def visit(i,total,has_unknown):
        nonlocal evaluated,pruned,tied,best_min,step,over_budget,comparison
        step+=1
        if step%128==1 and monotonic()>=deadline:raise TimeoutError
        if can_prune(i,total,has_unknown):pruned+=suffix[i];return
        if i==len(order):
            evaluated+=1; checks=full_checks(selection);vals=checks.values();key=rank(total)
            if 'FAIL' in vals:
                for name,v in checks.items():
                    if v=='FAIL':failure[name]+=1
                return
            if budget is not None and total > budget:
                failure["예산"] += 1
                if probe_budget and 'UNKNOWN' not in vals and (over_budget is None or total < over_budget):
                    over_budget = total
                    comparison = dict(selection)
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
            if can_prune(i+1,value,has_unknown):
                pruned+=(len(groups[i])-j)*suffix[i+1];break
            selection[slot]=item
            # Each group returned consists of checks whose dependencies have just
            # become bound. Reuse across different irrelevant selections.
            checks=relation_checks(slot,selection,cache)
            bad=[k for k,v in checks.items() if v=='FAIL']
            if forward and not bad:
                key = (slot, identity(slot, item))
                if key not in dead_ends:
                    dead_ends[key] = forward(slot, item, future)
                bad = dead_ends[key]
            if bad:
                pruned+=suffix[i+1]
                for k in bad:failure[k]+=suffix[i+1]
            else:visit(i+1,value,has_unknown or 'UNKNOWN' in checks.values())
            del selection[slot]
    if remaining:
        constant=relation_checks(None,{},cache)
        for status in ("FAIL", "UNKNOWN"):
            if topics := [k for k,v in constant.items() if v == status]:
                blockers.append(dict(slot=None, checks=topics, status=status))
        bad=[k for k,v in constant.items() if v=='FAIL']
        if bad:
            pruned=count
            for k in bad:failure[k]+=remaining
        else:visit(0,base,'UNKNOWN' in constant.values())
    if evaluated+pruned!=count:raise AssertionError('search accounting mismatch')
    return dict(best=best,unknown=unknown,blockers=blockers,comparison=None if best else comparison,failures=dict(failure),evaluated=evaluated,pruned=pruned,count=count,tied_count=tied)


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
    core = ("bundle",) if "bundle" in slots else ("cpu", "board", "cooler")
    # Bind the case and power constraints before expanding the large RAM/SSD ranges.
    order = (*core, "gpu", "case", "psu", "ram", "storage")
    def dependencies(fields):
        return tuple("bundle" if "bundle" in slots and k in ("cpu", "board", "cooler") else k
                     for k in fields)
    deps={name:dependencies(fields)
          for name,fields in BASE_DEPS.items() if fields}
    deps.update(relations)
    for target in goal.get("game_targets", []):
        pid = target["profile_id"]
        p = market.games.profiles[pid]
        label = market.games.label(pid)
        fields = ({name: fields for name, fields in deps.items() if name in BASE_DEPS}
                  if market.games.games[p["game_id"]].get("legacy") else PART_DEPS)
        if p.get("benchmark"):
            fields = {**fields, **BENCHMARK_DEPS}
        deps.update({f"{label} · {name}": dependencies(parts) for name, parts in fields.items()})
        deps.update({f"{label} · {name}": () for name in hardware_requirements(p)})
    if goal.get("game_targets"):
        deps["게임 합계 저장장치 용량"] = ("storage",)
    # The old RELATIONS entry for CPU power used bundle+PSU. Actual check depends on PSU only;
    # keeping the conservative superset is safe. Per-option availability and price never improve later.
    deps.update({labels[k]+' 판매 상태':(k,) for k in slots})
    deps.update({labels[k]+' 구매 상태':(k,) for k in slots})
    # search enforces the budget independently so it can also report the
    # closest fully checked cost outside it. Report rows use the original goal.
    unbounded = {**goal, "budget_krw": None}
    provisional_gpu = bool(goal.get("deferred_owned_gpu")
                           and set(options.get("gpu", {})) == {"OWN-GPU"}
                           and options["gpu"]["OWN-GPU"]["product"] == "unknown")
    def remainder_checks(states):
        # Only a calculation of the remaining parts, not a full-build verdict.
        # Known failures and every non-GPU UNKNOWN remain constraints.
        if not provisional_gpu:
            return states
        return {name: state for name, state in states.items()
                if not (state == "UNKNOWN" and "gpu" in deps.get(name, ()))}
    def check(selection):
        return remainder_checks(market.build_checks(selection,unbounded,rules))
    def ident(k,v):return v['ref']
    def cost(k,v):return v['price'] if v['price'] is not None else 0
    def is_owned(k,v):return v['owned']
    game_deps = {name: fields for name, fields in deps.items() if " · " in name or name.startswith("게임 합계")}
    hardware_deps = {name: fields for name, fields in deps.items() if name not in game_deps}
    def key_for(slot, row):
        return row["product"], row["owned"], row["availability"], row["condition"], row.get("installed_bios")
    hardware_goal = {**unbounded, "game_id": None, "game_targets": []}
    if game_deps:
        hardware_reader = relation_reader(hardware_deps, order,
                                          lambda selection: remainder_checks(market.build_checks(selection, hardware_goal, rules)), key_for)
        game_reader = relation_reader(game_deps, order, lambda selection: remainder_checks(market.assembly_game_checks(selection, goal, rules)),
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
    unary_reader = relation_reader({name: fields for name, fields in deps.items() if len(fields) == 1},
                                   order, check, key_for)
    unary_cache = {}
    def unary(slot, row):
        states = unary_reader(slot, {slot: row}, unary_cache)
        if row["price"] is None:
            states["가격 확인"] = "UNKNOWN"
        return states

    # A fixed part with no possible partner invalidates its entire branch.
    # Look ahead across intervening slots, including when game requirements
    # have already removed every matching RAM kit for a particular board.
    pairs = {}
    for label, fields in hardware_deps.items():
        if len(set(fields)) == 2:
            first, last = sorted(fields, key=order.index)
            pairs.setdefault(first, {}).setdefault(last, []).append(label)

    def forward(slot, item, future):
        for other, names in pairs.get(slot, {}).items():
            for partner in future[other]:
                states = market.build_checks({slot: item, other: partner}, hardware_goal, rules)
                if not any(states.get(name) == "FAIL" for name in names):
                    break
            else:
                return [" / ".join(names)]
        return []

    reference_floor = None
    if any(market.games.profiles[t["profile_id"]].get("benchmark") for t in goal.get("game_targets", ())):
        per_slot_min = []
        for slot, rows in options.items():
            reference_keys = {f"{market.games.label(t['profile_id'])} · {name}"
                              for t in goal.get("game_targets", ())
                              if market.games.profiles[t["profile_id"]].get("benchmark")
                              for name, parts in BENCHMARK_DEPS.items() if dependencies(parts) == (slot,)}
            prices = []
            for row in rows.values():
                if not reference_keys:
                    prices.append(cost(slot, row))
                    continue
                states = unary(slot, row)
                if all(states.get(k) != "FAIL" for k in reference_keys):
                    prices.append(cost(slot, row))
            if prices:
                per_slot_min.append(min(prices))
        if len(per_slot_min) == len(slots):
            reference_floor = sum(per_slot_min)
    result=search({k:list(options[k].values()) for k in slots},order,relation,check,cost,ident,is_owned,goal['budget_krw'],deadline,
                  unary=unary, forward=forward, probe_budget=True)
    rows=[market.build_report({k:sel[k] for k in slots},goal,rules) for _,sel,_ in result['best']]
    conditional_rows = []
    if provisional_gpu:
        for row in rows:
            # Full original checks are restored here and must not be relabeled PASS.
            if row["status"] != "UNKNOWN" or any(state == "FAIL" for state in row["checks"].values()):
                continue
            if any(state == "UNKNOWN" and "gpu" not in deps.get(name, ())
                   for name, state in row["checks"].items()):
                continue
            for part in row["parts"]:
                if part["option"] == "OWN-GPU":
                    part["after"] = goal["reported_inventory"]["gpu"] + " (장착 사양 미확인)"
            conditional_rows.append(row)
        rows = []
    unknown=[dict(pc_id=' · '.join(sel[k]['ref'] for k in slots),total=key[0],reasons=[k for k,v in checks.items() if v=='UNKNOWN']) for key,sel,checks in result['unknown'] if not rows or key[0]<=rows[0]['total']]
    cost_lower_bound = sum(min((v["price"] or 0) for v in options[k].values()) for k in slots) if all(
        options[k] for k in slots) else None
    status='NEEDS_INFO' if unknown or conditional_rows or provisional_gpu else 'VERIFIED' if rows else 'INFEASIBLE'
    notes = ["부품 기준 견적입니다. 운영체제·보안 설정·실제 설치 여유 공간은 별도 확인이 필요합니다."]
    for target in goal.get("game_targets", []):
        profile = market.games.profiles[target["profile_id"]]
        if rows and (offer := options["gpu"].get(rows[0]["plan"]["gpu"])):
            gpu = offer["product"]
            if comparison := market.profile_checks.gpu_comparison(profile["id"], gpu):
                notes.append(market.games.label(profile["id"]) + " · PassMark G3D Mark 추정 비교(천 점 단위) · "
                             + comparison + ". 실제 게임 성능은 다를 수 있습니다.")
        if rows:
            plan = rows[0]["plan"]
            cpu_id = options["cpu"][plan["cpu"]]["product"] if "cpu" in plan else market.bundles.get(
                options["bundle"][plan["bundle"]]["product"], {}).get("cpu_id")
            if comparison := market.profile_checks.cpu_comparison(profile["id"], cpu_id):
                notes.append(market.games.label(profile["id"]) + " · PassMark CPU 추정 비교 · "
                             + comparison + ". 실제 게임 성능은 다를 수 있습니다.")
        details = [*profile.get("os_names", []), *sorted(RUNTIME_CHECKS.intersection(profile.get("remaining_checks", [])))]
        if details:
            notes.append(market.games.label(profile["id"]) + " 실행 조건 · " + ", ".join(details))
    if rows and goal.get("game_targets"):
        for advisory in market.games.performance_advice:
            kind = advisory["kind"]
            part = options[kind].get(rows[0]["plan"].get(kind), {})
            if part.get("product") in market.catalog[kind]:
                notes.append("실측 참고 (" + advisory["title"] + "): " + advisory["finding"] + " " + advisory["guidance"])
    budget_comparison = None
    if result["comparison"] is not None and not provisional_gpu:
        comparison = market.build_report(result["comparison"], unbounded, rules)
        if comparison["status"] != "PASS" or comparison["total"] <= goal["budget_krw"]:
            raise ValueError("Invalid budget comparison")
        total = comparison["total"]
        budget_comparison = dict(total=total, gap=total - goal["budget_krw"])
    return dict(status=status,rows=rows,conditional_rows=conditional_rows,unknown=unknown,budget_comparison=budget_comparison,
                blockers=result["blockers"], failure_counts=result['failures'],missing_slots=[labels[k] for k in slots if not options[k]],count=result['count'],evaluated=result['evaluated'],pruned=result['pruned'],complete=True,tied_count=result['tied_count'],os_scenario=" ".join(notes),cost_lower_bound=cost_lower_bound,reference_floor=reference_floor)
