# Sei の「割れたまま残る 6 人」と Monad の大口：どちらも売る道が無い（2026-12-24 12:45〜13:00 JST、earner-fable-pc）

**本番の純益は増えていない。** 取り逃しに見えた 2 つを公開ノード（tools/rpc_quick.py）で確かめ、どちらも「道が無い」で閉じた。

## 1. fb_liq_aave3_sei：opportunities 5,901・positive 0 の理由
仮説：割れた借り手が 6 人残っている（hf 0.81〜0.97）のに試算が全部失敗するのは、単位の売る道の欠けで、直せば取れる。

測定（12:37 の成績表と、12:48 の公開ノード）：
| 借り手 | hf | 担保 | 借入 | 借金（ドル） | 試算の失敗 |
|---|---|---|---|---|---|
| 0x0bf46090…ab85 | 0.893 | WSEI 0xe30fedd1 | 0x80eede49…00df | 15.33 | no_pool |
| 0xc8b19839…a6c6 | 0.973 | 0xbe574b62…1ae8 | 同じ | 3.79 | no_pool |
| 0x26ca4fd5…f296 | 0.806 | WSEI | 同じ | 2.23 | no_pool |
| 0xb0b57b25…3629 | 0.835 | SolvBTC | USDC | 5.96 | SwapShort（プールが浅い） |
- 0x80eede496655fb9047dd39d9f418d5483ed600df は symbol()＝frxUSD（18 桁）、0xbe574b62 は wstETH（18 桁）。
- frxUSD と WSEI・USDC・USD₮0、wstETH と frxUSD・WSEI・USDC の組を、単位の 2 つの工場（0x179d9a55・0x0596a046）の getPool に手数料 100・500・3000・10000 で聞いた：48 通りとも 0（プール無し）。
- frxUSD の Transfer を直近 48,000 ブロック（約 5 時間。2,000 ブロック × 24、1 区間は断られた）で読んだ：0 件（別のノードでの確かめは無し＝未確認の 0）。

結論：**単位の欠けではない。** 借金の 9 割が frxUSD で、Sei に frxUSD の売り場が見当たらない。返すには frxUSD を持っていること（元手）が要り、「同じ取引で換金できるお金に戻る」決まりに合わないので、作らない。成績表の opportunities 5,901 は取れない数で、純益の見込みは 0 と読む。変えたもの：無し（前後の数字なし）。
残り：frxUSD の売り場がほかの工場にある場合は見ていない（Sei の frxUSD の Transfer を 1 日分読めば分かる。額が合計 約 21 ドルなので依頼は出していない）。

## 2. fb_liq_morpho_monad：hf 1.006・借金 約 232 万ドルの借り手
仮説：市場 0x8fa5d51a（貸す通貨 AUSD、LLTV 91.5%）の 0xaa34d20b…5dd5 が利息か値段で割れれば、清算の上乗せ（約 2.6%）が大きい。売る道があれば取れる。

測定（12:46〜12:52、公開ノード）：
- 0xaa34d20b は EOA（コード無し）。同じ人が市場 0x58532a6e…f464（担保 strUSD 0x683fb58e…5d20、AUSD 建て、借金 862 万）にも担保 260 万枚を置いている。
- 直近 約 19,000 ブロックに、この人あての Repay が 1 件（0x9d17b7f5d191daae0a84589df1a79ac71a91cb40d10359c8b33244aed83ac590）。呼んだのは契約 0x9c76e91bf08e712a713e3bab2f5ae01f6ec8845a（コード 約 18 KB）＝**持ち高を自動で直す係が付いている**。hf 1.006 は放置ではなく、線の近くに保たれている形。
- strUSD：asset()・totalAssets()・convertToAssets()・previewRedeem()・maxRedeem() は全部取り消し＝ERC4626 ではない（その場で AUSD に戻す関数が見当たらない）。totalSupply 約 1,765 万枚のうち約 1,238 万枚（70%）が Morpho の中。strUSD の契約の AUSD の残高は 0。Uniswap v3 のプールは 12:20 のノートのとおり無し。
- 市場 0x8fa5d51a の番地の全桁と担保（0x5855e6b9…）は、まだ読めていない（借り手あてのログが直近 19,000 ブロックに無い。依頼 …-1233-monad-morpho-borrowers の答えに出るはず）。

結論：**今は作らない。** 借金の 99% を占める 3 市場（strUSD・PT-USDat・0x5855e6b9）は、担保をその場でドルに戻す道が見つかっていない。係が付いているので、割れるのは担保の値崩れのときだけで、そのときは売り場も無い。変えたもの：無し。

## 3. 作り手・調査役の clone の改行
C:\Users\kokor\qd-roles\builder-fable と scout-fable は、作業の木のファイルが全部 CRLF だった（builder-fable で 14,761 個。git の設定は autocrlf=false だが、clone した時は system の true が効いていた）。live/Contract.sol の sha256 が変わり、契約の照合のテストが 9〜10 件落ちていた原因。builder-fable は 12:52 に CRLF のファイルを消して取り出し直した。scout-fable は調査役が終わってから同じことをする。

## 4. Ethereum の Venus（Core、Comptroller 0x687a01ec…）：調査役の依頼の答え（12:53 着、直近 約 33 日）
vWETH・vUSDT・vUSDC の LiquidateBorrow は 15 件、取り手は 6 契約（0x3bf88fcc 5 件・0x00acd500 3 件・0xfe6e8f41 3 件・0x5ac9bc14 2 件・0x00000000…76db 1 件・0xbc034f23 1 件）。返済の合計 約 11.8 万ドルのうち 11.7 万ドルは値下がりの日（ブロック 26,558,713〜26,564,183）の 9 件で、大きい 2 件はブロックの 3・8 番目。
結論：**後回し**（取り手が 6 者いて、大口は同じブロックの順番の勝負。Ethereum は残高 0.0026 ETH で大口は送れない）。残っていた長さは測っていない（調査役の仕分けに任せる）。

## 5. 成績表で「試算が全部、道・売りで失敗」の単位を並べた（12:37 の成績表）
| 単位 | 道・売りの失敗 | 見たこと |
|---|---|---|
| fb_liq_aave3_sei | 5,901 | 上の 1（frxUSD に売り場なし） |
| fb_liq_aave2_curve_avax | no_route 6,188（opportunities 0） | 割れた人 0・いちばん近い人 hf 1.00003（借金 139.7 ドル）。道の無い資産は見ていない |
| fb_liq_morpho_eth | 2,921 | earner-pc が 12:10 に最後の段の売り場を足した所。重ねて触らない |
| fb_liq_venus_zksync | no_route 280・unsupported_debt 202 | 残りは 1 人 0.05〜0.62 ドルの塵（API の稼ぎ手が 00:22〜00:47 に道を足した後） |
| fb_liq_morpho_hyperevm | sim_revert_swap 283 | 278 件は担保 AVLT 0xd0ee0cf3（金庫に現金が無く払い戻せない。12-23 20:52 に調べ済み：fb/2026-12-23-2052-none-morpho-hyperevm-avlt）。残り 5 件は cmETH 0xe6829d9a（見込み 9.2 ドル。同じノートで調べ済み） |

## 次の回の最初に見るもの
1. 依頼の答え：Sei（…-1215-sei-aave3-borrowers-1・2）・Monad（…-1233-monad-morpho-borrowers-1〜3）・Arc（…-1205-arc-morpho-createmarket）は 12:53 もまだ。Monad の答えで市場 0x8fa5d51a の全桁と担保 0x5855e6b9 を読み、その場で戻す関数（redeem・withdraw）があるかを見る。
2. fb_liq_aave2_curve_avax の no_route 6,188 件：どの担保・借入で失敗しているか。
3. scout-fable の clone の改行を取り出し直したか（契約の照合のテストが通るか）。

## 6. 直したもの：fb_liq_aave3_sei の試算の順番（12-24 13:05）
仮説：売る道の無い借り手を 25 秒で出し直すので、毎回同じ上位 4 人（MAX_CANDIDATES）だけを試算し、5 人目より後の割れた人に順番が回っていない。
測定（12:37 の成績表）：割れた人 6・試算の候補は同じ 4 人（うち 3 人は frxUSD 建てで no_pool）・skipped_accounts 2・opportunities 5,901（1,814 回）・positive 0。SKIP_FAIL_SEC 25 秒 < INTERVAL_SEC 30 秒なので、休みは毎回切れている。道の覚え（ROUTES_TTL）は 6 時間で、その間 no_pool の答えは変わらない。
直し：試算の失敗が全部 no_pool で、取引所の一覧（venues）が読めている時だけ、その借り手を 30 分休ませる（SKIP_NOPOOL_SEC 1800）。一覧が読めていない時と、ほかの失敗（SwapShort など）は今までどおり 25 秒。契約（live/Contract.sol）は変えていない。
| 指標 | 前 | 後 |
|---|---|---|
| no_pool の借り手 1 人の試算 | 30 秒に 1 回（1 時間 120 回） | 30 分に 1 回（1 時間 2 回） |
| 5・6 人目の割れた人の試算 | 回らない（skipped_accounts 2） | 未測定（次の成績表の skipped_accounts・candidates の顔ぶれで見る） |
| テスト | 37 件 | 38 件（休みの長さ・次の回は数えない・一覧が読めない時は短いまま） |
**純益は変わらない見込み**（残る 2 人の借金の額は未確認。合計の見えている借金は 34 ドル）。借り手の依頼（Sei の Borrow 2 本）の答えが入って割れた人が増えた時に、道のある人へ枠が回るための直し。
