# fb_liq_surge_arb：Arbitrum の Surge 型プールの清算（12-20 00:30 JST、作り手 builder-pc）

実資金なし・送信なし・鍵なし。私は RPC を呼んでいない（サーバーが中継で取った答えだけ）。paper のみ・本番用の契約なし・依頼なし。

## 仮説
台帳（event_ledger の silo_or_firm）に 24 時間で 1 件ずつ出た Arbitrum の清算 4 契約は、同じ型の小さな貸し借りプールで、
清算者は 1 取引で「貸す通貨を用立てる → 清算 → 担保を全部売る」をしてプラスを残している。写せる。

## 測定（RPC の答え。私は読んだだけ）
- `fb-20261219-2310-arbitrum-new-liq-logs`（answered 12-19 23:15:29 JST、research、arbitrum）：2 契約のログ各 1 本。
  topic0 0xf3fa0eaee8f258c23b013654df25d1527f98a5c7ccd5e951dd77caca400ef972 は手元の keccak で
  `Liquidate(address,address,uint256,uint256)` と一致。topics は 3 つ（借り手・呼び手）、data は 2 語（返した額・受け取った担保）。
  topics[2] が清算者の契約（取引の宛先）と同じ ＝ (user, caller) の並び。
- `fb-20261219-2345-arbitrum-silo-like-txs`（answered 12-19 23:45:39 JST）：
  - name() は「Surge A9 Pool」（0x027e578ab1886e1fdb8922be6df9cbf48e0a7ef6、symbol A9）と「Surge A94 Pool」（0x61c7c9ea51a7a535d807692e14c0b9c84bcf52ff、symbol A94）。asset() は無い。
  - 取引 0x0ff4773527e0cf0104d02a44ea06c477e9a4370396ca57a868a6caf84e785802（ブロック 534,651,920、成功、ガス 389,513・0.00000779 ETH ≒ 0.012 ドル）：
    送り主 0xdda9128988bfba5fe415850e7de7902a8944d918 → 契約 0x1fa4431bc113d308bee1d46b0e98cb805fb48c13（関数 0x374f435d）。
    プールに USDT +6.985784・WETH −0.004614、0x641c00a8…c79d に WETH +0.004614・USDT −7.181959。
    差の USDT 0.196175 ＝ 送り主 +0.186075、0x9954afb6 +0.010081、契約 +0.000019。**純益 約 +0.17 ドル（送り主の分 − ガス）**。
  - 取引 0xb506b9b33ea461332185dd9ae7b73dfe4eee4ef89ba6e03075ee23812b0aeac7（ブロック 534,634,767、成功、ガス 387,545・0.00000892 ETH ≒ 0.014 ドル）：
    送り主 0xfe836081738af7cc0b7c7e5edc5127a3f62602e1 → 契約 0xf68bf16aa0d86b3cd2f2da17f027e32d5d320de3（関数 0xf183befe）。
    プールに DAI +4.587504・WETH −0.003、0x31fa55e0…6001 に WETH +0.003・DAI −4.666337。差の DAI 0.078833 が契約に残る。**純益 約 +0.065 ドル**。
    （この送り主は fb_liq_aavefork_arb・fb_liq_aavefork_mantle_d9a4 でまねた相手と同じ。）
- 担保の値段との差：1 件目は 7.181959／6.985784 ＝ +2.8%、2 件目は 4.666337／4.587504 ＝ +1.7%。オラクルが無い型なので、
  「清算できる」と「得になる」は別（担保の市場の値段が借金より高いときだけ得）。
- 台帳（23:51 JST 版）：同じ署名の Arbitrum の契約は 0x027e578a・0x61c7c9ea・0x2f1d464b・0x58863574（各 24 時間に 1 件）と Silo v1 の 0xea996128（既存の単位）。

## 作ったもの
- `bots/fb_liq_surge_arb/`（unit.py・manifest.yaml）、`tests/test_fb_liq_surge_arb.py`（14 本。手組みの EVM の命令列はテストの中の小さな EVM で動かす）。
- 試算：本物のプールの liquidate(借り手, 最大) を、仮の呼び手（override でコードと貸す通貨の残高を置く）から Multicall3 経由で順に eth_call（ガス上限付き）。
  通った借り手 ＝ いま清算できる。残高の差 ＝ 実際に返す額・受け取る担保。担保を QuoterV2 で貸す通貨に替えた量 − 返す額 − ガス代 ＝ 純益。
- プラスなら仕上げに、相手と同じ「元手なしの 1 取引の形」を 1 回の eth_call で通す（残高は置かない。置くのは手組みのコードだけ）：
  Uniswap v3 のプールの swap で貸す通貨を先に受け取る → 呼び戻しの中で liquidate → 受け取った担保でプールに払う → 貸す通貨の残りが下限未満なら取り消す。
  通って、残りがガス後プラスのときだけ sim_positive_step に数える（result: atomic_ok）。換金が 2 段になる組は数えない（sim_revert_route）。
- 取り消しの下限（min_profit）は「試算の利益の 98% と ガス代の 1.5 倍の大きい方」（依頼は出さない）。
- 他人の清算と見比べて won_race / lost_race / unknown を記録。清算者の契約ごとの件数（top_liquidators）も出す。

## 未確認（RPC の依頼 `fb-20261220-0012-arbitrum-surge-pools` の答えで確かめる）
- 読み取りの関数（LOAN_TOKEN 0x6ebcd5e2・COLLATERAL_TOKEN 0xf5f1f1a7・debtSharesBalanceOf 0xadaf958d・collateralBalanceOf 0xc964a2f2）がこのプールで返るか。
- Borrow(address,uint256)（0xcbc04eca…）のログが実際に出ているか。
- liquidate(借り手, 最大)（0xbcbaf487）が「全部返す」の意味で通るか（相手の取引の中の呼び出しの形）。
- 相手の換金場所 0x641c00a8・0x31fa55e0 の種類、残り 2 プール（0x2f1d464b・0x58863574）の正体。
違えば shape_verdict（プールが読めない）・users が増えない・not_liquidatable の理由に出る（manifest の bad_signs）。

## 結論
- 受領書でプラスの清算者が 2 者いる新しい型（既存の単位なし）なので、paper の単位を 1 本作った。**大きさは 1 件 0.07〜0.19 ドル・1 日 数件**で小さい。
- 本番用の契約はこの回は作らない：1 取引で閉じる形は paper の試算に入れたが、本物のチェーンでまだ 1 回も通っていない（読み取りの関数も未確認）。
  paper で atomic_ok（sim_positive_step）と won_race が出てから、同じ形の Solidity の契約（guarantor: atomic_revert、利益は貸す通貨）を作る。
- 見る数字：shape_verdict、users・debtors、liquidatable、sim_positive_step、race_cum、top_liquidators（earner_seen）。

## 12-20 03:40 JST 追記：RPC の答え `fb-20261220-0012-arbitrum-surge-pools`（answered 12-20 00:15:46 JST、research、arbitrum）で確かめ直した
（前の回はこの単位を commit せずに終わっていた。この回に答えと突き合わせてから push した。）
- 読み取り：4 プールとも COLLATERAL_TOKEN()（0xf5f1f1a7）＝ WETH 0x82af4944…、LOAN_TOKEN()（0x6ebcd5e2）＝ A9：USDT 0xfd086bc7…／A94：DAI 0xda10009c…／
  0x2f1d464b（symbol A4）・0x58863574（symbol A60）：USDC.e 0xff970a61…。FACTORY() は 4 つとも 0x503a14768e23456620fb3cb61e37a36a2736cbd0。
  プールのコード（eth_getCode）に単位が使う関数番号が全部ある：liquidate 0xbcbaf487・debtSharesBalanceOf 0xadaf958d・collateralBalanceOf 0xc964a2f2・0xae45d36e・0xab69647a。
- **いまの借金**：0xae45d36e（借金の持分の合計）・0xab69647a（借金の合計）は A9・A4・A60 が 0、A94 だけ 228.4 DAI（0x0c61f5ffd592925a29）。＝ **4 プール合わせて借金は約 228 ドル**。機会はごく小さい。
- 清算のログ（topic0 0xf3fa0eae…、ブロック 534,634,767〜534,716,657 に 4 本）：
  A94 0xb506b9b3…（借り手 0x4bba6ee7、呼び手 0x80b68a09…d942fe5a、DAI 4.587504・WETH 0.003）／A9 0x0ff47735…（借り手 0xc901d5b8、呼び手 0x1fa4431b、USDT 6.985784・WETH 0.004614）／
  A4 0xa022b6b260380ba0dfc7844228a90395f54dbf958601950b2396e96a771c31f0（ブロック 534,714,450、借り手 0xc901d5b8、呼び手 0x139a46da68e88a43922d67eacffd71bc381be45a、USDC.e 1.675741・WETH 0.001105）／
  A60 0x3383822c974051e27ab6690d04b335c093bc6c530ca4cbfcc77d370401fdbac4（534,716,657、同じ借り手・同じ呼び手、USDC.e 1.724462・WETH 0.001133）。
  ＝ 清算者は 3 者（3 人目 0x139a46da は Polygon・Base でも見た多チェーンの清算者。純益は未確認＝依頼 fb-20261220-0340-arbitrum-surge-borrow-logs の txs）。
- 相手の取引の形（受領書のログの順）：証拠 1 は USDT 6.985803 を借りて（0x6c247b1f… のフラッシュ）プールに approve → Liquidate は 6.985784 だけ取る（＝ 多めに渡しても借金の額までしか取られない。
  単位の liquidate(借り手, 最大) の前提と合う）→ WETH 0.004614 を Uniswap v3 の 0.05% のプール 0x641c00a8（factory 0x1f98431c・token0 WETH・token1 USDT・fee 500）で 2 回に分けて売る。
  証拠 2 は Balancer（0xba122222…）で DAI を借り、Uniswap v3 の 0.05% の WETH/DAI 0x31fa55e0 で売る。＝ 単位の「同じ工場の getPool の swap で先に受け取る」形と換金場所は同じ。
- **未確認のまま**：Borrow のログの形（依頼の全イベント読みは清算より前の 30 万ブロックで 0 本・打ち切り）。依頼 fb-20261220-0340-arbitrum-surge-borrow-logs（清算の前後 534,600,000〜534,846,000 の全イベント）で確かめる。
  それまで借り手は SEED_USERS（清算された 2 人 × 4 プール）と Liquidate のログから入る。
- 結論：形は合っている（関数・換金場所・「多めに渡す」）。大きさは 4 プールで借金 228 ドルなので、**本番用の契約は作らない**（1 件 0.07〜0.19 ドル・相手 3 者）。paper で数字だけ取る。
