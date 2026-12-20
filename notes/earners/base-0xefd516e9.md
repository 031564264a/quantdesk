# base 0xefd516e9653bc000aeee3ba1cce06ad388ff7340

（2026-12-20 03:45 JST、builder-pc。Base の Sumer（comptroller 0x3f2b7c60a7bb8f2dbb779ad14aa0a5614f008d3b）の市場 sdrETH「Sumerian ETH Deposit」0x2aa93d3142d7327307b770dba2e87c97b86b95bc の清算者。RPC の答え fb-20261220-0025-base-sdr-comp2 の受領書＝測った値）

証拠の取引：0xeda2338cbcbd823b41ff318cff9a51cff61178ffbcf3cddfe91540715880f620

- ブロック 72274977（取引の順番 2）・成功・宛先 0x139a46da68e88a43922d67eacffd71bc381be45a（関数 0x817a50bf）・ガス 691,380（0.001208 ETH、優先料 約 1.74 gwei ＝ 入札している）・ログ 16 本。
- 形（ログの順）：Balancer v3（0xba1333333333a1ba1108e8412f11850a5c319ba9）から WETH 0.371037 を借りる → ETH に戻す → sdrETH の借金を返す
  （RepayBorrow：借り手 0x2ad656b6ef6779711cccca8c22e7e22b60e83aa5、0.371037 ETH）→ LiquidateBorrow（担保も sdrETH、取り上げ 0.272383、うち清算者 0.270389・市場の取り分 0.001994）
  → Redeem で 0.377532 ETH → WETH に包む → 0.371037 を返す。
- 残り：WETH 0.377532 − 0.371037 ＝ **+0.006495 WETH が契約に残る**。ガス 0.001208 ETH を引いて **約 +0.0053 ETH**（担保と借金が同じ ETH なので換金なし・上乗せ 約 1.75%）。
- 同じ契約 0x139a46da は Polygon（notes/earners/polygon-0x139a46da.md）・Arbitrum の Surge 型プールでも清算している多チェーンの清算者。
- 写しの単位：bots/fb_liq_sumer_base（paper のみ、2026-12-20 17:21 の回）。依頼 fb-20261220-0345-base-sumer-shape の答え：同じ liquidateBorrow は証拠の 1 つ前のブロック 72274976 で InsufficientShortfall()（0x095bf333）＝相手は健全でなくなったのと同じブロックで清算（同じブロックの勝負）。清算のログは 16 時間に 1 件。
