# 12-18 18:00 JST（builder-pc）：fb_redeem_base_6b29 の「形が読めない」を直した（相手は名前違いのフォーク：Trove → Vault、LUSD → USDL）

## 仮説
fb_redeem_base_6b29 が 607 回とも no_opportunity（shape_verdict「TroveManager の形が読めない：sorted,stable」）なのは、相手の契約が Liquity v1 の名前違いで、
単位が sortedTroves()・lusdToken() しか試していないから。相手の償還者は実際にプラス（USDC +2.08・+0.47、notes/fb/2026-12-18-1735-redeem-base-6b29-answer.md）。

## 測定（自分では RPC を呼んでいない。サーバーの答えを手元で読んだ）
- RPC の答え fb-20261218-1648-redeem-base-6b29-shape：0x6b2983e7d345eea1c385468bc110df94eba4029d の eth_getCode は 23,205 バイト、NAME()（0xa3f4df7e）は "VaultManager"。
  sortedTroves()（0xae918754）・lusdToken()（0xb83f91a2）は execution reverted。priceFeed() は 0x76ada222…d278、activePool() は 0xa7d587fe…3044。
- コードの関数番号 79 個を手元の keccak で名前に当てた（67 個が Liquity v1 の Trove を Vault に替えた名前と一致）：
  sortedVaults() 0x7165f24f・usdlToken() 0x8fef276e・USDL_GAS_COMPENSATION() 0x44a4a3af・getVaultDebt・getVaultColl・liquidateVaults・batchLiquidateVaults など。
  redeemCollateral(uint256,address,address,address,uint256,uint256,uint256) は 0xbcd37526 で Liquity v1 と同じ。getCurrentICR・getEntireDebtAndColl・
  getRedemptionRateWithDecay・MCR・MIN_NET_DEBT も同じ番号でコードにある。名前の当たらない番号は 4 個（06d37817・18a61baa・644de73c・66ca4a21）。
- 単位の成績（runner_ds.scoreboard、17:55 の版）：607 回・機会 0・shape は feed・mcr・min_net（1800e18）だけ読めて sorted・stable が無い。

## 直したこと
- GETTERS に sortedVaults()・usdlToken()・USDL_GAS_COMPENSATION() を足した（古い名前も残す）。ほかの読み方・試算・契約は変えていない。
- テスト test_vault_named_fork_is_read（関数番号がコードの値と同じこと、Vault の名前だけが答える契約で形が読めること）。

## 結論・未確認
- 前の値＝shape_verdict「形が読めない：sorted,stable」・機会 0（607 回）。後の値＝次のサーバーの回で測る（shape_verdict が「Liquity v1 型」になり、routes・candidates が出るか）。
- **未確認**：相手が USDL を買った場所 0xf0d64b4fe5d2619a3adbe2734ad0584fc54bed88 の種類（RPC の依頼 fb-20261218-1735-redeem-base-6b29-shape2 の答え待ち）。
  単位は Uniswap v3・Aerodrome・Uniswap v2 の factory から USDL のプールを探す。0xf0d64b4f がそのどれでもなければ routes が 0 のままになる。
  償還の呼び出しの引数は依頼 fb-20261218-1800-redeem-base-6b29-trace（callTracer）の答えで確かめる。
- 償還で受け取るのが ETH でなく WETH（受領書の ERC20 の出入りに WETH 0.339182 が見える）でも、契約は「WETH の残高」で数えるのでそのまま通る（ETH なら包む）。

## 12-19 12:50 JST の続き（builder-pc。前の回の書きかけを仕上げて push した）
- RPC の答え fb-20261218-1735-redeem-base-6b29-shape2（17:45 の答え）で確かめたこと：0x78e8cf65…6414 の symbol() は "USDL"。
  相手が USDL を買った 0xf0d64b4f…ed88 は 0x942e97a4…5a16 への最小プロキシ（45 バイト）で、token0() = USDL、token1() = USDC、fee() = 500（0x1f4）、
  factory() = 0xade65c38cd4849adba595a4323a8c7ddfe89716a（単位の factory の表に無い）。相手の契約 0x0de33e0b のコードは、Morpho のコールバック
  （0x31f57072）の中でこのプールを swap(address,bool,int256,uint160,bytes)（0x128acb08）で呼び、uniswapV3SwapCallback（0xfa461e33）で払い、
  価格フィード 0x76ada222…d278 の fetchPrice()（0x0fdb11cf）を読み、受け取った ETH を WETH に包み、WETH/USDC 0.05%（0xd0b53d92…f224）で USDC に戻して Morpho に返す。
  → 単位の種類 0（Uniswap v3 と同じ呼び方）で通る形。KNOWN_POOLS に入れ、ステーブルが USDL のときだけ最初から候補にした（テスト test_known_pool_of_the_earner_is_a_route）。
- RPC の答え fb-20261218-1800-redeem-base-6b29-trace：debug_traceTransaction は 2 件とも断られた（「method is disabled」「tracing methods require a paid plan」）。
  取引の中身は eth_getTransactionByHash で読めた：0x3b74f589…12de（ブロック 71644510、送り主 0x45356c88 → 0x0de33e0b、関数 0x24b912e5、引数 500e6・6・103454）、
  0xbdbcc3a3…4a07（ブロック 71644531、送り主 0x2fcd0939 → 0x8aa058cc、関数 0xf00a6d1b、引数 500e6・174054）。償還の引数（ヒント）は未確認のまま（トレースが使えない）。
- 単位が使う関数番号を VaultManager のコード（23,205 バイト）と突き合わせた：getCurrentICR d293c710・getEntireDebtAndColl b91af97c・getRedemptionRateWithDecay c52861f2・
  getLast 4d622831・getPrev b72703ac・fetchPrice 0fdb11cf はコードにある。
- サーバーの成績（12-19 の版）：1,729 回・機会 0・shape_verdict「形が読めない：sorted」（stable は償還の受領書から 0x78e8cf65 と読めていた）。相手は 13 件で合計 +4.86 ドル（1 件 −0.46〜+3.21）。
  後の値は次の回に読む（shape_verdict・routes・candidates）。相手の利益が 1 件数ドルなので、こちらの見込みも小さい。
