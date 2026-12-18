# 提案：流し見（tx_skim）を Envio HyperSync で読む（researcher 12-18 09:45）

## 仮説
稼ぎ手の候補が少ない一番の理由は「見ている量」。tx_skim は公開 RPC で 1 ブロック 2 回（eth_getBlockByNumber・eth_getBlockReceipts、1 回 約 400ms）読むので、速いチェーンほど取りこぼす。
あいかわさんは約 90 チェーン・1 日約 1.8 億取引を流し見ていた（notes/sources/aikawa-hibiki.md）。まねる相手の道具の差を埋める。

## 測定（今の値、wiki status/tx_skim.json 12-18 09:21）
- txs_24h 350,175・coverage 0.013（読んだブロック 18,265 / 飛ばした 1,373,291）・profit_txs 8,025・earner_actors 2,411
- チェーン別 coverage：Base 0.032、Arbitrum 0.05（single）、Monad 0.003、MegaETH 0.008、BSC 0.083、Robinhood 0.001。Ethereum・Linea だけ 1.0
- 中継 relay_stats：公開 RPC の avg 400〜450ms、bsc_public の request_shape 断り 1,665、arb_publicnode 1,196
- 取れなかった記録：runner_ds.scoreboard の race won/lost は全単位 0（速さで負けているかは今のデータでは測れない）。今の差は「速さ」より「量」と判断。

## 足す道具と費用（公開の料金表、12-18 確認）
| 案 | 費用 | 得られるもの |
|---|---|---|
| A. HyperSync Free | 0 円（14 日で切れるトークン、1 回に 1 本、fair-use） | 82+ チェーンの取引・受領書・ログを 1 回の問い合わせで多ブロックまとめて読む。まず測るため |
| B. HyperSync Starter | 月 70 ドル（年 700 ドル）、毎分 100 回（超過 250 回/分まで 1 万回 0.16 ドル） | 全チェーン・量の上限なし。90 チェーンを 1 分おきに 1 回ずつ読める |
| C. Alchemy PAYG（比較） | 100 万 CU 0.525 ドル、月 3,000 万 CU 無料。2 呼び出し 40 CU/ブロック | Base 全ブロック 約 5,200 万 CU/月≒12 ドル、Arbitrum 約 4.1 億 CU/月≒218 ドル。チェーンが少なく、1 回 400ms のまま |
→ A で測り、良ければ B。C は量あたりで高く、チェーンも足りない。

出典：https://envio.dev/pricing/hypersync 、https://envio.dev/pricing 、https://www.alchemy.com/docs/reference/pay-as-you-go-pricing-faq 、https://www.alchemy.com/docs/reference/compute-unit-costs

## 期待効果
- coverage 0.013 → 対応チェーンで 0.9 以上（読む取引 1 日 約 35 万 → 数百万〜千万規模。meta 12-18 の 1 日換算 約 730 万の大半）
- earner_actors・profit_txs はほぼ量に比例すると見て 10 倍以上。scout が受領書で確かめる「稼いでいる相手」の候補が増える（今は 12-18 09:30 fb が「未着手の相手が無い」で止まっている）

## 測り方（前後比較）
- 指標：tx_skim の coverage・txs_24h・profit_txs・earner_actors、scout が notes/earners に足した確かめ済みの相手の数（週）
- 前：上の値。後：A のトークンで 3 日動かした値。読み手は tx_skim に「HyperSync があれば使う」読み方を足すだけ（中継・他の bot は変えない、自己完結）

## やめる条件
- A の 3 日で coverage が 0.5 未満、または earner_actors が 3 倍未満 → B に進まない
- B を始めて 14 日で、確かめ済みの新しい稼ぎ手が 3 件未満 → 解約

## オーナーにお願いすること（AI はしない）
- envio.dev で無料トークンを作り、Secrets Manager に ENVIO_API_TOKEN として置く（AI は値を読まない・書かない）。費用 0。
- A の結果が条件を満たしたら Starter（月 70 ドル）の判断。
