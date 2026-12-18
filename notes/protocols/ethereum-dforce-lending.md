# ethereum dforce-lending：dForce Lending（Lending）

（2026-12-18 15:25 JST、Opus 定期の偵察・PC。入力 wiki status/llama_survey/ethereum.json（index 更新 1797573118、protocols_with_candidates 30）。送り主・関数・トークンの出入りはサーバーが中継の RPC で読んだ値（llama_survey が受領書 20 件から集計）。1 件ごとの tx ハッシュは survey に無く、個別の受領書は未確認。Ethereum は live/limits.yaml の max_gas_gwei 0＝本番はオーナーの変更が要る）

- 読んだ契約 14 のうち 8 が生きている（0x7fdcdad3・0x45804880 ほか）。イベント Transfer 1,504・Approval 88。

## 誰が・どの関数で・何を受け取り・何を払っているか
- 0x5b43453f… → 0xe4169852 関数 0x00000000 5 回：WETH +104.7・USDC −84,204・USDT −51,484 ほか 60 種のトークンが出入り（ガス 0.00114 ETH）＝送り主と契約の出入りを合わせて数えた可能性。中身は未確認。
- 0x1d042c72… → 0xb4ef300b 2 回：WETH +0.00009（clever と同じ汎用 bot）。
- 0xd2aba05b… → 公開の入口 0x278d858f 1 回：0x45804880 −0.229・USDC +836.9＝片側の売り。

## 判定
- **取れない（清算の取引が 20 件に無い。0x5b43453f は多トークンで中身不明＝未確認のまま保留しない）**
