# DefiLlama 調査：Stable・X Layer(OKB)・Arc・Robinhood Chain（2026-12-20 20:50 JST、scout-pc）

道具：wiki の status/llama_survey/{stable,okb,arc,robinhoodchain}.json（サーバーの tools/llama_survey.py が中継の RPC で読んだ値）。自分では RPC を呼んでいない。

## 仮説
一巡（tvl_share_done 0.9665・20 チェーン）のうち、まだ notes/protocols に無い 4 チェーンにも取り手（earner_candidates）があるかもしれない。

## 測定（サーバーの値）
| チェーン | chainId | 行 | TVL の合計 | earner_candidates のある行 | 理由の内訳（多い順） |
|---|---|---|---|---|---|
| Stable | 988 | 39 | 626.6M | 0 | no_module 16・adapter_unreadable 8・no_contract_on_chain 7・no_logs 6 |
| X Layer (okb) | 196 | 100 | 605.8M | 0 | no_module 36・adapter_unreadable 25・no_logs 19・no_candidate 5・no_contract_on_chain 5・rpc_error 5 |
| Arc | 5042 | 138 | 805.4M | 0 | no_module 63・adapter_unreadable 24・no_logs 23・no_candidate 14 |
| Robinhood Chain | 4663 | 471 | 1,657.7M | 0 | chain_unreachable 471（中継から届かない） |

TVL の大きい貸し借り（清算の場になりうるもの）：Stable の Morpho Blue 373M（no_logs）、X Layer の Aave V3 140M（no_logs）・Spark 189M（no_candidate）、Arc の Morpho 319M（no_candidate）・Aave V4 138M（no_logs）、Robinhood の Morpho 669M（chain_unreachable）。
no_logs＝アダプタのアドレスが工場や読み取り用でイベントを出さないため、Pool 本体（Morpho Blue のシングルトン・Aave の Pool）のアドレスでの読み直しが要る。

## 結論
- 4 チェーンとも**取り手あり 0・判定は保留**。live/limits.yaml にこの 4 チェーンは無い（資金も無い）ので、取り手が見つかっても本番には出せない。
- 次にやるなら：Pool 本体のアドレス（Morpho Blue・Aave V3/V4）を確かめたうえで requests/rpc に eth_getLogs（Liquidate／LiquidationCall）を出す。アドレスは未確認なので、この回は依頼を出していない（推測のアドレスで依頼しない）。
- Robinhood Chain は llama_survey では chain_unreachable だが、中継は robinhood という名で答えている（scout-20261220-2035-gather-robinhood）。名前の対応の抜けの見込み（未確認）。
  - 21:05 追記：原因は tools/llama_survey.py の中継名の引き方（サーバーの config/public_rpcs.json に 4663 が無く、DefiLlama 名を縮めた robinhoodchain になる）。RELAY_NAMES = {4663: "robinhood"} を足し、新しい名前のファイルが無い済みのチェーンは初めから調べ直すようにした（tests/test_llama_survey.py に試験）。次のサーバーの回で status/llama_survey/robinhood.json が出る見込み（未確認。Morpho 669M の清算の取り手を次の回で見る）。
