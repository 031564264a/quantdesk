# 偵察役のまとめ 2026-12-24 12:28〜13:10 JST（scout-pc）

## 仕分けた件数
流し見の続き 4,487 件（2,023 組・32 チェーン、深掘り候補 3 組＝base の同じ在庫型）、依頼の答え 23 件（5 依頼・19 組）、台帳の上位の未見 85 行。合計 4,595 件（ledger/batch-20261224-1228-scout-pc・1308-scout-pc-answers・1309-scout-pc-ledgertop）。台帳の上位 600・借り手 400・稼ぎ手 300 の突き合わせで、未見は台帳の 85 行だけ（Beefy・Yearn の係がほとんど）。

## research の単位（0.5）
132 本を見た（結果に取引なし 80 本）。拾った取引 382 件、新しい 23 件を 5 チェーンに依頼し、同じ回に答えを仕分けた。まねる相手 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 453／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,150、protocols_with_candidates 171。この回の行は 4（protocols/llama-20261224-1255-stakelink-stakewise-synthetix）：まねない 1、取れない 2、未確認 1（Frax Swap）。

## 深掘りした相手（どれも清算以外）
| 相手 | 手口 | 測ったこと | 結論 |
|---|---|---|---|
| base 0xe54747b3536a66c92f6f6771524395fcf59e47f6・0x542b878faee399f5a6eb931e15bef6e9f6833cd0 | GEN の 1 プールで在庫を持つ売り買い | 9 時間で 10,971 回・評価額 約 +603 ドル、14 時間で 16,716 回・売り買いの分だけで 約 +521 ドル（ガスの前） | まねない（1 取引で閉じない。ledger/base-0xe54747b3） |
| ethereum 0xaa700e1ea7dadb5d426fab0b70f88013c2cd13bc・0xfa653acca123c3d4af1f5f24daf8cf57de963beb・0x950fd558f47e234a2fde23b7d61f7ccdbcb4a86f ほか 6 | stake.link の待ち行列を使う stLINK ⇔ LINK の 1:1 交換と Curve の差 | 約 45 日で 71 件、読めた 61 件で 12.74 LINK − ガス 0.007 ETH ＝ 約 0.057 ETH。2 ブロック前に取れたのは 10 件・計 0.177 LINK | まねない（9 者で 1 日 約 0.001 ETH、同じブロックの取り合い。earners/2026-12-24-ethereum-stakelink-priority-pool） |
| ethereum StakeWise 0x9fc8c7f3c1ff6d0df39ecb5870884d59777ea2bb | 換金の列の osETH を帳簿の値段で受け取る窓口 | だれでも 約 960 ETH まで通る（eth_call）。市場のほうが 0.41% 安い | 取れない（いま。osETH が帳簿より高い時だけ開く） |
| ethereum 0x559cedf006cd7753bdc6fcc674611c458c92ce4a・0x9fc77f4251840037858a78fc29cd0a79d062d438・0x29c81e5abefb1fd2d58c3e8d74cc690cefdc9848 ほか | トークンの移行の窓口（MKR→SKY・MATIC⇔POL ほか、計 13 組） | 約 13 日で変換 1,066 件、手元の増えは 1 件 0〜0.0006 ETH | まねない（earners/2026-12-24-ethereum-token-migration-windows） |

## 仮説・測定・結論
- 仮説：ノートに一度も出てこない「決まった比で替える窓口」には、見られていない差が残る。測定：上の 3 種類。結論：外れ。動いている窓口には 9〜10 者以上がいて残りはほぼ 0、差が大きく見える窓口（LEND）は閉じている。
- 受領書の「WETH が増えた」は、native で払った分と打ち消しのことがある（0x559cedf0 は +0.0369 WETH に見えて、残高の前後は 0）。

## 次に作る上位
無し（埋めない）。この回に、作り手に渡せる黒字の相手は見つからなかった。

## 答え待ち・未確認
- scout-20261224-0946-degenbox-deploy-ethereum・0927-kashi-deploy-polygon はまだ。
- 0300-fstakerbump の 5 本は届いた（計 150 区間・誤り 0・ログ 1 件）。その 1 件は Beefy の係の取引（0x6aa6bfc4d4cbe75eca358328da7f9f0404f60e3b039dd38c0d90b742628e4d95）で、Tally の心づけではない。
- 流し見から、同じ取引を前後のブロックの残高で締めたのは上の深掘りの分だけ。
- 台帳に足す署名：無し。
