# 偵察役のまとめ 2026-12-24 11:46〜12:28 JST（scout-pc）

## 仕分けた件数
流し見の続き 4,355 件（1,892 組・34 チェーン、深掘り候補 1 組）、依頼の答え 20 件（7 依頼、11 組）。合計 4,375 件（ledger/batch-20261224-1147-scout-pc・batch-20261224-1215-scout-pc-answers）。深掘り候補 bsc 0xa3329bfa3d3e60c34b95766d9757234dbcdb5f8a は受領書 2 件とも 10 USDT で同じトークン（0xb86126b872e3f23bc62d6a4a3152ec65202a2073）を買うだけ＝まねない。
間をあけて繰り返す組（tools/scout_batch_regular.py）157 組も見た。受領書の無い組から 9 件を読み、全部が片道の売り買い・発行と償還だった。残りは読んでいない（arbitrum-nova 0xb7ad32b4 は公開ノードが無く未確認）。台帳の未見の清算 4 行（mode の Compound v2 型）は 3 件読み、受け取りは 0.000004 WETH まで。

## research の単位（0.5）
132 本を見た（結果に取引なし 75 本）。拾った取引 379 件、新しい 18 件を依頼して答えも仕分けた。まねる相手 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 451／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,146、protocols_with_candidates 171。この回の行は 4（protocols/llama-20261224-1224-yieldyak-carbon-aegis）：まねない 2、未確認 1、前の判定のまま 1。候補の送り主 198 組は全部ノートに既出。

## 深掘りした相手（どちらも清算以外）
| 相手 | 手口 | 1 件の残り | 残っていた長さ | だれでも呼べるか |
|---|---|---|---|---|
| sei 0x8460e37be0bd959f1d1d496240ee4bc47005942c・0xb2a2f14979a68c21181c6a63ca55a5b3693c9d2a | Carbon の Vortex（10 日で半値の競売）で SEI を買い、プールで売る | 0.73 SEI − ガス 0.05 SEI、0.0000067〜0.0000107 WETH − ガス 約 0.03 SEI ＝ 約 0.01〜0.03 ドル | 市場の値段に届いたとたんに小さく刻んで取られる | 作りの上ではだれでも（無関係の番地からの試しはしていない） |
| avalanche 0xe4f269091158605404b82166aef11c6808db22a1・0x4da6fa436965c02fd72088e95eb84038ebc299aa | Yield Yak の reinvest の呼び出し報酬 | 報酬 0.0000112・約 0.0005 AVAX に対しガス 0.0086・0.0029 AVAX ＝ マイナス | — | 4 金庫中 2 つは eth_call が通った |

## 仮説・測定・結論
- 仮説：値段の下がり方がとても遅い競売なら、届いた後に 1% 前後残る（12-23 のノートの見込み 約 15 ドル）。測定：過去の状態と受領書 3 件。結論：外れ。見ている人が 2 人いれば残りはガスの少し上まで下がる。遅い競売を「競争が無い」と読まない。
- Panoptic（ethereum）の強制行使を 12-05 の 10 時間で 1 件（0xa589a7f607d6663dffa92ef42bfc89f2be538e60a9951b0f3aea9c19a001a170、Safe からの実行）。利益を取る形には見えないが、中身は追っていない。同じ窓の Superfluid・TenderSwap・Reserve の印は ethereum で 0 件、base は 40 区間とも読めず、ほかのチェーンは時間切れで読んでいない。

## 次に作る上位
無し（埋めない）。この回に、作り手に渡せる黒字の相手は見つからなかった。

## 答え待ち・未確認
- scout-20261224-0957-abra-xsushi-borrowers-0・-1、0946-degenbox-deploy-ethereum はまだ。
- pytest：全部で 3,686 件通過、1 件（tests/test_fable_earner_1224.py）が接続切れで失敗。そのファイルだけ流し直して 15 件とも通った。
- 台帳に足す署名：Carbon の Vortex の TokenTraded 0x16ddee9b3f1b2e6f797172fe2cd10a214e749294074e075e451f95aecd0b958c。
