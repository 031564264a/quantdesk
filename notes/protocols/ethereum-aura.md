# ethereum aura：Aura（Yield）

（2026-12-18 15:25 JST、Opus 定期の偵察・PC。入力 wiki status/llama_survey/ethereum.json（index 更新 1797573118、protocols_with_candidates 30）。送り主・関数・トークンの出入りはサーバーが中継の RPC で読んだ値（llama_survey が受領書 20 件から集計）。1 件ごとの tx ハッシュは survey に無く、個別の受領書は未確認。Ethereum は live/limits.yaml の max_gas_gwei 0＝本番はオーナーの変更が要る）

- 読んだ契約 8（Balancer Vault 0xba122222 と BAL 0xba100000 を含む＝共有のアドレスが混じる）。イベント 0x2170c741 557 ほか。

## 誰が・どの関数で・何を受け取り・何を払っているか
- 0x957517f0… → BAL へ transferFrom・transfer 3 回：BAL +3,641.7＝移し替え。
- 0x15da7556… → BAL transfer 2 回：BAL −589,766＝運営の大口の送金。
- 0xd5dda1b1… → 0x39abc23b 関数 0x6f579ca1 2 回：WETH +0.000315（約 1 ドル）・ガス 0.00028 ETH＝**ガス負け**。
- 0x33639d78… → 0x0c8c5891 関数 0x0a40a804 1 回：WETH +0.0000416。

## 判定
- **取れない（送金と 1 ドル未満の取り分。報酬の取り込み（earmark）の取り手は見えない）**
