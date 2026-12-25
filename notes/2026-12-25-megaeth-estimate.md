# MegaETH に契約を置けない原因は、1 つの提供元の見積もりの上限（12-25）

- **症状**：status/ai_live.json の megaeth が「out of gas: gas required exceeds: 50000000」。
- **測定（15:2x、公開 RPC の読み取り。同じ共有の契約 6,398 バイト）**：mainnet.megaeth.com と globalstake は 65,270,974 ガスと答える。drpc は、gas を 1 億・2 億・10 億と書いても 5,000 万の上限で断る。ブロックの上限は 100 億ガス。
- **原因**：drpc の側の上限。契約と送る係の誤りではない。中継はこの断りを「引数の誤り」と読み、そのまま返していた。
- **直し**：quantdesk/agentdesk/rpc_relay.py の is_slow_error。eth_estimateGas のこの文面だけ、別の提供元へ回す。残高不足（exceeds allowance）と契約の取り消しは今までどおり返す。送る係・関門・上限は変えていない。
- **前 → 後**：前 error。後（15:31 の status/ai_live.json）：「deposit_needed（残高 $0.0000）」＝見積もりは通った。
- 置く費用の目安：65,270,974 × 1.2 × 0.001 gwei ＝ 約 0.00000008 ETH（読んだ時の基本料金。L1 の分があるかは未確認）。
