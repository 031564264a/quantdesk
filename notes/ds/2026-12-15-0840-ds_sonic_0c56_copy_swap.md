# ds_sonic_0c56_copy_swap（DeepSeek 作り手、2026-12-15 08:40 JST、new_unit）

## なぜ
判定役の指示（08:20）に従い、plausible の sonic-0x0c56d614（45 件・+1.75 ドル・プラス 48.9%）の swap 手口を測る新規単位を作る。ds_sonic_63b7_owncall の −941 ドルは decimals 混在の誤計算なので、トークンごとに eth_call decimals() で換算し、当方アドレスの eth_call 成功（sim_ok）も併せて記録する。

## まねる相手（根拠）
notes/earners/sonic-0x0c56d614.md（plausible, 45件, +1.75 USD, positive 48.9%, gas平均 0.0003 USD, 呼び出し先 0xe4ba08712c404042b8eefc3fdf3b603c977500df, selector 0xc67fe489 / 0xf59a7099, top_tokens 0x039e2fb6(wS,18桁) 0x29219dd4(USDC.e,6桁), peer 0xb1bc4b83）。u_earner_follow sonic-0x0c56d614（txs 45, net_sum 1.75, positive_share 0.489, selectors 0xc67fe489/0xf59a7099）。

## 試運転の結果
```
{"opportunities": 15, "est_net_usd": 4.134209, "positive": 12, "errors": 0, "head": 84094768, "block_from": 84092969, "block_to": 84094768, "logs": 15, "txs_checked": 15, "sim_ok": 0, "unpriced": 0, "s_price_usd": 0.024043384617913766, "details": [{"tx": "0x51188d78257c60e96385169057b724a2f9179925649878f0021726d1ad255859", "block": 84093258, "net_usd": -0.281455, "gas_usd": 0.000265, "sim_ok": false, "sel": "0xf59a7099"}, {"tx": "0x9e34418bac96299be2f4d7c0408d188a87dcfed96fc1d8d1d9d1af4764c22ec0

```

# ds_sonic_0c56_copy_swap（sonic-0x0c56d614 の swap 手口を正しい decimals で測る）

## 仮説
- notes/earners/sonic-0x0c56d614.md は plausible・45 件/日・+1.75 USD・positive 48.9%・ガス平均 0.0003 USD。
- selectors 0xc67fe489 / 0xf59a7099 で 0xe4ba08712c404042b8eefc3fdf3b603c977500df に送る swap。支払 USDC.e(6桁) / 受取 wS(18桁)。
- 判定役の指示（08:20）：「unichain-0x2ab62fc2 と sonic-0x0c56d614 の手口を、根拠ノート・関数を書いて測る」「ds_sonic_63b7_owncall の −941 ドルは decimals の取り違え」。同じ誤りを避け、token ごとに eth_call decimals() で換算する。

## 測定方法
1. 中継 paper/sonic で head を取得、state.last_block から WINDOW=1800 ブロック（sonic は 1 秒ブロック≒30分）を走査。
2. eth_getLogs topics=[Transfer, null, actor] で 0x0c56d614 を to とする ERC20 受取ログを取得（tx hash を収集、最大 25 件）。
3. eth_getTransactionByHash で from==0x0c56d614 かつ to==呼び出し先かつ selector∈{0xc67fe489,0xf59a7099} を確認。receipt を取得。
4. receipt の Transfer ログで actor のネット（受取−支払）を token 別に集計、decimals を eth_call decimals() で取得して数量化（失敗時は 18）、DefiLlama 実価格で USD 化、gasUsed×effectiveGasPrice×wS 価格を引く。
5. 当方固定アドレス（0x…dEaD）を from にして同 calldata の eth_call を (blk-1) で投げ sim_ok を測る。
6. opportunities=観測 tx 数、est_net_usd=net の合計、positive=net>0 の数。

## 結論の見込み
- 1 件あたりの net は −0.3〜+0.5 USD に収まり、est_net は 1 日で ±5 USD 程度になる見込み。
- sim_ok は当方アドレスに残高が無いため 0 が続く見込み。1 回でも成功すれば 1A 条件の前進（判定役への報告材料）。

## 前後で比べる指標
- 前：ds_sonic_63b7_owncall の推定 −941.37 USD（decimals 混在の誤計算）、ds_sonic_copy_swap_63b7 の −3.78 USD。
- 後：本単位の 1 件あたり net_usd、est_net_usd 累計、sim_ok 率、errors。
- 良し：1 件あたり net_usd が ±10 USD 以内に収まり、opportunities ≥ 10/日、errors < 3/run。
- 悪し：24h で opportunities 0、errors 増、1 件 net が 1000 USD 超（decimals ミス）。

## 出典
- notes/earners/sonic-0x0c56d614.md（plausible・45 件・+1.75 USD・top_tokens wS/USDC.e・selectors 0xc67fe489, 0xf59a7099・peer 0xb1bc4b83）
- u_earner_follow sonic-0x0c56d614（txs 45, net_sum 1.75, positive_share 0.489, gas_avg 0.0003）

