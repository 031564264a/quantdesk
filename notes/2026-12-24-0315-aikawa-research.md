# 偵察役のまとめ 2026-12-24 02:45〜03:15 JST（scout-fable-pc）

## この回に仕分けた件数
- 流し見の当たり（直近 3 時間）：**23,771 件**・5,360 組・38 チェーン → 深掘り候補 1 組（bsc 0x77ae95a2→0x0cfa87aa。受領書 4 件とも手持ちのトークンと USD1 の売り買い＝まねない）。
- 台帳 600 行・借り手 400 行：番地がノートに無い行 75（全部 harvest）、借り手 0。Ethereum の harvest 2 行を受領書で読んだ：送り主に +0.000301 WETH・ガス 0.000297 ETH、もう 1 行は報酬なし。
- Compound v2 型で名前も番地もノートに無かった Comptroller 14 個・282 市場（1,128 呼び出し）。
- 調査の表の貸し借り以外の 15 分類 285 行、依頼の答え 1 本（monad、ログ 5 件）、手で読んだ受領書 6 件。
- 合計 約 26,300 件（重なりを除く新しい分は 約 2,000 件）。表は ledger/batch-20261224-0310-fable。12-23 22:15 からの 5 回で約 174,000 件。

## research の単位（0.5）
- 132 本を見た。結果に取引の無いもの 83 本。拾った取引 359 件、未読 37 件（base 5・ethereum 15・optimism 17）を依頼 scout-20261224-0250-fresearch-*。この回のうちに答えは届かず＝未確認（答え待ち）。notes/earners に足したものは無し。

## DefiLlama 調査（3b）
- index.json：chains_done_this_round 393／surveyable 376、tvl_share_done 1.0、protocol_rows 17,814、protocols_with_candidates 171（前の回と同じ。候補つきの行は全部ノートにある）。
- 貸し借り以外の 15 分類で名前も番地もノートに無い行は 285（TVL 30 万ドル以上）。EVM の行の理由は no_contract_on_chain・adapter_unreadable・no_module・no_address が大半で、取り手の候補は 0。
- 表で番地の分からなかった行のうち aurora の Aurigami は Comptroller 0x817af6cfaf35bdc1a634d6cc94ee9e4c68369aeb と分かった：借金 約 16.7 万ドル・現金は足りる＝保留（小さい）。
- 判定を書いたもの：Iron Bank 4 チェーン（取れない）、Flux（取れない：許可制）、Strike・Onyx・Cream・Sonne・Tropykus・Scream・0VIX・Ionic（取れない：現金 0 か中身なし）。

## 深掘りした相手
| 相手 | 手口 | 測った数字 | 誰でも呼べるか | 判定 |
|---|---|---|---|---|
| ethereum Iron Bank（Comptroller 0xab1c342c7bf5ec5f02adea1c2270670bca144cbb） | Compound v2 型の清算（の候補） | 24 市場・借金 約 1 億 5,819 万ドル。iUSDT・iWETH・iUSDC・iDAI（合計の 97%）は現金 0 | — | 取れない（取った iToken を引き出せない。protocols/multi-iron-bank-20261224-0305） |
| ethereum Flux Finance（Comptroller 0x95af143a021df745bc78e845b54591c53a8b3a51） | Compound v2 型。OUSG を担保にステーブルを借りる | 借金 約 3,501 万ドル、担保 約 3,959 万ドル（借金÷担保 88%・線 92%）、取り分 5%、年利 約 4.8% | 呼べない：fOUSG・fUSDC に kycRegistry()＝0x7ce91291…・group 1 | 取れない（許可制。利息で割れる形だが名簿の外は担保を受け取れない） |
| optimism Sonne（Comptroller 0x60cf091cd3f50420d50fd7f707414d0df4751c58） | 同上 | 借金 約 2,713 万ドル・12 市場が現金 0 | — | 取れない |
| bsc 0x0cfa87aa171e95174dc27c5d7a82b522c792d535（送り主 0x77ae95a256af766236d69422a54a4216ebd07752） | 手持ちのトークンを USD1 と売り買い | 0x53546a1f4ce341a339d32ca92fe686bc3fde75a8ed5dc0bc5f8cf1f7b26dda53：62,843 枚を出して +224.27 USD1 | — | まねない（自己資金の売買） |

## 今回分かったこと（仮説・測定・結論）
- 仮説：台帳は清算の印が出た契約しか載せないので、印が一度も出ていない有名な分家に取り手の居ない清算が残っている。
- 測定：名前と Comptroller の番地で全文を引き、無かった 14 個を読んだ。借金は表の上で合計 約 6 億ドルあるが、現金が残って動いているのは Flux（3,501 万ドル）・Aurigami（16.7 万ドル）・Iron Bank の Optimism（1.1 万ドル）だけ。
- 結論：印が出ていないのは、取り手が居ないからではなく、畳まれている（現金 0）か名簿で閉じているから。**この回も、まねできて残りがガスを超える新しい相手は見つからなかった。**

## 次に作る上位（この回の分）
| 順 | 種類 | どのチェーンか | 1 取引で取り消せるか | quantdesk にあるか | 換金の確かめ |
|---|---|---|---|---|---|
| 1 | （候補なし）Tally の Staker 型の心づけ（bumpEarningPower：預けの計算の更新を外の人が呼ぶと、溜まった報酬から心づけ）と GovLst の決まった額での買い取り | zksync・ethereum・arbitrum・base・optimism で印を探している（依頼 scout-20261224-0300-fstakerbump-*）。この PC で読めた直近（4 チェーン 各 40,000 ブロック）は 0 件 | 未確認 | 無い | 未確認（受け取るのは統治トークン。答えが来てから） |
| 2 | Aurora の Aurigami の清算 | aurora | はい（清算の型） | 無い | 未確認。借金 16.7 万ドルと小さく、清算の印もまだ数えていない＝保留 |
作れる形のものは 0 件。

## 答え待ち
- scout-20261224-0250-fresearch-*（3 本）、scout-20261224-0300-fstakerbump-*（5 本）、scout-20261224-0312-fcomp2list-*（moonbeam・moonriver・blast・scroll）。
- 前の回から：scout-20261224-0230-comp2util-bsc・ethereum、scout-20261223-2222／2224-newmkt-*（74 本、答え 0 本）、scout-20261223-2240-fsigs-* の残り。

## 台帳に足すべき署名
- EarningPowerBumped(uint256,uint256,uint256,address,address,uint256)＝0x04d2114cbff027138003f7a9e452588f683397107f4d4ab1a83f17e80ebad12e、RewardDistributed(address,address,uint256,uint256,uint256,address)＝0x3818a3312bf096178ea856052001b3167cdea524874a0c9c9dcd7e1970ee8f92（どちらも名前から計算した値。本物の契約で出るかは未確認）。

## テスト
- python -m pytest -q tests/：4 failed・3 errors・3,244 passed。落ちたのは test_fb_liq_comp2_base_fd68・comp2_eth_de2a・moola_celo・moonwell_dust_base（コンパイルしたバイトコードの末尾の印がリポジトリの値と違う）と test_fb_auction_hai_op。この回の変更（notes と requests だけ）を外しても同じに落ちる＝この PC の clone の側の差。
