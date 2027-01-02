# 雷ハザード 引継書(削除時点のアーカイブ)

本ドキュメントは、china-hazard-mapから「雷」ハザードを削除するにあたり、
将来復活させる場合に必要な情報をまとめたものである。削除時点
(2026年9月)のindex.html(全3,990行)を基に作成した。

---

## 1. 概要

- **表示名**: Lightning / 雷 / 雷电(英・日・中)
- **性質**: リアルタイムデータではなく、**気候値(climatology)**。2010〜2023年の
  多年平均落雷密度を表示するもので、日次・週次で更新される性質のものではない
- **全国俯瞰ヒートマップは非表示**: 2026年9月の改訂で全国ヒートマップ表示は
  取りやめ済み(地震・台風のみ全国表示を提供する方針に整理されたため)。
  雷は**地点検索時の評価バッジ・150m格子タイル**としてのみ機能していた

## 2. データソース

- **出典**: WGLC(WWLLN Global Lightning Climatology)
  Kaplan, J.O. & Lau, K.H.-K. (2021), WWLLN(World Wide Lightning Location
  Network)由来
- **引用表記**(DATA_ATTRIBUTION、index.html 734行目):
  `'Lightning', 'WGLC — Kaplan, J.O. & Lau, K.H.-K. (2021), derived from WWLLN'`
- **取得スクリプト**: `scripts/fetch_lightning.py`
  約27MBのNetCDFファイルを取得(README/update-data.yml記載)。気候値のため
  ほぼ更新不要、`update-data.yml`の`run_lightning`(workflow_dispatch手動入力)
  でのみ再実行
- **出力ファイル**: `data/lightning.geojson`
  格子点(**約55km間隔**)ごとに`properties.risk`(0〜1に正規化済みの相対密度)
  を持つPointのFeatureCollection

## 3. データ構造・アルゴリズム(index.html該当部)

### 3.1 キャッシュ・読込

```
751: // 雷: WGLC(WWLLN Global Lightning Climatology)由来のgeojsonをキャッシュする
752: let lightningGeojsonCacheGlobal = null;

1171: async function loadLightning() {
1172:   const geojson = await fetchGeojsonSafe('data/lightning.geojson');
1173:   if (!geojson) return;
1174:   lightningGeojsonCacheGlobal = geojson;
1175:   // 【2026年9月改訂】全国俯瞰のヒートマップ表示を取りやめた(地震・台風のみ
1176:   // 全国表示を提供する方針に整理)。地点検索側(lightningRiskInfo)はこの
1177:   // キャッシュを直接参照するため、ここでのデータ取得自体は変更していない。
1179: }

3825: loadLightning();  // 起動時に一度だけ呼ぶ
```

### 3.2 地点検索時のスコア算出(核心ロジック)

```
2389: function lightningRiskInfo(lat, lon) {
2390:   if (!lightningGeojsonCacheGlobal) return null;
2391:   let nearest = null, nearestDist = Infinity;
2392:   lightningGeojsonCacheGlobal.features.forEach(f => {
2393:     const [slon, slat] = f.geometry.coordinates;
2394:     if (!degBboxFilter(lat, lon, slat, slon, 55)) return;
2395:     const d = haversineKm(lat, lon, slat, slon);
2396:     if (d < nearestDist) { nearestDist = d; nearest = f.properties?.risk; }
2397:   });
2398:   if (nearest === null || nearest === undefined || nearestDist > 55) return null;
2399:   // 格子点(約55km間隔)からの距離で緩やかに減衰させ、格子の境目が
2400:   // 不自然に見えないようにする
2401:   const falloff = Math.max(0, 1 - nearestDist / 55);
2402:   const ratio = nearest * falloff;
2403:   if (ratio <= 0.01) return null;
2404:   const tier = Math.min(4, Math.floor(ratio * 5));
2405:   return { tier, ratio, color: WARNING_TIER_COLORS[tier], valueLabel: ratio.toFixed(2) };
2406: }
2407: function lightningTileColor(lat, lon) {
2408:   const info = lightningRiskInfo(lat, lon);
2409:   return info ? info.color : null;
2410: }
```

**設計上の注意点(コメントより)**: 探索半径55kmは元データの格子間隔(55km)に
合わせたもの。半径をさらに絞ると格子間の隙間が「データなし」だらけになるため
意図的にこの値。**将来データソースの解像度が変わった場合、この55kmという
定数を2箇所(degBboxFilter呼び出しとfalloff計算)とも合わせて変更する必要がある**。

## 4. UI統合箇所 一覧(index.html、削除時点の行番号)

| 行 | 内容 |
|---|---|
| 666 | `COLORS.lightning: '#D9A22C'`(凡例・バッジの基準色) |
| 709–718 | `LAYERS`配列(全国レイヤー切替UIの凡例エントリ、note文言含む) |
| 721 | `BADGE_LAYER_KEYS`(地点検索でバッジ表示する4レイヤーの一つ) |
| 726–736 | `DATA_ATTRIBUTION`(出典表記、METHODOLOGY画面・PDFレポート両方で使用) |
| 738–746 | `METHODOLOGY`(画面表示用の詳細説明文) |
| 751–752 | `lightningGeojsonCacheGlobal`キャッシュ変数宣言 |
| 873 | `layerGroups.lightning = L.layerGroup();` |
| 946 | `dataRanges`に`lightning: '2010–2023'`(レポート内の期間表記に使用) |
| 1171–1179 | `loadLightning()`(データ取得。起動時1回) |
| 2389–2410 | `lightningRiskInfo()` / `lightningTileColor()`(スコア算出の核心) |
| 2688–2692 | 地図タップ時のポップアップ表示ロジック(`activeLayers.has('lightning')`) |
| 2728 | タイル描画関数のディスパッチテーブルへの登録(`lightning: lightningTileColor`) |
| 2941, 2948, 2955 | `HAZARD_DESCRIPTIONS_I18N`(英・日・中、地点レポート内の説明文) |
| 3100–3195 | `perilNames` / `sectionTitles` / `hazardLabel` / `noDataLightning`(英日中3言語分) |
| 3294–3297 | レポート生成時の`ltInfo`取得・`lightning`オブジェクト組み立て |
| 3318 | レポートのバッジ一覧配列への追加 |
| 3351 | レポートデータオブジェクトへの格納(`return { ..., lightning, ... }`) |
| 3521 | PDFレポート内の出典表記(`T.provenance.lightning`) |
| 3618 | PDFレポートのテーブルセル(`x.r.data.lightning.ratio`) |
| 3665–3668 | PDFレポートのセクション(見出し・説明文・凡例バー・バッジ) |
| 3825 | `loadLightning();`(起動時呼び出し) |

**合計 約20箇所**。cross-file整合性の観点から、CHANGELOG.md・README.md・
PPTXマニュアルの該当記述(雷のデータ更新頻度の表、トラブルシューティング等)
も削除・注記の対象になる。

## 5. 削除時にリポジトリから消えるもの

- `data/lightning.geojson`
- `scripts/fetch_lightning.py`(スクリプト自体を残すかは要検討。残す場合は
  README上で「現在は使用していない」旨を明記)
- `.github/workflows/update-data.yml`の`run_lightning`入力と`update-lightning`ジョブ
- 上記4節の index.html 該当箇所(約20箇所)

## 6. 復活する場合の手順(将来用)

1. `scripts/fetch_lightning.py`を実行(または`run_lightning`ジョブを復活)し
   `data/lightning.geojson`を再生成
2. 本ドキュメント4節の行番号を参考に、該当箇所をindex.htmlに戻す
   (行番号は削除時点のものなので、復活時のファイルとは実際の行がずれている
   可能性が高い。`lightning`という文字列でgrepし直すのが確実)
3. `lightningRiskInfo()`内の55km定数が、復活時点のデータソースの格子間隔と
   一致しているか確認(データソースをWGLC以外に変更した場合は特に注意)
4. `node --check`でJS構文確認、地点検索での表示・PDFレポート生成の両方を
   目視確認してから本番反映

---
*作成: 2026年9月、雷ハザード削除に伴う引継資料として*
