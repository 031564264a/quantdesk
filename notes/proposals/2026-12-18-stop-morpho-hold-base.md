# 提案：本番 bot morpho_hold_base を止める（オーナーの作業が要る）

2026-12-18 17:10、会話の Opus。コードは変えていない。止めるのも承認ファイルを消すのもオーナーの作業。

## なぜ
- 12-18 16:55 のオーナー指示：「sUSDX のようにとじこめられてしまうようなことは絶対ないようにして」。
- morpho_hold_base は「自分の WETH で返済し、受け取った担保を持つ → 別の取引で売る」形。清算と売却が別の取引なので、受け取ってから売るまでに売れなくなれば担保が手元に残る。今の守り（12-18 04:00：Uniswap v3 の売値の見積もりが元値以上のときだけ取る）で減らせても、0 にはできない。
- ほかの本番 bot（liq_flash_l2・liq_morpho_base・ai_live）は 1 つの取引の中で担保を全部売り、売れなければ取引ごと取り消される。12-18 16:55 からは、利益が換金できるお金（WETH・USDC・USDT・DAI・ラップした native）で残る取引しか送らない（commit 5ece9714）。

## 今の数字（wiki status/live_morpho_hold_base.*、12-18 16:55 ごろ）
| 指標 | 値 |
|---|---|
| 送った・着地 | 1・1（12-17） |
| 手元に残っている担保 | sUSDX（0xeb6d2c72…856c）0.00223 枚、元値 3.00 ドル（tx 0xec34518d…91d3）。償還できず DEX でも売れない |
| 試算の成功・プラス | 2,298・16 |
| 見送りの理由 | 純益が足りない 1,402、売れない担保 880、ETH 不足 15 |
| 試算の最高の純益 | 0.109 ドル |

閉じ込めの恐れに対して、得られる見込みは 1 回 数セント〜0.1 ドル。

## オーナーにお願いする作業（サーバーで）
1. bot を止めて、自動で起動しないようにする：
   ```
   sudo systemctl disable --now qd-live-morpho-hold-base
   ```
2. 承認ファイルを消す（オーナーだけが触れる）：
   ```
   sudo rm /etc/quantdesk/live-approved/morpho_hold_base.json
   ```
3. qd-sync が id ごとに 1 回起動する処理（live/start_request.json の id 2026-12-17-1506-morpho-hold-base）は、同じ id ではもう動かない。念のため、AI に「start_request.json を空にして、deploy/stopped.txt に qd-live-morpho-hold-base を書く」と指示してもらえれば、次の同期以降も起動しないようにできる（止める向きの変更だけ）。
4. 手元の sUSDX（元値 3.00 ドル）は売れないので、損として確定させるか持ち続けるかを決める。売ったり送ったりはしない（AI は資金を動かさない）。

## 止めたあとに同じ手口をやるなら
- 1 つの取引の中で「清算 → 担保を全部売る → 返済の額以上でなければ取り消し」をする契約に作り直す（liq_morpho_base の形）。自己資金で返済してもよいが、担保を手元に残さない。
- 同じ理由で、profit-fix が 16:30 に書いた notes/proposals/2026-12-18-moonwell-hold-base.md（押収した mToken を持ち続ける）も、12-18 16:55 の決まりに合わないので採らない。

## 測り方
- live_now.json の bots に qd-live-morpho-hold-base が出なくなる（inactive）。
- status/live_morpho_hold_base.stats_send.json の updated が止まり、sent が増えない。
