#!/usr/bin/env python3
"""
compare_chirps.py (2027年1月。降雨データをv3へ切り替える前の比較用。一度使ったら削除してよい)

CHIRPS v2 と、v3 の2種類(rnl=ERA5で日別に分割、sat=IMERGで日別に分割)について、
同じ年・同じ地点の「期間内で最も多かった1日の雨量」を求めて並べる。
v3は種類によって1日の大雨が弱く出るという報告があるため、どちらを使うかをこの結果で決める。

- 対象: 2016年、2020年、2021年の5〜10月(年最大の大雨が集中する時期)
- 地点: 中国域の1度格子(北緯18〜54度)。fetch_rainfall.py と同じ点の読み方
- 出力: data/chirps_compare.json。今の rainfall_risk.geojson には触らない
- 途中で止まっても、次に実行すると続きの月から再開する
"""
import argparse
import calendar
import gzip
import json
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import requests

BASE = "https://data.chc.ucsb.edu/products"
PRODUCTS = {
    "v2": lambda d: f"{BASE}/CHIRPS-2.0/global_daily/tifs/p05/{d.year}/chirps-v2.0.{d:%Y.%m.%d}.tif.gz",
    "v3rnl": lambda d: f"{BASE}/CHIRPS/v3.0/daily/final/rnl/{d.year}/chirps-v3.0.rnl.{d:%Y.%m.%d}.tif",
    "v3sat": lambda d: f"{BASE}/CHIRPS/v3.0/daily/final/sat/{d.year}/chirps-v3.0.sat.{d:%Y.%m.%d}.tif",
}
WAITS = [3, 10]           # 失敗時の待ち時間(秒)。合計3回まで試す
INTERVAL = 0.3            # サーバーへの配慮
MAX_CONSECUTIVE_FAILURES = 15


def grid():
    return [(float(la), float(lo)) for la in range(18, 55) for lo in range(73, 136)]


def download(session, url):
    for n in range(len(WAITS) + 1):
        if n:
            time.sleep(WAITS[n - 1])
        try:
            r = session.get(url, timeout=(15, 90))
            if r.status_code == 404:
                print(f"  [404] {url}", file=sys.stderr)
                return None
            r.raise_for_status()
            return gzip.decompress(r.content) if url.endswith(".gz") else r.content
        except (requests.RequestException, OSError) as e:
            print(f"  [失敗 {n + 1}回目] {url}: {type(e).__name__}", file=sys.stderr)
    return None


def sample(raw, points):
    """各地点の雨量(mm)。範囲外と欠損は nan"""
    from rasterio.io import MemoryFile
    with MemoryFile(raw) as mem, mem.open() as src:
        band = src.read(1)
        inv = ~src.transform
        out = np.full(len(points), np.nan)
        for i, (la, lo) in enumerate(points):
            c, r = inv * (lo, la)
            r, c = int(np.floor(r)), int(np.floor(c))
            if 0 <= r < band.shape[0] and 0 <= c < band.shape[1]:
                v = float(band[r, c])
                if np.isfinite(v) and v >= 0 and v != src.nodata:
                    out[i] = v
        return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", default="2016,2020,2021")
    ap.add_argument("--months", default="5,6,7,8,9,10")
    ap.add_argument("--out", default="data/chirps_compare.json")
    ap.add_argument("--max-minutes", type=float, default=270, help="この時間を超えたら保存して終える")
    a = ap.parse_args()
    years = [int(x) for x in a.years.split(",")]
    months = [int(x) for x in a.months.split(",")]
    points, t0 = grid(), time.time()

    out = Path(a.out)
    data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    data.setdefault("points", points)
    data.setdefault("months", months)
    if [list(p) for p in data["points"]] != [list(p) for p in points] or data["months"] != months:
        sys.exit("前回と条件が違います。data/chirps_compare.json を消してから実行してください。")
    data.setdefault("max", {})       # "v2/2016": [地点ごとの最大値]
    data.setdefault("max_day", {})   # その日付
    data.setdefault("done", {})      # "v2/2016": 終わった月
    data.setdefault("missing", {})   # 取得できなかった日
    data.setdefault("info", {})

    session = requests.Session()
    failures = 0

    def save():
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(out)

    for y in years:
        for m in months:
            for name, url in PRODUCTS.items():
                k = f"{name}/{y}"
                if m in data["done"].get(k, []):
                    continue
                if (time.time() - t0) / 60 > a.max_minutes:
                    save()
                    print("時間の上限に達したため、ここまでを保存しました。もう一度実行すると続きから再開します。")
                    return
                best = np.array([np.nan if v is None else v for v in data["max"].get(k, [None] * len(points))], dtype=float)
                day = list(data["max_day"].get(k, [None] * len(points)))
                miss, t1, size = [], time.time(), 0
                for d in range(1, calendar.monthrange(y, m)[1] + 1):
                    dt = date(y, m, d)
                    raw = download(session, url(dt))
                    if raw is None:
                        miss.append(dt.isoformat())
                        failures += 1
                        if failures >= MAX_CONSECUTIVE_FAILURES:
                            save()
                            sys.exit(f"{failures}日続けて取得できません。時間をおいて実行してください(続きから再開します)。")
                        continue
                    failures = 0
                    size += len(raw)
                    v = sample(raw, points)
                    up = np.isfinite(v) & (~np.isfinite(best) | (v > best))
                    best[up] = v[up]
                    for i in np.flatnonzero(up):
                        day[i] = dt.isoformat()
                    time.sleep(INTERVAL)
                data["max"][k] = [round(float(v), 1) if np.isfinite(v) else None for v in best]
                data["max_day"][k] = day
                data["done"].setdefault(k, []).append(m)
                data["missing"].setdefault(k, []).extend(miss)
                n = calendar.monthrange(y, m)[1]
                data["info"][f"{k}/{m}"] = {"sec_per_day": round((time.time() - t1) / n, 2), "mb_per_day": round(size / 1e6 / max(1, n - len(miss)), 1)}
                save()
                print(f"{k} {m}月 完了(1日あたり{data['info'][f'{k}/{m}']['sec_per_day']}秒、欠け{len(miss)}日)", flush=True)

    # 切り替え版の設計用: 必要な範囲だけを読む方式が使えるか
    try:
        r = session.get(PRODUCTS["v3sat"](date(2021, 7, 20)), headers={"Range": "bytes=0-99"}, timeout=30, stream=True)
        data["info"]["range_request"] = r.status_code  # 206なら使える
        r.close()
    except requests.RequestException as e:
        data["info"]["range_request"] = type(e).__name__
    data["complete"] = True
    save()

    print("\n都市に近い格子点の最大1日雨量(mm)")
    for city, la, lo in [("上海", 31, 121), ("武漢", 31, 114), ("鄭州", 35, 114), ("天津", 39, 117), ("杭州", 30, 120),
                         ("深圳", 23, 114), ("南京", 32, 119), ("北京", 40, 116), ("成都", 31, 104), ("瀋陽", 42, 123)]:
        i = points.index((float(la), float(lo)))
        print(city, {y: {p: data["max"][f"{p}/{y}"][i] for p in PRODUCTS} for y in years})


if __name__ == "__main__":
    main()
