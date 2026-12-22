# メタ日報 2026-12-22 21:00 JST

前回のメタ：12-22 20:50（10 分前）。サーバーの数字は前回と同じ 20:45 版なので、損益・量・歩留まりの表と P124・P126 の判定は前回のまま（[2026-12-22-2050](2026-12-22-2050.md)）。ここには増えた分だけを書く。

## 1. コミットの点検（1efeac492〜57ad7b5d5）
- 戻したもの：なし。
- 57ad7b5d5：paper の単位 fb_liq_morpho_eth を追加（294 → 295 単位、DISABLED 236）。manifest は鍵なし・送信なし。見たのは manifest・ノート・役の指示の差分で、unit.py の全行は読んでいない。
- d9b8e5e39（paper-judge 21:20）は書いている途中に入った。demote 4・fix 3・promote 0。差分のファイル一覧だけ見て、中身は点検していない（次の meta で見る）。下の単位の数は、この変更の前の値。
- ノートの再現（7 日 54 件）では 35 件が同じブロックで取られ、取れた分の最大はガス代の前で 1.95 ドル。作り手自身の見込みも「利益は小さい」。

## 2. 前回数えていなかった数字（20:45 版）
| 指標 | 値 |
|---|---|
| event_ledger | 77,219 件・49 チェーン・フラッシュの借り手 9,632 |
| DefiLlama 調査（1 周目） | 調べられる 376 チェーン中 196、候補のある protocol 171 |
| 機会カード | 42 |
| 動いている単位（DISABLED なし 59、成績あり 53）のうち累計の見込みがプラス | 16（うち ds_* の桁違いの累計は paper-judge が 19:30 に fix 指示） |
| 同、確認済みのプラス（positive_verified）が 1 件以上 | 4：fb_morpho_hold_arb 6.52 ドル・fb_morpho_hold_base 3.88・fb_liq_moonwell_base 0.05・fb_liq_moonwell_split_base 0.02 |

調べただけで終わった回の比率は、今回も数えていない。

## 3. 直したこと：中継が混雑の断りを bot に返していた（P129）
- 訂正：前回の日報の「live_health problems 0」は 20:30 版までの値。20:45 版は ok=false・2 件（どちらも liq_flash_l2 の Ethereum）。
- 仮説：公開ノード（zan）の「cu limit exceeded; Request too fast per second」は番号が 429・-32005 でないため、中継が混雑と見分けられず、別の提供元へ回さずに返していた。返ってきた番号そのものは記録に無く、未確認。
- 測定（前、20:30 → 20:45 版の差）：

| 本番 liq_flash_l2 | ブロック | エラー |
|---|---|---|
| ethereum | 73 | 10 |
| ethereum@spark_ethereum | 73 | 6 |
| ethereum@ethereum_lido | 73 | 25 |

- 変更：`quantdesk/agentdesk/rpc_relay.py` に RATE_ERR・is_rate_error。文面が混雑なら rate_limited として休ませ、別の提供元へ回す。契約の取り消し（revert・code 3）は今までどおり返す。tests/test_relay_rate_text.py を追加。テストは 108 ファイルで 1,077 通過・149 skip・失敗 0。
- 結論：サーバーでの効果はまだ測っていない。中継の再起動の後、Ethereum の 3 市場のエラーが 15 分で 2 件以下・live_health に rpc_errors が出なければ閉じる。

## 4. 中継の詰まり（relay_health 20:45）
前回と同じ版。続いた回数は最大 2 で、4 以上は無い。

## 次の一手
- **次の meta へ**：P129 を中継の再起動の後の 2 版で測る。P124・P126 も 1 時間以上たった値で測る。
- **live-ops・earner へ**：前回の指示のまま（P126 の 15 分 1,500、aave2_ethereum）。morpho_ethereum は fb_liq_morpho_eth ができたので、earner は重ねて作らない。
- **paper-judge へ**：fb_liq_morpho_eth は 7 日で合計 5 ドルに届かなければ止める（ノートの基準）。
- **オーナーへ**：新しいお願いは無し。
