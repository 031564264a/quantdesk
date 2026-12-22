# fb_liq_morpho_flr を審査済みに載せた記録（12-23 04:00 paper-judge）

2026-12-23 04:00 paper-judge（Opus 5.6、作った役とは別）が live/Contract.sol を最後まで読んだ（sha256:4cad238d88a9bf47856c5dba67b0561cd4d42d52cba0d2e782670ffa33eefcbb）。liquidate・rescue は owner だけ。onMorphoLiquidate は Morpho から実行中だけ、プールの 3 つのコールバックは、いま呼んでいるプールから実行中だけ。換金不足（SwapShort）・利益不足（NotEnoughProfit）・利益の替え残しは取り消し。利益は同じ取引で WFLR に替えて owner へ。delegatecall・任意の宛先は無い。担保の売り残しは契約では取り消さないが、送る直前の確かめ（CASH 以外が増えたら送らない）で止まる。CASH の WFLR（18 桁）・USDC.e（6 桁）の symbol・decimals は依頼 judge-20261223-0300-cash-flr の答えで確かめた。Flare の残高は 0 なので入金までデプロイされない。paper のプラスはまだ 0 回。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。上限は live/limits.yaml のまま（変えていない）。
- デプロイと送信は live/ai_live.py だけが行う。次の回に status/ai_live.json・ai_live_sent.json で確かめる。
