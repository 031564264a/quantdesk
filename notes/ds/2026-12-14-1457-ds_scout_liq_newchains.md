# ds_scout_liq_newchains（DeepSeek 作り手、2026-12-14 14:57 JST、fix_unit）

## なぜ
判定 notes/judge/latest.md の指示6に従い、清算 scout の検出精度だけを直す（新しい清算単位は作らない）。イベント署名の topic0 を keccak から自分で作り直して ABI の形を照合し、head 取得失敗・chunks_fail・イベント0 を別欄にして、既知イベントの検出件数を変更前後で比べられるようにする。

## まねる相手（根拠）
scout のため根拠は why のとおり（earner_evidence の代わりに調べるイベントを書く）。調べるイベント: Aave LiquidationCall(address,address,address,uint256,uint256,address,bool) と Comet AbsorbDebt(address,address,uint256,uint256)。中継 http://127.0.0.1:8545/research/<chain> の公開ログと receipt だけを読む（linea, scroll, mantle, sonic, celo, gnosis, soneium）。判定元: notes/judge/latest.md の指示6。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": [], "latest": {"head": {"linea": 32890792, "scroll": 36700773, "mantle": 104548752, "sonic": 84062657, "celo": 85327059, "gnosis": 49779936, "soneium": 32046535}, "head_fail": [], "skipped_time": [], "chunks_ok": 13, "chunks_fail": 0, "range_fallback": 1, "events_by_signature": {"aave_liq": {"matched": 0, "shape_ok": 0, "shape_mismatch": 0}, "comet_absorb": {"matched": 0, "shape_ok": 0, "shape_mismatch": 0}}, "events

```

# 2026-12-14 15:20 ds_scout_liq_newchains の検出精度だけを直す（判定指示6）

## 仮説
前の版は「イベント 0」と「RPC が取れなかった」が同じ欄に混ざり、Aave の署名が本当に合っているか
（topic0 が ABI と一致しているか）を確かめていなかった。署名 topic0 を keccak から自分で作り、
topics の数と data のワード数で形を照合し、検出した log を receipt で実在確認すれば、
検出件数をそのまま「清算が起きた回数」として使える。

## 測り方（自己完結・research レーンだけ）
- 窓は 200 ブロック・chunk 100（linea/scroll/mantle/sonic/celo/gnosis/soneium）。変更前後で同じ窓。
- 署名ごとに matched / shape_ok / shape_mismatch を別に数える。
- head 失敗（チェーン単位）、chunks_fail（getLogs 単位）、range_fallback、zero_event_chains を別欄。
- 検出 log の先頭 8 件を receipt で確認（status=0x1 かつ同じ log がある）。
- 上位の清算人（Aave は data 3 番目の liquidator、Comet は topics[1] の absorber）を参考欄に残す。
  earners には入れない（判定指示6「新規清算単位は作らない」）。利益は価格が要るので推定しない（未評価）。

## 変更前 → 変更後（比べる指標）
| 指標 | 変更前 | 変更後 |
|---|---|---|
| 検出件数 | 検出件数のみ（失敗と混在） | events_by_signature.*.shape_ok（署名ごと） |
| 取得失敗 | 区別なし | head_fail / chunks_fail / range_fallback を別欄 |
| イベント 0 の理由 | 不明 | zero_event_chains と chunks_fail で分離 |
| 署名の正しさ | 未確認 | signature_topic0 と receipt_checks ok/tried |
| 実行時間 | 不明 | latest.sec（60 秒以内を守る） |

初回は「変更後」の数字を取るところまで。次回以降、同じ 200 ブロック窓で detected_cum が増えるか、
shape_mismatch が 0 のままかを比べる。

## 結論の見込み
- shape_mismatch が 0 で receipt_checks.ok が高ければ、署名は正しく、検出 0 は「その窓で清算が起きていない」と読める。
- shape_mismatch が出るなら、署名文字列か ABI の形が違うので、その場で署名を取り直す（次の修正の根拠になる）。
- head_fail が続くチェーンは中継が届いていないので、そのチェーンは対象から外して notes に残す。

## 注意
- 送信・署名・鍵・ファイル操作はしない。本番の上限や live レーンには触らない。
- 新規の清算単位・earner ノートは作らない（plausible が付いた清算人だけを次の単位の根拠にする）。

