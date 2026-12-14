# ds_liq_paper_emerging（DeepSeek 作り手、2026-12-14 09:55 JST、new_unit）

## なぜ
notes/earners の清算人（mode 0x96fc3ca1…）が Aave 型プールの LiquidationCall を繰り返して利益を出しているのをまね、まだ paper の清算市場が無い新興チェーン（linea・zksync・metis・mode・scroll）へ同じ手口を広げる。既存の liq_paper_aave は市場を名指しで監視する形なので、こちらは Borrow ログからプールと借り手を自分で見つける形にして重ならないようにする。

## まねる相手（根拠）
notes/earners/mode-0x96fc3ca1.md：送信者 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80 が呼び出し先 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8 経由で Aave 型プールの liquidationCall（LiquidationCall ログ）を 24h に 4 回、実測ガスを引いてもプラスで回している

## 試運転の結果
```
{"errors": 2, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chains": {"linea": {"from": 32888892, "to": 32889292, "borrow_logs": 1, "liq_logs": 0, "watch": 1, "checked": 1, "hf_below_1": 0}, "zksync": {"from": 73355246, "to": 73355646, "borrow_logs": 0, "liq_logs": 0, "watch": 0, "checked": 0, "hf_below_1": 0}}, "gas_gwei": {"linea": 0.2, "zksync": 0.04525}, "eth_usd": 1476.16, "races": {"won": 0, "lost": 0, "unknown": 0}, "opportunities_detail": [], "note": "\u65b0\u8208\u30c1\u30a7\u

```

# ds_liq_paper_emerging 仮説・測定・結論の見込み

## 仮説
notes/earners/mode-0x96fc3ca1.md の清算人（送信者 0x96fc3ca1…、契約 0x04c3f4c9… 経由で liquidationCall）は、
新興チェーンでも清算の相手が少ないために、小さいながら繰り返しプラスを出している。
同じ手口を、まだ paper の清算市場が無い linea・zksync・metis・mode・scroll に広げれば、
1 件 0.02〜1 ドル（live/limits の 1 回 0.50 ドル以内）の機会が拾えるはず。

## 測定方法（すべて実測値）
- 機会 = 直近 400 ブロックの Borrow ログ（topic0 のみ）で見つけた借り手のうち getUserAccountData の HF<1 のもの。
- 純益 = min(債務×50%, 担保/ボーナス)×(ボーナス−1) − 売却コスト(30bps) − ガス(500k gas × eth_gasPrice × ETH価格)。
- ボーナスは pool.getConfiguration(担保資産) の bits 32..47（資産ごとの実測）。
- 価格は coins.llama.fi、ガスは各チェーンの eth_gasPrice の実測。取れないトークンは数えない（＝利益は下限）。
- 速さ: 検出ブロック(detect_block)と、同じ user の LiquidationCall の winner_block を比べ、後なら won、同じ以前なら lost。
- 同じ借り手は 1 時間 1 回だけ数える（機会の水増しを防ぐ）。送信・署名・割り込みはしない。

## 前後で比べる指標
- 変更前: 新規（この 5 チェーンに paper の清算単位は無い）。
- 変更後: opportunities / positive / est_net_usd / races.won / errors を初回 3 実行で見る。
- 良い印: opportunities>0 かつ positive>0、races.won が 1 以上、net_usd の最大が 0.02 ドル以上。
- 悪い印: 5 実行すべて borrow_logs=0、または errors>20 が続く。

## 結論の見込み（先に書いておく）
- 新興チェーンは TVL が小さく HF<1 が長時間放置されやすいので、機会は出るが 1 件の金額は小さい（0.01〜0.1 ドル）と予想。
- 売却コストは Quoter ではなく 30bps 固定で引いている（この 5 チェーンに汎用 Quoter の住所をまだ確認していないため）。
  実際のスリッページが 30bps を超える資産では過大評価になるので、機会が出たら次の回で Quoter（または DEX の実測 Swap ログ）に置き換える。
- races は won/lost が付くまでに数時間かかる見込み。won が付かない場合は「検出が遅い（900 秒間隔）」か「清算人が速い」かを切り分ける。

