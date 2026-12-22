# fb_liq_hyperlend_alg_hyperevm を審査済みに載せた記録（12-23 06:00 paper-judge）

2026-12-23 06:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:b3f23341426dd11872ea41b61515e4dfb44db23e311105ba4d200305b5410d4c）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（割れた借り手が 0 人）。確認済みの fb_liq_aavefork_arb の契約（sha256 3b136a32…。fb_liq_hyperlend_hyperevm と同じ）と diff を取り、差は algebraSwapCallback の 1 つだけ。中身は uniswapV3SwapCallback と同じで、いま呼んでいるプールからだけ・実行中だけ・渡すと決めたトークンだけを払う。liquidate・rescue は owner だけ、実行中の印、利益不足（NotEnoughProfit）と換金不足（SwapShort）は取り消し、残高は同じ取引で owner へ。delegatecall なし。重なり：fb_liq_hyperlend_hyperevm と同じ借り手を見るが、ONLY_BETTER = True の間は手取りが 0.05 ドル以上多いときだけ依頼を出す。本物のプールでの試算の表は作った役の測定で、動かし直していない

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：デプロイを確かめたら、fb_liq_hyperlend_hyperevm に DISABLED を置き、同じコミットでこの単位の ONLY_BETTER を False にする（片方だけだと機会を落とすか重なる）。
