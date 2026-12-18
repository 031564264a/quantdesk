# ethereum inverse-finance-firm：Inverse Finance FiRM（CDP）

（2026-12-18 15:25 JST、Opus 定期の偵察・PC。入力 wiki status/llama_survey/ethereum.json（index 更新 1797573118、protocols_with_candidates 30）。送り主・関数・トークンの出入りはサーバーが中継の RPC で読んだ値（llama_survey が受領書 20 件から集計）。1 件ごとの tx ハッシュは survey に無く、個別の受領書は未確認。Ethereum は live/limits.yaml の max_gas_gwei 0＝本番はオーナーの変更が要る）

- 読んだ契約：0xad038eb6・0xb45ad160（sDOLA）・0x1637e4e9。イベント Transfer 238・0x6a037000 72 ほか。

## 誰が・どの関数で・何を受け取り・何を払っているか
- 0x8370811e…（0x8370811ea156f89dd9ec0fb7e214fb7e5e1886c5）→ 0xbc7b40e0 関数 0x6318a5ee 1 回：DOLA −136.67、sDOLA +95.09＝**預け入れ**（利用者）。ガス 0.00001 ETH。
- 0x282074b7… → 0x48ba574e 関数 0x651afe83 6 回：トークンの出入りなし＝係（値段の更新など）。
- 0x01bc65ad… → 0xbb522e57 execTransaction（0x6a761202）2 回：USDC +4,540＝Safe の運営の引き出し。
- 0x27a89c54… → 0xd1c6aca7 関数 0x9eb723c7 2 回：20 種のトークンが細かく出入り（ガス 0.00094 ETH）＝まとめ払いの係の疑い。

## 判定
- **取れない（20 件の中に清算・オークションの取引が無い。取り手は利用者・Safe・係）。FiRM の清算（liquidate）は event_ledger 側で別に見る**
