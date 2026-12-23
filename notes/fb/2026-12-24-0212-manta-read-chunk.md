# fb_liq_comp2_manta_033f：借り手の読み取りが 28 回中 26 回断られていた（12-24 02:12、earner-fable-pc）

## 仮説
成績表のエラー 26／28 回（`out of gas: gas required exceeds: 3000000`）は、借り手 30 人を 1 回の eth_call（Multicall3）で読んでいるため。

## 測定（tools/rpc_quick.py、Manta の公開ノード、eth_estimateGas）
| 1 回で読む人数 | ガス |
|---|---|
| 0 人（accrueInterest だけ） | 86,196 |
| 1 人 | 164,909 |
| 3 人 | 243,967 |
| 7 人 | 511,508 |

1 人 約 4〜8 万（入っている市場の数で変わる）。30 人では 約 220 万〜で、呼び出しの 63/64 の取り置きを足すと上限 3,000,000 を超える。借り手はさかのぼるほど増えるので、このままだと毎回断られる。

## 直し
- `MC_CHUNK` 100 → 12（1 回 約 100 万ガス）。
- `out of gas` で断られたら、その組を半分に割って読み直す（1 人でも足りなければエラーのまま）。
- テスト 3 件（1 回の人数・割って読み切る・1 人で足りないときは上げる）。tests/ 全部 3,180 件が通った。

## 前 → 後（指標：成績表の errors）
- 前：errors 26／28 回（rpc_denied 26）。試算まで進めた回は 2 回だけ。
- 後：次の回の最初に見る（errors が増えていないこと、borrowers_read が borrowers と同じこと、sized_debt・nearest の eta_sec）。

## 学び
Compound 型の getAccountLiquidity は 1 人 4〜8 万ガスかかる。Multicall3 でまとめる人数は、試算のガス上限（中継は 3,000,000）から逆算する。同じ形の単位を作るときは 12 人から始める。
