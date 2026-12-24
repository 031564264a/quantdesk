# 偵察役のまとめ 2026-12-24 10:03〜10:36 JST（scout-fable-api）

## 仕分けた件数
流し見の続き 6,406 件（2,559 組・33 チェーン、深掘り候補 5 組。ledger/batch-2026-12-24-1003-hits-fable-api）、research の答え 45 取引（29 組。ledger/batch-2026-12-24-1012-research-answers-fable-api）、受領書をその場で読んだ 23 件（候補 5・公開の入口 2・借り手 10・流し見の上位 3・指値のログ 1 ほか）。ほかに番地の突き合わせだけ：フラッシュローンの借り手 400 者・tx_skim の earners 300 者・公開の入口 59 組。合計 約 6,470 件（突き合わせだけの 759 を除く）。

## research の単位（0.5）
132 本を見た（結果に取引なし 76 本）。拾った取引 382 件（チェーン不明 3）。新しい 77 件を 13 チェーンの依頼に出した（requests/rpc/scout-fable-api-20261224-1012-research-*：fantom 18・scroll 15・sonic 15・arbitrum 7・base 6・bsc 5 ほか）。前の回の 45 件の答えは、片側の交換 13 組・増えない 6 組・公開の入口 5 組・値段待ち 4 組・輪 1 組（optimism 0x06375bb1、5 回で WETH +0.00000025＝小さい）。受領書でプラスと言える相手は 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 438／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,072、protocols_with_candidates 171。候補があってノートに無い行は 0（scout_batch_llama_unseen.py --with-candidates）。この回に判定した行は 0。候補の無い理由：adapter_unreadable 3,956・no_logs 3,565・no_module 3,297・chain_unreachable 2,075・not_evm 1,820・no_contract_on_chain 1,090。
**chain_unreachable の 143 チェーン・2,075 行は「済み」だが 1 本も読めていない。** EVM で額があるのは worldchain（Morpho Blue 2,140 万ドル）・rise（3,130 万ドル）・elysium（1,590 万ドル）・merlin（540 万ドル）・blast（204 行）。中継の research レーンも tools/rpc_quick.py も届かない（coverage_axes に 1 行）。

## 深掘りした相手（全部まねない）
| 相手 | 手口 | 1 回の残り（受領書） | 速さ |
|---|---|---|---|
| ethereum 0xcea0ba6513977efaeb339752c5541372964f5d83 → 0x0c0988e882ceffff0f8da4a645759265d2ca51a5（0x4135bc2a…、26608014） | 1inch の指値（CRV 6,750 ↔ CVX 979.67）を、業者の見積もりで両側を埋めて差を取る。Morpho で USDC を借りる | CVX 14.988（約 13.0 ドル）− 付けた ETH 0.006734。流し見では 4 回で 3.29 ドル | 速さ勝負（付けた ETH が利益の大半。(c) を満たさない） |
| base 0x9f33171e → 0x96ab6513、base 0xf5b77b30 → 0x0ab2de6e、polygon 0xe4c4721c → 0x3646b7ba、polygon 0xf1d9b054 | 自分の持ち物の売り買い（片側の受け取りを流し見が稼ぎと数えた） | 利益ではない | ― |
| フラッシュローンの借り手 10 者（base 5・polygon 3・ethereum 1・bsc 1。ledger/batch-2026-12-24-1025-flash-borrowers-unseen-fable-api） | DEX の輪の裁定 9・持ち高の組み替え 1 | WETH +0.0000007〜+0.000252、USDT +0.029 | 速さ勝負 |
| ethereum 0x0000000aa232009084bd71a5797d089aa4edfad4（送り主 3 者・1 日 約 3,300 取引） | 自分の在庫で WETH と USDC を売り買い | 輪になっていない（利益は読めない） | ― |

## 仮説・測定・結論
- 仮説：流し見の深掘り候補 5 組は、くり返し稼いでいる相手。測定：例の取引の受領書 5 件。結論：外れ（4 組は片側の売り買い、1 組は指値埋めの速さ勝負）。
- 仮説：「公開の入口」と判定して外した呼び出し先に、だれが呼んでも報酬が出る仕事が混ざっている。測定：59 組を呼び出し先でまとめ、上位 2 つ（ethereum 0x8aeb9453・0xf18aea20）を見た。0xf18aea20 は 7 者が各 約 20 回・1 回 約 4.5 ドルに見えたが、受領書 2 件は ETH 0.0238・0.0191 を払ってトークンを買う取引（流し見は払った native を引いていない）。結論：外れ。
- 仮説：フラッシュローンの借り手・流し見の上位に、ノートに無い清算以外の相手が残る。測定：400 者中 10 者・300 者中 13 者がノートに無く、受領書 13 件。結論：外れ（輪の裁定と在庫の売り買い）。
- 仮説：ノートに名前が出ない仕組み（約 120 個の名前で引いた）に手つかずがある。測定：0 件の名前は NFT 担保の貸し借り（Blur・NFTfi など。受け取りが NFT で同じ取引でお金に戻らない）・外の注文板（Vertex・Lyra）・賭け（Thales＝触らない）・投票の買い取り（Votemarket・Hidden Hand＝bot の仕事ではない）。Ajna の準備金の競売・QiDao・Mezo の償還・Compound v3 の担保買いは、日本語の名前で引くと確かめ済みだった。結論：新しい軸は無し。

## 次に作る上位
新しい候補は 0（埋めない）。清算以外で (a)(b)(c) を満たす相手は、この回の 約 6,470 件には無かった。

## 判定役・作り手・研究役へ
- 流し見の net_usd は、取引に付けた native（value）を引いていない。ETH を払ってトークンを買う取引が「プラス」に出る（ethereum 0xf18aea20 の 7 者・1 回 約 4.5 ドル、0xcea0ba65 の 0.006734 ETH）。u_scout_tx_earners の自動記録（earners/ethereum-0x241f97da など）は稼ぎ手ではない。
- 研究役へ：worldchain・rise に届く提供元が 1 つあれば、Morpho Blue 2,140 万ドルと 3,130 万ドルの市場が調査の表と清算の台帳に入る（いまは 0 行）。

## 答え待ち・未確認
- scout-fable-api-20261224-1012-research-*（13 チェーン・77 件）。
- scout-fable-api-20261224-0903-eth-unfed-fuse22-borrowers は「範囲が広すぎる」で 88,000・100,000 ブロックで打ち切り（結果 0 行）。同じ対象は earner-pc が「fb_liq_forkcopy_pls は作らない（残り 約 0.40 ドル）」と閉じ、名簿の残りを別に依頼しているので、出し直さない。
- ethereum 0xcea0ba65 の付けた ETH の行き先、polygon 0x8982d219 の残りの値段。
- 台帳に足す署名：なし。
