# DefiLlama 調査：Hyperliquid L1 の対応抜け・Flare・Pharos（2026-12-20 21:20 JST、scout-pc）

道具：wiki の status/llama_survey/{hyperliquidl1,flr,pharos,index}.json（サーバーの tools/llama_survey.py が中継の RPC で読んだ値）。自分では RPC を呼んでいない。

## 仮説
一巡（tvl_share_done 0.9787・25 チェーン）のうち、chainId が分からず飛ばしたチェーンに、quantdesk の本番チェーンが紛れているかもしれない。

## 測定（サーバーの値）
| チェーン | chainId | 行 | TVL | earner_candidates | 理由の内訳 |
|---|---|---|---|---|---|
| Hyperliquid L1 | null | 432 | 約 22.7 億ドル | 0 | evm_no_chain_id 432（全行。RPC を一度も読んでいない） |
| Flare | 14 | 57 | 98.3M | 1 行 | adapter_unreadable 15・no_logs 13・no_module 12・no_candidate 8・no_address 4 |
| Pharos | 1672 | 26 | 177.1M | 0 | no_logs 11・no_module 8・adapter_unreadable 3・no_contract_on_chain 1・no_address 1 |

- Hyperliquid L1 の EVM の行（HyperLend・Felix・Morpho など）は HyperEVM（chainId 999）。中継名は hyperevm（tools/build_public_rpcs.py の KNOWN、config/agentdesk.yaml の hyperevm_pub0・hyperevm_pn1）。**limits.yaml の本番チェーンで、fb_liq_hyperlend_hyperevm・fb_liq_euler_hyperevm_f9bb が載っているのに、DefiLlama 調査では 432 行すべて未調査だった。** TVL の大半は HyperCore（EVM でない）の Hyperliquid 本体（1,783M）なので、EVM の行の TVL は未確認。
- Flare の候補：Team Finance Token Locker（0xee5ff5bc…）に 0xa13a855b… が multicall（0xac9650d8）5 回、受け取り 2 トークン。ロックの引き出し＝自分の資金（own_funds）なので **まねない**（ethereum-team-finance.md と同じ）。
- Pharos：候補 0。live/limits.yaml に無いので本番には出せない。保留。

## 直したこと（変更の前後）
- tools/llama_survey.py：ALIASES に `"Hyperliquid L1": 999`、RELAY_NAMES に `999: "hyperevm"`。テスト test_hyperliquid_l1_maps_to_hyperevm を足した。
- 前：Hyperliquid L1 は evm_no_chain_id・RPC で読んだ行 0／432。後：済みのチェーンでも新しい名前のファイル（hyperevm.json）が無ければ調べ直す既存の仕組み（12-20 robinhood と同じ）で、次の巡回から 999 で読み直される見込み（未確認。次の回に status/llama_survey/hyperevm.json の protocols_seen と earner_candidates を見る）。

## 結論
- 取り手あり 0（この回）。Hyperliquid L1 の読み直しの結果待ち。HyperEVM は本番チェーンなので、候補が出たら最優先で深掘りする。
