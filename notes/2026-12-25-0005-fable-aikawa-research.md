# 2026-12-24 23:43〜2026-12-25 00:10 JST 偵察（scout-fable-pc）：流し見の続き 3.2 万件・research の答え 2 回分・Perps の続きと V2 の余り

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc、12-24 19:10 より後）：**31,846 件**・8,158 組・40 チェーン（ledger/batch-20261224-2345-hits-fable）。深掘り候補 11 組のうち 7 組を受領書 7 件で確かめた（tools/rpc_quick.py。依頼なし）：全部「値段の付く通貨を受け取り、値段の無い通貨を払った」両替・買い・自分の分の受け取りで、輪なし＝稼ぎ手 0（ETH を買った取引は、後で値段が 1,440 → 1,575 ドルに動いた分がプラスに見えていた）。残り 4 組は宛先が自分の口座・ルーターの両替で、読んでいない。
- research の単位：見た単位 **132 本**（結果に取引なし 82 本）、拾った取引 364 件。
  - 前の回の答え（scout-fable-20261224-1928-research-*、15 チェーン）：**66 件**・46 組（ledger/batch-20261224-2347-scout-fable-pc-research）。深掘り候補 0。polygon の 0x25a4b842…・0x8ca97f41… は包んだ通貨を 1:1 でほどく利用者（例 0x0a26b18f…：0x99a57e6c… 1,778.3 → 0xeb51d9a3… 1,778.3）。
  - この回に出した依頼（scout-fable-20261224-2347-research-*、19 チェーン・209 件）は同じ回に答えが届いた：**198 件**・124 組（ledger/batch-20261225-0004-scout-fable-pc-research）。深掘り候補 4 組＝base 0x2c0dfbc5…（WETH +0.0000069、ガス 0.0000036）・optimism 0x0afd3125…（WETH +0.0000017）・optimism 0x3464598c…（+3e-8）・ethereum の CoW の決済（0xa7842153… → 0x9008d19f…、登録制）。1 回 1 セント未満の速さ勝負か許可制＝まねない。mantle 0x4dde0002… → 0x4783a040…（5 件）は既にノートのある Lendle の清算者。
- 合計 **32,117 件**（当たり 31,846 ＋ 受領書 66＋198＋7）。

## 深掘り（速さを競わない形から）
| 相手 | 何をしているか | 測った数字 | 14 日の手残り・元手 | 判定 |
|---|---|---|---|---|
| ethereum IPOR Derivatives（ルーター 0x16d10400…、AmmStorage USDT 0x364f1163…・USDC 0xb3d1c1ab…・DAI 0xb99f2a02…） | 満期の金利スワップを閉じた人に預け金（1 件 25 ドル相当） | 開いている建玉の担保は 3 つとも 0。最後の番号 463・1,378・360 | 0（対象なし）。元手なし | 取れない |
| optimism Synthetix PerpsV2（sETHPERP 0x2b3bb4c6…・sBTCPERP 0x59b007e9…） | flag・清算の係の報酬 | 約 22 時間（40,000 ブロック）ログ 0。残り建玉 ETH 25.67・BTC 0.85 | 0。元手なし | 取れない（動いていない） |
| arbitrum azverse-perps（0x91ba5258…、調査の表で 5,050 万ドル） | チェーンの外の Perps の預かり金庫 | 約 14 時間で 33 取引、読んだ 2 件（0x392dafd3…・0x92b5669a…）は利用者の USDT の引き出し | 0 | 取れない |
| ethereum の V2 型のプールの余り（skim。Uniswap V2・Sushi の 15 プール） | 残高 − 帳簿をだれでも受け取れる | WETH の余り 15 個とも 0、stETH・AMPL も 0、最大でも 4.6e-7 stETH。当たり 7 日分に skim の直接の呼び出し 0 件 | 0 | 作らない |
詳しくは protocols/llama-20261224-2356-ipor-perpsv2-keeper-reward・ledger/batch-20261224-2359-v2-skim-excess-fable。

## coverage の 3 枠
- まねできる形の相手：None。盲点の契約：None。
- 見ていない軸を 1 行足した（coverage_axes の最後）：「V2 型のプールの余り（残高 − 帳簿）を skim で受け取る形」。Perps の行には IPOR・PerpsV2・Derivatives 70 行の読みを足した。
- 名前の突き合わせ：貸し借りの名前 60 個ほどを notes で引き、出ないのは Ironclad・Pac Finance・TownSquare・Stout・Burrbear・Nostra（EVM でない）。調査の表では TVL 10 万ドル以上の行が無いか EVM でない。Derivatives の TVL 100 万ドル以上 70 行は、注文板・運営の係（Hyperliquid・Aster・Lighter・Extended・ApeX・Nado・dYdX）か係の名簿つき（GMX・MUX・Alpaca・Symmio 系）。

## DefiLlama の調査（3b）
- index.json：chains_done_this_round **536／612**（前の回 505）、tvl_share_done 1.0、protocols_with_candidates **171**（変わらず）、行 18,705。
- 候補つきの行で、番地も名前も notes・bots・requests に無いもの：**0 行**（tools/scout_batch_llama_unseen.py --with-candidates、種類の絞りなし）。
- この回に判定した行 4（elfi-protocol（base、no_logs → 取れない）を含む）：IPOR Derivatives（ethereum、no_logs → 取れない）、azverse-perps（arbitrum、no_logs → 取れない）、Synthetix PerpsV2（optimism → 取れない）。
- 候補の無い行の理由は変わらず：EVM でない、no_address、no_contract_on_chain、adapter_unreadable。Lending・CDP で番地も名前も無い行の上位は全部 EVM でない（Sui・Solana・Algorand・Stacks ほか）。WEMIX.FI Lend（217 万ドル）と Bifrost の BiFi・BTCFi CDP（447 万・197 万ドル）は chain_unreachable で、公開ノードの一覧にも無く**未確認**のまま。Basis Trading の monetrix（hyperevm、300 万ドル・no_logs）は見ていない。

## 次に作る上位（証拠つき）
この回に、稼ぎ手がすぐ単位にできる新しい候補は **0 件**。台帳に足すべき署名：なし（skim は印を出さない）。
次の回：elfi（base）は 00:07 に読み、7 番地とも 24 時間ログ 0＝取れない（protocols の追記）。skim を工場の全プールで読むなら、先にオーナーに「誤送金・LP の取り分を拾う形を作ってよいか」を聞く。
