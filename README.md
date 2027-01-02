# china-hazard-map

中国本土を対象とした自然災害(地震・台風・水害・凍結)の過去実績ベース・ハザードマップ。
サーバーを持たない静的サイト(GitHub Pages + GitHub Actions)として構成している。
社内ではCloudflareを使っていない(中国から使えないため)。2026年9月に試しに作った
Cloudflare Workersのサイトは、2027-01-02に公開アドレスを無効にした。

**利用は社内のみ。** お客様にはレポート(PDF)だけを提供する。ただし現在のGitHub Pagesは
URLを知っていれば社外からも開けるため、社内サーバーへの移行を検討中(2027年1月時点)。

2026年9月後半、雷ハザードを削除し凍結ハザード(水道管凍結・破裂リスク)に置き換えた。
算出基準・計算式の詳細は`china_hazard_map_manual`(p.26〜28)、設計変遷は`CHANGELOG.md`
を参照。雷の復活が必要になった場合は`LIGHTNING_HANDOVER.md`を参照。

- **設計の全体像・算出式・データソースの詳細・引き継ぎ情報**: `china_hazard_map_manual_v28.pptx`
  (2027-01-02時点。計算手順が食い違うときは`index.html`を正とする)
- **変更履歴(なぜ今の形になったか)**: 2026-11-27以降は`CHANGELOG_追記_2026-11-27.md`。
  それより前の`CHANGELOG.md`はこのリポジトリにない(2027-01-02確認)
- **このファイル(README.md)**: 「今どう運用するか」だけを載せる手順書

---

## 目次

1. [構成](#構成)
2. [サイトの初期設定(必須)](#サイトの初期設定必須)
3. [計算手順](#計算手順)
4. [データ更新の一覧](#データ更新の一覧)
5. [GitHub Actionsでの手動実行](#github-actionsでの手動実行)
6. [ローカルで実行する場合](#ローカルで実行する場合)
7. [再現用スクリプト(通常は実行不要)](#再現用スクリプト通常は実行不要)
8. [トラブルシューティング](#トラブルシューティング)

---

## 構成

```
china-hazard-map/
├── index.html                  サイト本体・全ロジック
├── README.md                   このファイル
├── CHANGELOG_追記_2026-11-27.md  変更ログ(2026-11-27以降)
├── EARTHQUAKE_SOURCES.md       地震の補正の根拠とURL
├── china_hazard_map_manual_v28.pptx  説明書
├── .github/workflows/
│   └── update-data.yml         定期実行・手動実行の定義
├── scripts/                    データ取得・再生成スクリプト
│   ├── fetch_earthquakes.py
│   ├── fetch_typhoons.py
│   ├── fetch_rainfall.py
│   ├── fetch_freeze.py
│   ├── fetch_floods.py
│   ├── fetch_rivers.py
│   ├── fetch_coastline.py      再生成用(通常は実行不要)
│   ├── fetch_confluences.py    再生成用(通常は実行不要)
│   ├── fetch_elevation.py      再生成用(通常は実行不要、AW3D30版)
│   ├── fetch_lakes.py          再生成用(通常は実行不要、HydroLAKES版)
│   └── requirements.txt
└── data/                       生成済みデータ(リポジトリに同梱)
    ├── earthquakes.geojson          1900年〜、M5.0以上(USGS)。核実験などは除外
    ├── typhoons.geojson
    ├── rainfall_risk.geojson
    ├── rainfall_annual_max_cache.json
    ├── freeze_risk.geojson          凍結ハザード(1度グリッド、FDD・寒潮階級・暖房日数)
    ├── heating_boundary.geojson     秦嶺・淮河線(供暖境界)。手動作成の静的ファイル、生成スクリプトなし
    ├── floods.geojson              単独表示なし。水害の実績重み専用
    ├── rivers.geojson               単独表示なし。外水氾濫の計算専用
    ├── lakes.geojson                単独表示なし。外水氾濫の計算専用(湖沼、HydroLAKES由来)
    ├── coastline_points.json        単独表示なし。高潮の計算専用
    ├── river_confluences.json       単独表示なし。外水氾濫の合流部補正専用
    ├── elevation_risk.geojson       全国ヒートマップ用(1度グリッド)。凍結ハザードのグリッドもこれを再利用
    └── elevation_tiles/             地点検索用(150mタイル1,578枚・0.646GB)
```

**`update-elevation`ジョブは存在しない(2026年9月に削除)。** 標高タイルは基本的に更新不要のため、
再生成が必要な場合のみ手動で`fetch_elevation.py`を実行する(後述)。

**`lakes.geojson`はHydroLAKES(0.1km²以上、中国国内24,518件)を面積で6段階に区分している。**
10ヘクタール未満の農業用の小さな溜池などは対象外(HydroLAKES自体の最小収録単位のため)。
経緯・閾値の検討過程は`CHANGELOG.md`参照。

**`freeze_risk.geojson`は`elevation_risk.geojson`と同じ1度グリッドを再利用している**が、
経度73〜135.5度・緯度18〜54度の範囲外(中国国外)の地点は`fetch_freeze.py`側で除外する
安全フィルタを追加済み(実行時に除外件数がログ出力される)。

---

## サイトの初期設定(必須)

`index.html`をデプロイする前に、以下の2箇所を確認・設定すること。

### ログイン情報

サイトを開くとID/パスワードを求める簡易的な入口が表示される(社内関係者以外が
偶然URLを開いて閲覧するのを防ぐためのもの)。

**これはアクセス制御ではない。** ページのソースを読めばIDとパスワードが分かり、
`data/`のファイルはログインなしで開ける。物件名や住所などの社内情報は、このリポジトリに置かないこと。
社内サーバーへ移行するときに、社員認証へ置き換える。

- IDとパスワードは、このREADMEに書かない(リポジトリを見られる人全員に伝わるため)。担当者に確認する。
- 変更する場合: ブラウザのコンソールで以下を実行し、出力されたハッシュ値を
  `index.html`内の`LOGIN_HASH`に貼り替える。`LOGIN_ID_FALLBACK`/`LOGIN_PW_FALLBACK`
  (`crypto.subtle`が使えない環境向けの平文)も書き換える。他のサービスと同じパスワードは使わない。

```js
crypto.subtle.digest('SHA-256', new TextEncoder().encode('新ID:新パスワード'))
  .then(b => console.log([...new Uint8Array(b)].map(x=>x.toString(16).padStart(2,'0')).join('')))
```

### CARTOのAPIキー(地図の見た目)

`index.html`内の`BASEMAP.cartoApiKey`にCARTOのAPIキーを設定すると、白×紺の
ベクター地図(Positron)が表示される。未設定の場合は、キー不要のOpenStreetMap
標準タイルに自動でフォールバックする(見た目は簡易的なものになるが、地図としては
機能する)。現在の本番`index.html`には2026年9月に取得済みのキーが既に設定されている。
再取得・再設定が必要になった場合のみ以下を参照。

- 取得先: https://carto.com/basemaps/apikey (アカウント登録不要、1分程度)
- `BASEMAP.cartoStyle`で`positron`(既定・白基調)/ `voyager`(色付き)/
  `dark-matter`(黒基調)を切り替え可能

---

## 計算手順

2027年1月2日時点の`index.html`に合わせている。食い違いがあれば`index.html`を正とする。
4つのハザードは別々に0〜1で評価し、総合点は出さない。
水害・凍結・地震の表示は5段階(Low / Moderate / High / Severe / Extreme、0.2刻み)。

### 水害(外水氾濫・内水氾濫・高潮)

`点数 = min(1, 3つのうち最大の値 × 洪水実績の重み)`

1. **外水氾濫** = 距離 × 規模 × 比高。2km以内の川と湖を1つずつ評価し、最大値を採る。合流部が500m以内なら1.15倍。

   | 距離 | 値 | 川の次数 | 湖の面積 | 値 | 水面からの高さ | 値 |
   |---|---|---|---|---|---|---|
   | 500m以下 | 1.0 | 9以上 | 1,000km²超 | 1.0 | 2m以下 | 1.0 |
   | 1,000m以下 | 0.7 | 8 | 500km²以上 | 0.85 | 5m以下 | 0.6 |
   | 1,500m以下 | 0.4 | 7 | 100km²以上 | 0.7 | 10m以下 | 0.25 |
   | 2,000m以下 | 0.2 | 6 | 10km²以上 | 0.55 | 10m超 | 0.05 |
   | | | 5 | 1km²以上 | 0.4 | | |
   | | | 4以下 | 1km²未満 | 0.3 | | |

2. **内水氾濫** = 降雨強度 × 窪み係数(上限1.0)
   - `降雨強度 = (10年に一度の24時間雨量 - 25) ÷ 225`(0〜1に制限。25mmと250mmは気象局の区分)
   - 窪み係数は、約1km四方の低い側(下位20%)の標高との差で決める: 0.5m以下1.3、2m以下1.15、5m以下1.0、10m以下0.8、10m超0.6。起伏が2m未満なら1.0
3. **高潮**: 想定水位 `W = 3.0 - 0.2 × 海岸からの距離(km)` と地点の標高を比べる。
   - 標高がW以下なら1.0、Wより2m以内なら0.6、7m以内なら0.25、それ以上は0。海岸から15km以上は対象外
4. **洪水実績の重み**: `1 + 0.2 × (80km以内で最も近い洪水記録の面積 ÷ 全記録の最大面積)`。記録がなければ1.0

含まないもの: 堤防、排水設備、河口での遡上。高潮の減衰と降雨・湖の一部の区分以外は社内基準。

### 凍結(NASA POWER、2005年7月〜2025年6月の20シーズン)

`点数 = min(1, max(持続型, 急変型) × 暖房係数)`。最も近い1度格子の値を使う。

1. **持続型** = `ln(1 + FDD ÷ 10) ÷ ln(1 + 6600 ÷ 10)`(上限1.0)。FDDは、シーズンごとの最も厳しい連続結氷から求めた10年に一度の値
2. **急変型** = 各シーズンで到達した最も重い寒潮の階級(藍0.33、黄0.66、橙1.0)の平均
3. **暖房係数**: 日平均5℃以下の日数が60日未満なら1.3、90日以上なら0.7、その間は直線でつなぐ。
   60日未満でも、8℃以下の日数が75日以上なら1.0に抑える

10、6600、暖房係数は仮置きで、実際の損害とは照合していない。

### 台風(IBTrACS、2016年〜)

2027年1月に計算方法を変更した。経緯は`CHANGELOG.md`を参照。

1. 台風ごとに、地点に最も近づいたときの風速を推定する。
   - 中心から最大風速半径 `Rm` までは最大風速 `Vmax`。その外側は距離とともに弱まり、34kt半径 `r34` でちょうど34ktになる。
   - `風速 = Vmax × (Rm / 距離)^x`、`x = ln(Vmax/34) / ln(r34/Rm)`
   - `Rm(km) = 46.4 × exp(-0.0155 × Vmax(m/s) + 0.0169 × 緯度)`(Willoughby et al. 2006)。上限は `r34` の半分(社内基準)
   - `r34` が無い観測点は200kmとみなす(社内基準)
2. 全台風の最大値を、JMAの階級(34/64/85/105kt)で0〜1の点数にする。階級の中は直線でつなぐ。
3. 影響回数による重みを掛ける: `1 + 0.5 × min(1, 34kt以上の回数 ÷ 5)`(1.0〜1.5倍、上限1.0。社内基準)

含まないもの: 突風、進行方向の右側で強まる風、地形の影響。

### 地震(USGS、1900年〜、M5.0以上)

2027年1月に計算方法を変更した。経緯は`CHANGELOG.md`を参照。

1. 地震ごとに、地点の烈度(中国地震烈度、CSIS)を推定する。
   - `烈度 = A + B × M + C × log10(R + 25)`(GB 18306-2015の基礎になった俞言祥ほか2013の式、長軸)

   | 地域(震央の位置。境界は社内の近似) | A | B | C |
   |---|---|---|---|
   | 東部(東経105度以東) | 5.7123 | 1.3626 | -4.2903 |
   | 新疆(東経97度未満、北緯37度以北) | 5.6018 | 1.4347 | -4.4899 |
   | 西南・青蔵(上記以外) | 6.4580 | 1.2746 | -4.4709 |

   - `R` は震央距離(km)。震源が30kmより深い場合は、超えた分を `√(距離² + 超過分²)` で加える(社内基準)
   - USGSのデータは、`index.html`で読み込むときに補正する。規模の置き換え`EQ_MAGNITUDES`(66件、中国側のMs)、位置`EQ_CORRECTIONS`(2件)、追加`EQ_ADDITIONS`(10件)
   - 補正は`data/earthquakes.geojson`に書き込まないため、毎日の更新や取り直しで消えない。根拠とURLは`EARTHQUAKE_SOURCES.md`
   - レポートには、推定烈度の大きい順に最大3件の地震を載せる(余震などは省略)。震央の名称は`EQ_NAMES`に登録
   - レポートは1拠点3ページ(1枚目=一覧と水害、2枚目=凍結と台風、3枚目=地震)
2. 最大の烈度を採用する。3度未満は影響なしとする。
3. `点数 = (烈度 - 5) ÷ 5`(0〜1に制限)。色の境目は烈度6・7・8・9度に当たる。

**「Low」を安全と読まないこと。**

- 1900年より前の大地震は含まない。1970年代より前は、小さい地震の多くが欠けている。
- そのため、国の耐震設計用の区分(GB 18306)より低く出る都市がある。区分の値は、改正の
  反映を続けるのが難しいため、画面とレポートには載せない(2027-01-02決定)。
- 震源を点として扱うため、長い断層の近くでは過小になりうる。地盤も反映しない。

---

## データ更新の一覧

| ハザード | 更新方式 | 頻度 |
|---|---|---|
| 地震 | GitHub Actions 自動 | 毎日 |
| 台風 | GitHub Actions 自動 | 週3回(月・水・金) |
| 降雨強度 | GitHub Actions 手動実行(`run_rainfall`) | 必要なとき(通常は年1回未満) |
| 凍結(NASA POWER) | GitHub Actions 手動実行(`run_freeze`) | 気候値のためほぼ不要 |
| 洪水実績(DFO) | GitHub Actions 手動実行(`flood_gpkg_url`を入力) | DFOが新しいGeoPackageを公開したとき |
| 河川(HydroRIVERS) | 手動(下記参照) | ほぼ不要。地形データのため時間で変化しない |
| 湖沼(HydroLAKES) | GitHub Actions 手動実行(`run_lakes`+`hydrolakes_url`) | ほぼ不要。地形データに近い性質のため時間で変化しない |
| 標高(AW3D30) | 手動(下記参照) | ほぼ不要。地形データのため時間で変化しない |
| 供暖境界(秦嶺・淮河線) | 手動(一度限り、生成スクリプトなし) | 境界の定義自体を変更する場合のみ座標を手で書き換える |
| 海岸線・河川合流部 | 手動(下記参照) | rivers.geojsonやelevation_tilesを更新したときのみ |

地震・台風以外は**自動実行のスケジュールに乗っていない**。理由や検討経緯は`CHANGELOG.md`を参照。

---

## GitHub Actionsでの手動実行

GitHubリポジトリの **Actions → Update Hazard Data → Run workflow** から実行する。

入力できる項目は7つ:

| 入力 | 用途 |
|---|---|
| `run_earthquakes` | 地震を更新する(既定でオン) |
| `run_typhoons` | 台風を更新する(既定でオン) |
| `flood_gpkg_url` | DFOの新しいGeoPackage(.gpkg)のURLを入力すると`floods.geojson`を更新。空欄なら何もしない |
| `run_rainfall` | チェックすると`rainfall_risk.geojson`を更新(所要時間の目安: 約1.6時間/10年分。タイムアウト300分) |
| `run_freeze` | チェックすると`freeze_risk.geojson`を更新(NASA POWER、認証・APIキー不要。1,516地点で約45分) |
| `run_lakes` | チェックすると`lakes.geojson`を再生成(HydroLAKESから中国分を抽出。初回生成後は基本的に再実行不要) |
| `hydrolakes_url` | `run_lakes`実行時に必須のテキスト入力。**HydroSHEDSの配布サーバー(data.hydrosheds.org)がGitHub Actions実行環境からのダウンロードを403で拒否するため、直接のURLは使えない。** 一度手元の端末でHydroLAKESのshapefile(.zip、約820MB)をダウンロードし、GitHub Releasesに添付してから、そのReleaseのダウンロードURLをここに入力する運用にしている(実例・経緯は`CHANGELOG.md`参照) |

地震・台風はスケジュール実行に加えて、上記フォームからいつでも手動実行できる。
ほかのデータだけを更新するときは、`run_earthquakes`と`run_typhoons`のチェックを外す。

---

## ローカルで実行する場合

```bash
pip install -r scripts/requirements.txt --break-system-packages

# 地震(日次自動更新と同じ処理)
python scripts/fetch_earthquakes.py --minmag 5.0 --out data/earthquakes.geojson

# 地震を1900年から強制的に取り直す(通常は不要。取得条件が変わったときは自動で取り直す)
python scripts/fetch_earthquakes.py --minmag 5.0 --out data/earthquakes.geojson --rebuild

# 台風
python scripts/fetch_typhoons.py --out data/typhoons.geojson

# 降雨強度(CHIRPS。10年分で1〜2時間程度)
python scripts/fetch_rainfall.py --grid-deg 1.0 \
    --out data/rainfall_risk.geojson \
    --cache data/rainfall_annual_max_cache.json

# 凍結ハザード(NASA POWER。認証・APIキー不要。elevation_risk.geojsonのグリッドを再利用、約45分)
python scripts/fetch_freeze.py --elevation data/elevation_risk.geojson --out data/freeze_risk.geojson

# 洪水実績(DFOのGeoPackage URLが必要)
python scripts/fetch_floods.py --gpkg-url "<DFOのURL>" --out data/floods.geojson
```

地震以外は一時ファイル経由で書き込むため、途中で止めても既存の正常なファイルは壊れない。
地震は直接書き込むが、GitHub Actionsでは途中で失敗するとコミットされないため、公開中のファイルは壊れない。

### 河川(HydroRIVERS)— 完全自動化はしていない

```bash
python scripts/fetch_rivers.py
```

hydrosheds.org からのダウンロードは自動化していない(ライセンス上の理由と、ほぼ更新不要なため)。
`scripts/fetch_rivers.py`の冒頭コメントに手動ダウンロードの手順を記載している。生成後は
GitHub Web UIから`data/rivers.geojson`を直接アップロードする。

### 標高タイル(AW3D30)— 初回のみ手動ダウンロード

`data/elevation_tiles/`の150mタイルはJAXA公式サイトから手動でダウンロードしたものである
(自動化不可。詳細は`china_hazard_map_manual`p.8)。通常はこのタイル自体を
更新する必要はない。

### 供暖境界(秦嶺・淮河線)— 生成スクリプトなしの静的ファイル

`data/heating_boundary.geojson`は、秦嶺・淮河線を北緯33度の直線で簡略近似した
座標を手作業で記述した静的ファイルで、対応する取得・生成スクリプトは存在しない。
境界の定義自体(直線近似の緯度、あるいは折れ線化など)を見直す場合のみ、座標を
直接書き換える。詳細・検討経緯は`china_hazard_map_manual`p.26と`CHANGELOG.md`参照。

---

## 再現用スクリプト(通常は実行不要)

以下の3つは、**既存のデータファイルを作り直すためのスクリプト**である。今のファイルは
正しく動いているので、壊れたり更新元(`rivers.geojson`や`elevation_tiles/`)が変わったりしない限り、
実行する必要はない。

```bash
# 海岸線の点群(elevation_tiles/ から抽出。高潮ハザードの計算に使用)
python scripts/fetch_coastline.py \
    --tiles data/elevation_tiles \
    --out data/coastline_points.json

# 河川の合流部(rivers.geojson から抽出。外水氾濫の補正に使用)
python scripts/fetch_confluences.py \
    --rivers data/rivers.geojson \
    --out data/river_confluences.json

# 全国ヒートマップ用の標高グリッド(elevation_tiles/ から生成。AW3D30版)
python scripts/fetch_elevation.py \
    --tiles data/elevation_tiles \
    --out data/elevation_risk.geojson
```

実行後は、出力内の点数・合流本数の内訳などをコンソール表示で確認すること(各スクリプトが
自動で表示する)。大きく数字がずれた場合は、`rivers.geojson`や`elevation_tiles/`側の変更を疑う。

**このスクリプト群を実行しても、通常運用中のスコア計算やUIの挙動は変わらない。**
既存ファイルを同じ手順で再生成できるようにするためのものである。

---

## トラブルシューティング

- **GitHub Actionsが「成功」と表示されたのに数値がおかしい**: `run_rainfall`は途中で
  タイムアウトしても正常終了したように見える設計。`rainfall_annual_max_cache.json`の
  `_progress`キーで完走を確認すること(詳細は`CHANGELOG.md`)。
- **地震・台風・水害のハザードが急に「データなし」表示になった**: 該当するGeoJSONの取得に
  失敗している。2026年9月以降、取得失敗時は0や「影響なし」ではなく、明示的に
  「未評価」と表示する設計にしてある(詳細は`china_hazard_map_manual`p.17)。
  2027年1月に、高潮・河川・湖沼・洪水実績・地震の表示漏れを修正した。
- **レポート作成時に「読み込めないデータがあります」と出る**: 通信が不安定で、川や湖などの大きいファイルを読めていない。
  電波のよい場所かWi-Fiでやり直す。そのまま作ると「未評価」になり、危険度が低く出ることがある。お客様用には使わない。
- **直したはずの表示が変わらない**: レポート画面の下とPDFの最後に出る版の番号(`APP_VERSION`)を確認する。古ければ、
  タブを閉じて、アドレスの最後に`?v=番号`を付けて開き直す。
- **台風に「No 34kt+ wind」、地震に「None recorded」と出る**: 評価した結果、記録上の影響がなかったという意味。
  台風は風だけの評価で、大雨は水害で評価する。
  「No data」はデータを取得できず評価していない状態で、安全という意味ではない。
- **標高が「No data」と出る**: その地点の標高タイルが無いか、読み込めなかった。座標を外部のサービスへ
  送ることはしない(2027年1月に廃止)。高潮は「未評価」、川からの高さと窪みは反映しない点数になる。
  通信エラーなら、もう一度検索すると読み直す。
- **地震の説明に「1976年9月〜、唐山地震を含まない」と出る**: `earthquakes.geojson`がまだ旧版である。
  `fetch_earthquakes.py`が新版なら、次の自動更新で1900年からのデータに置き換わる。続く場合は、
  Actionsの`update-earthquakes`のログに「全期間の取得に失敗しました」と出ていないか確認する。
- **湖の近くなのに外水氾濫のスコアが低い(0.00に近い)**: `lakes.geojson`(HydroLAKES由来)は
  面積0.1km²(10ヘクタール)未満の池・小規模な貯水池を収録していない。この場合は
  「地形データの解像度による制約」であり、取得失敗ではない。
- **凍結ハザードのスコアが特定の地域だけ不自然に高い/低い**: ①FDDの区分閾値と
  ②暖房係数(0.7〜1.3)は仮置きの暫定値(寒潮の黄色・橙色は、気象局の公式基準から風の条件を除いたもの)であり、実データのヒストグラム検証を経て今後調整される可能性がある
  (現時点の値・根拠は`china_hazard_map_manual`p.26〜28参照)。
- **凍結ハザードの地点に日本・フィリピン海付近が混じる**: `fetch_freeze.py`は
  `elevation_risk.geojson`のグリッドを再利用しており、同ファイル自体に中国国外の地点が
  含まれる場合はバウンディングボックス(経度73〜135.5度・緯度18〜54度)で除外される。
  それでも混入する場合は`elevation_risk.geojson`側の生成ロジックを確認すること。
- **設計判断の理由が知りたい**: まず`china_hazard_map_manual`を確認し、
  経緯の詳細が要る場合のみ`CHANGELOG.md`を日付で検索する。
