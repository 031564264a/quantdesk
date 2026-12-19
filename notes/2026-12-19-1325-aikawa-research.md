# 偵察のまとめ 2026-12-19 13:25 JST（scout-pc）

## 仮説
今日の依頼（12:45〜13:20、受領書 5.6 万件ほか）の答えはまだ無い。待つ間に、tx_skim の earners（300）と event_ledger の top（600 契約）の送り主で台帳に無い残りを、サーバーの値だけで仕分けられる。

## 測定（読むだけ。wiki 12-19 13:00 JST 版。RPC は呼んでいない）
- RPC の答え：`status/rpc_answers/` に 12-19 の id は **0 件**（index.json は 12:45 の回で answered_total 325・pending 0。13:00 の回は 04:00:03 UTC に始まり、wiki の 13:00 版の時点で実行中）。前の回までの依頼（retry 3,273・gather 52,478・plausible 21・flashb・llama）は全部 **未確認（答え待ち）**。
- tx_skim の earners 300 件のうち台帳に無い 48 件、event_ledger の top の送り主 138 行のうち台帳に無い 8 行 → **56 件**を仕分け（notes/ledger/batch-20261219-1325-skim.md、tools/scout_batch_skim.py）。
  - まねない（公開の入口の利用者）29：呼び出し先 0x278d858f・0x51c72848・0x14669d5e・0xa7304d32 など、同じ呼び出し先を 3 人以上が呼ぶ swap の入口。
  - 保留（受領書の答え待ち）27：証拠の取引 27 件は前の回の依頼にすべて入っていた（新しい依頼 0）。
- 額・回数はサーバーの流し見の値（読んだ数字）。受領書で確かめた数字はこの回は無い。

## 結論
- この回に仕分けた件数：56（累計は 12:50 の 55,883＋13:05 の 789＋13:15 の 118＋13:20 の 22 に足す）。新しく「まねる相手」と言えるものは無い（未確認）。
- DefiLlama 調査の進み（index.json 12-19 13:49 JST）：chains_done_this_round 3（Ethereum 1,771/1,771 済み、Base 720/1,132 途中）、tvl_share_done 0.675、protocols_with_candidates 83（Ethereum 66・Base 17、どちらも仕分け済み）。

## 次に確かめる上位（答えが届いたら tools/scout_batch_classify.py で）
| チェーン | 送り主 | 呼び出し先 | 種類 | サーバーの値 | 作れるか |
|---|---|---|---|---|---|
| mantle | 0x12fb82fc | 0x5d521b4f | Aave 型の清算（契約 0xcfa5ae7c、7 日 3,786 件・送り主 5 人） | 見本 15 回 | フラッシュローン清算の形なら liq_flash_l2 の市場追加。mantle は limits.yaml に無ければオーナーの変更が要る |
| mantle | 0xefd516e9・0x73f7a952 | 0x0cc26940・0x429b6057 | 同上 | 見本 1 回ずつ | 同上 |
| hyperevm | 0x344f86e9 | 0xf2314753 | Morpho の清算（契約 0x68e37de8、7 日 43 件・送り主 1 人） | 見本 1 回 | 資金なし（保留） |
| optimism | 0x13c79a1f | 0x551c92e9 | Aave v3 の清算（7 日 25 件・送り主 1 人） | 見本 1 回 | liq_flash_l2 にある市場か確かめる |
| ethereum | 0x7bc40746 | 0x66ddce67 | Yearn v2 の harvest（7 日 17 件・送り主 2 人） | 見本 1 回 | 係の仕事（keeper）の見込み・未確認 |

前の回の上位（base 0x99999960・0x682718ef・0x9e683f64、optimism 0x98374401・0x3fdd4959、base 0xc9a56bab・0x1294d0ee）は答え待ちのまま。

## 追記 13:40 JST：13:00 の回の答えが届いた（wiki 13:16 版）
- 測定：答え 16 件のうち 15 件が全部 **Connection refused**（受領書 16,292 件・生の呼び出し 14 件。answered_at 13:00:49〜58 JST）。受領書が取れたのは scout-20261219-1245-gather-ethereum-2 の **1,546 件**（残り 1,254 は予算切れで次の回、119 は not found）。pending 93 依頼。
- 仕分け（tools/scout_batch_classify.py、notes/ledger/batch-20261219-1335.md）：1,546 取引・637 組 → 深掘り候補 14、値段待ち（swap）321、未知トークン 15、公開の入口の利用者 263、増えない 24。
  - 深掘り候補 14 組は全部 Ethereum の「輪で WETH が増える」形（0x930b88a5→0x1103fc56 13 回で WETH +2.135・ガス 0.00145 ETH、0xa323f647→同じ契約 5 回で +0.354 など）。同じブロックの速さ勝負の裁定で、Ethereum の本番は limits.yaml の max_gas_gwei が 0 → **まねない（速さ勝負・資金なし）**。0x00ae3b7e→0x00acd500（3 回で USDT +1,563・WETH +0.0168）は fb_morpho_hold_eth がまねている Morpho の清算者で、受領書でもプラスを確かめた。
- 答え係の直し：同じ時刻に live-ops が直していた（31590bae、P83：中継につながらない呼び出しがあれば relay_down を付けて済みにせず次の回に読み直す）。偵察役の同じ直しは取り下げ、そちらを使う。確かめる数字：次の回の scout-20261219-1340-retry-* で Connection refused の件数（前 16,292／16,292 → 目標 0）。
- 出し直し：空振りの 17,607 件（scout-20261219-1340-retry-*、16 依頼）と base 0x1294d0ee の受領書・Base の Morpho FlashLoan ログ（scout-20261219-1340-base-*）。古い id は済みになっているので新しい id にした。
- 毎時 0 分ごろ中継が数十秒落ちる原因は未確認（12-18 17:00・18:00、12-19 13:00 と同じ形。live-ops の P84・P86 と同じ時刻帯）。
