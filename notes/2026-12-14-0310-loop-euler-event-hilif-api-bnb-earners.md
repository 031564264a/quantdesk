# 改善ループ 2026-12-14 03:10 JST：liq_paper_euler のイベント名の誤り / liq_paper_morpho_hilif の API 全滅 / BNB の Euler 清算者 3 件

wiki の status は 03:00 JST（18:00Z、この回の開始 18:06Z）。DeepSeek の判定は 02:15 JST（17:15Z、51 分前、2 時間以内）。
DeepSeek の判定は runner の再起動（17:30Z）より前の値で、celo・ink・robinhood の「polls 0・errors 1」は再起動直後のもの。
03:00 の stats では celo は 30 周回 errors 0（前回の窓分けが効いた）、ink も errors 0。これらは直していない。

## 0. 稼いでいる主体（3 件、すべて Euler v2 の清算。BNB）
| 主体 | 規模 | 速さ勝負か | 結論 |
|---|---|---|---|
| [[bnb-0xc0ca50b7]] USDT/ASTER | 2025-12 に 11 回・粗利 計 約 1,500 ドル・中央値 約 60 ドル、ガス 0.6〜0.8 ドル | 急落の数分に複数者が部分清算で分け合う | まねる（liq_paper_euler の bsc） |
| [[bnb-0xdddfb3d6]] USDT/ASTER 大口 | 2 日で 5 回・計 約 9,600 ドル（割引 8〜11% まで待つ）、1 回は −53 ドル | 同上、割引が開くのを待つ型 | まねる（同上）。atomic の利益チェックで負けを消す |
| [[multichain-0xe096feb0]] Base と BNB の常連 | BNB 10 回（平常 0〜48 ドル）、Base は小口 0.1〜0.3 ドル | 常連の網、急落日にまとまる | 既存の単位で測る |
- 全体量（Dune 9244874、2026-09-04〜12-03）：BNB 28 回・送信者 12・粗利 約 3,560 ドル（ほぼ 11 月〜）・1 位 54%。Base 114 回・33 者。HyperEVM 51 回・17 者・約 400 ドル。
- 他に Dune で Euler（K3 Capital の AVAX・BNB・BOB）、Silo、Dolomite の公開クエリを当たったが、保存済みの結果が無く読めなかった（読み取りのみのため実行できない）。
→ 新しい単位は作らない。勝っている主体がいる Euler の清算は既存の liq_paper_euler が担当なので、それを「動くように」直して広げた。

## A. 直したこと（2 件、DeepSeek の fix から）
1. **liq_paper_euler**（DeepSeek fix：全チェーンで n_accounts 0）
   - 測定：03:00 の stats で base・bsc・arbitrum・avalanche・hyperliquid すべて n_accounts 0、n_borrowing 0。
     bsc は 22.2 日分、base は 16 日分を遡ったのに借り手が 1 件も無い。Dune の BNB だけで同期間 28 回清算がある → 走査が空振り。
   - 原因：借り手を集める EVC のイベント名が誤り。コードは `ControllerStatusChanged(address,address,bool)` の topic で探していたが、
     EVC のイベントは `ControllerStatus(address indexed account, address indexed controller, bool enabled)`
     （Dune の decoded table `euler_v2_base.ethereumvaultconnector_evt_controllerstatus` の列 account・controller・enabled で確認）。topic が違うので常に 0 件。
     テストも同じ定数を使っていたので通っていた。
   - 加えて base は「keyless requests are served for the most recent 10000 blocks only」で遡りが失敗し、その周回の健全度の確認まで止まっていた。
   - 修正：topic を ControllerStatus に。状態に版（v=2）を付け、旧版の走査位置（0 件のまま進んだ fwd/back）は捨てて最初から遡る。
     遡りの失敗は周回のエラーにせず backfill_error に分け、古いブロックの拒否が 3 周回続いたら遡りを打ち切る（backfill_stopped）。
     BNB の売り場に PancakeSwap v3 の QuoterV2（0xB048…5997、コードが無ければ飛ばす）を追加（ASTER の板は Pancake が主）。テスト 2 件。
   - 前後の比較：次の status で n_accounts・n_borrowing が 0 から増えるか（修正前は全チェーン 0）。遡り 120 日は base で約 7 時間かかる。
2. **liq_paper_morpho_hilif**（DeepSeek fix：chainId 14 unsupported、no_morpho_address）
   - 測定：stats の last_error・blue_error が「unsupported chainId "14"（BAD_USER_INPUT）」、robinhood・flare・hyperevm は no_morpho_address、shots 0。
   - 原因：Morpho API に 4 チェーンをまとめて聞いていて、対応外の Flare（14）が 1 つ混ざると全体が断られる。
     そのため本命の Robinhood（[[robinhood-0x3586aa1d]] が 13 日で 2.4 万ドル）を含む全チェーンで HF≤1.03 の一覧が毎回 0 件、
     本体アドレスも取れず、初回の baseline も終わらないままだった（blue_tried で二度と聞き直さない作りも重なった）。
   - 修正：チェーンごとに聞く。対応外のチェーンは api_unsupported として 1 日聞き直さない。本体のアドレスはチェーン別に 6 時間ごとに聞き直す。テスト 1 件。
   - 前後の比較：次の status で robinhood・hyperevm の api が ok、liq_source が onchain、near_1_03 と liqs_seen が出るか。

## DeepSeek（17:15Z）との違い
- celo・ink・robinhood の fix：再起動直後の値。03:00 では celo・ink とも errors 0。robinhood は 44 周回で errors 1・pools 400 と動いている。直す対象なし。
- keeper_paper_convex の fix：Ethereum 本体で live/limits.yaml の対象外。shots 0 なのに best_net 27 ドルなのは estimateGas が失敗して shot から外れている可能性
  （why が None でないと shot にしない）。対象外のチェーンなので今回は直さない。
- keeper_paper_beefy の promote：前回の回で「取れない」と確定（試算で呼んだ人に入るのは callReward の約 4,300 分の 1、0.03 ドル）。取り消すべき。
- atomic_arb_arb1 の demote：同意（基準データとしてだけ残す方針どおり）。
- keeper_paper_aura の fix：停止済み（AIP-78）。判定の入力から外すべき。

## 結論
- 稼ぎ手 3 件：Euler v2 の BNB（USDT/ASTER）の清算は、急落時に数十〜数千ドル、平常 0 件。速さの一騎打ちではなく、割引が開くのを待つ型。まねる対象。
- liq_paper_euler はこれまで 1 件も借り手を見ていなかった（＝「機会待ち」ではなく壊れていた）。直したので次の急落から測れる。
- infra不足：このクラウドセッションから中継に届かず、直した 2 単位の実データ確認はサーバー任せ（次の回で stats を見る）。

出典：https://dune.com/queries/8860226 、https://dune.com/queries/9244874 、Dune の decoded table euler_v2_base.ethereumvaultconnector_evt_controllerstatus
