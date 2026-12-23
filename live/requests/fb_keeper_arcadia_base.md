# fb_keeper_arcadia_base を審査済みに載せた記録（12-23 15:00 paper-judge）

2026-12-23 15:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:720acb78533f591dd3b03438849cfbcf121b30b77b3809da6347e6b983f0d962）。14:00 に同じ役が、コールバックに実行中の印（active）を足した版を読み直した。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（184 回、割れた口座 0）。run・sweep・rescue は owner だけ。借りも元手も無く、清算の契約・貸し手のプール 3 つ・売り場は constructor で固定。uniswapV3SwapCallback は決めた売り場から売っている間（active）だけで、払うのは cbBTC だけ。報酬は同じ取引の中で owner へ USDC か WETH で届き、cbBTC は全部 USDC に売る（売り残しは取り消し）。owner に届いた額が minOut 未満・0 なら全体を取り消し。minOut はガス代の 1.5 倍。delegatecall なし。弱いところ：minOut は試算の額に近づけていないので、先に一部を取られると少ない報酬でも通る（ガス代の 1.5 倍は残る）。口座を違うプールの番号で渡すと、その報酬は貸し手のプールに預かり分として残る（単位は同じプールの口座だけをまとめる。戻す sweep は owner だけで、送る係からは呼べない）。静的検査と手元のチェーン（anvil）のテストは通った。12-05 の再現（作った役の測定）は動かし直していない。始めの半分は約 2 秒で取られる

- チェーン：Base。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
