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
