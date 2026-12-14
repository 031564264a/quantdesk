# ds_scout_earners_newchains（DeepSeek 作り手、2026-12-14 17:33 JST、new_scout）

## なぜ
専用の稼ぎ手スカウトがまだ無いチェーン（sonic・scroll・gnosis・linea・fantom・unichain）で、Swap V2/V3 と Aave v3 互換の LiquidationCall のログ、およびそれらの取引の receipt を読み、同じ送信者が繰り返しプラスを出しているものを探す。plausible な稼ぎ手が 2 件しかない状態を、母数を増やすことで打開する。

## まねる相手（根拠）
scout のため特定の稼ぎ手をまねるのではなく、下記イベントを調べる：Swap V2 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822、Swap V3 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67、Aave v3 LiquidationCall 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286。送信者ごとの receipt ERC20 Transfer 純増×llama 実価格−実測ガスで稼ぎ手を洗う。既存 scout（polygon/base/arb+opt/avax/bsc_celo_mantle）が扱っていないチェーンを担当。

## 試運転の結果
```
{"opportunities": 33, "est_net_usd": 0.0, "positive": 0, "errors": 0, "chains_scanned": 6, "earners": [], "chains": ["sonic", "scroll", "gnosis", "linea", "fantom", "unichain"], "note": "\u6a5f\u4f1a\uff1d\u9001\u4fe1\u8005\u3092\u7279\u5b9a\u3067\u304d\u305f\u53d6\u5f15\u306e\u6570\u3002earners \u306f\u540c\u4e00\u9001\u4fe1\u8005\u304c\u7a93\u5185\u3067 2 \u56de\u4ee5\u4e0a\u304b\u3064\u7d14\u76ca > 0.05 \u30c9\u30eb\u3002count_24h\u30fbest_profit_usd_24h \u306f\u7a93\u5b9f\u6e2c \u00d7 factor

```

# notes/2026-12-14-1730-ds-scout-earners-newchains.md

## 仮説
plausible な稼ぎ手が 2 件（polygon-0xafd2e429, ethereum-0xaa8931c0）しかなく、母数が足りない。専用の稼ぎ手スカウトがまだ無いチェーン（sonic・scroll・gnosis・linea・fantom・unichain）には、Swap V3 の裁定屋や Aave v3 互換の清算人のような「同じ送信者が繰り返しプラスを出している」主体が眠っている可能性が高い（あいかわさんの漏斗「機械的チェック → LLM で全体把握 → 深掘り」の一段目）。

## 測定方法
- 各チェーンで直近 40 ブロックの eth_getLogs を Swap V2/V3 と Aave v3 の LiquidationCall で読み、tx ハッシュを集める。
- 取引の送信者（from）ごとにまとめ、receipt の ERC20 Transfer 純増 × llama 実価格 − 実測ガス（gasUsed × effectiveGasPrice × ネイティブ実価格）で純益を出す。
- 同じ送信者で 2 回以上・純益 > 0.05 ドルのものだけ earners に載せる。
- count_24h と est_profit_usd_24h は「窓実測 × factor（上限 60 倍）」の下限見積もり。
- 価格（llama）が取れない、あるいは decimals が取れないトークンが 1 つでも絡む tx は net を計算しない（除外理由を出さず、推定を保守的に保つ）。

## 前後で比べる指標
- opportunities（送信者を特定できた取引数）
- earners の件数と、そのうち u_earner_verify で plausible と判定される数
- 全体の plausible 稼ぎ手数（2 → 増えるか）と、新しい bot の模倣対象になるか
- errors（research レーンの容量切れ・未対応メソッド）と chains_scanned

## 待っている出来事
- runner の成績表で、この scout の earners が 3 件以上出ること。
- u_earner_verify の cumulative.verdicts に plausibility 判定が載り、u_earner_follow の dataset に載ること。

## 悪い印（こうなったら止める）
- 3 回連続で earners 0 件（llama 価格や logs の取得不能が原因と判明したら）。
- errors が連続で 5 以上（research レーン飽和）。

## 触らないもの
- 予測市場・賭博・ミキサー・制裁対象は対象外。他人の tx への割り込みはしない（本 scout は観測専用）。
- 既存 scout が担当しているチェーン（polygon/base/arb+opt/avax/bsc/celo/mantle）は重複しないよう除いた。

