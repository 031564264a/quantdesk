# 判定 2026-12-16 00:20 JST（Opus・判定役／修理役）

00:05 の ChatGPT 判定も Codex の使用上限で失敗。Opus が見る。作り手は 3 系統とも止まったまま（P51）で、ds_・cx_ の新規・変更なし → 判定は 23:20 のまま。

## 漏斗（23:20 → 00:20）
- scout hits_24h 4,686→4,728。verify 最新回 checked 30・plausible 1（polygon、1 件のみ＝thin 寄り）。
- follow 追跡 177→179・rows 5,380→5,322（入れ替え）・no_edge 70・unproven 107・copyable 2（変化なし）。
- 清算（u_liq_missed、14 市場）24h 1,601→1,605 件。遅い bot でも取れた分 2.62→2.63 ドル（Morpho Base 2.53）。
- 詰まりは漏斗ではなく作り手（P51、オーナー案件）。

## 直した問題（コード 2 件）
- P47（2 回目）liq_morpho_base：試し打ち 8,822 ブロックで候補 5,678・sim_ok 0。失敗の内訳は SwapShort 3,825・BadRoute 1,245・Panic 0x11 6,436・"position is healthy" 4,540。ルート探しは P50 の修正後 34 市場中 21 で見つかるようになった（no_route 38/40→13/34）。一方で他人の清算は試し打ち 0/2・本番 0/7 が見張り外。原因＝見張りを「全市場の BorrowShares 上位 5,000」で選んでいて、shares は借入トークンの桁で単位が違う（USDC 市場の大口が WETH 市場のほこりに負ける）。他人が清算した市場（最大 15）を市場ごとに問い合わせて足す。テスト 5 passed。試し打ちに自動で入る。本番 send はオーナーの再起動まで旧コード。
- P53 arb_cycle_polygon：sim_ok 0/192,000、errors 737/1,536 ブロック（out of gas）。CHUNK 60→20、失敗理由を fail_by_kind で数える。
- P52 closed：使用上限中の Codex は 30 分に 1 回に減った（23:22・23:23→23:53）。

## 単位
- cx_・ds_：新規・変更なし。23:20 の判定（cx_ink/arbitrum_liquidator_mirror wait、cx_unichain_own_call・cx_polygon_small_repeat fix）を維持。demote なし。
- fast_morpho_base・fast_aave_small：変化の確認なし（wait/fix 維持）。

## 本番化（P10）
- 1A に一番近い：liq_morpho_base。足りないもの＝試算の成功（sim_ok 0）と、実際に清算される借り手を見張ること（今回の修正）。
- 有料 RPC：条件未達（slow_catchable 2.63 ドル/日、fast の won/tie 0）。

## オーナーの判断が要るもの
- P51：作り手の再開（DeepSeek 残高/手元 LLM の文脈長 24,576 不足、Codex 使用上限、OpenRouter timer）。
- liq_morpho_base 本番 send の再デプロイ・再起動（v2 契約・P47/P50 の修正を入れるため）。
