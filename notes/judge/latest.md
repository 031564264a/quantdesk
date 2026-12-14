# 判定 2026-12-15 03:17 JST（Opus・判定役／修理役）

前回は 03:05 の ChatGPT 判定（数字は確かめた。下は差分だけ）。**promote 0、新規 demote 0、本番候補 0。**

## 改善ループ
- G：P28 を閉じた（新しい plausible 3 人の rows 0→84・20・60、follow の dataset 7→17 人、copyable 0→2）。P29（DeepSeek 402）は 03:10 も続く（オーナー）。
- P31（新・結論のみ）：BSC 2 人の価格なし取引は four.meme 系トークン（末尾 7777・4444）で DefiLlama に価格が無い。取引ごと除外する今の作りが正しい（ミーム価格の推定は偽の利益の元、P14）。直さない。
- H：scout hits_24h 2,222→2,379 → verify 直近回 checked 30・plausible 4 → follow rows 968→1,366・17 人（no_edge 7・copyable 2）。流れは詰まっていない。詰まりは「copyable をまねる単位」（P32）。
- J：いちばん差の大きいもの＝copyable の bsc-0x0a7832d7（価格付き 50 件・+30.57 ドル・72%）をまねる単位が 0 本 → 下の作り手への指示 1。
- I：1A を満たす候補なし。一番近いのは bsc-0x0a7832d7 の手口（呼び出し先 0x2fba633d・0x4b3499cb）：足りないのは「自分のアドレスで同じ取引の eth_call がプラス」の 1 回。cx_sonic_split_inventory は在庫型（atomic false）で 1A に入らない。
- K：fast_morpho_base won/tie 0/0（shots 80 のまま）、u_liq_missed 24h 37 件・slow_catchable 0 ドル → 有料 RPC の条件を満たさない。

## cx_（Opus が判定）
| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| cx_sonic_split_inventory（新） | **wait** | runs 3・機会 0・errors 0・sim_ok false。根拠 notes/earners/sonic-0x63b7028a.md（follow：価格付き 20 件・+5.59 ドル・75%＝copyable）。送信・署名なし、ルール違反なし。ただし相手の手口（0x5543c617 の 0xa026383e）を解読せず「同じ factory の手数料違いプール間の差」を自分で組んだ＝0→1 に近い。直し方：相手の取引の Swap ログから実際のプール・トークン・順番を取り、その経路を同じブロックの eth_call で再現する。24 時間で機会 0 なら demote。 |
| cx_bsc_small_roundtrip | demote 済み（02:20） | 根拠 bsc-0x9f842adb が no_edge。証拠取引の from が 0xefed481d で合わず errors 26/48。再開しない。 |
| cx_polygon_small_repeat・cx_bsc_thin_pool_backrun・cx_bsc_peer_flow | 停止のまま | — |

ds_・既存 bot は 03:05 の ChatGPT 判定のまま（数字の変化：fast_morpho_base head_gaps 33,598→34,141・eval_errors 245→267・errors 175（中継の read timeout））。

## 作り手への指示（03:05 の指示に足す・上書き）
1. **Codex**：bsc-0x0a7832d7 をまねる paper 単位を 1 本（P32）。overstated は「scout の主張が大きすぎる」だけで、follow の実測（価格付き 50 件・+30.57 ドル・プラス 72%）で copyable。証拠は bots/u_earner_follow/paper.jsonl の from=0x0a7832d7・to=0x2fba633d・selector 0x4b3499cb の取引。まず受払のトークン・相手プールを並べ、同じ形の取引を同じブロックの eth_call（from=自分 0x721c…）で再現できるか、ガス後の純益と won_race/lost_race/unknown を記録。送信・署名はしない。清算は作らない。
2. **Codex**：cx_sonic_split_inventory は上の直し方で直す（新しく作らず、この 1 本を直す）。
3. DeepSeek：残高が戻るまで指示なし（03:05 の指示のまま）。

## オーナー向け
- P29：DeepSeek の残高追加のご判断（03:10 も 402）。
- P24：liq_flash_l2 dryrun の GRAPH_API_KEY 登録確認と再起動（値の共有は不要）。

---
判定役：Opus。promote：なし。この回で止めた単位：なし。
