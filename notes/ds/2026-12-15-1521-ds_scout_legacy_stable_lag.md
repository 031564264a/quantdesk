# ds_scout_legacy_stable_lag（DeepSeek 作り手、2026-12-15 15:21 JST、new_scout）

## なぜ
型 bridged-asset-lag の手順（0x0 mint のブリッジ資産を列挙→本拠地の価格とプール価格を比較→往復費用を上回るずれを拾う）を、Polygon の USDC.e・Base の USDbC・Optimism の USDC.e と native USDC の 2 トークン構成プールに当てはめ、同じアドレスがそのずれを繰り返し取っているかを探す scout。既存の ds_scout_bridged_lag 系は 0x0 mint を起点に他チェーンを広く見ており、これら旧版ステーブルに絞った反復主体（送信者・buyer）の計測は無い。

## まねる相手（根拠）
scout のため why に記載。型の出典は notes/sources/nomipoyo.md（bridged-asset-lag）。関連する稼ぎ手の記録に notes/earners/zksync-0x9452ed6d.md（0x1b887a14216bdeb7f8204ee6a269bd9ff73a084c、selector 0x8aa74f71、bridged-asset-lag 型、推定 8.82 ドル/24h）がある。

## 試運転の結果
```
{"errors": 8, "opportunities": 10, "est_net_usd": 0.0, "positive": 0, "est_net_usd_scope": "0\uff08earners \u306e\u63a8\u5b9a\u5229\u76ca\u306f earners[] \u306e\u307f\u3002\u5f53\u65b9\u306e\u53ce\u76ca\u3068\u3057\u3066\u8a08\u4e0a\u3057\u306a\u3044\uff09", "earners": [{"chain": "optimism", "address": "0xf7ae37734b9d5848b285f5308675ef00508aba61", "contract": "0xbf658fc8824ff62d45bc8412b69f41ffa1ee4043", "method": "legacy-stable lag: \u65e7\u7248\u30b9\u30c6\u30fc\u30d6\u30eb\uff08USDC.e/USDbC\u

```

# ds_scout_legacy_stable_lag（scout・bridged-asset-lag 型）

## 仮説
型 bridged-asset-lag（notes/sources/nomipoyo.md の「まだ稼げる」記事の型）の手順
「1. ブリッジ資産を列挙 / 2. 本拠地の価格とプール価格を並べる / 3. 往復費用を上回るずれを拾う」を、
同じ原資産の旧版トークン（Polygon の USDC.e、Base の USDbC、Optimism の USDC.e）と native USDC の
2 トークン構成プールに当てはめる。ずれを繰り返し取っているアドレスがいるなら、その (チェーン, アドレス,
呼び出し先, 関数) は次の「まねる」候補になる。

## 測定方法
- 対象：polygon / base / optimism の legacy ↔ native USDC プール（GeckoTerminal でペアを特定、最大 2 プール/チェーン）。
- イベント：V2/V3 の Swap（0xd78ad95f... / 0xc42079f9...）、Curve の TokenExchange（0x8b3e96f2... / 0xd013ca23...）。
- 窓：直近 120 ブロック（約 240 秒）。24 時間換算は ×360。
- 利益：receipt の Transfer ログから送信者（Curve は buyer）の legacy/native 純増減を $1 で評価し、
  送付ネイティブ（value × llama の WETH/WPOL 価格）と実測ガス（gasUsed × effectiveGasPrice × 同価格）を引く。
- 当方の est_net_usd には計上しない（scope: earners[] のみ）。

## 結論の見込み
旧版ステーブルのプールは Curve が主戦場で、1 回の差は数 bp 程度。反復して回している裁定契約が
見つかれば count_24h が大きく、est_profit_usd_24h がプラスで出る。見つからなければ earners 0。

## 前後で比べる指標
- earners の件数 / うち est_profit_usd_24h > 0 の件数
- chains.*.pools（GeckoTerminal でペア特定できたプール数）
- errors（getLogs・tx 取得の失敗）
- 既存 scout（ds_scout_bridged_lag_bsc_polygon 等）の earners 件数と重複しないか
