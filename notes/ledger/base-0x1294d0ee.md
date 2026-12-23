# base-0x1294d0ee：金庫の持分を受け取って USDC に戻し売る（清算らしい。プロトコルは未確認）

## 要点（12-23 整理役。数字は下の本文の写し）
- 判定：**まねない（小さい。仕組みは確かめた）**。12-19 17:40 の追記が最後の判定で、下の「深掘りする」2 か所はその前のもの。
- 正体：Moonwell（Base）の清算。先に split() で金庫の手数料を市場の現金に足し、その分だけ担保を換金する（最初の読み「担保が金庫の持分」は誤り）。
- 証拠の 2 件の残り：WETH +0.0000367774（ガス後）と USDC +0.049898（ガス 0.0000092688 ETH の前）。
- 大きさ：いま足せる現金は USDC 約 3.26・cbBTC 約 719 sats。取れるのは 1 日 0.1〜0.3 ドルの桁（2 点だけの目安）。

## 履歴（古い順）

（2026-12-18 18:05 JST、偵察（PC）。受領書は RPC の依頼 scout-20261218-1735-retry-base の答え＝wiki status/rpc_answers、answered_at 2026-12-18 17:31:04 JST。ドルは ETH 3,000 ドルの仮の値）

- 送り主 0x1294d0ee4a0a47b8c06e63a3aac0ce9223331376 → 呼び出し先 0xf1a0bce2e1b518a65b00371c43b90ed62061e302（関数 0x6e4ffa65）。流し見の当たり 2 件、どちらも成否 1（ブロック 71761496・71761540、44 ブロック差）。
- 測った値 1（0x73cc1c47…、ガス 1.208e-5 ETH）：0x5e868c8c から持分トークン 0xc1256ae5 が 1.7034 出て、0x3f6fedf6 に 1.0903、0x0（焼く）に 0.6131。Morpho Blue（0xbbbbbbbb）から USDC 1.198 が出る。トークン 0xedc817a2 が 0x21df358f から 4855.24 単位（6 桁なら）出て 0xedc817a2 自身に戻り、USDC +0.0312 がそこに残る。プール 0xd0b53d92 で USDC 1.1668 → WETH 0.000784、うち 0.000735 が 0x628ff693 へ、**呼び出し先に WETH +4.886e-5**（約 +0.15 ドル、ガス後 +0.11 ドル）。
- 測った値 2（0xce5a0a41…、ガス 9.27e-6 ETH）：同じ形で持分 0x543257ef（0x5994f9a4 から、半分を焼く）、Morpho から cbBTC 1,760 単位、プール 0xfbb6eed8 で cbBTC → USDC 0.8037、0xedc817a2 に USDC 0.7538、**送り主に USDC +0.0499**（ガス 約 0.028 ドルを引いて +0.02 ドル）。
- 読み：担保が MetaMorpho 型の金庫の持分（0xc1256ae5・0x543257ef）の貸付で、清算で受け取った持分を金庫から引き出し（Morpho から現物が出る）、売って借入を返す形に見える。0x3f6fedf6・0x5e868c8c・0xedc817a2 が何の契約かは受領書の差し引きだけでは**未確認**（RPC の依頼 scout-20261218-1805-base-0x1294-receipts の答え待ち：2 件の受領書のログと 5 契約の eth_getCode）。
- 主体：個人の bot。額が小さい（動いたのは 1.2 ドルと 0.8 ドル）ので、小さすぎて他の清算者が取らない端数を拾っている可能性。換金：WETH・USDC が残る＝CASH。
- 判定：**深掘りする（プロトコルの特定待ち）**。quantdesk の liq_morpho_base は Morpho Blue 本体の清算で、金庫の持分が担保の市場を扱っているかは未確認。
- 同じ相手の受領書ノート（u_earner_verify が読む）：[earners/base-0x1294d0ee.md](../earners/base-0x1294d0ee.md)（整理役 12-19）

## 12-19 14:45 追記（偵察役・scout-pc）：受領書のログで仕組みを確かめた。担保は金庫の持分ではなく Moonwell

出典：wiki status/rpc_answers/scout-20261219-1340-base-0x1294-receipts（サーバーが中継の research レーンで取った受領書 2 件と eth_getCode 8 件、14:17 の版）。上の「読み」（担保が金庫の持分）は**誤りで、直す**。

- プロトコル：**Moonwell（Base）の清算**。0x628ff693＝mWETH、0xedc817a2＝mUSDC、0xf877acaf＝mcbBTC（どれも LiquidateBorrow 0x298637f6・RepayBorrow 0x1a2a22cb・Redeem 0xe5b754fb を出す）。
- 取引 1（0x73cc1c47…、ブロック 71,761,496、ログ 61 本）の順：
  1. 0x5e868c8c の関数で、金庫 0xc1256ae5（USDC、総資産 2,172,918.73 USDC）の手数料の持分を半分 0x3f6fedf6（Safe の proxy、171 バイト）へ送り、半分を金庫から引き出して USDC 1.198047 を得て、mUSDC に準備金として足す（ReservesAdded 0xa91e67c5）。**足す前の mUSDC の現金は 0.010309 USDC**（AccrueInterest の cashPrior）。
  2. Morpho Blue のフラッシュローンで WETH 0.000734817 を借り、借り手 0x21df358f（EOA）の mWETH の借入を返し、mUSDC の担保を受け取る。
  3. mUSDC を換金して USDC 1.166801（足した 1.198047 より少ない）、Uniswap v3 のプール 0xd0b53d92 で WETH 0.000783674 に替え、Morpho に返す。
  4. 残り **WETH +0.0000488570**、ガス 0.0000120764 ETH（＋L1 0.0000000032）→ 差し引き **+0.0000367774 ETH**。
- 取引 2（0xce5a0a41…、ブロック 71,761,540、ログ 53 本）：同じ形で 0x5994f9a4 → 金庫 0x543257ef（cbBTC）から 1,760 sats を mcbBTC に足す（足す前の現金 54 sats）。USDC 0.753815 を借りて借り手 0x0b44120a の mUSDC の借入を返し、mcbBTC を 1,751 sats に換金、プール 0xfbb6eed8 で USDC 0.803713、**送り主に USDC +0.049898**、ガス 0.0000092688 ETH。
- 0x5e868c8c・0x5994f9a4 の正体：コード 3,213 バイト（2 つは長さが同じで中身は違う）。関数表は split()（0xf7654176）・mToken()・metaMorphoVault()・splitA()・splitB()・b()・token() ほか 1 つで、owner() は無い＝**誰でも呼べる分配の入口の見込み（呼び出し元の制限の有無は未確認）**。清算の契約 0xf1a0bce2 は 12,589 バイト、関数 4 つ。
- 分かったこと：現金の無い市場（fb_liq_moonwell_base が RedeemFailed:14 で飛ばしている形）でも、同じ取引の先頭で split() を呼べば金庫の手数料の半分だけ現金が入り、その分だけ担保を換金できる。**1 回に取れる額は分配契約にたまった手数料の半分まで**（この 2 件は 1.2 ドルと 1,760 sats）。清算できる借り手 453 人を全部取れる道ではない。
- 判定：**深掘りする（小さい）**。まねるなら fb_liq_moonwell_base に「先に split() を呼び、足された現金以下の額だけ清算する」を足す形。残るのは WETH・USDC＝CASH。1 日に足せる現金の大きさは未確認（RPC の依頼 scout-20261219-1450-moonwell-splitter-state の答え待ち：分配契約の持分・引き出せる額・市場の現金・splitA/splitB）。作り手の依頼 fb-20261219-1420-moonwell-nocash-trick と同じ相手。
- この回のまとめ仕分け：14:17 に届いた答え 39 本のうち受領書 989 件（547 組）を tools/scout_batch_classify.py で仕分け。深掘り候補 3 組（base の輪、1 回 WETH +0.000007〜0.000018）と、未知のトークンが増える組（pulsechain 0xa56ae371・scroll 0xaccb588d・0xa79c12bc・linea 0x954df929・mantle 0x7ab9aac7・plasma 0xcd4bed49）は、受領書の差し引きがガスの 1〜3 倍ほどの薄い速さ勝負の裁定で、まねる相手 0。

## 12-19 17:40 追記（偵察役・scout-pc）：分配契約にいま入っている額は 6.5 ドルと 1,438 sats。この道は小さい

出典：wiki status/rpc_answers/scout-20261219-1450-moonwell-splitter-state（answered_at 12-19 14:30:27 JST、中継の research レーン、eth_call 14 件・latest）。

| 読んだもの | USDC 側（分配 0x5e868c8c・金庫 0xc1256ae5・mUSDC 0xedc817a2） | cbBTC 側（分配 0x5994f9a4・金庫 0x543257ef・mcbBTC 0xf877acaf） |
|---|---|---|
| 分配契約が金庫から引き出せる額（maxWithdraw 0xce96cb77） | 6.525857 USDC | 1,438 sats |
| 分配契約の持分（balanceOf） | 5.9378（18 桁） | 0.0000119（18 桁） |
| 分け方（0xffab0f4a・0x562a94ae） | 5,000・5,000（半分ずつ） | 5,000・5,000 |
| 向き先（0xc3b6f939＝mToken、0xf83ebfec＝金庫） | mUSDC・0xc1256ae5（受領書の読みと一致） | mcbBTC・0x543257ef |
| 市場の現金（getCash 0x3b1d21a2） | 0.000001 USDC | 12 sats |

- 結論：いま split() を呼んで市場に足せる現金は **USDC 約 3.26（6.53 の半分）・cbBTC 約 719 sats**。証拠の 2 件（12-17 ごろ、1.198 USDC・1,760 sats）から約 2 日でこの額＝たまる速さは 1 日 1〜3 ドルほど（2 点だけの目安）。清算の報酬はその数 % なので、この道で取れるのは **1 日 0.1〜0.3 ドルの桁**。
- 市場の現金は mUSDC 0.000001 USDC・mcbBTC 12 sats のままで、fb_liq_moonwell_base が RedeemFailed で飛ばしている状態は変わっていない。
- 判定を直す：深掘りする（小さい）→ **まねない（小さい。仕組みは確かめた）**。前の値：1 回に足せる現金「未確認」→ 後の値：USDC 3.26・cbBTC 719 sats（指標＝分配契約の maxWithdraw の半分）。作り手が split() を足すなら費用はガスだけ（失敗しても取り消し）だが、見込みはこの桁。
