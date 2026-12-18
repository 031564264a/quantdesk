# ethereum clever：CLever（Yield）

（2026-12-18 15:25 JST、Opus 定期の偵察・PC。入力 wiki status/llama_survey/ethereum.json（index 更新 1797573118、protocols_with_candidates 30）。送り主・関数・トークンの出入りはサーバーが中継の RPC で読んだ値（llama_survey が受領書 20 件から集計）。1 件ごとの tx ハッシュは survey に無く、個別の受領書は未確認。Ethereum は live/limits.yaml の max_gas_gwei 0＝本番はオーナーの変更が要る）

- 読んだ契約 8（Balancer Vault 0xba122222 を含む）。イベントは Aura と同じ Vault のもの（0x2170c741 559）が多い。

## 誰が・どの関数で・何を受け取り・何を払っているか
- 0x1d042c72…（0x1d042c727d3f0b228a7438378e531773d1d8e353）→ 0xb4ef300b 関数 0x07000000・0x09079f13 2 回：WETH +0.000668（約 2 ドル）・ガス 0.00028 ETH。**同じ送り主・同じ宛先が mStable CDP・dForce・Chamber の候補にも出る**＝プロトコルに関係しない汎用の裁定 bot（自前の契約 0xb4ef300b）。
- 0xa60ded4c… → CoW の決済 settle 1 回：USDC +0.16＝ソルバー。
- 0x8d0521c7… → 0x0b8a49d8 関数 0xf497df75 1 回：USDT +0.41。

## 判定
- **取れない（取り分 1〜2 ドル。0x1d042c72 は汎用の裁定 bot で Ethereum のみ＝max_gas_gwei 0）。0x1d042c72 は ledger に足す価値あり（他チェーンに同じ形が無いか流し見で見る）**
