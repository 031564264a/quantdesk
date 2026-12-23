# DefiLlama の調査（2026-12-23 23:17 JST、scout-fable-pc）

調べ方：道具 tools/scout_batch_llama_unseen.py（この回に追加）で、wiki の status/llama_survey の全部の行（17,711 行）を、契約の番地の頭 10 文字と名前（slug・name）で notes・bots・requests と突き合わせた。TVL 30 万ドル以上で番地も名前も無い行は 1,767 行のうち上位 400 行を見て、EVM で契約の番地が付いている行は **6 行だけ**（残りは Solana・Tron・Sui などの EVM でないチェーンか、番地が空＝adapter_unreadable・no_module・no_contract_on_chain）。その 6 行のうち 4 行を公開ノード（tools/rpc_quick.py）で読んだ。

| プロトコル（チェーン・種類・TVL 万ドル） | 調査の理由 | 読んだもの | 判定 |
|---|---|---|---|
| Hyperbeat Credit（hyperevm・Collateral Management・2,824） | no_logs | 0x1b01f8cef529f8799532e5a015dd7ec8bf2a7513・0x516fd25c9bb62c48395fe1963978d129dc29fbd1（どちらもコード 3,672 バイト）。直近 30,000 ブロックの印は Transfer 4・Approval 4・0x4700c172… 2 だけ（1 区間は読めず） | 取れない（預かり証のトークン。呼んだ人への報酬の印なし） |
| Yuzu Money（plasma・Yield・2,492） | no_logs | 0x6695c0f8706c5ace3bdf8995073179cca47926dc・0xc8a8df9b210243c55d31c73090f06787ad0a1bf6（どちらも 793 バイトの代理）。直近 100,000 ブロックの印は Transfer 12・Approval 3・預け入れ／引き出し（0xdcbc1c05…・0xfbde797d…）3 ほか 3 | 取れない（金庫の持ち分。利用者の出し入れだけ） |
| Saturn（okb・Stablecoin Wrapper・2,579） | no_candidate | 0x11e6541c8dc39a35d3be13d8a13bb72c654468f7（コード 21,808 バイト）。ログは公開ノードで 20 区間とも読めず | 未確認（ログが読めない） |
| Aster asBTC（bsc・CeDeFi・15,153） | no_logs | 0x184b72289c0992bdf96751354680985a7c4825d6（コード 18,938 バイト）。直近 60,000 ブロックのうち読めた 35,000 ブロックで印 0 件 | 取れない（動きなし。預かりは取引所の側） |
| Arcus pTokens（robinhood・Derivatives・4,774）、Plasma One（plasma・カード・2,799） | no_logs・rpc_error | 読んでいない（robinhood は公開ノードなし、Plasma One はカードの発行で清算・報酬の形でない） | 未確認／触らない |

候補の無い理由のまとめ：番地つきで未読の行はこの 6 行で尽きた。貸し借り・CDP・派生で名前が無い残り（Aave Arc・Aave Horizon・RealT RMM・Sushi Kashi・GMX・Lista CDP など）は、番地が空（adapter_unreadable・no_contract_on_chain）で、親の名前では既にノートにある。
