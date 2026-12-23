# Ethereum：Lazy Summer（Summer.fi）の報酬トークンの値下がり競売（Raft）を買って売る（12-24 scout-pc）

数字は公開 RPC（tools/rpc_quick.py）で 02:33〜02:55 JST に確かめた。「読んだ」と書いたものは推定・名前だけ。

## 仕組み
- 売り手：Raft 0xeccd16aa1ae0b32b231a3b5ffe8567abf68616e2（Ethereum・Base・Arbitrum で同じ番地）。金庫（Ark）に溜まった報酬（MORPHO・SPK・COMP・FLUID・SKY・GEAR）を 48 時間で値段が下がる競売で売る。
- 買う関数：buyTokens(address ark, address rewardToken, uint256 amount)＝だれでも・一部だけでも買える。今の値段は getCurrentPrice(ark, token)、状態は auctions(ark, token)。
- 始められるのは運営だけ（startAuction）。始めの値段と終わりの値段は固定：MORPHO 3.32 → 0.332 USDC、SPK 0.2 → 0.01、COMP 0.03 → 0.0015 WETH。
- 印：TokensPurchased 0xe8d7e55108ae7ddb60173461d2950c7a8e22a7ac7f442825564fe84c8c6f9a38、開始 ArkRewardTokenAuctionStarted 0x5b66543d3d25b638d45065504e7ba2610119c2ce1a07781059cd1dfd67f483c6

## 相手と受領書（測った数字）
| 相手（送り主 → 契約） | 取引 | 中身 | 手元に残った額 | ガス |
|---|---|---|---|---|
| 0x4486c71a08d4e4050a0b17ce188b099823c932f1 → 0xdef91610c6c0dca11a7c91226cf5b3b1c77bb231 | 0xb703776a76058fcb5e6be274690f3bc4c3d1d5889d8892567fbb7906a5458e7b（26,291,230） | Morpho の無料の借り入れ 170.12 USDC → SPK 10,800 枚を 129.79 USDC で買い、196.55 USDC で売る | **66.75 USDC**（送り主へ） | 0.000146 ETH（約 0.34 ドル） |
| 0xa2e1c42f5cd9f6b88894e6ad8a85dbd8d02ac496 → 0x0c0a9cb47c3ed477d27310386973571992cfe993 | 0xf6a3e8008643381e4ce040cd857afe1a172973da92e1e881ae9826dc2ac115b9（26,279,161） | USDT を無料で借りて MORPHO 40.97 枚を買い、MORPHO／WETH（0xc8219b87）で売る | 0.00973 ETH（約 22 ドル） | 0.0000287 ETH |
| 同じ | 0x7633844a808ada2de107434c12e627fb233285e8e337b3bc1687c46dcd9b121c・0x3b25904934890cd63d9da1ade30e2a8e8538494914887fa227bf1a25aec8652e・0x16f55bf5c495f452406ae36cf86a8c379af9cd2edd81a4de474374e3f8abe37c | MORPHO 18.6・15.6・9.7 枚 | +0.00296・+0.00247・+0.00154 ETH | 各 0.00002 ETH |
| 0xc0ffeebabe5d496b2dde509f9fa189c25cf29671 → 0xe08d97e151473a848c3d9ca3f323cb720472d015 | 0x4465cd2b2d6a8a4ba9898b02313f67022c12e4ab6e1ba33115f3284397435da6（26,279,151・位置 0） | Morpho から WETH を借りて MORPHO 21.2 枚 | +0.0052 ETH（約 12 ドル） | 0.0000159 ETH |
0xb6ff5c5de2fa24a12742eb9eb9c8da344a078f69a4f7d56014354c5542a3e9bc（MORPHO 24.9 枚）は受領書が読めず未確認。

## 速さ（いちばん大事）
- MORPHO は 1.54 USDC で売れたが、同じブロックの Uniswap v3（QuoterV2、25 枚）は **2.10 ドル**。3.32 から 2.10 を過ぎて 1.54 になるまで **約 9 時間、黒字のまま だれも買わなかった**（下がり方は 1 時間に 0.062 ドルのまっすぐ、getCurrentPrice の式から計算）。
- SPK は 0.0120 で買い 0.0182 で売れた＝黒字になってから **約 1.6 時間** 残っていた。
- 1 人目（自分の USDC で買った 0x3226ae107684731b9c000e87a72184d68d57a612、26,279,149）が買った 2 ブロック後に c0ffeebabe、12〜24 ブロック後に 0xa2e1c42f が残りを全部取った＝**見張っている人はおらず、だれかが買ったのを見てまねた**。

## 量と、いまの状態
- 競売の番号から、2026-01-06〜10-27 の Ethereum で見えたもの 47 件（MORPHO 32 件・1 件 10〜92 枚、FLUID 5、COMP 4、GEAR 3、SPK 2、SKY 1）。取り外された金庫の分は一部見えていない。
- **ただし、もう次の競売は起きない見込み**：LVUSDC の資産は 24,600,000 ブロックで 1,478 万 USDC → 25,400,000 で 968 万 → 25,800,000 から 0。今は Ethereum・Base・Arbitrum の Ark 24 個のうち 23 個が 0（Arbitrum の Silo に 639 USDC だけ）。最後の競売は 10-27。Base・Arbitrum は Ark が有効な間も MORPHO・COMP・EUL・WELL・SEAM・ARB の競売が 0 件。
- 残り物：Raft に GEAR 60,792 枚（3 月の競売で売れ残り。終わっているので買えない）。

## 判定
**手口はまねる・この売り手は「まねない」（畳まれていて次が無い）。** 元手なし・換金できる（Uniswap）・1 取引で取り消せる・何時間も残る、の 4 つがそろった形は、この型で初めて数字で見えた。
作り手へ：同じ「運営が不定期に始める、報酬トークンの値下がり競売」を、売り手の一覧から毎時間 eth_call で見るだけの単位にする価値がある（速さは要らない）。売り手はほかの契約で探す（次の節）。

## 同じ型の売り手の候補（ノートに一度も出ていないもの）
Moonwell の準備金の自動売り（Base。WELL を払って USDC などを割引で買う作り。読んだ：番地は未確認）、sDOLA の DBR 売り、Balancer の burner、Ajna の準備金の競売。確かめた結果は下に足す。
