"""Reprice the active teaching market without changing any product or listing identity.

The archived snapshot is an explicit input: repeated runs are byte-identical.
Market anchors are illustrative estimates, not live listings or transaction prices.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADJECTIVES = "신나는 즐거운 느긋한 부지런한 다정한 용감한 조용한 신중한 씩씩한 유쾌한 졸린 행복한 산뜻한 포근한 활발한 한가로운 든든한 수줍은 친절한 낙천적인 엉뚱한 똑똑한 명랑한 따뜻한 차분한 호기심많은 반짝이는 귀여운 멋진 부드러운 상냥한 상쾌한".split()
NOUNS = "비버 곰 나무 여우 고양이 강아지 토끼 다람쥐 고슴도치 펭귄 수달 판다 사슴 코알라 부엉이 참새 오리 고래 돌고래 거북이 하마 사자 기린 얼룩말 바다 달 별 구름 숲 강 호수 산 바람 햇살 무지개 노을 단풍 모래 조약돌 밤하늘 민들레 튤립 해바라기 라일락 선인장 감자 고구마 사과 복숭아 자두 귤 레몬 라임 포도 망고 멜론 딸기 수박 체리 블루베리 밤 호두 도토리 모자 연필 책 커피 우유 빵 쿠키 와플 푸딩 자전거 기차 로켓 등대 찻잔 종이비행기 시계 피아노 기타 종달새 오소리 라쿤 알파카 바다표범".split()
# Representative asking-price anchors (KRW, deliberately not exact scraped prices).
GPU = {
    "GT 1030": 35000, "GTX 960": 45000, "GTX 1050": 45000, "GTX 1050 TI": 60000,
    "GTX 1060": 65000, "GTX 1070": 95000, "GTX 1070 TI": 110000, "GTX 1080": 125000, "GTX 1080 TI": 160000,
    "GTX 1650": 105000, "GTX 1650 SUPER": 120000, "GTX 1660": 115000, "GTX 1660 SUPER": 150000, "GTX 1660 TI": 145000,
    "RTX 2060": 155000, "RTX 2060 SUPER": 195000, "RTX 2070": 200000, "RTX 2070 SUPER": 220000, "RTX 2080": 250000,
    "RTX 2080 SUPER": 270000, "RTX 2080 TI": 320000, "RTX 3050": 170000, "RTX 3060": 300000, "RTX 3060 TI": 350000,
    "RTX 3070": 350000, "RTX 3070 TI": 410000, "RTX 3080": 470000, "RTX 3080 TI": 560000, "RTX 3090": 850000, "RTX 3090 TI": 1000000,
    "RTX 4060": 400000, "RTX 4060 TI": 530000, "RTX 4070": 760000, "RTX 4070 SUPER": 900000, "RTX 4070 TI": 1000000,
    "RTX 4070 TI SUPER": 1220000, "RTX 4080": 1650000, "RTX 4080 SUPER": 1800000, "RTX 4090": 3600000,
    "RTX 5050": 350000, "RTX 5060": 540000, "RTX 5060 TI": 740000, "RTX 5070": 1200000, "RTX 5070 TI": 1850000, "RTX 5080": 2950000, "RTX 5090": 7900000,
    "RX 570": 45000, "RX 580": 60000, "RX 590": 70000, "RX 5500 XT": 85000, "RX 5600 XT": 110000, "RX 5700": 125000,
    "RX 5700 XT": 155000, "RX 6600": 215000, "RX 6600 XT": 245000, "RX 6650 XT": 255000, "RX 6700": 280000, "RX 6700 XT": 335000,
    "RX 6750 XT": 350000, "RX 6800": 420000, "RX 6800 XT": 480000, "RX 6900 XT": 580000, "RX 6950 XT": 650000,
    "RX 7600": 330000, "RX 7600 XT": 385000, "RX 7700 XT": 470000, "RX 7800 XT": 590000, "RX 7900 GRE": 690000,
    "RX 7900 XT": 850000, "RX 7900 XTX": 1050000, "RX 9060 XT": 600000, "RX 9070": 900000, "RX 9070 XT": 1200000,
    "ARC A310": 65000, "ARC A380": 95000, "ARC A580": 145000, "ARC A750": 175000, "ARC A770": 230000, "ARC B570": 230000, "ARC B580": 300000,
}
CPU = {"RYZEN 5 2600X":35000,"RYZEN 5 3600":75000,"RYZEN 5 5600":140000,"RYZEN 5 5600X":150000,"RYZEN 7 3700X":85000,
       "RYZEN 7 5700X":175000,"RYZEN 7 5700X3D":310000,"RYZEN 7 5800X3D":370000,"RYZEN 5 7500F":120000,"RYZEN 5 7600":140000,
       "RYZEN 7 7800X3D":340000,"RYZEN 7 9800X3D":520000,"I5-9400F":85000,"I5-10400F":120000,"I5-12400F":135000,
       "I5-14400F":150000,"I7-12700F":260000,"I7-13700K":350000}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def stable(text):
    value = 2166136261
    for char in text:
        value = ((value ^ ord(char)) * 16777619) & 0xffffffff
    return value


def catalog(root):
    files = {"cpu":["cpus"], "gpu":["gpus"], "ram":["ram"], "storage":["storage"], "psu":["psus"],
             "board":["motherboards", "assembly/boards"], "case":["assembly/cases"], "cooler":["assembly/coolers"]}
    return {kind:{r[kind+"_id"]:r for f in paths for r in read(root / "data" / (f+".csv"))} for kind, paths in files.items()}


def anchor(row, part, original):
    kind = row["kind"]
    if kind == "gpu":
        chip = part["gpu_chip"].upper().removeprefix("GEFORCE ").removeprefix("RADEON ")
        if chip in GPU:
            return GPU[chip]
        # Older cards without a sampled price: keep plausible low-end tiers.
        if chip.startswith(("HD ", "GT ", "GEFORCE ")) or chip in {"8400 GS", "9500 GT"}:
            return max(8000, min(original, 30000))
        if chip.startswith(("GTX ", "GTS ", "R7 ", "R9 ")):
            return max(12000, min(original, 85000))
        return max(15000, min(original, 180000))
    if kind == "cpu":
        model = part["model"].upper().removeprefix("AMD ").removeprefix("INTEL CORE ")
        if model in CPU:
            return CPU[model]
        socket = part["socket"]
        if socket in {"LGA775", "LGA1156", "LGA1155", "LGA1150", "AM2", "AM2+", "AM3", "AM3+", "FM2", "FM2+"}:
            return max(5000, min(original, 45000))
        if model.startswith("RYZEN") and socket == "AM4":
            generation = int(next((s[0] for s in model.split() if len(s) >= 4 and s[:4].isdigit()), "3"))
            return max(25000, min(original, {1:45000,2:60000,3:115000,4:120000,5:240000}.get(generation,180000)))
        return original
    if kind == "ram":
        # Capacity and generation matter more than sequential product IDs.
        gb = int(part["total_gb"])
        per = {"DDR2":1500, "DDR3":1600, "DDR4":6500, "DDR5":17000}.get(part["ddr_type"], 6500)
        return max(4000, gb*per)
    if kind == "storage":
        gb = int(part["capacity_gb"])
        return max(15000, round(gb*(180 if part["interface"] == "NVMe" else 145)))
    if kind == "psu":
        watts = int(part["rated_w"])
        return max(15000, int(watts*65) + (15000 if watts >= 850 else 0) + (15000 if part["form_factor"] != "ATX" else 0))
    if kind == "board":
        return {"LGA775":18000,"LGA1156":25000,"LGA1155":28000,"LGA1150":35000,"LGA1151":45000,
                "LGA1200":60000,"LGA1700":85000,"LGA1851":130000,"AM4":65000,"AM5":110000}.get(part["socket"], max(18000,original))
    if kind == "cooler":
        return 25000 if row["product_id"] == "CL01" else max(8000, min(original, 25000))
    return max(12000,min(original,100000))


def refreshed(rows, products):
    result = []
    # Use the lowest original asking price per product as the fallback baseline.
    base = {}
    for row in rows:
        key = row["kind"], row["product_id"]
        price = int(row["price_krw"])
        base[key] = min(base.get(key, price), price)
    # A stable permutation of all adjective–noun combinations, no numeric suffixes.
    used_names = set()
    size = len(ADJECTIVES)*len(NOUNS)
    for row in rows:
        row = dict(row)
        key = row["kind"], row["product_id"]
        ref = row["listing_id"]
        index = stable("seller:"+ref) % size
        while index in used_names:
            index = (index+1) % size
        used_names.add(index)
        row["seller"] = ADJECTIVES[index//len(NOUNS)] + " " + NOUNS[index%len(NOUNS)]
        center = anchor(row, products[key[0]][key[1]], base[key])
        # Used asking prices vary ±12%; unused goods have a separate premium band.
        factor = (115 if row["condition"] == "new" else 88) + stable("price:"+ref)%25
        raw = center*factor//100
        step = 1000 if raw < 100000 else 5000 if raw < 1000000 else 10000
        row["price_krw"] = str(max(step, ((raw+step//2)//step)*step))
        result.append(row)
    return result


def main():
    path = ROOT / "data/assembly/listings.csv"
    snapshot = ROOT / "data/assembly/legacy_single_listings.csv"
    rows = read(snapshot)
    current = read(path)
    assert [r["listing_id"] for r in rows] == [r["listing_id"] for r in current], "listing identity changed"
    write(path, refreshed(rows, catalog(ROOT)))


if __name__ == "__main__":
    main()
