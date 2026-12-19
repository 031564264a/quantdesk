# base 0x0b1fa504a05093060a6214aed75a57aff27ae698

- 何をしているか：Morpho Blue（Base、0xBBBB…FFCb）の清算。Morpho のフラッシュで借り、受け取った担保を Uniswap v4（PoolManager 0x498581ff718922c3f8e6a244956af099b2652b2b）で売る。関数 0x9e5faafc。
- 数字（wiki status/markets.json 12-19 18:16 JST 版の morpho_base の routes：この相手は 3 件・Morpho のフラッシュ 6 回・v4 のプール。成績表 fb_morpho_hold_base の top_liquidators では 8 件で 1 位）。
- 遅い清算：fb_morpho_hold_base の won_examples で、借り手 0x176f97be…・0x6e99bdef… を単位はブロック 71,472,933 から清算できると見ていて、この相手が 72,059,365（約 32 時間あと）に 1 取引で 2 人とも取った。競争相手がいない形。
- 証拠の取引：0x60584cf6a79d463984a9a3f87fd4f5155389e1474ae83495e51b78fb1424003a
- 受領書での純益・換金の道（v4 のどのプールか）：未確認（u_earner_verify と RPC の依頼 fb-20261219-1835-morpho-base-v4-seller の答え待ち）。
- quantdesk との差：本番 liq_morpho_base と fb_morpho_hold_base・fb_liq_morpho_arb は Uniswap v3 でしか売らない（fb_morpho_hold_base の not_sellable 5,672 回・sell_short 975 回）。v4 で売る形の単位はまだ無い。
