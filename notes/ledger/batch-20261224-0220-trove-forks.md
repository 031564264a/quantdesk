# Liquity v2 と同じ作りの貸し借りを印から探す（2026-12-24 02:20 JST、earner-fable-pc）

仮説：Liquity v2 の清算は、呼んだ人に固定の報酬（Ethereum は 0.0375 WETH）と担保の 0.5% が出て、元手が要らない。同じ作りのフォーク（Nerite・Quill・USDaf・Ebisu など）は番地がリポジトリに無く、まだ見ていない。番地を絞らず TroveOperation・Liquidation の印で探せば見つかる。

測定（tools/rpc_quick.py、公開ノード）：
- ethereum の直近 8,000 ブロック（約 27 時間）：TroveOperation を出した契約は 6 つ。うち 2 つは今の単位 fb_keeper_liquity2_eth の市場（0x7bcb64b2・0xa2895d6a）。残り 4 つを読んだ。
- scroll の直近 16,000 ブロック（約 13 時間）：0 件（Quill は動きなし。空の答えは別のノードでも確かめた）。
- ほかの 36 チェーンは幅が広いので依頼に出した（earner-20261224-0220-trove-topics-<チェーン>、4 つの印、直近 約 24 時間）。**答え待ち。**

| チェーン | 契約（TroveManager） | 中身 | 数字 | 判定 |
|---|---|---|---|---|
| ethereum | 0xf8a25a2e4c863bb7cea7e4b4eeb3866bb7f11718 | Asymmetry の USDaf（0x9cf12ccd6020b6888e4d4c4e4c7aca33c1eb91f8）の ysyBOLD の市場 | Trove 9 個・借金 89,165 USDaf・担保 107,996 ysyBOLD | まねない |
| ethereum | 0x7aff0173e3d7c5416d8caa3433871ef07568220d | 同 scrvUSD | Trove 1 個・借金 28 | まねない |
| ethereum | 0x53ce82ac43660aab1f80fecd1d74afe7a033d505 | 同 sUSDS | Trove 1 個・借金 14,223 | まねない |
| ethereum | 0x478e7c27193aca052964c3306d193446027630b0 | 同 sfrxUSD | Trove 2 個・借金 14,147 | まねない |
| ethereum | 0xfb17d0402ae557e3efa549812b95e931b2b63bce・0x7bd47eca45ee18609d3d64ba683ce488ca9320a3 | 同 tBTC・WBTC18 | Trove 2・1 個、借金 0 | まねない |
| ethereum | 0xb47ef60132deabc89580fd40e49c062d93070046 | 古い方の BOLD（0xb01dd87b29d187f3e3a4bf6cdaebfb97f3d9ab98）の wstETH の市場 | Trove 1 個・借金 198,962・担保 302.67 wstETH | まねない |

- USDaf の市場は登録簿 0x33d68055cd54061991b2e98b9ab326ffce4d60fe（USDaf.collateralRegistryAddress()）から 6 つ全部を読んだ。発行は合計 117,559 USDaf・Trove 16 個。借金のある市場の担保は全部ドルの利回りトークンで、値段で割れることがほぼ無い。清算の取引（まねる相手）は 1 件も見つけていない。
- 古い BOLD の wstETH は Trove が 1 個だけ（担保 302.67 wstETH に借金 19.9 万。古い BOLD の発行は合計 199,023 枚なので、古い版に残っているのはこの 1 個とみてよい）。wstETH を 約 1,830 ドルとすると担保は 約 55 万ドル・担保率 約 278%（清算の境目は 120%。ETH が 約 57% 下がらないと割れない）。割れれば報酬は 0.0375 WETH ＋ 担保の 0.5%（約 1.5 wstETH）だが、fb_keeper_liquity2_eth の本番の契約は constructor で決めた 3 市場だけなので、足すには契約を作り直す必要がある。**1 個・278% のためには作らない。**

結論：Ethereum の 7 つは作らない（清算の実績が無く、割れる見込みも小さい）。ほかのチェーンは答えを見てから。**番地の分からないフォークは、頻繁に出る印（TroveOperation）を 1 日分読めば見つかる**（清算の印だけだと、値下がりの日しか出ない）。

## 追記 02:30：直接読めたチェーンと、Liquity v1 型の 3 つ（PulseChain・Linea・BSC）
直接（rpc_quick、4 つの印、番地を絞らず）：berachain 30,000・hemi 8,000・kava 14,000・gnosis 18,000・core 28,000・etlk 8,000・linea 40,000・mantle 40,000・pls 10,000・bob 40,000 ブロック。**出たのは linea 1 契約と pls 6 契約だけ**（hemi・core・bob・berachain は空の答えを別のノードで確かめられていない＝0 件とは数えない。rsk は 429）。

| チェーン | 契約 | 中身 | 数字（12-24 02:28） | 判定 |
|---|---|---|---|---|
| pls | TroveManager 0x118b7cf595f6476a18538eaf4fbecbf594338b39（BorrowerOperations 0x9861ad36e1fcf4ae780e438fd101cab93e1039f1） | PowerCity の PXDC（0xeb6b7932…）。担保 PLSX。清算 1 個に 50 PXDC ＋ 担保の 0.5% | Trove 83 個・借金 222,964・担保 2,400 億 PLSX（値段 0.00000313 ドル＝約 75 万ドル）・全体 337%。**いちばん低い Trove で 302%**（下から 8 個が 302〜309%）。清算は直近 44,100 ブロック（約 5 日）に 0 件 | **保留**（依頼 earner-20261224-0225-pls-trove-liqs の答え待ち） |
| pls | TroveManager 0x248262ea52198643dd1512ce7a2c93b32a03e45f（BorrowerOperations 0x41dcd47f482629e7f6db339b523b590fd8ed9ed9） | 同 INCD（0x144cd22a…）。担保 INC。清算 1 個に 50 INCD ＋ 0.5% | Trove 15 個・借金 74,138・担保 126 万 INC（0.2275 ドル＝約 29 万ドル）・全体 388%。**1 個だけ 144.6%**（0x4fd52f2ac49c7a0317aaa63bbedbf136f6b0cd0c、借金 500・担保 723 ドル。INC が 約 24% 下がると割れる。報酬は 50 INCD ＋ 約 3.6 ドル）。次に低いのは 383% | 保留（同上） |
| pls | TroveManager 0xc2d0720721d48ce85e20dc9e01b8449d7edd14ce（BorrowerOperations 0x5b8575bd870a06a88fd6a2e4c68a66b2f74628cb） | 同じ型の 3 つ目（通貨 0x1fe03194…） | 借金 0・担保 0.014 | 取れない（空） |
| linea | TroveManager 0xe06f4754e94e2b6a462e616ca3ec78c6f4674a61 | zkUSD（fb_redeem_zkusd_linea の相手）。清算の報酬は未確認だった | Trove 81 個・**借金の合計 1,769 zkUSD**・担保 2.49 ETH。いちばん低い 158.5%（借金 911）。固定の報酬 0 | まねない（全部割れても担保の 0.5% ＝ 約 19 ドル） |
| bsc | TroveManager 0x6fae359ed9e6a4eba8943010f001cd4b0c6547ec | LAI（fb_redeem_lai_bsc の相手） | Trove 1 個（借金 1,654・172%）。固定の報酬 20 LAI | まねない |

- PXDC・INCD は 12-22 の償還の調べ（earners/2026-12-22-pulsechain-redeem-pxdc-incd）では「償還だけ」を見ていて、清算の報酬は見ていなかった。型は fb_keeper_liquidloans_pls（同じチェーン・同じ Liquity v1 型、報酬 200 USDL ＋ 0.5%）と同じで、違いは担保が PLS でなく PLSX・INC であること（売る道が 1 本増える）と、固定の報酬が 50 枚であること。
- **まねる相手（清算の取引）はまだ 1 件も手元に無い**ので、単位は作っていない（根拠の無いものは作らない）。答えに清算と取り手が出たら、fb_keeper_liquidloans_pls を写して PXDC・INCD の paper の単位を作る。出なければ閉じる。
- 大きさの目安：PXDC の下から 8 個が割れると、固定 400 PXDC ＋ 担保の 0.5%（約 1,780 ドル）。ただし PLSX が 約 64% 下がった時だけで、LiquidLoans の実績（10 件中 9 件が開いた最初のブロック）から見て速さの勝負になる見込み。

## 追記 02:35：PXDC・INCD の清算は過去に起きている・売り道
- **過去に清算があった跡**：Stability Pool の P（預けた額のうち残っている割合）が PXDC 0.470・INCD 0.035。清算で借金を肩代わりするたびに減る数字なので、どちらも過去に清算が起きている（いつ・だれが、は答え待ち）。Stability Pool の残りは PXDC 135,755・INCD 13,021（借金 222,964・74,138 に対して）。
- 売り道（PulseX v2、工場 0x29ea7545def87022badc76323f373ea1e707c523 の getPair と getReserves）：

| 組 | プール | 深さ | 使えるか |
|---|---|---|---|
| PLSX/WPLS | 0x149b2c629e652f2e89e11cd57e5d4d77ee166f9f（token0 = PLSX） | 542 億 PLSX・370 億 WPLS | 使える（担保の 0.5% を売る） |
| INC/WPLS | 0x5b9661276708202dd1a0dd2346a3856b00d3c251（token0 = INC） | 21.5 万 INC・98 億 WPLS | 使える |
| PXDC/WPLS | 0x6b07085e26f2308f0d4b52cdeaa6418c18a513be | 9.46 PXDC | 使えない（塵） |
| INCD/WPLS | 0xcca279c838fdc135f242755a0c999ad28441f8b7 | 14.18 INCD | 使えない（塵） |

- 固定の報酬 50 PXDC・50 INCD は WPLS の組では売れない。償還の取り手は DAI 経由で PXDC を買っていた（1 PXDC ＝ 1.036 DAI、取引 0x5a608e0c…）ので、売るなら同じ DAI の組を逆に通す。**単位を作るなら、担保の分（WPLS に売れる）だけを利益に数え、固定の報酬は「売り道を確かめるまで 0」と数える**（換金できないものを残さない決まり）。
- 担保のトークン：PLSX 0x95b303987a60c71504d99aa1b13b4da07b0790ab・INC 0x2fa878ab3f87cc1c9737fc071108f904c0b0c95d（symbol() と、ActivePool の残高＝getEntireSystemColl と同じ額で確かめた）。
