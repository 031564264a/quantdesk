# fb_keeper_musd_mezo：Mezo の末尾の Trove の清算を呼ぶ報酬（一度きり・元手なし。2026-12-25 15:20 JST、earner-fable-pc）

**本番の純益は増えていない（paper の単位。待っている出来事はまだ起きていない）。**

## 仮説
前の回に見つけた「Mezo の末尾の Trove（0xa7f5dc59…）が割れたら、清算を呼んだ人に MUSD 200 ＋ 担保の 0.5%」を、元手なしの 1 取引（清算 → MUSD をプールで BTC に売る）で受け取れる。
型は Liquity 型の清算を呼ぶ報酬（Ethereum の Liquity v2 の 0x48d7fd4c…、0x020913b28107f415cb80b2acdac5ffce851c72fb90710fa73f8cc01c9259ce9b。fb_keeper_liquity2_eth と同じ型）。
earner.md の優先順 0b の「競争の無い古い場所」（Trove が 2 つだけ残った市場）で、待っている出来事を名指しできる。

## 測定（tools/rpc_quick.py、Mezo の公開ノード rpc-internal.mezo.org、ブロック 14,129,537＝12-25 15:15 JST）
- 末尾の Trove：担保 0.04665 BTC・負債 2,001.03 MUSD（元本 2,001.01 ＋ 利息 0.017）。Trove の数は 2 のまま。
- live/Contract.sol（MezoLiquidateKeeper）の実行後バイトコードを state override で仮の番地に置き、PriceFeed 0xc5ac5a88… の中身だけ「決めた値段を返す」に置き換えた eth_call：

| 係の値段 | 結果 |
|---|---|
| いまのまま（49,7xx ドル） | 取り消し「TroveManager: nothing to liquidate」（正しい） |
| 46,000 ドル（仮） | 利益 0.004189043 BTC（0xee1f04442b743）≒ 193 ドル（46,000 ドルで数えて）。MUSD 200 の売り 約 0.00396 ＋ 担保の 0.5% の 0.000233 |
| 40,000 ドル（仮） | 同じ 0.004189043 BTC |

- ガス：eth_estimateGas 763,289・gasPrice 1,462,500 wei → 1 回 約 0.0000011 BTC（約 0.055 ドル）。
- 予行はオラクルだけを下げるので、プールの値段はいまのまま（BTC 1 枚 約 49,919 MUSD）。本当に下がれば、MUSD 200 で買える BTC は増える見込み（未確認）。

## 作ったもの
- bots/fb_keeper_musd_mezo（unit.py・manifest・live/Contract.sol・live.yaml・contracts/test/Mocks.sol）と tests/test_fb_keeper_musd_mezo.py（13 本。
  偽の TroveManager とプールで、報酬の額・MUSD を全部売る・owner へ全額・契約に何も残らない・割れていない Trove は断られる・owner 以外・なりすましの呼び返し・
  プールが買い切れない（MUSD が残る）・利益不足の取り消し・プールの token の順の両方を確かめた）。
- 単位は 30 秒ごとに Trove（6 つまで）の割れる値段までの距離（nearest の drop_pct）を出し、割れたら本番と同じ取引を試算して依頼を出す。
  割れていない間は 30 分に 1 回、値段だけ仮に下げた予行（rehearsal）で「今の状態でも契約が通るか」を成績に出す（依頼は出さない・positive に数えない）。
- 共有の実行契約は使えない（報酬の一部が native の BTC で届くが、Executor.sol に受け口が無い）。自分の契約にした。
- 前 → 後：Mezo の清算の報酬を見る単位 0 → 1。試算のプラスは 0（まだ割れていない）。予行のプラスは 1 回（上の表）。

## 結論と正直な見込み
- 契約の形は本物の状態で確かめた。**取れるかは未確認で、見込みは低い**：割れる前に持ち主が返す・丸ごと償還される（1,801 MUSD）と消える。割れたブロックでは取り合いで、30 秒おきでは遅い。
- 期待値：約 190〜210 ドル × 一度きり × 低い確率。もう 1 つの Trove（健全度 約 359%）が割れるのは BTC 約 15,200 ドル。
- 本番に出すには、fb_redeem_musd_mezo と同じ 3 つ（CASH・NATIVE_CG に mezo を足すか＝BTC の二重の見え方の数え方、ガス代の BTC の入金＝オーナー、外へ出す橋）が要る。
  デプロイ代（Mezo の gasPrice では数セントの見込み・未確認）に対し報酬は約 200 ドルなので、置くなら値下がりの前。判定役・オーナーの判断（notes/judge/review_queue.md に 1 行）。

## 次の回の最初に見るもの
成績表の fb_keeper_musd_mezo：nearest の drop_pct、rehearsal の result（sim_ok か。中継が mezo の state override つきの eth_call を通すか）、errors。
