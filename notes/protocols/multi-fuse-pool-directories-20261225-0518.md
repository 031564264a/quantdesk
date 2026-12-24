# Rari Fuse 型の組を全部並べ、割れた借り手を数えた（2026-12-25 05:05〜05:18 JST、scout-pc）

判定：**作らない（割れた借り手は 1,216 人いるが、売値で黒字の清算は最大でも 0.0003 ETH ほど）**。

## 仮説
止まった貸し借りは清算の印が出ないので、台帳にも市場の表にも出ない（Kava・PulseChain の掃き取りと同じ盲点）。Fuse 型は Comptroller が借り手の全員の一覧（getAllBorrowers()）を持つので、ログなしで全員を見られる。写しの PulseChain では 12-24 に見たが、本物のチェーンは番地がノートに無かった。

## 測定（tools/scout_batch_fusepools.py。公開 RPC、latest。同じ eth_call の中で全市場の accrueInterest を先に呼ぶ）
| チェーン | 登録簿 | 組 | 延べの借り手 | 健全度を読めた | 割れている |
|---|---|---|---|---|---|
| ethereum | 0x835482FE0532f169024d5E9410199369aAD5C77E | 205 | 10,394 | 9,415 | 794 |
| polygon | Market.xyz 0xA2a1cb88D86A939A37770FE5E9530E8700DEe56b・Midas 0x9A161e68EC0d5364f4d09A6080920DAFF6FFf250 | 20 | 6,430 | 4,131 | 377 |
| bsc | Midas 0x295d7347606F4bd810C8296bb8d75D657001fcf7 | 15 | 417 | 303 | 27 |
| base | Ionic 0xE1A3006be645a80F206311d9f18C866c204bA02f | 4 | 1,111 | 42 | 18 |
| mode | Ionic 0x39C353Cf9041CcF467A04d0e78B63d961E81458a | 2 | 一覧を読めない | — | — |

「1 回の清算で受け取れる担保」（係の値段、担保の市場の現金で頭打ち）が 0.0005 以上あったのは ethereum 78 人・bsc 2 人・polygon 1 人・base 1 人（base だけ 0.00001 以上で見た）。残りは担保か現金が空の焦げ付き。

## 上位を DEX の売値で見直した
| 組 | 係の値段で受け取れる額 | 売値で見ると |
|---|---|---|
| ethereum ICHI Pool 0xabdfcdb1503d89d9a6ffe052a526d7a41f5b76d6 | 上位 1 人で 40.1 ETH（担保 ICHI Vault LP、上乗せ 0%） | 係の ICHI は 0.041 ETH、Sushi の組（0x9cd028b1…、1,156,300 ICHI・29.84 WETH）では 約 0.0000258 ETH＝約 1,600 倍高い。ETH・USDC・WBTC を返す清算は大赤字。係が 1 ドルと見る oneUNI・oneBTC は売値 約 0.0006〜0.003 ドルで、oneUNI の借金 × ICHI/oneBTC の LP だけが計算上 約 5 割の黒字だが、その組み合わせは 0x2dddb6a69f071313580073941a4491313303b1ab の 2,924 oneUNI が最大＝1 回 約 0.0003 ETH（ガスの前、計算だけ。流していない） |
| ethereum 0xb1's Kitchen Sink 0x3f2d1bc6d02522dbcdb216b2e75edddafe04b16f | 3.04 ETH（担保 JPEG） | 係 1.79e-7 ETH、Uniswap v3 で 2.43e-9 ETH＝赤字 |
| ethereum Stake DAO Pool 0x35de88f04ad31a396aedb33f19aebe7787c02560 | 1.43 ETH（担保 BPT） | 係 6.8e-5 ETH、組 0x57024267… で 約 5.9e-7 ETH＝赤字 |
| bsc BOMB 0x5373c052df65b317e48d6cad8bb8ac50995e9459 | 1.31 BNB（担保 BOMB） | 係は組 0x84392649… の値段の 約 110 倍＝赤字 |
| ethereum Vesper Pool 0xf53c73332459b0dbd14d8e073319e585f7a46434 | 値段が壊れている（VUSD の値が 1e36 の桁） | **触らない**（値段の係の壊れを使う形になる） |
| ethereum Babylon 0xc7125e3a2925877c7371d579d29dae4729ac9033 | 0.39 ETH | 差し押さえが停止中（seizeGuardianPaused＝1）で取れない |

## 学んだこと
「割れたまま残っている」の大半は、係の値段が実際の売値よりずっと高い担保。係の値段だけの「受け取れる額」は機会ではない。

## 未確認
- 健全度を読めなかった借り手：polygon 2,299・base 1,069・ethereum 979・bsc 114（値段の係の取り消しなどで getAccountLiquidity が答えない。清算も同じ関数を通るので取れない見込みだが、1 件ずつは試していない）。
- mode の一覧と、Arbitrum の登録簿（0xC7D021BD… は getAllPools に答えない）。Midas の Moonbeam などは公開 RPC の一覧に無い。
