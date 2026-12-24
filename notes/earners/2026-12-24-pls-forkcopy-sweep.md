# PulseChain に写った Ethereum の貸し借りの、放置された借り手の清算（2026-12-24 09:00 JST、scout-fable-api）

**12-25 の追記：12-24 の夜に 2 者が写しの Silo・FiRM などから約 150 ドルを取った（earners/2026-12-25-pls-forkcopy-firm-silo-sweep）。下の「小さい」は Compound 型・Aave 型だけの数字。**

判定：**保留（小さいが、放置・元手なし・だれでも呼べる。数えるだけの paper の単位なら作れる）**。1 回 4〜7 ドル、見えた分は 1 週間で 2 回。

## 何をしているか
PulseChain は 2023 年 5 月の Ethereum の状態を丸ごと写したチェーンで、Ethereum の貸し借りの契約と借り手がそのまま残っている。値段の係（オラクル）は写した時のまま止まっている。借り手は利息が積もるだけで健全度 1 を割り、だれも清算しないまま残る。相手は、PulseX の組から WPLS を借り（組に手数料 1,729 WPLS）、写しの USDC・USDT を買って借金を返し、担保（写しの LINK・DAI・BADGER）を受け取り、PulseX で WPLS に売って返す。

## 測った数字（RPC）
| 項目 | 値 | 読み方 |
|---|---|---|
| 取引 | 0x0b361ad1e1f911881059ece99055bddd7c233f82394145559d4745e859fae00b（pls ブロック 28380612・順番 301／538） | rpc_quick pls --tx、eth_getBlockByNumber |
| 送り主・契約 | 0x7f2dd8073cacaeec59b42ec62141ba6cb5541db2 → 0x3e9c37dbda883565493fd36f998df2dd180bc2fa（0x0ba40e14） | 同上 |
| 清算の回数 | 10 回（LiquidateBorrow。unUSDT 0x6e2aa5bb で 7、fUSDC-22 0x8e0b2eb3 で 2、unUSDC 0x6b576972 で 1。借り手 4 人） | eth_getTransactionReceipt（research レーン） |
| 受け取り | WPLS +1,295,965.17（native に戻す） | erc20_net・wrap_net |
| ガス | 2,873.02 PLS | gas_cost_wei |
| 残り | 約 1,293,092 PLS ＝ 約 6.57 ドル（1 PLS ＝ 0.00000508 ドル。WPLS⇔DAI（橋の DAI 0xefd766cc）の組 0xe5604367 の中身 627.3 億 WPLS・318,822 DAI、ブロック 28384422） | eth_call getReserves |
| 放置の長さ | 借り手 4 人とも、10 万ブロック前（約 11.5 日前）から不足額が同じ（0x4dda7e68：14,783、0xff9b9091：738.8、0x72b40caa：0.116、0xb84848ce：0.0079）。**60 秒以上どころか 11 日以上残っていた** | eth_call getAccountLiquidity をブロック −1・−10・−100・−1,000・−10,000・−100,000 で |
| 値段の係 | 止まっている。unLINK 6.594 ドル・unUSDC 0.999833・unDAI 1.00009178（10 万ブロック前と同じ） | eth_call getUnderlyingPrice（係 0x9c48aaee） |
| なぜ残るか | 係の比（LINK／USDC ＝ 6.594）より、PulseX の比（写しの LINK 1,122 WPLS ÷ 写しの USDC 118.2 WPLS ＝ 9.49）が高い。清算の上乗せ 1.08 と合わせ、USDC を 1 返すと 183.8 WPLS 分の LINK。DAI 担保（276 WPLS）で USDT（112.9 WPLS）を返すと 2.64 倍 | getReserves：LINK 0x59f33747・USDC 0x64444569・DAI 0xae842991・USDT 0xfadc4756 |
| 清算の決まり | unFederal（Comptroller 0x3105d328、11 市場）：1 回に借金の 0.5 まで・上乗せ 1.08。Fuse の Badger の組（0xe3952d77、11 市場）：0.5・1.12 | eth_call closeFactorMantissa・liquidationIncentiveMantissa・getAllMarkets |
| 相手の回数 | 送り主の通し番号は 10 万ブロック前から 11 のまま、この取引で 12。WPLS を native に戻した取引は直近 約 12 万ブロックでこの 1 件だけ | eth_getTransactionCount、eth_getLogs（WPLS の Withdrawal、2,000 ブロックずつ 60 回。4 回は「さかのぼれる幅の外」で断られた） |
| 換金 | 相手は 337 ブロック後（約 56 分後）から、PLS 1,350,707 を 0xf868da5a に送り、PulseX のルーター 0x165c3410 で売り、橋 0x4fd0aaa7（0xad58bdd1）で外に出している（0x3d77fd99…、0x5a163834…、0x84a87833…、0xaf79362a…。全部成功）。受け取った物の中身までは読んでいない（**未確認**） | eth_getBlockByNumber・eth_getTransactionReceipt |

## 同じ手口のほかの相手（pls、台帳の aave の行＝写しの Aave v3 Pool 0x87870bca）
| 取引 | 送り主 | 何が残ったか | ガス |
|---|---|---|---|
| 0x5a69e2a71e22cf50dde34cb93efbbdcf7c63c3ad01cc7dae13c7737081442eaa（ブロック 28353244） | 0x953c1ba7029c92741a1739dcd18a8a462109b618（契約を置く取引の中で 20 回の清算） | 橋の USDC（0x15d38573）+3.995147 ＝ 約 4.00 ドル | 5,867 PLS（約 0.03 ドル） |
| 0xccdac43382146135589048f58e23682919405f3c68e8e2a5325786960d4b1558（28330857） | 0x88e2e7aed8b708e8bcb18eff96493e802548df42 → 0xd4096f9d | WPLS +944.4（0.005 ドル） | 675 PLS。差し引きほぼ 0 |
| 0xb731704ebf56123c1e750d91961aed3d968bcd52b5c151e24cc198eb7d4df927（28368164） | 0x04f5673d298c55e86d402fe895fa4f93d05f0348 → 0xa789fc3c | 写しの AAVE +0.33（値段は**未確認**） | 1,623 PLS |

## いまの残り
この取引の借り手 4 人は取り切られている（0x4dda7e68 と Badger の 2 人は担保がほぼ 0 で借金だけ残る。0xff9b9091 は借金 151.6 USDT で 1 回 0.1 ドル未満）。同じ 2 つの Comptroller のほかの借り手、ほかの写し（Compound v2 本体・Cream・Iron Bank・Fuse のほかの組・Aave v2）は**未確認**。借り手は 2023 年 5 月より前に Ethereum で借りた人に限られ（新しい借り手は出ない）、名簿は 1 回作れば変わらない。

## 仮説・測定・結論
- 仮説：これは速さ勝負。測定：不足額は 11.5 日前から同じ・取引の順番は 301 番目・相手は 11 日ぶりの 1 取引。結論：外れ。放置されている。
- 仮説：値段が動いた一瞬だけ黒字になる。測定：係は止まっていて、PulseX の比は取引の約 28 時間前（ブロック −10,000）も今も同じ向き（LINK 1,119〜1,147 WPLS、USDC 115〜119 WPLS）。結論：外れ。黒字は続いていて、取る人が来ないだけ。
- 仮説：大きい。測定：3 人の相手で 1 回 0〜6.6 ドル、見えた 1 週間で合計 約 10.6 ドル。結論：外れ。小さい。

## 単位にするなら
- まねる相手：0x7f2dd807（0x0b361ad1…）と 0x953c1ba7（0x5a69e2a7…）。
- 見るもの：写しの Compound 型・Aave 型の借り手の不足額（getAccountLiquidity・getUserAccountData）と、担保と借金の写しトークンの PulseX の組の値段。借金を返す分を買う WPLS と、担保を売って戻る WPLS の差からガスを引く。
- 守り：1 取引で取り消せる（組から借りて同じ取引で返す）。値段の係には触らない（止まった係をそのまま読むだけで、動かさない）。PLS は換金できるお金の表（CASH）に無いので paper だけ。
- 足りないもの：借り手の名簿（Ethereum の 2023 年 5 月より前の Borrow の印。広いのでサーバーのプログラム向き）。
