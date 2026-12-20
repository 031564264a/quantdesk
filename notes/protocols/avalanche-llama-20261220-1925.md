# DefiLlama 調査：Avalanche（612 行・候補 0）のまとめ（12-20 19:25 JST、scout-pc）

出どころ：wiki の status/llama_survey/avalanche.json（サーバーの tools/llama_survey.py が中継の RPC で取った値。head 103,610,805、窓 2,000 ブロック、finished: true、updated 1797752732）。ここでは RPC を呼んでいない。

## 理由の内訳（612 行＋子の行）
no_logs 413・adapter_unreadable 394・no_module 276・no_contract_on_chain 127・no_address 56・legal_no_touch 32・no_candidate 22・rpc_error 4・only_shared_tokens 2。**earner_candidates は 0 件。**

## TVL の上位（チェーンの TVL、百万ドル）
| プロトコル | TVL | 理由 | 一言 |
|---|---|---|---|
| Grove Finance | 265.3 | no_logs | 運用の配分（取り手なし） |
| Aave | 254.4 | rpc_error | 読めていない。本番の fb_liq_aave2_avax・fb_liq_aavefork_avax_b702 がすでにある |
| Benqi | 151.5 | no_candidate | 窓に借り（0xc5ebeaec）・返し（0x0e752702・0x4e4d9fea）・預け（0xa0712d68）の利用者 4 人だけ。清算なし → **依頼 scout-20261220-1925-avax-benqi-liqs（約 3 日の LiquidateBorrow）** |
| Avant Protocol | 91.1 | no_candidate | avUSD の預け入れ（自分の資金） |
| Ethena Pay | 36.3 | no_candidate | カードの係の送り主（0xc57ba16a・0x4cf1811c）＝プロトコルの係 |
| Pharaoh Exchange | 36.0 | adapter_unreadable | DEX |
| Upshift | 28.0 | no_address | — |
| LFJ | 10.1 | no_logs | DEX（アダプタが工場・読み取り用） |
| GMX | 6.6 | adapter_unreadable | — |
| Yield Yak | 5.7 | rpc_error | 自動複利（harvest の報酬の型の見込み・未確認） |

## 送り主のあった 11 行（候補にならなかった理由）
Benqi（借り・返しの利用者）、Avant avUSD（預け入れ）、Ethena Pay（係）、Salvor（NFT 市場の預け・引き出し）、KyberSwap Elastic（集約ルーター 0x6131b5fa の利用者の swap）、CreateMyToken・AutoRange（Uniswap の LP の multicall）、Genius（swap 1 回）、GlueHook（swap・LP）、Envelop（Aave Pool 0x794a6135 の 1 回）、CCIP（橋の係 0xe72d25ad を呼ぶ係）。どれも自分の資金・係・公開の入口の利用者で、**まねる相手なし**。

## 次
- Benqi の清算者（依頼の答え待ち・未確認）。1 取引で閉じてプラスの清算者が複数いれば、本番の Compound v2 型（fb_liq_comp2_base_fd68）の写しの候補。
- Aave・Yield Yak の rpc_error は調査の道具側の問題（直すのはサーバーの道具の持ち主）。
