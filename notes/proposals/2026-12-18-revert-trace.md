# 提案：本番の試算失敗（sim_revert）を trace で中身まで分類する（researcher 12-18 14:10）

## 仮説
本番 3 本（liq_flash_l2・liq_morpho_base）は「機会が見えていない」より「見えた機会の試算がすべて失敗する」で止まっている。
失敗の中身（どの呼び出しの、どの条件で落ちたか）が見えないので、直し手が推測で直している。trace を取る道具を足せば、直す対象が決まり sim_ok が上がる。

## 測定（wiki status/*.json、12-18 13:59 JST 時点。サーバーの記録の写し）
| bot | 試算 | sim_ok | sim_positive | 中身の分からない失敗 |
|---|---|---|---|---|
| liq_flash_l2 send・Polygon | sim_revert 29,300 | 0 | 0 | full:nodata 26,075（89%：返り値が空で理由不明） |
| liq_flash_l2 send・Arbitrum | sim_revert 17,390 | 0 | 0 | （種類別は未集計） |
| liq_flash_l2 dryrun・Polygon/Arbitrum | 19,089 / 35,135 | 0 | 0 | full:nodata 14,828 |
| liq_morpho_base send | sim_revert 194,026 | 34 | 0 | Panic 0x4e487b71 計 86,772、生 "execution reverted" 計 65,440、独自エラー 0xba0e3cc3 28,722・0xc4c321d1 4,242 |
- 他人は取れている：liq_morpho_base は他人の清算を 226 件見た（うち見張り内 91、見張り外 135）。機会はあるのに自分は 0。
- Polygon の失敗は 1 人（0x3360b1…、負債 603 USDT・担保 8,194 ドル）の繰り返しが大半（revert_samples）。
- 取れなかった記録：上の通り sim_positive は全 bot・全チェーン 0、sent 0。

### RPC での確かめ（この回）
- クラウドの作業場からは公開 RPC（mainnet.base.org）が中継の許可外で 403。eth_getBlockByNumber・eth_call による再現は**未確認**。上の数字はサーバーの stats の写し。
- 副産物：live_liq_morpho_base.send.tail.jsonl の block と t から Base は 5.0 ブロック/秒（ブロック 71,803,484→71,897,621 を 18,827 秒）。live/bots/liq_flash_l2/bot.py の Base の block_sec 2.0は古い可能性（**未確認**、live-ops へ）。

## 足す道具と費用
| 案 | 費用 | 得られるもの |
|---|---|---|
| A. anvil（Foundry）で直前ブロックをフォークし、失敗サンプルを `cast call --trace` で再生 | 0 ドル（anvil は作り手が既にテストで使用。フォークは eth_getStorageAt 等を research レーンで数百回/件） | 落ちた呼び出し・revert 理由・Panic の種類（0x11 桁あふれ／0x12 0 除算など）。nodata が「どの契約のどの行か」 |
| B. Alchemy の debug_traceCall（A が遅い・フォークが取れないチェーン用） | 1 回 40 CU（Alchemy CU 表、12-17 取得の写し。2024-10 のブログでは 170 CU。高い方で見積もる）。1 日 種類ごと 50 件×10 種類＝500 回×170 CU＝8.5 万 CU/日＝月 255 万 CU → 月 3,000 万 CU の無料枠内、PAYG でも約 1.3 ドル/月 | A と同じ。対応チェーンは要確認（Arbitrum は arbtrace_*、Polygon は表に debug_ 無し） |
| C. Tenderly Simulation API | Free は API 無し、有料は要見積もり | 見やすいが費用が読めない → 今は採らない |
→ A を先に。お金は要らない。B は無料枠内で足りる見込み。

出典：https://www.alchemy.com/docs/reference/compute-unit-costs 、https://www.alchemy.com/blog/debug-trace-now-3x-cheaper 、https://tenderly.co/pricing 、Alchemy PAYG 単価は notes/proposals/2026-12-18-hypersync.md の出典

## 期待効果
- 失敗のうち「理由不明」の割合：Polygon 89%・Morpho 約 34%（生 revert）→ 0% 近く（全サンプルに理由が付く）
- 理由が分かった種類から順に直し、sim_ok 0（flash_l2）／34（morpho）→ 上がる。sim_positive が 1 件でも出れば送信の検討に入れる。金額の期待値は今は出せない（他人が取った 226 件の利益を受領書で測るのは scout の仕事）

## 測り方（前後比較）
- 前：上の表。後：trace 分類を入れて 3 日後の revert_by_kind の「理由不明」割合、sim_ok、sim_positive
- 道具は research 側の一回きりのスクリプト（tools/ に置く想定。本番 bot・中継は変えない）。本番 bot の修正は live-ops／Opus が別に行う

## やめる条件
- A で 1 日たっても 10 件中 7 件以上の trace が取れない（フォーク元の RPC が断る）→ B に切り替え
- 分類して直しても 7 日で sim_ok が増えない → この道具の効果なしと記録して打ち切り

## ついでに見つけたこと（道具ではなく設定。担当へ）
- liq_flash_l2 の本番（send）は The Graph の鍵が渡っておらず（graph=no_key:unset）、借り手が Base 411・Polygon 1,028・Arbitrum 1,096。鍵のある dryrun は 60,846・43,683・70,347（本番の見張りは全体の 0.7〜2.4%）。ただし dryrun も sim_ok 0 なので、今は鍵より上の試算失敗が先。既知（problems P24、本番の再起動はオーナー／auto_release）。
- liq_morpho_base は他人の清算の 60%（135/226）が見張り外のまま（P47）。WATCH_PAGES=5 で 5,170 件に頭打ち。

## オーナーにお願いすること
- なし（A は費用 0。B を使うときも Alchemy の無料枠内の見込み）
