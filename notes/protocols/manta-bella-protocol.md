# Manta：Bella Protocol（TVL ほぼ 0）と、Kava：Sushi（TVL 8 ドル）

（2026-12-22 23:12 JST、scout-pc。入力 wiki status/llama_survey/manta.json・kava.json の earner_candidates と、公開 RPC のログ・受領書）

- 誰が：manta は 0x02139ab3・0x098d1768・0x05c6516a・0x0449410e → 0x01996f2bcceb5a43a79e7645f334fa8feef64470。kava は 0x14cc8bef・0x098d1768 など → 0xab340ca7754300862975ecc6df8940b8438d3763。**送り主が重なる＝同じ運営**（fantom の 0x68248204 も）。
- 何を：プールの輪。例 manta 0x8738ebdc18c5e3e358dc85fe2c5203937182a909008564a39e1b59d93c0278a9（ブロック 10,348,325）WETH +0.0000000276、ガス 0.0000000097。
- 1 日：manta は約 0.26 ドル（48 時間で 3,915 件・+0.000362 ETH）、kava は 20.6 時間で 495 件・+2.42 WKAVA。
- 判定：**取り手あり・まねない（小さすぎる）**。Bella や Sushi 自身の機能（harvest など）ではなく、プールがアダプタの一覧に入っているだけ。
- 同じ回に見て、候補だが取れないもの：ufarm-digital（arbitrum 0xe350f871・ethereum 0x4dbeb0b5・0x85f742f5）＝アダプタが Uniswap v3 の NFT の係 0xc36442b4 を見ているだけで、出ているのは LP の持ち主が自分の手数料を受け取る取引（他人は取れない）。liquid-driver（fantom 0xd304c65e → 0xb8ed2c55、11 件）＝関数 0x065b6983 で WFTM を受け取る。直近 4 万ブロックでは同じ 3 つの契約のログが 1 件だけで、確かめられず**未確認**。
