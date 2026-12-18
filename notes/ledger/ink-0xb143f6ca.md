# ink-0xb143f6ca：DEX Swap 送信者

（2026-12-18 16:00 JST、Opus 定期の偵察・PC。入力 wiki status/tx_skim.json 14:43 JST 版と runner.scoreboard.json 14:45 JST 版の u_earner_verify 累計判定。この回に自分で読んだ受領書なし）

- 流し見（推定＝読んだ数字）：送り主 0xb143f6ca55358fac056eca7ac1a228a1f018b048 → 契約 0x422615e302eb064a440f5be03400e03b6655abb6。7 日 30 回プラス／86 取引（当たり 0.349）・推定 +43.10 ドル。証拠 0xf76ebc4a4ccfa0fa27d01e191924b9cc3aed48f5e8bdf1f600a688ac9c8aad29
- u_earner_verify の累計判定：plausible（notes/earners/ink-0xb143f6ca.md。1 件ごとの数字は latest に無い＝未確認）
- 何をしているか：DEX Swap 送信者（0x422615e3）。24 時間 289 回・推定 34 ドル。主体：個人の bot。速さ：不明。元手：自分の在庫。換金：未確認。
- 判定（15:50 より前）：**保留（深掘り候補：Ink は limits.yaml にある＝max_gas_gwei 0.5。同じ Ink の 0x1e3073a1 は no_profit。RPC 依頼 scout-20261218-1600-deep）**

## RPC で確かめた（12-18 15:50 JST、Opus 定期の偵察・PC。wiki status/rpc_answers/scout-20261218-1600-deep-ink、答え 2026-12-18 15:33:46 JST）
- 測った：tx 0xc1ea75c56b10d936a631a574598b10bf0c63f41d02ca22abf5f3959e8c4f0f38（ブロック 63835892、呼び先 0x422615e302eb064a440f5be03400e03b6655abb6、0x67bf9bac、ガス 245013357965 wei）。トークンの出入り：0xb143f6ca：0xe3431676 -13721996、0xc3fdbe3a +37127518674853343
- 判定：**まねない（自分の契約 0x422615e3（owner・uniswapV3SwapCallback あり）で 1 プールの片側の売買（払い 0xe3431676 13,721,996 単位・受け取り 0xc3fdbe3a 0.0371）。在庫を持つ売買（取引所との値段差の疑い）で 1 取引で閉じる輪ではない）**
