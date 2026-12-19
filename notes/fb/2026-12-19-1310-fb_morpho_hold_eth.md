# fb_morpho_hold_eth（Fable、12-19 13:10 JST、builder-pc。新しい paper の単位。本番用の契約なし）

## 仮説
fb_ の 32 個で試算プラスが出ているのは Morpho の清算を Morpho.liquidate の eth_call で数える型だけ（成績表 12-19 13:00 JST：fb_morpho_hold_arb 8 件 6.52 ドル・
fb_morpho_hold_base 9 件 3.88 ドル・ほかは fb_liq_moonwell_base の 1 件 0.05 ドル）。市場の表でいちばん点が高い morpho_ethereum（score 59.3）には、
この型の単位がまだ無い。同じ型を足せば、Ethereum の遅い清算のうち「同じ取引の中で売り切れる」分がいくらかが数字で出る。

## まねた相手（数字はサーバーの u_liq_missed ＝ 中継 RPC の測定。wiki status/markets.json 12-19 13:00 JST 版。この回に自分では RPC で確かめていない）
- 市場の行 morpho_ethereum：24 時間で清算 34 件・清算者 3 人・プラス合計 296.37 ドル・最大 181.48 ドル・遅くても取れた割合 0.5・遅くても取れた額 296.02 ドル・不良債権 1。
- 0x6b66d9a424268eaf3219d2873159bf55e94bc62a（送信者 0xb3983cddba4b127960a4cdd531ab989264509e23、関数 0x6a761202）：フラッシュ無し・スワップ無し。
  0xe7ab246d29956fe87b3deec8e712a97097189301ff34ed7e8404e5dfcf41351f（block 26659561）で 2 人（0xa8819e4b…・0xaa700e1e…）を清算、+181.48・+114.54 ドル、
  担保 0x657d9aba1dbb59e53f9f3ecaa878447dcfc96dcb を 112.6 個持ったまま。300 秒より後。額はオラクル価格の評価で、売値ではない。
- 0x00acd5005200e7009beb000000e35e1e002b5565（送信者 0x00cf7439ff00f30000540000ac00a4055000c5ab、関数 0x0102c02a）：
  0xe2f815ee768de69a6e5a871eb3e58084dbda9b528218a4d2187aa1d423475cf1（block 26657091）、担保 0x97ad7506… を v3 のプール 0x6dcba365… で WETH に売り 0.000835 WETH を残す（+0.35 ドル、同じブロック）。
- 0x9fc77f4251840037858a78fc29cd0a79d062d438（関数 0x88c1e895、Morpho のフラッシュ）：0x1b0a90b8…366d は −0.28 ドル（小さい清算はガスで赤字）。

## 測定方法
fb_morpho_hold_base の写し（import しない）。変えた点：
1. Ethereum の設定（chainId 1、WETH 0xC02aaA39…、USDC 0xA0b86991…、Uniswap v3 の工場 0x1F98431c…、QuoterV2 0x61fFE014…、L1 の別建ての費用 0、さかのぼり 300 ブロック）。
2. 試算の eth_call にガス上限 SIM_GAS（300 万）、中継の接続切れは 1 回だけやり直す（12-18 の注意）。
3. full_atomic_usd_now を足した：清算できる最大の分を同じ取引の中で売り切った額（観測。est_net_usd には入れない）。
   Ethereum はガス代が高く、元手 10 ドルの分はほとんど赤字になるので、元手の要らない形（コールバックで売って返す）にしたときの見込みをここで見る。
数え方は写し元と同じ：売った見積もり − 返済 − ガス代 がプラスのときだけ est_net_usd（元手 10 ドルまで）。相手の利益は数えない。

## 測定（オフライン）
- tests/test_fb_morpho_hold_eth.py：15 通過・1 飛ばし（anvil が無い）。WETH/USDC の並びが Base と逆（USDC が token0）でも ETH の価格が 3000 と読めること、
  試算にガス上限が付くこと、full_atomic_usd_now が est_net_usd に混ざらないこと、接続切れのやり直しを足して確かめた。
- 前の値：Ethereum の Morpho を同じ取引で試算した数字は 0（単位が無い）。後の値は次の成績表で読む（positive_verified・full_atomic_usd_now・race_cum）。

## 未確認
- RPC の依頼 fb-20261219-1310-morpho-eth-config の答え待ち：設定のアドレス（symbol・getPool・eth_getCode）と証拠の取引 2 件の受領書。
- 相手 1 の担保 0x657d9aba… が何か・売れるか（売れなければこの単位では not_sellable に出る。持つ形は本番では送らない＝12-18 16:55 オーナー指示）。
- 12-19 の RPC の答えはまだ 1 件も wiki に無い（13:00 JST 版）。前の回の依頼 6 件（silo1-arb・base-c9a5・manta-2f9b）は次の回に読む。

## 結論
paper の単位を 1 つ足した。本番用の契約は付けない（Ethereum は limits.yaml の max_gas_gwei が 0。数字が出てからオーナーに提案する）。
