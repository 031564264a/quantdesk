# ethereum ekubo：Ekubo（Dexs）

（2026-12-18 15:25 JST、Opus 定期の偵察・PC。入力 wiki status/llama_survey/ethereum.json（index 更新 1797573118、protocols_with_candidates 30）。送り主・関数・トークンの出入りはサーバーが中継の RPC で読んだ値（llama_survey が受領書 20 件から集計）。1 件ごとの tx ハッシュは survey に無く、個別の受領書は未確認。Ethereum は live/limits.yaml の max_gas_gwei 0＝本番はオーナーの変更が要る）

- 読んだ契約：0x00000000000014aa（Core）・0xe0e0e08a。イベント none 3,135（匿名ログ＝Ekubo の swap）・0xf7e050d8 60。

## 誰が・どの関数で・何を受け取り・何を払っているか
- 0x5ed864e8… → CoW の決済 0x9008d19f settle（0x13d79a0b）2 回：0xf1c9acdc −0.00095・rETH +0.000113＝**CoW のソルバー**（登録制）。
- 0xae2fc483… → 0x1f2f10d1 2 回：LINK・WETH・DAI・USDC が少しずつ入る（ledger の ethereum-0xae2fc483 で まねない 判定済み）。
- 0x44088871… → 0x29f88f30 関数 0x48d840ec 1 回：WETH −3.75・rETH +3.29＝**片側の交換**（利用者）。
- 0xbee7c5fd… → 0xbee162fa 関数 0x6d7b7040：トークンの出入りなし。

## 判定
- **取れない（ソルバーは登録制、ほかは片側の交換）**
