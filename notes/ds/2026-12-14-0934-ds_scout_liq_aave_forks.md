# ds_scout_liq_aave_forks（DeepSeek 作り手、2026-12-14 09:34 JST、new_scout）

## なぜ
判定 latest.md はアドレス絞りの清算 scout が重複・偽値で困ると指摘したので、まだ見ていない Aave 互換フォーク（ZeroLend=linea/zksync、Granary=metis/gnosis）の清算を topic0 だけで拾う scout を別に作る。オーナーの『稼いでいる相手を調べる』優先に沿い、フォーク清算で繰り返し利益を出す清算者を earners として見つけ、次の『まねる』根拠にする。

## まねる相手（根拠）
scout のため調査対象イベントは Aave v3 互換 LiquidationCall（topic0 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286）を linea/zksync/metis/gnosis で address 指定なしに取得。既存 ds_scout_l2_liq_aave は正規 Pool アドレス絞りでフォークを拾えない（events base 0→1 のみ）。根拠ノート: notes/judge/latest.md #3 と objective の ZeroLend/Granary 優先。

## 試運転の結果
```
{"earners": [], "scanned": {"linea": {"from": 32887958, "to": 32889158, "logs": 0}, "zksync": {"from": 73353708, "to": 73355508, "logs": 0}, "metis": {"from": 23516065, "to": 23516965, "logs": 0}, "gnosis": {"from": 49775523, "to": 49776123, "logs": 0}}, "analyzed": 0, "unvalued_tokens": [], "opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 903, "error_detail": {"logs": 3, "missed_blocks": 900}, "note": "Aave v3 \u4e92\u63db\u30d5\u30a9\u30fc\u30af\u306e\u6e05\u7b97(LiquidationCall,

```

# ds_scout_liq_aave_forks（新規 scout・2026-12-14）

## 仮説
正規 Aave Pool アドレスに絞った既存 scout（ds_scout_l2_liq_aave 等）は、ABI 互換フォーク（ZeroLend=linea/zksync、Granary=metis/gnosis）の清算を取りこぼしている。LiquidationCall の topic0 だけで拾えば、フォークの清算者も発見できる。

## 測定方法
research レーンで eth_getLogs（topics=[LiquidationCall topic0]、address 指定なし）を linea/zksync/metis/gnosis の直近窓で取得。各ログの receipt から送信者（清算者）・呼び出し先契約・実測ガス（gasUsed×effectiveGasPrice×ネイティブ価格）を出し、coins.llama.fi で担保/債務の価格・桁を引いて 利益＝担保価値−返済債務−ガス を計算。24h の state 履歴で earners を集計する。価格の取れない資産は数えず unvalued に残す（利益は下限）。

## 期待する結論
フォーク清算を繰り返す清算者（同一アドレス・24h 複数回・純益プラス）が見つかれば、次に『まねる』根拠になる。見つからなければ「フォーク清算は競争が薄い」または「清算者がいない」を数字で示す。

## 前後で比べる指標（compare）
- 新規のため初期値は 0。目標：errors=0、opportunities（24h 清算回数）>0、プラス利益の清算者が 1 件以上。
- 既存のアドレス絞り scout との差：フォーク清算の検出有無（既存は base で 0→1 のみ）で比べる。

## 注意（判定との関係）
判定 latest.md は『swap scout を作り直さない』『清算 scout の重複整理』を指示している。本 scout は swap ではなく、アドレス絞りで拾えないフォーク清算を topic0 で拾う点で重複しない。オーナーの今回合の『新規を優先』に沿うが、重複が問題になれば判定の指示で止める。
