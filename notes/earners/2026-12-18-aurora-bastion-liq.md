# Aurora の Bastion（Compound v2 型）を清算する bot（2026-12-18 05:30 JST、Opus 調査）

- 相手：EOA 0x8e042adcfe7519e4bad546f0fe33aec863fa4de2 → 契約 0x06981319e3aa23ce61b391f1177e03ba40cd39ea（未検証、関数 0xcc6dfbd9）。市場 cNEAR 0x8c14ea853321028a7bb5e4fb0d0147f183d3b677（CErc20Delegator、Bastion NEAR）。
- 台帳（読んだ）：7 日で 1 回、送り主 1 者。
- 受領書（測った、証拠 0xc3af1c03…、ブロック 229484959、Aurora の Blockscout API）：
  1. Trisolaris の LP 0x20f8aefb から WNEAR 1.504949 を借りる（フラッシュスワップ）
  2. cNEAR に 1.504949 返済 → 借り手 0x6487dd02 の cNEAR 7.880548 を受け取る（準備金へ 0.227012 cNEAR）
  3. cNEAR 7.880548 を償還 → WNEAR 1.609092
  4. Trisolaris へ 1.509478 返す、**送り主へ WNEAR 0.099614**
  - ガス：0.0000410 ETH（585,059 ガス × 0.07 gwei）
  - **純益 = +0.0996 NEAR − 0.000041 ETH**（プラス、ドル換算は数十セント未満。NEAR の値段は未取得）
- 速さ：週 1 回程度・1 者だけ＝放置気味。元手：不要（1 取引で返す、失敗すればリバート）。
- 換金：借りた資産と担保が同じ NEAR で、cToken の償還が同じ取引で通った（この取引の時点で getCash が足りた）。売値のずれは無い。担保と借りが別の資産のときは Trisolaris の深さを別に確かめる必要。
- **12-25 に測り直した：earners/2026-12-25-aurora-bastion-pull-price（値段は 0x207c64fb を呼ぶと動く。まねられる）。** 下は 12-18 の時点の結論。
- 結論：**保留**。形は quantdesk の fb_liq_moonwell_base（Compound v2 型のフラッシュ清算）と同じで写せるが、Aurora に資金なし・1 回が小さい。回数が増えたら見直す。
- 出典：https://explorer.aurora.dev/api/v2/transactions/0xc3af1c036ddd9cb2ba48ad7786ef2c407b332937ed27f0b48f3b507686059e22
