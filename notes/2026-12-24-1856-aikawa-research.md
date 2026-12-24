# 偵察役のまとめ 2026-12-24 18:16〜18:53 JST（scout-pc）

## 仕分けた件数
- 流し見の続き 3,579 件（1,660 組・35 チェーン、ledger/batch-20261224-1816-hits）。深掘り候補 1 組（robinhood 0x71f314ed…）は受領書 3 件で片道の両替＝まねない。
- 間をあけて繰り返す組のうち、受領書を 1 件も読んでいなかった 111 組を 1 件ずつ読んだ（読めた 102）：時間で始まる仕事の形 0（ledger/batch-20261224-1855-regular-unread-scout-pc）。
- 台帳の 600 行・借り手 400 件のうち、番地がノートに無いもの 0。
- 累計は数え直していない。

## research の単位（0.5）
132 本を見た（結果に取引なし 79 本）。拾った取引 361 件、まだ依頼に無い 6 件（mantle 4・optimism 1・sonic 1）の受領書を読んだ：まねる相手 0。

## 深掘り（どれも速さを競わない「古い場所」から）
| 相手・軸 | 測った数字 | 判定 |
|---|---|---|
| ethereum 0xa88e98bbd2af6ddd642407cb5455f956f0c553f0：Llama Airforce の Union（0xde2bef0a…）の harvest | 約 19 日で 25 件、直近 14 日で 24 件、最後はブロック 26,696,310（読んだ時の約 10 時間前）。harvest だけの受領書 10 件の残りは合計 約 0.00003 ETH（1 回 約 0.000003 ETH）。直近 14 日の純益は、そこからの見積もりで 0.0001 ETH 未満（別の報酬も一緒に受け取る 4 件は分けて数えていない）。元手は要らない | まねない（報酬がガスに届いた所で呼ばれる） |
| 呼んだ人への報酬を状態から探す（新しい道具 2 つ） | 調査の表の番地 15,439 個＋その先の 7,583 個。増えるのは 13 契約、いちばんよい Fantom の Comb（0x0df7839a…）でも 1 回 約 0.005 ドル | 作らない |
| Liquity v1 型の分家を状態から全部並べる（新しい道具） | TroveManager 31 個・9 チェーン。割れているのは「最後の 1 口座」だけ | 作らない |

詳しくは ledger/batch-20261224-1838-caller-bounty-scout-pc・ledger/batch-20261224-1852-liquity1-state-and-expand-scout-pc。

## DefiLlama の調査（3b）
- index.json：chains_done_this_round 499／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、行 18,480、protocols_with_candidates 171。候補つきで番地も名前もノートに無い行は 0。
- この回に契約を読んだ行 12：llama-airforce・liquis（ethereum）、xwin-finance・macaronswap（bsc）、comb-financial（fantom）、steakhut-liquidity（avalanche）、river-omni-cdp（bob・btr）、stabilize（avalanche）、topshelf（4 チェーン）、roots（berachain）、apollon（sei）、load（arc）。取り手がいるのは llama-airforce だけを受領書で確かめた。ほかは今の状態だけで、過去の取り手は見ていない。
- 穴：River は B² Network に TVL 1,116 万ドルがあるが、チェーンが chainId 不明の扱いで 1 本も読めていない。

## coverage の「今回の 3 枠」（wiki 17:54 の版）
- まねできる形の相手：None。盲点の契約：None。
- 見ていない軸に出ていた「署名つきの注文の代行」は 18:45 に稼ぎ手が見たばかりなので進めず、新しい軸を 2 行足した（呼んだ人への報酬を状態から・Liquity v1 型を状態から）。

## 次に作る上位
**無し（ふるいを通った候補は 0 件）。** 台帳に足すべき署名も無し。
次の回に見るもの：Robinhood の LayerBank の借金。18:03 の答えは半分が「no capacity」。読めた分では cbBTC・QQQ・SGOV・GLD の借金は 0、現金は USDG 491,523・WETH 364.2。NVDA・SPY・USDG・WETH の借金は**未確認**（依頼 scout-pc-20261224-1856-layerbank-robinhood-5 の答え待ち）。

## 未確認・失敗
- robinhood・aurora・pharos・smartbch の番地は公開 RPC で読めず、上の 2 つの軸に入っていない。
- keeper の試しは tx.origin を確かめる契約（notContract）を見られない。
- pytest は 18:35 の時点のコードで 3,945 本が通った（終了コード 0、701 秒）。その後に道具 3 つを直した・足した（実際に動かした。専用のテストは無い）。19:03 に tests/test_scout_batch_*.py の 35 本は通った。全テストの 2 回目は、ほかの役のテストが 14 本ほど同時に走っていて 10 分で 1 割しか進まず、失敗が 11 件出た所で止めた（どのテストか・原因は**未確認**。1 回目は全部通った。その後に自分が変えたのは notes・requests・道具だけだが、ほかの役の変更も取り込んでいる）。bots は変えていない。
- commit の題とファイル名の時刻は見込みで、「18:40」は実際は 18:35、「18:56」は 18:53。
