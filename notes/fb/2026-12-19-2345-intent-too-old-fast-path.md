# 直し：遅い回の依頼は、送る係に見える前に古くなって捨てられていた（fb_liq_moonwell_split_base。12-19 23:45 JST、作り手 builder-pc）

## 仮説
fb_liq_moonwell_split_base（本番の契約 0x1b00e4d8…、Base）は、本番の契約への eth_call まで通った依頼を出しているのに、送る係が 1 本も送っていない。
理由は依頼の年齢：送る係（live/ai_live.py）は成績表の last_ok から 90 秒（INTENT_MAX_AGE）を超えた単位の依頼を、記録を残さずに飛ばす。
runner は last_ok に**回の始まり**の時刻を入れ、成績表のファイルは **60 秒に 1 回**しか書かない（runner/runner.py の `sb["last_ok"] = int(t0)`・`now - last_scan > 60`）。
1 回 68〜79 秒かかるこの単位の依頼は、ファイルに出た時点で 68〜139 秒たっている。

## 測定（サーバーの値。私は RPC を呼んでいない）
- wiki 23:02 JST 版 status/runner_ds.scoreboard.json：updated 1797688784、fb_liq_moonwell_split_base の last_ok 1797688687・sec 68.56 ＝ **書き出しの時点で 97 秒**（＞ 90）。
- wiki 23:14 JST 版：runs 242・positive_verified 4。最新の回の候補は借り手 0xb641c79a…（借入 mUSDC・担保 0xf877acaf）、試算の利益 0.041219 ドル、
  `live_dry: ok`・`live_profit_usd` 0.041237（本番の契約の戻り値。試算との差 0.00002 ドル）、ガス 1,328,205、`intent_held: repeat`
  ＝ 前の回に同じ依頼を出していて、10 分の出し直し待ちに入っている。
- status/pnl.json（23:15 JST）：ai_live の sent 0。status/ai_live_exec.json（23:02・23:18 JST）：sent []・skipped {}（古い依頼は skipped にも出ない作り）。
- RPC の答え fb-20261219-2255-moonwell-split-live-check（answered 23:00:45 JST、Base）：契約のコードあり（16 進 13,968 字）、owner() ＝ 0x721c2c3c…a1d3、
  morpho() ＝ 0xbbbbbbbb…ffcb、aavePool() ＝ 0xa238dd80…d1c5、wnative() ＝ 0x4200…0006（live.yaml の引数と同じ）。
  owner でない送り主の liquidateAfterSplit は 0x30cd7471（NotOwner）、owner からの道が空の呼び出しは 0xc4c321d1（BadRoute）＝ 入口 → split() → 清算の中まで届く。
  22:55 のノートの「未確認」は解けた。契約・番地・引数に問題は無い。

## 結論
依頼が送られないのは契約でも守りでもなく、依頼の年齢。1 回が 25 秒を超える単位の依頼は、ほぼ必ず 90 秒を超えてから送る係に見える
（回の長さ ＋ 書き出し待ち 0〜60 秒 ＋ 送る係の見回り 5 秒）。**runner・送る係の側（私が変えない場所）の話なので、Opus・meta への申し送り**：
last_ok を回の終わりにする／依頼に作った時刻を持たせる／依頼が出た回はすぐファイルを書く、のどれかで全部の単位が直る。
同じ形で送れない見込みの単位：fb_liq_aave2_poly_3f4a（本番の契約あり・sec 58.51）、fb_liq_hyperlend_hyperevm（sec 41.15）。

## 直し（この単位の中だけ）
- 遅い回（始めから FRESH_SEC 10 秒を過ぎてから見つけたプラス）は依頼を出さず、候補（借り手・市場・返済額・道・ガスの見積もり）を state の pending に置く（intent_held: next_run）。
- 次の回の頭（`fast_intents`）：pending を本番の契約への eth_call 1 回（owner → liquidateAfterSplit、minProfit 1）で確かめ直し、戻り値の利益を今のガスの値段・ETH の価格で
  ガス後プラス・送る係の勘定（margin）に通して依頼を出し、**その回は借り手の読みに行かずに終える**（RPC は 5 回ほど＝数秒）。
  minProfit は確かめ直した利益から作る（ガス代の 1.5 倍以上・利益は超えない）。通らなければ依頼は出さず、ふつうの回を続ける。240 秒より古い候補は捨てる。
- 速い回（10 秒以内）に見つけたものは今までどおりその回に出し、その回の試算は始めから 20 秒で打ち切る（20 ＋ 60 ＋ 5 ＜ 90）。
- 出した依頼は今までどおり 10 分は出し直さない。送る係の守り（直前の eth_call・閉じ込めの確認・1 回と 1 日の上限・停止スイッチ）は変えていない。
- テスト 2 本（遅い回は置くだけ → 次の回の頭で出して読みに行かない → その次は出し直さない／確かめ直しが通らなければふつうの回に戻る・古い候補は捨てる）。

## 前後で比べる指標
- 前：依頼が見えた時点の年齢 97 秒（sec 68.56 の回）。ai_live の sent 0（positive_verified 4・live_dry ok 1）。
- 後で見る：成績表の `fast_path`・その回の `sec`（数秒のはず）・`intents`、status/ai_live_exec.json の sent（tx・status・gas_usd）と skipped の理由、status/pnl.json の ai_live.sent。
- 見込み（未確認）：いまの候補は 1 回 +0.009〜+0.02 ドル（利益 0.041 − ガス）。小さいが、本番の契約で初めての送信になり、道具立てが端から端まで通るかが分かる。

## 追記（同じ回）：fb_liq_aave2_poly_3f4a にも同じ直し
- 測定（wiki 23:14 JST 版）：runs 341・sec 58.51（scan 11.21＋accounts 19.24＋試算）＝ 依頼を出しても、見える時点で 58〜118 秒。本番の契約は 12-19 22:45 にデプロイ済み（0x9009cbd0…）。機会はまだ 0（残っている借り手は塵：dust_skipped 40）。
- 直し：遅い回（始めから 10 秒より後）のプラスは pending に置き（intent_held: next_run）、次の回の頭で同じ取引（仮の置き場所の契約への eth_call 1 回・今の価格とガスの値段）を確かめ直して依頼を出し、読みに行かずに終える。
  取り消しなら依頼は出さずふつうの回を続ける。テストは test_slow_reading_does_not_starve_the_simulation に足した。
- 次に見る数字：成績表の fast_path・intents・intent_held（next_run・recheck:*）、ai_live_exec.json の sent。
- 触っていない：fb_liq_hyperlend_hyperevm（sec 41.15、hyperevm は本番の表に無い）ほか。runner・送る係の側が直れば、この回り道は要らなくなる。
