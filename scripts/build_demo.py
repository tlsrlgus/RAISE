"""Export fixed UI examples from the dataset audit. Run python -m scripts.build_demo."""
import json
from pathlib import Path

from scripts.validate_dataset import PARTS, ROOT, evaluate, load_tables


EXAMPLES = {
    "fortnite": {
        "PC002": {"gpu": "GPU11"},
        "PC001": {"gpu": "GPU11", "ram": "RAM02", "storage": "SSD05", "psu": "PSU02"},
        "PC003": {},
        "PC007": {},
        "PC009": {},
        "PC005": {"gpu": "GPU12", "psu": "PSU04"},
    },
    "valorant": {"PC008": {}, "PC010": {}, "PC011": {}, "PC004": {"gpu": "GPU11"}},
}
MODEL = {"cpu": "model", "board": "exact_model", "gpu": "exact_model", "ram": "model",
         "storage": "model", "case": "display_name", "psu": "display_name"}


def build_snapshot():
    tables = load_tables()
    parts = {kind: tables[table].set_index(kind + "_id") for kind, table in PARTS.items()}
    pcs = tables["used_pcs"].set_index("pc_id")
    sources = tables["sources"].set_index("source_id")
    rules = json.loads((ROOT / "knowledge/rules.json").read_text(encoding="utf-8"))
    goals = {}
    source_ids = {"SRC_FN", "SRC_VAL"}
    for game, plans in EXAMPLES.items():
        for level in ("minimum", "recommended", "high"):
            rows = []
            for pc_id, upgrades in plans.items():
                result = evaluate(tables, pc_id, upgrades, game, level)
                pc = pcs.loc[pc_id]
                base = int(pc.price_krw)
                total = result["total_krw"]
                config = {}
                for kind, table in parts.items():
                    original_id = pc[kind + "_id"]
                    before = table.loc[original_id]
                    after = table.loc[upgrades.get(kind, original_id)]
                    changed = original_id != after.name
                    config[kind] = dict(before=before[MODEL[kind]], after=after[MODEL[kind]],
                                        cost=int(after.price_krw) if changed else 0,
                                        source=after.source_id)
                    source_ids.add(after.source_id)
                rows.append(dict(id=pc_id, cpu=config["cpu"]["after"], base=base, total=total,
                                 extra=total-base,
                                 upgrades=list(upgrades), config=config, **{
                                     k: result[k] for k in ("status", "checks")}))
            goals[game + "_" + level] = sorted(rows, key=lambda row: (row["total"], row["id"]))
    listings = []
    fit = {}
    for pc_id, pc in pcs.iterrows():
        if pc.availability != "available":
            continue
        listings.append(dict(id=pc_id, base=int(pc.price_krw),
                             cpu=parts["cpu"].loc[pc.cpu_id, "model"],
                             gpu=parts["gpu"].loc[pc.gpu_id, "gpu_chip"]))
        fit[pc_id] = {}
        for gpu_id in parts["gpu"].index:
            report = evaluate(tables, pc_id, {"gpu": gpu_id})
            fit[pc_id][gpu_id] = dict(total=report["total_krw"], status=report["status"],
                                      checks=report["checks"])
    gpu_catalog = parts["gpu"][["gpu_chip", "exact_model", "source_id"]].to_dict("index")
    source_ids.update(row["source_id"] for row in gpu_catalog.values())
    return dict(version=rules["dataset_version"], goals=goals, fit=fit, gpus=gpu_catalog,
                listings=sorted(listings, key=lambda row: (row["base"], row["id"])),
                sources=sources.loc[sorted(source_ids), ["title", "url", "location"]].to_dict("index"),
                rules=[dict(id=r["rule_id"], game=r["applicability"]["game_id"],
                            level=r["applicability"]["target_level"], location=r["location"])
                       for r in rules["rules"] if "target_level" in r["applicability"]])


if __name__ == "__main__":
    out = Path(ROOT, "demo", "snapshot.js")
    data = json.dumps(build_snapshot(), ensure_ascii=False, separators=(",", ":"))
    out.write_text("const snapshot = " + data + ";\n", encoding="utf-8", newline="\n")
