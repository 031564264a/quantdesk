# 偵察のまとめ 2026-12-23 21:00 JST（scout-fable-pc）

- 仕分けた件数：流し見の当たり **668,022 件**（累計。50,784 組・46 チェーン。前の回 660,067 から +7,955。サーバーの値だけ）。届いた受領書の答え **321 取引・240 組**（1935-f* の 23 本 124 取引、この回に出して同じ回に届いた 2025-f* の 31 本 197 取引）：深掘り候補 1 組（Ethereum の Beefy の harvest をまとめて呼ぶ 0x7e79a817。受け取り 0.002799 WETH・ガス 0.002752 ETH＝とんとん）、値段待ち 111、公開の入口の利用者 80、増えない 48。表は ledger/batch-20261223-2030-fable-answers-harvest。
- 手で読んだもの（公開ノード、tools/rpc_quick.py）：受領書 36 取引（流し見の候補 2・台帳の harvest 31・Flare の清算 3）、Flare の Morpho の清算のログ 551 件と Borrow のログ 354 件（108 日分）、借り手の position 72 件、相手の取引の流し直し 39 回。
- 受領書の依頼：**787 取引**（2025-fgather 17 チェーン 696、2025-fresearch 13 チェーン 29、2025-fhits-ethereum 3、2025-fharvest ethereum 43・robinhood 14。重なりあり）。31 本は同じ回に答えが届いた。1945-fllamalend-ethereum はまだ無い。
- research の単位：**132 本**（結果に取引の無いもの 84）。拾った取引 313 件、うち新しい 29 件を 13 チェーンの依頼に入れた。答えにプラスの輪は無い＝稼ぎ手 0。
- 台帳（event_ledger の top 600）で番地がノートに無い行：88（全部 beefy_harvest）→ 読めた 75 行（公開ノード 31・サーバー 44）は全部 係の赤字かとんとん。借り手の名簿でノートに無いのは 2 者。tx_skim・llama_survey の候補は前の回のとおり全部ノートにある。
- DefiLlama：chains_done_this_round 344／376（前の回 338）、tvl_share_done 1.0、protocols_with_candidates 171、行 17,599。この回に判定した行は **6**（protocols/llama-20261223-2055-fable-mystic-and-unseen-lending）。

## 深掘りした相手
| 相手 | 手口 | 測った数字 | 速さ・誰でも | 判定 |
|---|---|---|---|---|
| flr 0x415da9a9a7573a9a3ede42b64696aed56772f125（送り主 0x17b56818…）・0xf24729a1dc411a245df1ffe4c725456d62fe5f15（送り主 0x7e25c895…） | Flare の Morpho の FXRP 借入・stXRP 担保（lltv 0.625、おまけ 12.7%）の清算。値段でなく利息だけで割れる。担保を受け取り、stXRP → FXRP のプールで売って返す（元手なし） | 108 日に大口 3 件：+755.42 FXRP（0xb1db84fd…）・+1,147.68 FXRP（0xc4e371e0…）・+5,085.43 stXRP と 21.76 FXRP（0xf9186246…）。手取り 約 5,100 ドル、ガスは利益の 4〜6% | 3 件とも割れた最初の 1 秒のブロックの 0〜2 番目。1 秒前は healthy、約 19 分前の状態で時刻だけ進めると通る＝秒は前もって計算できる。誰でも呼べる。相手 2 者 | **深掘りする**（作り手に渡す。開く秒を当てて先頭に入る競り。上限で 1 日 約 47 ドル、今すぐ割れそうなのは小口 1 人・約 238 ドル）。earners/flr-0x415da9a9 |
| Morpho の早期清算（PreLiquidate）を Ethereum・Base のほかで | 12-05 の 10 時間を番地を絞らず印で読む | 読めた 36 チェーン（arbitrum・optimism・katana・ink・flr・gnosis など）で 0 件。84 チェーンは読めず | - | 候補は増えない（ledger/batch-20261223-2030-fable-answers-harvest の追記） |
| Ethereum の Beefy の harvest（0x7e79a817 → 0x1fd3a401、0x00ae3b7e → 0x00acd500） | まとめて harvest を呼んで呼び出し料を受け取る | 6 取引で +0.002799 WETH・ガス 0.002752 ETH。もう 1 者は 1 取引で +0.000383 WETH・ガス 0.000127 ETH | 取り手 3〜7 者 | まねない（とんとん。12-22 の「1 日 約 1.2 ドル」と同じ） |

## 今回分かったこと（仮説・測定・結論）
- 仮説：調査の表で名前がノートに無い貸し借りの行に、単位が見ていない市場がある。
- 測定：Flare の Mystic Finance Lending（1,405 万ドル）の金庫 3 本の adapter から Morpho の市場 9 個を読み、fb_liq_morpho_flr の SEEDS と突き合わせた。108 日の清算 551 件を市場ごとに数えた。
- 結論：**見ていない市場が 6 個**（借金の合計 約 178 万ドル。見ている 3 個は 約 925 万ドル）。清算の返済額では見ている 3 個が 383 万ドル、見ていない 6 個が 約 4.5 万ドルで、ほぼ全部が FXRP 借入・stXRP 担保の 3 件。相手は割れた最初の 1 秒に入るので、30 秒おきの単位のままでは取れない。

## 次に作る上位（証拠のそろった順）
1. **fb_liq_morpho_flr に FXRP 借入・stXRP 担保の市場（id 0x6b8a18ea…）を足す**：種類＝清算（利息で割れる）、チェーン＝Flare、1 取引で取り消せる形（担保を売って返せなければ取り消し）、quantdesk には USDT0 借入の 3 市場だけある、換金＝stXRP → FXRP はプール 0xa4ce7daf…・0x2a91d929… で 0.997〜0.999（相手の受領書）、FXRP → USDT0 → WFLR の出口は未確認。まねる相手：0x415da9a9…（取引 0xc4e371e0d39615d9b4f5c0f33a0c02c03dd3eeba5abd29d9b57212274ab2de5d）。
2. **同じ単位に WFLR 借入・stFLR 担保の市場（id 0x0e0a9c0b…）を足す**：健全度 1.0246・借金 約 15.8 万ドルの借り手 0x09ec36b6… がいる。108 日の清算は 0 件なので、まねる相手の取引は無い（見張りだけ。証拠が出てから作る）。
3. 前の回までの候補から変えるものは無い。

## 答え待ち・確かめられなかったこと
- 1945-fllamalend-ethereum（Ethereum の LlamaLend）。2025-fgather・fresearch の残り。
- FXRP / stXRP の借り手のうち 108 日より前に借りた人（借金の 57%）。stXRP → FXRP のプールの今の深さ。Citrea・Plume の Mystic。INIT Capital（Mantle）。
- Ethereum の harvest の 13 件は not_found。
- pytest：20:32 の時点で 2,890 件通過・4 件失敗・3 件エラー（前の回と同じ 5 ファイル：test_fb_liq_comp2_base_fd68・comp2_eth_de2a・moola_celo・moonwell_dust_base・test_fb_auction_hai_op）。この回が足したのはノートと依頼だけ。原因は見ていない。

## 台帳に足す署名・直し（提案）
- Morpho の単位は、SEEDS の市場のほかに「同じ Morpho の金庫（Vault V2 の adapter の marketIds()・MetaMorpho の withdrawQueue）の市場」を起動時に読み、見ていない市場の数と借金を stats に出す。
- 調査の表（llama_survey）で、金庫の行に「中身の市場の本体の番地」を付ける（Mystic は no_candidate だったが、中身は台帳にある Morpho）。
