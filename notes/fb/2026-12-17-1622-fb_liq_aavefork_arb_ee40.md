# fb_liq_aavefork_arb_ee40（Fable、12-17 16:22 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。

## 仮説
Arbitrum の Aave 型フォーク（プール 0xEE40097b7C3DC7Ef73DC21ac7d15Eb00f4b4964e）は清算者が 1 人だけで、その 1 人は 12 秒より後に取っている。
同じ形（Morpho のフラッシュ → liquidationCall → 返す。担保と借入が同じ資産なので換金なし）を 60 秒おきに試算すれば、先に見つかる回がある。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json の aave_auto_arbitrum_0xee4009、12-17 の 24 時間。私はこの作業場からチェーンを読めていない）
- 市場の行：清算 1 件・清算者 1 人・プラス 0.05 ドル。
- 0xf68bf16aa0d86b3cd2f2da17f027e32d5d320de3（送信者 0xfe836081…02e1、関数 0xf183befe）：Morpho のフラッシュ 1740（WBTC の最小単位）→ 担保 WBTC・借入 WBTC → 残り 174。
  +0.0541 ドル・12 秒より後。証拠 0xe5c02bab79e9cde4359ce4c731169af02d1f90c7ccaaf5db5fe15642c67c2d64。notes/earners/2026-12-17-multichain-0xfe836081.md。
- 同じ相手が別のプール 0xef4a21…（fb_liq_aavefork_arb）でも取っている。1 市場 1 単位なので分けた。u_earner_verify の plausible_evented には入っていない。

## 測定方法
fb_liq_aavefork_arb と同じ（コードは写しで、単位どうしは import しない）。違うところ：プール・相手・最初から入れる借り手（0xdc08f182…5820）、
塵の線を 0.5 → 0.2 ドル（相手の例が返済 0.5 ドル級のため）、Repay のログも読む、evidence_asset_listed（WBTC がプールの資産にあるか）を出す。
契約 live/Contract.sol は fb_liq_aavefork_arb のものと 1 文字も違わない写し。live.yaml：atomic_revert・liquidate・chains [arbitrum]。

## 弱いところ（正直に）
- 額がとても小さい（24 時間で 0.05 ドル・1 件）。ガス（L1 の分 0.01 ドル＋実行）を引くと 1 件 0.03〜0.04 ドル。
- どのプロトコルのフォークか分かっていない。プールの型・オラクルの基準通貨はサーバーの最初の回で分かる（market_config_bad・price_unreliable）。
- fb_liq_aavefork_arb は今のところ sim_revert_protocol 7・プラス 0（wiki 12-17）。同じ作りなので、同じ理由で通らない恐れがある。
- anvil のテストはこの作業場では飛ばされた（道具なし）。

## 前後で比べる指標
- 前の値：このプールを試算する単位は 0。市場の表のプラス 0.05 ドル/24h。
- 後で測る：evidence_asset_listed、unhealthy_accounts、positive_verified、fail_by_kind、race_cum の won_race ÷（won_race＋lost_race）、earner_seen。

## テスト
tests/test_fb_liq_aavefork_arb_ee40.py：ネットワークなしの 15 本が通る（担保＝借入で換金なしの依頼、塵の線、Repay のログ、won/lost_race）。anvil の 4 本は道具が無く飛ばし。

## 結論
まだ無い（サーバーで動いてから）。unhealthy_accounts が 3 日 0 なら止める。
