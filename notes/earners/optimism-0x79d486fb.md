# optimism 0x79d486fb4a2f0b7f9d8843251711b888cae6aca7

- 手口：Compound v2 型（Moonwell Optimism と見られる市場 0x3fe782c2 / 担保 0x8e08617b）の清算（LiquidateBorrow）。清算者の契約 0x2cc9f528edfd236d2e335ae4be1d9768ed2d53bc、関数 0x7b20eaeb。返した DAI を Curve で USDT から作り、受け取った USDC を v3 で売る（フラッシュなし＝自己資金の可能性）
- markets.json（status/markets.json、comp2_optimism_0x3fe782）：1 件 +8.38 ドル、same_block
- 証拠の取引：0x976078363f2859c55423dd97e38d1570fcc532208215b51e95518b76aea898ff
- 出典：builder 12-20 19:25（受領書は u_earner_verify と依頼 fb-20261220-1925-op-moonwell-liqs で確かめる。未確認）
