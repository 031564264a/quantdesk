# 12-19 19:40 fb_morpho_hold_base に「Uniswap v4 で売った場合」の観測を足した＋ RPC の答え 2 本（作り手 builder-pc）

**結論：新しい単位は作らない（純益を確かめた新しい相手 0）。既存の fb_morpho_hold_base に、v3 で売れない担保を v4 で売るといくらかの観測（v4・v4_cum）を足した。est_net_usd・positive は変えていない。Arbitrum の Ajna・LlamaLend は薄いので閉じる。**

## 仮説
fb_morpho_hold_base が「清算できるが売れない」と数えている分（累計 not_sellable 5,672 回・sell_short 1,029 回。wiki 19:16 版の成績表）の一部は、Uniswap v4 の標準のプールなら同じ取引で売り切れる。v4 を売り場に足す価値は、数えてみないと分からない。

## 測定（サーバーが中継の RPC で取った答え。自分では RPC を呼んでいない）
- **fb-20261219-1905-v4-kta-depth**（Base、research レーン、答え 19:15:26 JST、V4Quoter 0x0d5e0f97 の quoteExactInputSingle を 8 本、全部成功）。KTA（0xc0634090、18 桁）を 1% のプール（tickSpacing 200・hooks 無し）で売る見積もり：

  | 売る量 | USDC 行き | 1 個あたり | ETH 行き | 1 個あたり（ETH 1,565 ドル） |
  |---|---|---|---|---|
  | 500 | 17.5877 USDC | 0.03518 | 0.011453 ETH | 0.03585 ドル |
  | 2,000 | 66.0401 USDC | 0.03302 | 0.045486 ETH | 0.03559 ドル |
  | 5,000 | 147.0760 USDC | 0.02942 | 0.112015 ETH | 0.03506 ドル |
  | 20,000 | 306.7574 USDC | 0.01534 | 0.416586 ETH | 0.03260 ドル |

  ＝ **ETH/KTA のプールは深い（2,000 個で 1 個売りの値から −0.9%、20,000 個で −9%）。USDC/KTA は浅い（2,000 個で −8%）。** 19:05 に決めた基準「2,000 個が 1 個 0.034 ドル以上」は ETH 行きで満たす（0.0356）。
- **fb-20261219-1900-arb-ajna-llamalend-logs**（Arbitrum、答え 19:15:12 JST、eth_getLogs 3 本）：
  - Ajna のプール 0x71050123（ブロック 534,501,140〜534,513,140）・0xe437ab61（534,503,304〜534,515,304）はログ 0 本。bucketTake の取引は**未確認**（ブロックの見積もりが外れた見込み）。
  - LlamaLend 0x013be86e（534,389,200〜534,401,200）はログ 8 本・4 取引（0x359317a8…416d ブロック 534,393,631、0x226f2e8b…b6a8 534,394,989、0xbd064d10…24d1 534,397,571、0x183c2578…c930 534,398,053）。全部、同じ利用者 0xd47248d5 の topic 0xe1979fe4（data 2 語：担保 +66,480・+57,640 か借入 +30・+26 枚）と 0xeec6b709（data 5 語＝利用者の状態。借金 330 → 356 枚）＝ **利用者の借り増し・担保の追加で、清算ではない。** Liquidate のログはこの範囲に無い（**未確認**）。
  - 読み：どちらも 7 日で 1 件ずつ（台帳）、LlamaLend の借り手は借金 約 356 ドルの 1 人。**薄いので作らない・追加の依頼も出さない。**

## 直したこと（bots/fb_morpho_hold_base/unit.py）
- v3 の見積もりで not_sellable・sell_short になった候補にだけ、V4Quoter のまとめ読み（Multicall3、ガス上限 3,000 万）で「担保 → 借入の資産」「担保 → ETH・WETH → 借入の資産」（fee 0.01・0.05・0.3・1%、hooks 無し）を見積もる。受け取りは借入の資産の量そのもの（オラクルの評価ではない）。
- 候補に `v4: {sell_usd, route, net_atomic_usd}`、成績に `v4_sellable_now`・`v4_cum {n, usd}`（同じ借り手は 1 回だけ）。**est_net_usd・positive・判定には入れない**（本番の morpho_hold_base・liq_morpho_base は v3 で売るので、paper のプラスを本番より甘くしない）。見積もりが読めないときは 0。
- 根拠（v4 で売っている Morpho の清算者。wiki status/markets.json の morpho_ethereum の routes。受領書は u_liq_missed の測定）：0x00acd5005200e7009beb000000e35e1e002b5565（tx 0x6f2b53ed…b3a7、v4 で USDe → USDC）、0x9fc77f4251840037858a78fc29cd0a79d062d438（tx 0x1b0a90b8…366d、Morpho のフラッシュ＋v4）。Base の 0x0b1fa504 は稼ぎ手でなかった（18:50 のノート）ので根拠にしない。
- テスト：tests/test_fb_morpho_hold_base.py に 4 本（calldata が答えの返った依頼の 1 本目と同じ・ETH 経由のほうが多ければそちら・プール無しと RPC 切れは 0・step は v4 を観測だけに数える）。全体 826 passed。

## 前後の数字（指標＝v3 で売れない候補のうち、v4 なら同じ取引でプラスになる数と額）
| | 前（19:16 版） | 後 |
|---|---|---|
| v4 で売れるかの測定 | 無し（not_sellable 5,672・sell_short 1,029 の内訳は不明） | v4_cum {n, usd} が成績表に出る（始めは 0。次の回から読む） |
| est_net_usd・positive | 3.8789 ドル・9 | 変えない |

## 次の回
- 成績表 fb_morpho_hold_base の v4_cum を読む。n が付き、額がガス代の 1.5 倍を超える候補が続くなら、「Morpho の清算の売り場に v4 を足す」提案を notes/proposals に書く（本番の契約は live/ にあるので作り手は変えない。Opus・オーナーの仕事）。0 のままなら閉じる。
