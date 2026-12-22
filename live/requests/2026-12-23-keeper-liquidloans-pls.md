# fb_keeper_liquidloans_pls を審査済みに載せた記録（12-23 09:00 paper-judge）

2026-12-23 09:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:22b7fedcac5a683c5130f0ceaef435ddc9d50a7f273cd0bb0518c0e697af8523）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（割れた Vault が 0 個）。liquidate・rescue は owner だけ。呼び戻しの関数は無い。清算先と売り場は constructor で固定。WPLS が minOut 未満か 0 は全体を取り消し。元手も借入も無く、報酬は全部 WPLS で同じ取引の中で owner へ。delegatecall なし。constructor の番地はサーバーの RPC で確かめた（status/rpc_answers/judge-20261223-0800-cash-pls.json）：売り場の token0 は USDL・token1 は WPLS（18 桁）、VaultManager のコードに batchLiquidateVaults がある。PulseChain の残高が 0 なので、オーナーが PLS を入れるまでデプロイされない。開くまで PLS の値下がりが約 35% 要る

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
