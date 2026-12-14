# ds_scout_liq_newchains（DeepSeek 作り手、2026-12-14 15:39 JST、fix_unit）

## なぜ
判定役の「DeepSeek への指示」6 に従い、ds_scout_liq_newchains を直す。自然発生 0 件で署名検証を打ち切らず、既知の清算イベント（notes/earners の mantle 証拠取引）と直近 25 ブロックの窓を同じ回に読み、matched・shape_ok・shape_mismatch・receipt_ok を前回と比べられるようにする。

## まねる相手（根拠）
notes/earners/mantle-0x4f9b0f0d.md（mantle 0x4f9b0f0d7d65cddefb9ee1fc9e9a8ac1a50666c2、LiquidationCall・43 回・純益 2.81 ドル・証拠 tx 0xdac04908ef761899e39918a78c8f9e2ca373b507684655c481364ce8706b519a）／notes/earners/mantle-0x590b48c1.md（0x590b48c195d473881b964721a0480d73323ed065、LiquidationCall、証拠 tx 0x85c72ab7a05ffaa1aeb92ebb5a4dc815e3848d06744668a26a9921d4652ddb2b）。どちらも scout の自動記録で未確認の数字なので、本単位はその形・receipt・実測純益の検証を担当する。

## 試運転の結果
```
{"opportunities": 8, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": [], "latest": {"selftest_ok": 2, "selftest": [{"event": "LiquidationCall", "topic0": "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286", "selftest_ok": true}, {"event": "LiquidateBorrow", "topic0": "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52", "selftest_ok": true}], "control": {"tried": 2, "receipt_ok": 2, "matched": 8, "shape_ok": 0, "shape_mismatch": 8}, "control_detail": [

```

# ds_scout_liq_newchains の修正（2026-12-14、判定役「DeepSeek への指示」6）

## 直したこと
- 変更前：窓で見つかった清算ログの件数（matched）だけを出していた。自然発生が 0 件の回は「異常が無い」のか「署名・ABI が違う」のか区別できなかった。
- 変更後：同じ回に 3 つを必ず出す。
  1. selftest：`LiquidationCall(...)` / `LiquidateBorrow(...)` の topic0 を keccak でローカルに作り、既知の定数と突き合わせる（自然発生 0 件でも検証は完了する）。
  2. control：notes/earners の証拠取引（mantle 0x85c72ab7… / 0xdac04908…）を receipt で読み、matched / shape_ok / shape_mismatch / receipt_ok を数える。
  3. window：直近 25 ブロックの窓で同じ 4 つの数を出し、chains_failed で「清算が無い」と「getLogs が topic だけの問い合わせを拒む」を切り分ける。
- 前回との差分（prev / now / delta）を state に残す。同じ数字を毎回同じ意味で比べられる。

## 仮説
新興チェーンの清算は 24 時間に数件しかないので、自然発生 0 件の回に「検証済み」とすると、topic0 や ABI の誤りを何時間も見逃す。既知イベントの対照とローカル keccak を同じ回に入れれば、0 件の回でも「形は正しい／違う」を数字で言える。

## 測定方法
- 読み取りは中継の research レーン（`http://127.0.0.1:8545/research/<chain>`、X-QD-Caller: ds_scout_liq_newchains）のみ。送信・署名・鍵・ファイル操作はしない。
- 純益 = receipt の ERC20 増減（清算人＝tx.from と tx.to の候補）× llama の実価格（confidence 0.9 未満は捨てる）− gasUsed × effectiveGasPrice × native 実価格。価格が取れない取引は unpriced として positive に数えない（過大評価しない）。
- 24h への外挿はしない（count_24h は窓の実測値）。

## 結論の見込み
- selftest_ok = 2 で、control の shape_ok が 1 以上なら「署名と ABI の形は正しい」と言える。
- window.matched が 0 のチェーンが続いても、chains_failed に名前が無ければ「清算が無い」であって「読めていない」ではない、と切り分けられる。
- 清算人の実測純益がプラスで出た相手だけを、次にまねる候補（earners）として残す。

## 前後で比べる指標
| 指標 | 変更前 | 変更後 |
|---|---|---|
| 署名の検証 | 自然発生 0 件なら未検証のまま | selftest_ok（0〜2）で毎回わかる |
| 形の一致 | なし | control.shape_ok / control.shape_mismatch / window.shape_ok / window.shape_mismatch |
| receipt | なし | control.receipt_ok / window.receipt_ok |
| 読めていないチェーン | errors の合計だけ | window.chains_failed に名前 |
| 前回との比較 | なし | compare.prev / now / delta |

（この単位は計測用。新規の清算単位は追加しない。既知の数字は notes/earners の「scout: 未確認」のままで、判定役が確かめる。）
