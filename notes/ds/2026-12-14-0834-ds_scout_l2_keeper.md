# ds_scout_l2_keeper（DeepSeek 作り手、2026-12-14 08:34 JST、new_scout）

## なぜ
objective は『L2 の清算・keeper 報酬・オークション』のうち記録が少ない分野から scout を作れと指示しているが、keeper 報酬（誰でも呼べる処理の報酬）を調べる ds_scout はまだ無い。既存の swap/清算 scout は Swap・LiquidationCall ログだけを見るので、それ以外の複雑な関数呼び出しで稼ぐ主体（keeper・請求・リバランス・決済）を取りこぼしている。

## まねる相手（根拠）
既存 notes/earners/ は scout の未確認数字のみ（swap 系は Opus が 2026-12-14 08:20 に偽と判定）。keeper 報酬の確認済み主体はまだ無いので、本 scout は根拠を作る側（調査対象は why に記載）。まねる単位は本 scout の結果が確認されてから作る。

## 試運転の結果
```
{"errors": 1, "opportunities": 1, "est_net_usd": 1.50136, "positive": 1, "earners": [{"chain": "base", "address": "0xde186d52575f5c5a4314d20ee122578c3b0ae75a", "contract": null, "method": "DEX swap \u3067\u3082\u6e05\u7b97\u3067\u3082\u306a\u3044\u8907\u96d1\u306a\u95a2\u6570\u547c\u3073\u51fa\u3057\uff08keeper \u5831\u916c\u30fb\u8acb\u6c42\u30fb\u30ea\u30d0\u30e9\u30f3\u30b9\u30fb\u6c7a\u6e08\u306e\u7591\u3044\uff09\u3002\u5229\u76ca\uff1dtx.from \u306e\u5168 ERC20 Transfer \u7d14\u5897\u00d7\

```

# ds_scout_l2_keeper（2026-12-14 作成）

## 仮説
- objective は「稼いでいる主体の記録が少ない分野・チェーン（L2 の清算・keeper 報酬・オークション）から先に scout を作る」と指示。keeper 報酬を調べる ds_scout はまだ無い。
- 既存の swap/清算 scout は Swap・LiquidationCall ログだけを見るので、それ以外の複雑な関数呼び出し（keeper・請求・リバランス・決済）で稼ぐ主体を取りこぼしている。
- L2（arbitrum/base/optimism）では、gas 数セントで、ネイティブ＋ERC20 の純増が gas を上回る呼び出しを繰り返す主体がいるはず。

## 測定方法
- 直近ブロックの関数呼び出し tx を少数サンプル（1チェーン最大4、全体最大10）。receipt を読む。
- Swap / LiquidationCall を含む tx は他の scout の担当なので除外（重ねない）。
- tx.from の全 ERC20 Transfer 純増をすべて llama 価格で評価し（価格の取れないトークンは除外＝利益は下限）、ネイティブ残高の tx 前→後（gas と送出/受取を全部含む）を足す。これで swap scout の「WETH/USDC だけ見て偽の利益」を出さない。
- 同ブロックに他の稼ぎ手がいれば speed_race=yes。
- 容量配慮：INTERVAL_SEC=3600、1 step の解析は最大10 tx に制限（research レーンの -32005 を増やさない）。

## 結論の見込み
- keeper/請求系の earner が数日で 1 件以上出れば、その method をまねる paper 単位（例：報酬付き harvest を呼ぶ）を作る根拠になる。
- 出なければ、L2 の複雑 tx は大半が swap か清算で、keeper 報酬は別の検出（プロトコル別ログ）が要る、と判断する。

## 前後で比べる指標
- before：keeper 分野の earners 0 件。
- after：earners の件数、est_profit_usd_24h の合計、method が keeper か、scoreboard の errors（容量切れ）。
- 既存 swap scout との違い：全トークンを評価するので偽の利益が出ないはず。arbitrum の偽 8121ドルのような値が出たら数え方が壊れているサイン。

## Opus への確認依頼
- earners の数字が本物か（全トークン純増が正しいか、ネイティブ差分の近似で誤差が出ていないか）を確かめてほしい。tx.from の前後残高は同ブロックに同送信者の別 tx があるとぶれる（稀）。

