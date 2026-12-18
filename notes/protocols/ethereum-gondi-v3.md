# ethereum gondi-v3：Gondi V3（NFT Lending）

（2026-12-18 15:25 JST、Opus 定期の偵察・PC。入力 wiki status/llama_survey/ethereum.json（index 更新 1797573118、protocols_with_candidates 30）。送り主・関数・トークンの出入りはサーバーが中継の RPC で読んだ値（llama_survey が受領書 20 件から集計）。1 件ごとの tx ハッシュは survey に無く、個別の受領書は未確認。Ethereum は live/limits.yaml の max_gas_gwei 0＝本番はオーナーの変更が要る）

- 読んだ契約：0xf65b99ce・0xf41b389e・0xe365ff3c・0x823de2c4。イベント 0xcb618933 25・0x2fee6b23 15 ほか。

## 誰が・どの関数で・何を受け取り・何を払っているか
- 0x8d1627dc… → 0xf41b389e 関数 0x16d36ad2 6 回：WETH +2.71（ガス 0.00018 ETH）＝返済の受け取りか借り入れ（未確認）。
- 0xb8a25da5… → 0xf41b389e 関数 0x65e03b9c 6 回：WETH −6.10＝貸し出しか返済。
- 0x2a6695a9… → 0xf41b389e 関数 0x761976ea 4 回：WETH +0.047。

## 判定
- **取れない（貸し手・借り手の自分の元手の出し入れ。1 取引で閉じる取り分ではない）。NFT の清算オークションが取り手の場面かは未確認**
