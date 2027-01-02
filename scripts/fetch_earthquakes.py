"""
地震データ取得スクリプト(バックフィル対応版)
出典: USGS Earthquake Catalog (FDSN Event Web Service) - 無料・APIキー不要
https://earthquake.usgs.gov/fdsnws/event/1/

使い方(手動でも自動更新でも同じ。オプションの追加は不要):
    python fetch_earthquakes.py --minmag 5.0 --out ../data/earthquakes.geojson

動作:
  ・既存ファイルに「1900年から取得済み」の記録が無ければ、全期間を取り直して置き換える(初回だけ)。
  ・記録があれば、最新の地震から「--overlap-days」分さかのぼった差分だけを取得して追記する。
  ・全期間の取得に失敗したときは、既存データを残して差分更新だけを行い、次回にもう一度試す。
  ・全期間を強制的に取り直すときは --rebuild を付ける。

【2027年1月改訂】
  ・取得開始を「50年前」から1900年に変更。以前は1976年9月からになり、
    同年7月の唐山地震が抜けていた。
  ・核実験などの爆発を除外(eventtype=earthquake)。以前はロプノール、セミパラチンスク、
    北朝鮮の核実験が「地震」として混ざっていた。
  ・終了日を翌日に変更。以前は当日分が翌日まで入らなかった。

注意: 1970年代より前は観測網が粗く、規模の小さい地震は多くが記録されていない。
      1900年より前の地震(1679年三河・平谷地震など)は含まない。
"""
import argparse
import json
import os
import time
import urllib.request
import urllib.parse
from datetime import datetime, timedelta, timezone

# 中国全土をカバーする緯度経度の範囲(華東地区含む)
BBOX = {
    "minlatitude": 18,
    "maxlatitude": 54,
    "minlongitude": 73,
    "maxlongitude": 135,
}

USGS_ENDPOINT = "https://earthquake.usgs.gov/fdsnws/event/1/query"
CHUNK_YEARS = 5  # 長期間を一度に問い合わせるとタイムアウトしやすいため分割する
CATALOG_START = "1900-01-01"  # 全期間の取得開始日。変えると次回の実行で全期間を取り直す
RETRIES = 4  # 一時的な通信エラーに備えた試行回数


def fetch_range(start: datetime, end: datetime, minmag: float) -> dict:
    params = {
        "format": "geojson",
        "starttime": start.strftime("%Y-%m-%d"),
        "endtime": end.strftime("%Y-%m-%d"),
        "minmagnitude": minmag,
        "eventtype": "earthquake",  # 核実験などの爆発を除く
        **BBOX,
    }
    url = USGS_ENDPOINT + "?" + urllib.parse.urlencode(params)
    print(f"[fetch_earthquakes] 取得中: {params['starttime']} 〜 {params['endtime']}", flush=True)
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as res:
                return json.loads(res.read().decode("utf-8"))
        except (OSError, ValueError) as e:  # 通信エラー・HTTPエラー・壊れた応答
            if attempt == RETRIES:
                raise
            wait = 5 * 2 ** (attempt - 1)
            print(f"[fetch_earthquakes] 失敗({e})。{wait}秒後に再試行します", flush=True)
            time.sleep(wait)


def tomorrow() -> datetime:
    """終了日は「その日の0時まで」と解釈されるため、当日分を含めるには翌日を指定する"""
    return datetime.now(timezone.utc) + timedelta(days=1)


def fetch_all(minmag: float) -> list:
    """CATALOG_STARTから現在までを、CHUNK_YEARSごとに分割して取得する"""
    end = tomorrow()
    cursor = datetime.strptime(CATALOG_START, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    all_features = []
    while cursor < end:
        chunk_end = min(cursor + timedelta(days=365 * CHUNK_YEARS), end)
        all_features.extend(fetch_range(cursor, chunk_end, minmag).get("features", []))
        cursor = chunk_end
    return all_features


def fetch_incremental(since: datetime, overlap_days: int, minmag: float) -> list:
    start = since - timedelta(days=overlap_days)
    raw = fetch_range(start, tomorrow(), minmag)
    return raw.get("features", [])


def simplify(features: list) -> list:
    """フロントで使う最小限の項目に整形する"""
    simplified = []
    for f in features:
        lon, lat, depth = f["geometry"]["coordinates"]
        p = f["properties"]
        simplified.append({
            "type": "Feature",
            "id": f.get("id"),
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {
                "mag": p.get("mag"),
                "place": p.get("place"),
                "time": p.get("time"),
                "depth_km": depth,
                "url": p.get("url"),
            },
        })
    return simplified


def load_existing(path: str) -> tuple:
    """既存ファイルを読み、(IDをキーにした辞書, 取得条件の記録)を返す(無ければ空)"""
    if not os.path.exists(path):
        return {}, {}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    existing = {feat["id"]: feat for feat in data.get("features", []) if feat.get("id")}
    return existing, data.get("metadata") or {}


def latest_time(existing: dict) -> datetime:
    """既存データの中で最も新しいイベント時刻を返す(無ければ30日前)"""
    times = [f["properties"]["time"] for f in existing.values() if f["properties"].get("time")]
    if not times:
        return datetime.now(timezone.utc) - timedelta(days=30)
    return datetime.fromtimestamp(max(times) / 1000, tz=timezone.utc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="全期間を強制的に取り直す")
    ap.add_argument("--overlap-days", type=int, default=3, help="差分取得時にさかのぼる日数(データ修正・遅延登録対応)")
    ap.add_argument("--minmag", type=float, default=5.0, help="最小マグニチュード")
    ap.add_argument("--out", type=str, default="../data/earthquakes.geojson")
    args = ap.parse_args()

    existing, meta = load_existing(args.out)
    print(f"[fetch_earthquakes] 既存データ: {len(existing)}件", flush=True)

    # 取得条件が前回と違うとき(旧版のファイルを含む)は、全期間を取り直す
    wanted = {"catalog_start": CATALOG_START, "min_magnitude": args.minmag, "event_type": "earthquake"}
    before = set(existing)
    rebuilt = False
    if args.rebuild or meta != wanted:
        try:
            features = {f["id"]: f for f in simplify(fetch_all(args.minmag)) if f.get("id")}
            # 応答の欠けで大きく減ったデータに置き換えないための確認
            if not features or len(features) < len(existing) * 0.9:
                raise ValueError(f"件数が少なすぎます({len(features)}件)")
            existing, meta, rebuilt = features, wanted, True
        except (OSError, ValueError) as e:
            print(f"::warning::地震の全期間の取得に失敗しました({e})。既存データを残し、次回に再試行します", flush=True)

    if not rebuilt:
        for feat in simplify(fetch_incremental(latest_time(existing), args.overlap_days, args.minmag)):
            if feat.get("id"):
                existing[feat["id"]] = feat  # 修正版で上書き(マグニチュード改定などに対応)

    added, removed = len(set(existing) - before), len(before - set(existing))
    merged = sorted(existing.values(), key=lambda f: f["properties"].get("time") or 0)
    geojson = {"type": "FeatureCollection", "features": merged}
    if meta:
        geojson["metadata"] = meta

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(geojson, f, ensure_ascii=False, indent=2)

    print(f"[fetch_earthquakes] 新規追加: {added}件 / 除外: {removed}件 / 合計: {len(merged)}件を {args.out} に保存しました", flush=True)


if __name__ == "__main__":
    main()
