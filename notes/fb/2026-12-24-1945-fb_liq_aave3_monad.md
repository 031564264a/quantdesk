# fb_liq_aave3_monad：Monad の Aave v3 の清算（契約つき・審査前・未デプロイ。2026-12-24 19:45 JST、builder-fable-pc）

earner.md 0e の 1 行（notes/coverage/type_by_chain.md「Aave V3｜Monad｜170,188,115 ドル｜無し」）。bots/fb_liq_aave3_plasma（＝ fb_liq_aave3_xlayer）の写し。
契約は同じファイル（sha256:fabc37b868b2ead4…。tests が比べる）。

- **仮説**：X Layer と同じ形（Pool 自身のフラッシュ → 清算 → Uniswap v3 のプールで売る → 利益を USDC に替える）が Monad でもそのまま動く。
- **測定 1（番地。tools/rpc_quick.py、公開ノード monad-rpc.huginn.tech、12-24 19:27〜19:38）**
  | もの | 番地・値 | 読み方 |
  |---|---|---|
  | Pool | 0x69a5f9ad4f96ebf0a0c792dd42a01cc5c0102fef | getReservesList() = 14、ADDRESSES_PROVIDER() = 0x34793fb9…、FLASHLOAN_PREMIUM_TOTAL() = 5 |
  | PoolAddressesProvider | 0x34793fb9935f7bb5e5ae920fb963f39063e7a615 | getPool() = 上の Pool、getPriceOracle() = 0x0c02b2c2038066c10eab8fe1d5cdb73d5a78a1bf、getPoolDataProvider() = 0xb65a68b98274ef7d9a60e0c0747dd1bec3d32fad |
  | 前の回のメモの「0xb65a68b9」 | Pool ではなく PoolDataProvider | 上の getPoolDataProvider() |
  | オラクル | 0x0c02b2c2… | BASE_CURRENCY_UNIT() = 1e8（ドル）。getAssetPrice(WMON) は revert（WMON は資産ではない） |
  | 資産（symbol()・decimals()） | USDT0 0xe7cd86e1…（6）・USDC 0x754704bc…（6）・USDe 0x5d3a1ff2…（18）・mUSD 0xaca92e43…（6）・AUSD 0x00000000efe3…（6）・WETH 0xee8c0e9f…（18）・cbBTC 0xd18b7ec5…（8）・wstETH・weETH 0xa3d68b74…・syrupUSDC 0xab6e5a0c…（6）・sUSDe・GHO 0xfc421ad3…（18）・PT-AUSD 2 本 | |
  | getReserveData の形 | 480 バイト。aToken・借入トークンは型の読み方（reserve_tokens）でそのまま読めた（WETH：aToken 0x4377b53a…・借入 0xd1f352c3…） | 単位の関数に答えを通した |
  | Uniswap v3 の工場 | 0x204faca1764b154221e35c0d20abb3c525710498 | getPool。プール 0x25ef1a21・0xacf82ecc の factory() も同じ、fee() = 3000・100 |
  | Multicall3 | 0xcA11bde05977b3631167028862bE2a173976CA11 | eth_getCode 3,808 バイト |
  | ガスの値段 | 102 gwei（MON） | eth_gasPrice。MON は WMON/USDC 0.3% の slot0 で 0.00867 ドル → 60 万ガスで約 0.0005 ドル |
  | Monad のもう 1 つの Aave 型の Pool | 0x80f00661b13cc5f6ccd3885be7b4c9c67545d585（provider 0x49d75170…、14 資産、WMON・WBTC あり） | 別の市場（notes/protocols/llama-20261223-1935 の「12-05 に 38 件以上・速さ勝負」）。この単位は見ない |
- **測定 2（借入と担保。PoolDataProvider の getTotalDebt・getATokenTotalSupply・getReserveConfigurationData、オラクルの値段）**
  | 資産 | 借入（ドル） | 預け入れ（ドル） | 担保（基本の設定） |
  |---|---|---|---|
  | USDC | 71,913,712 | 77,898,355 | 閾値 78%・上乗せ 7.5%（LTV 0） |
  | mUSD | 52,780,077 | 71,292,806 | 担保にならない |
  | USDT0 | 36,247,365 | 40,254,847 | 閾値 78%・上乗せ 7.5%（LTV 0） |
  | GHO | 6,268,405 | 7,859,379 | 閾値 78%・上乗せ 7.5% |
  | WETH | 2,420,903 | 2,964,791 | 閾値 84%・上乗せ 5.5% |
  | AUSD | 616,095 | 1,023,969 | 担保にならない |
  | USDe | 7,632 | 99,897,358 | 基本の設定では担保にならない（E-Mode とみられる。未確認） |
  | syrupUSDC | 0 | 89,944,079 | 同上 |
  | weETH | 0 | 2,561,633 | 同上 |
  | cbBTC | 0 | 130,270 | 閾値 78%・上乗せ 7% |
  合計の借入 **170,254,189 ドル**（表の 170,188,115 と合う）。全部 active・凍結なし。中身は「USDe・syrupUSDC を担保に安定通貨を借りる」がほとんどで、値動きのある担保は WETH の約 296 万ドルと cbBTC の 13 万ドルだけ。
- **測定 3（清算の数）**：前の依頼 earner-20261224-0943-monad-aave3-crash の答え（12-05 の窓 127,894,601〜128,038,600、1,000 ブロック × 144 区間）を読み直した。
  読めたのは 65 区間（残り 79 は「error getting block header from triedb and archive」）。読めた区間に **LiquidationCall 0 件**・Borrow 10 件（＝ログは読めている）。
  Euler の清算があったブロック 127,991,405・127,991,408 は読めた区間に入っている（そこでも Aave は 0 件）。Morpho の WETH の清算のブロック 127,986,596 は読めなかった区間。
  公開ノードで 127,980,000〜128,000,000 を聞き直したが、空の答えを 2 つ目のノードで確かめられなかった（unconfirmed_empty）＝ **未確認**。
  → 依頼 requests/rpc/builder-fable-pc-20261224-1945-monad-aave3-liq（読めなかった 16 区間の清算＋直近 12 万ブロックの清算・借り入れ）。
- **測定 4（売り場。Uniswap v3 の getPool と残高、12-24 19:35）**
  | プール | 残高 |
  |---|---|
  | WETH/USDC 0.3% 0x25ef1a210ff55bcee9f8fee979aaff6bd1be5bf1 | 3.56 WETH・494.5 USDC |
  | USDT0/USDC 0.01% 0xacf82ecc826a9fc2d8c8c4d370d2d268fa5b3500 | 3,363.6 USDT0・302.7 USDC |
  | USDT0/USDC 0.05% 0xa00d8ec3… | 197.3 USDT0・14.9 USDC |
  | WMON/USDC 0.3% 0x659bd0bc4167ba25c62e05656f78043e7ed4a9da | 33,625,783 WMON・193,450 USDC |
  | WMON/USDT0 0.3% 0x16d56469… | 31,193 WMON・8.1 USDT0 |
  | WETH/WMON 0.05% 0xa611c371… | 0.00036 WETH・259 WMON |
  | WETH/USDC 0.05%・WETH/USDT0・cbBTC/WETH・weETH/WETH・AUSD/USDC・AUSD/USDT0 | どれも 1 ドル未満（空に近い） |
  | mUSD・GHO・syrupUSDC・USDe の相手が USDC／USDT0 のプール、cbBTC/USDC | 無い（getPool が 0。手数料 100・500・3000） |
  ＝ この単位で売れるのは WETH 担保 → USDC の数百ドルまで。借入が mUSD・GHO（合計 約 5,900 万ドル）と、担保が USDe・syrupUSDC・weETH・cbBTC の清算は道が無い。
- **前 → 後**：Monad の Aave v3 を見る単位 0 → 1。Monad の清算者・再現の数字は無い（前も後も 0 件）。
- **結論**：作る（見る単位が無い 1.7 億ドルの市場を埋める）。ただし期待はほぼ 0：清算は 1 件も確かめられておらず、売り場が浅い。
  まねた相手は型の元の勝者（X Layer の 0xa1018068…、取引 0xb754acf5…、残り 597.24 USDG）。Monad の同じ売り場を使った取り手は Morpho の 0xce6b76eb…（取引 0x1096d073…、残り 262.92 USDC）。

## 型（Plasma の単位）から変えた所
- 設定：Pool・WMON・USDC（受け取る通貨）・USDT0（2 つ目の安定通貨の役）・WETH・工場・プール 2 つ。NO_EXIT は USDC・WMON だけ（送る係の CASH の monad は WMON・USDC。WETH・USDT0 の借入は利益を USDC に替える）。
- MON の値段：WMON が Pool の資産ではないので、WMON/USDC 0.3% の slot0 から読む（native_pool_usd。ガス代を数えるためだけ。0.0005〜100 ドルの外は読み違いとして 0）。
- ログ：100 ブロックずつ（中継の monad の上限）。新しい側が 2 万ブロックより遅れたら先頭近くへ飛ばす（遅れたノードの先頭で始めた回の取り戻し。scan_jumped）。
- 契約（live/Contract.sol）は 1 字も変えていない。

## 本番について（判定役へ）
- live/ は付けたが、**相手の受領書が Monad に 1 件も無い**ので採算（デプロイ代が何日で戻るか）は出せない。試算のプラスが出るまで置かれない決まりのままでよい。
- live/ai_live.py の CASH（WMON・USDC）と NATIVE_CG に monad はもうある。送る直前の閉じ込めの確認が Monad で通るかは未確認。

## 未確認
この Pool の清算者と件数（依頼の答え待ち）。サーバーの中継（paper/monad）での動作と 1 回の時間。借り手の一覧（種なし）。Pool の始まりのブロック。E-Mode の中身と上乗せ。
Monad のほかの売り場（Kuru・PancakeSwap v3・Curve）。過去のブロックでの再現（Monad の古い状態は公開ノードで読めないことが多い）。

テスト：tests/test_fb_liq_aave3_monad.py 35 件・スキップ 0（anvil・solc で契約を本当に動かすものを含む。MON の値段と飛ばしのテスト 2 件を足した）。
