# Ethereum の MEV Bot 0x1103…566 の輪の裁定（送り主 0x930b88a5）

（2026-12-18 14:30 JST、Opus 定期調査。etherscan の取引ページを web-fetch で読んだ。ログの一部は要約読みで未確実）

## 仮説
流し見で 7 日 +7,974 ドルと出た送り主は、1 取引で閉じる輪の裁定である。

## 測定
- 取引 0xfcb0eb07b98ec3df148c86e78151c803c0c57d1d7368e72419557ca1fbac6997・ブロック 26653313・送り主 0x930B88a592a045C428f3d99f7f3E5f95e3967508 → 0x1103fC560DE8B710983e7f3EC09d587f3F848566（etherscan の名前「MEV Bot: 0x1103...566」）、関数 0x055be6f1。
- 経路：Uniswap V2 の KEEP・ORBS・MVL のペア、V4 PoolManager、Balancer Vault を 15 本の送金で回す。WETH→KEEP→(V4)、WETH→ORBS、WETH→MVL、WETH→USDC（Balancer）→(V4)。
- 利益の置き場は別の契約 0xfE26…9251：受け取り 720.12 ドル − 支払い 701.74 ドル = +18.4 ドル（gross、explorer の価格）。ガス 0.000152 ETH（0.22 ドル）。
- 読んだ数字：流し見の 7 日 28 回・推定 +7,974 ドル（1 取引 +18 ドルとは合わない。推定は過大の可能性）。

## 換金
WETH・USDC で閉じる部分は問題なし。KEEP・ORBS・MVL・FOLD は薄いトークンで、評価と売値がずれる可能性（未確認）。

## 結論
- 仮説：**確認**（同じ WETH で閉じる多所の輪）。ただし Ethereum 本番（max_gas_gwei 0、資金なし）で、薄い V2 ペアの取り合い。
- 判定：**まねない**。Base で同じ型（V2/V4/Balancer の輪）は fb_arb_cycle_base_8a7c がすでに担当。
