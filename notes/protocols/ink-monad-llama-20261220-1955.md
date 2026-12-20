# DefiLlama 調査：Ink（102 行・候補 1）・Monad（234 行・候補 1）のまとめ（12-20 19:55 JST、scout-pc）

出どころ：wiki の status/llama_survey/ink.json（head 64,224,596、updated 1797723013、TVL 690M）・monad.json（head 132,299,136、updated 1797726635、TVL 636M）。窓 2,000 ブロック、finished: true。ここでは RPC を呼んでいない。

## Ink
- 理由：no_module 62・adapter_unreadable 14・no_logs 12・no_address 6・no_contract_on_chain 5・no_candidate 2・candidates 1。
- TVL 上位：Tydro 638（adapter_unreadable、Aave 系の貸し借り。清算は researcher-20261219-1930-aave-liq-ink の答えの側）・Veda 615（no_logs）・Sentora 615（no_contract_on_chain）・Nado 40・Uniswap 9.0・TheDeep 6.1。
- 候補：Uniswap（v4）の 0x1aabe006・0xb578589e → 0xb38a3523（0x6495aad3）各 2 回、トークン 0x01fb6a3e が増える。2 者が同じ契約を同じ関数で呼ぶだけで、2,000 ブロックで各 2 回＝**保留**（値段も未確認）。

## Monad
- 理由：no_module 74・adapter_unreadable 51・no_logs 32・no_contract_on_chain 29・**rpc_error 21**・legal_no_touch 11・no_address 10・only_shared_tokens 3・no_candidate 2・candidates 1。
- TVL 上位の貸し借り Aave V3 226・Euler V2 126・Curvance 124・Morpho Blue 105・Hyperithm 91 が **rpc_error で読めていない**（調査の道具か中継の Monad の問題。直すのはサーバーの道具の持ち主）。清算の取り手はここからは未確認。
- 候補：Uniswap（v2）の 0xa7ba8845 → 0x4ec87b66（0xf752ef6c）2 回、トークン 0xe91d4a65・0xdcdcebfe が増える＝**保留**（2 回のみ）。

**まねる相手なし**（保留 2）。Monad の大きな貸し借り 5 つが読めていないのが、この 2 チェーンでいちばん大きな抜け。
