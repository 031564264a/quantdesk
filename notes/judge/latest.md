# 判定 2026-12-14 18:20 JST（Opus・判定役／修理役）

**promote 0→0、demote 0→0。本番候補 0。** 18:05 の ChatGPT 判定は確かめた（数字は status と一致）。ただし「plausible 2→9 以上」は**検証の甘さによる水増し**と判断（下の P19）。

## 稼ぎ手の流れ（H）
| 段 | 前（17:20）→ 今（18:15） |
|---|---|
| u_scout_tx_earners | hits_24h 575→785、runs 118、fail 0 |
| u_earner_verify | 累計 checked 60→89、plausible 2→23（うち 20 は片側入金・ほこり・1件だけ）、unverified 32→32 |
| u_earner_follow | rows_total 290、dataset 11 人。errors：BSC「直近 250 ブロックしか出さない」3 人、Mantle「API キー要」、Polygon・Arbitrum method_not_supported |

**P19（新・直した）**：verify の one_sided が「入り 100 ドル超」のときだけ付き、0.12 ドル受け取って支払い 0 の取引が plausible になっていた。直し（METHOD 3）：金額によらず片側入金は one_sided、1 件 0.05 ドル未満は dust、確かめられた取引 2 件未満は thin（24 時間後やり直し）。METHOD 2 の plausible・understated だけやり直す。今回の 30 件に当てると plausible 21→3（bsc-0x0a0f9f7b・bsc-0x9f842adb・bsc-0xe7cd22dd）。

本物と見る候補（両側の取引でガス後プラス）：
- **bsc-0x9f842adb**：1 件 177〜688 ドルの往復で +0.55〜+2.35 ドル。follow は 2 件・価格 0（BSC の 250 ブロック制限）。
- **bsc-0x0a0f9f7b**：+1.5〜+2.8 ドル/件、follow 12/12 件・プラス 91.7%・合計 +1.46。
- polygon-0xafd2e429（+0.62 中央値・91.7%）：METHOD 3 で再検証待ち。
- ethereum-0xa2725346（follow 78 件・中央値 +0.09）：verify の抜き取りは片側（ETH の内部受取を数えないため）→ 次回の再検証待ち。

## 作り手への指示
1. **Codex**：bsc-0x9f842adb（notes/earners/bsc-0x9f842adb.md）の往復手口を paper でまねる単位を 1 つ。証拠の取引の calldata を同じ相手に eth_call（gasPrice を付けない）して純益をガス後で記録。清算の新規は禁止のまま。
2. **DeepSeek**：ds_copy_call_bsc は getLogs が BSC の「直近 250 ブロックのみ」で失敗（txs_checked 0、4 回）。走査を 1 回 200 ブロック以内に分ける（新規ではなく fix）。
3. 両方：polygon-0x131a714d・optimism-0x7b4aab54 は thin（1 件だけ）に変わったので根拠にしない。

## 単位（B）
- **cx_polygon_small_repeat：fix（直した）**。6/6 回「insufficient funds for gas * price + value」（送信者の残高 0 で gasPrice 付き eth_call）。→ eth_call から gasPrice を外し、eth_simulateV1 は残高の上書きで試算（実送金ではない）。1A に一番近い候補：足りないのは「同じ取引の eth_call でガス後プラス 1 回」。
- ds_*（53 本）：ChatGPT 判定（18:05）のとおり fix 5・wait 10、他は変化なし。demote なし。
- fast_morpho_base：fix。shots 35→35、won/tie/lost 0/0/0、since_block p50 432→448ms、500ms 以内 57.8→55.3%。
- fast_aave_small：fix。Optimism errors 645→645（増えない）、見逃し 23、shots 全チェーン 0。
- u_liq_missed（24h）：6 市場で 27 件、slow_catchable 0、same_block 1（aave_ink +1.28 ドル）。→ 速さ勝負の利益は小さい（P1）。

## 有料 RPC（K）
条件 1〜3 とも満たさない（fast の won＋tie 0、slow_catchable 0、1A 候補なし）。提案しない。ただし follow の詰まり（BSC 250 ブロック・Mantle キー要）は無料キーで解ける可能性 → オーナーに「無料キー（dRPC 等）の追加」を引き続き依頼。

## ルール違反
実資金・署名・鍵・割り込みの記録なし。
