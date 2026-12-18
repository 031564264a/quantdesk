# 提案：Moonwell（Base）で押収した mToken を持ち続ける清算（オーナーの判断が要る）

profit-fix 2026-12-18 16:30。コードは変えていない（自己資金を使うため）。

- まねる相手：Base の 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c（u_liq_missed 24h、comp2_base_0x628ff6 で +28.69 ドル、フラッシュも交換も無い＝liquidateBorrow を自分の USDC で呼び、押収した mToken を持つ）。
- 理由：Moonwell の担保の市場（mcbBTC 0xf877acaf など）は現金不足で引き出せず、フラッシュ型（fb_liq_moonwell_base）は返済が塵になる。持つ形なら現金不足に関係なく取れる。
- paper の裏付け：fb_moonwell_hold_base（model_only 514 回、返済 10 ドルあたり純益 約 0.64 ドル、押収した mToken はオラクル価格で評価＝売値ではない）。
- 費用：Base の USDC を 10〜20 ドル（morpho_hold_base と同じ「損失は合計 10 ドルまで」の承認ファイルの形）。ガスは 1 回 約 0.03 ドル。
- 危険：押収した mcbBTC が長く引き出せない（現金が戻るまで換金できない）。cbBTC の値下がり。
- 測り方：1 週間の押収額（オラクル）・引き出せた額・ガス代。引き出せたドル − 返済 − ガス がプラスか。
- やるなら：オーナーが live/start_request.json の形で承認（AI は承認ファイル・limits に触らない）。
