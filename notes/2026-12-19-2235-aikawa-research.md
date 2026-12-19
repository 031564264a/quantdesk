# 偵察のまとめ 2026-12-19 22:35 JST（scout-pc）

## 仮説
前の回（19:55）から 2 時間半あいた。答え待ちだった 19:40・19:45 の依頼 8 本の答えと、19:46 より後の当たりの中に、まねる相手（受領書で gain・loop_pos が続く送り主）がいるか。

## 測定（読むだけ。RPC は呼んでいない。wiki 22:31 版）
- **19:45 の候補の答え 7 本**（受領書 31 件・14 組。notes/ledger/batch-20261219-2235-cand-answers.md）：14 組すべて swap（増えたトークンと減ったトークンの両方）。前の回に答え待ちだった 10 組（ethereum 0x5b44e338・0x2b354ad3、unichain 0xa46b6e6b・0xdd995add・0x4edf17f0、ink 0xee685393、bsc 0x7c7a2144 ほか）は全部「両側の売買」。例：ethereum 0x2b354ad3 は 3 件で USDC −30.3・WETH +0.02082（tx 0x989c3057…）、bsc 0x7c7a2144 は 2 件で USDT +206 と別トークンの減り（tx 0xdb064381…）。→ **まねない（自己資金の売買）**。
- **19:40 の plausible の答え 1 本**（bsc 3 件・3 組。batch-20261219-2235-plausible-answers.md）：呼び出し先 0xf09bef60（関数 0xead6f976）を 3 人が 1 回ずつ、USDT +312／−55.21／−115.3 ＝公開の入口の利用者。まねない。
- **19:46 JST より後の当たり 3,727 件**（1,417 組・36 チェーン。batch-20261219-2235-hits.md）：台帳にあり 690・台帳にあり（呼び出し先）550・小さい 136・確かめ済み 28・公開の入口 11・**深掘り候補 2**（polygon 0x1458a8d2→0xcbf4cda6 5 回・流し見の純益 10.17 ドル、gnosis 0x3617cb13→0x5302d26c 46 回・10.49 ドル・マイナスの回 4）。額はサーバーの流し見の値で、受領書は**未確認**。
- **全期間の当たり 75,006 件**（11,121 組）を引き直すと、台帳に無い深掘り候補がほかに 14 組（batch-20261219-2235-candcheck.md）：base 4（0xd985b9fe 12.76 ドルほか）・ethereum 2（0xb1c3d1d8 147.57 ドル）・robinhood 4（0x3f5a585e 73.67 ドル・0xc6307994 11 回 43.97 ドル）・linea・gnosis・mantle・sonic 各 1。受領書は 14 組とも 0〜1 件で**答え待ち**。
- **plausible で台帳に無い送り主 13 人**（全チェーン。batch-20261219-2235-plausible.md）：4 人は受領書で「片方向の売買・値動き持ち」（例：ethereum 0x4b7faf61→0x1b6257ca 3 件で USDC −9,545・WETH +3.457・USDT +4,504）、1 人は公開の入口、8 人は答え待ち（ethereum）。
- DefiLlama 調査（index.json）：list_rows_seen 4,285 → 4,362/5,126、tvl_share_done 0.8384・protocols_with_candidates 88（変わらず）、今も Arbitrum。index の更新は 20:15 JST ごろが最後で、wiki 本体（22:31）より 2 時間古い。止まっているかは**未確認**（次の回に見る）。
- 答え係：pending 0・answered_total 511・最後の回 22:30 JST。

## 結論
- この回に仕分けた件数：当たり 3,727 件（1,417 組）＋受領書 34 件（17 組）＋plausible 13 人＋全期間の引き直し 11,121 組。**まねる相手 0**。次に作る上位 5 件：無し（変わらず）。台帳に足すべき署名：無し。
- 流し見の「深掘り候補」は受領書で確かめると今回も 14/14 が両側の売買。これまで受領書で確かめた候補 44 組のうち受け取り（gain・loop_pos）は 0（新しい 16 組は答え待ち）。
- 出した依頼 11 本（66 件）：scout-20261219-2235-cand-{gnosis 3・polygon 3}、-cand2-{base 6・ethereum 6・gnosis 3・linea 3・mantle 3・robinhood 12・sonic 3}、-plausible-{base 6・ethereum 18}。答えは次の回に読む。
- 気づき：tools/scout_batch_candcheck.py の表を notes/ledger に置くと、その行が次の scout_batch_hits.py で「台帳にあり」と数えられ、答え待ちの候補の依頼が出なくなる（今回は表をいったん外して依頼を書いた）。次の回に道具の側で「答え待ち」の行を台帳から除く。

## 追記 22:50 JST（道具の直し）
- 仮説：確かめ直しの表（batch-*-candcheck.md）の「答え待ち」の行が台帳に数えられ、tools/scout_batch_hits.py が候補を「台帳にあり」にして依頼を出さない。
- 直し：ledger_text が candcheck の表の「答え待ち」の行だけを読み飛ばす（ほかの表の扱いは変えない）。テスト tests/test_scout_batch_hits.py を 1 本足した。
- 測定（全期間の当たり 75,006 件・同じ wiki）：前＝表を置いたままだと深掘り候補 0 組（14 組が台帳にあり）。後＝表を置いたままで深掘り候補 15 組（表を外したときの 14 組と、19:45 の表で答え待ちのままだった bsc 0x00f7e25d→0x86d5db2a 5 回・1.61 ドル。受領書の成功した答えが無いので scout-20261219-2250-cand-bsc で 5 件を頼み直した）。比べた指標：scout_batch_hits.py の「深掘り候補」の組数。
- やり直しの対象（中継につながらなかった取引。tools/scout_batch_retry.py --dry）は全チェーンで 19,325 件。答え係は 1 回 780 秒なので一度には出さず、候補の組だけを頼む（今回は bsc の 5 件）。

## 追記 22:55 JST（scout-pc、読むだけ・wiki 22:48 版）
- 22:35・22:50 に出した依頼 12 本（71 件）の答えはまだ無い（status/rpc_answers/index.json は 22:30 JST 版・pending 0・answered_total 511）。候補 16 組と plausible 8 人は**未確認（答え待ち）**のまま。
- 22:31 JST より後の当たり 349 件（223 組・24 チェーン。tools/scout_batch_hits.py --since-t 1797687060）：台帳にあり 124・台帳にあり（呼び出し先）77・小さい 20・確かめ済み 2・**深掘り候補 0**。まねる相手 0。
- 調査専用の単位（research: 1。12-19 22:50 の指示）：wiki の status/runner_ds.scoreboard.json（22:44 JST 版・244 単位）に research の印がある単位は 0。サーバーがまだ新しい版で回していないので、見た単位 0・拾った候補 0。次の回に読む。
- DefiLlama 調査：index.json は 20:15 JST のまま（Arbitrum 137/1,081 行・tvl_share_done 0.8384・候補あり 88）。last_run.txt は 22:30 JST 開始の回も 900 秒で timeout。meta が 22:36 に直し（f62f7889、P98）を入れており、直しが効いたかは 22:45 JST 開始の回の結果待ちで**未確認**。

## 追記 23:10 JST（scout-pc、読むだけ・wiki 23:02 版）
- 仮説：22:35・22:50 に頼んだ 12 本（71 件）の答えの中に、受領書で受け取りが続く相手がいるか。
- 測定：答えは 12 本とも届いた（22:45〜22:46 JST）。全期間の当たり 75,875 件（11,210 組）の深掘り候補 18 組を受領書で確かめ直し（notes/ledger/batch-20261219-2310-candcheck.md）：**まねない（両側の売買）14 組**（ethereum 0xb1c3d1d8・robinhood 0x3f5a585e・0xc6307994・0x79eb8e01・0x0000004c、linea 0xc5ad90ca、gnosis 0x17fc3813、kaia 0xf577b34e、mantle 0x12517ec7、sonic 0x06afa7ca、base 0xd985b9fe・0xd8daf12b、ethereum 0x26c8de1b、bsc 0x00f7e25d＝USDT −54〜−60 と別トークン＋）、答え待ち 4 組（base 0x1b015b35・0x8afc3a57・0xd105fbbc、bsc 0x12d83450。受領書 0〜1 件）。
- **道具の表で「両側の売買」になるが中身が違う 1 組**：polygon 0x1458a8d2→0xcbf4cda6。受領書 3 件とも USDC.e を払って DAI を多く受け取り、差は +3.71〜+3.92 ドル（安定コイン同士）、ガス 8.5 POL。ただし 1 取引にログ 2,613 件・ガス 3,000 万で、丸めの悪用の疑いが残る → notes/ledger/polygon-0x1458a8d2.md に**保留**で書いた。gnosis 0x3617cb13→0x5302d26c は WETH→wstETH の在庫の売買でまねない。
- plausible の答え（base 6・ethereum 18、うち not_found 5）：base 0x61040e14（関数 0x00002082）と 0x08fb3354（0x000000d5）、ethereum 0x23617e59（Universal Router 0x3593564c）・0x02912516・0xeff6cb8b・0xf007476b・0x6a000f20 は、どれも複数の送り主が 1 回ずつ呼び、送り主か契約の側で増えたものと減ったものの両方 ＝ 公開の入口の利用者・両側の売買。まねない。残る plausible で台帳に無い送り主は base 0xb8d70514→0xe4a42541 の 1 人（証拠 3 件の受領書は答え待ち）。
- 22:48 JST より後の当たり（--since-t 1797688080）：深掘り候補 0。
- **調査専用の単位（research: 1）**：wiki の runner_ds.scoreboard.json に 11 本（見た単位 11）。候補があったのは 3 本・拾った候補は取引 16 件・アドレス 17 個：ds_scout_cow_settlement（CoW の solver 4 人。単位の推定は 4 人とも 24 時間でマイナス −53〜−101 ドル。solver は保証金つきの係なのでまねない見込み）、ds_scout_bundler_profit（ERC-4337 のバンドラー 7 人・推定 +58〜+345 ドル/日。**読んだ数字**。もうけは native で払われるので受領書の ERC20 の差し引きには出ない）、cx_sonic_peer_router_scout（sonic 1 件）。残り 8 本は結果が空（エラーの累計：ds_scout_forensics_arbitrum 261・cx_sonic_peer_router_scout 219・ds_scout_l2_liq_comet 202・ds_xvenue_dex_dex_bsc 115・ds_scout_forensics_base 96 ほか）。受領書でプラスと確かめたもの 0（答え待ち）。
- DefiLlama 調査：index.json が 23:04 JST に更新（meta の直し P98 が効いた）。list_rows_seen 4,362 → 4,407/5,126、候補あり 88 → 89、tvl_share_done 0.8383、今も Arbitrum。
- 結論：この回に仕分けたのは受領書 71 件（候補 18 組・plausible 7 つの呼び出し先）＋research の単位 11 本。**まねる相手 0、保留 1（polygon 0x1458a8d2）**。次に作る上位 5 件：無し。
- 出した依頼 5 本：scout-20261219-2310-deep-polygon-0xcbf4（txs 19・calls 33）、-cand3-base（10）、-cand3-bsc（5）、-research-ethereum（15）、-research-sonic（1）。答えは次の回に読む。

## 追記 23:20 JST（scout-pc、読むだけ・wiki 23:02 版）
- 前の回（23:08 push）から wiki は新しくなっておらず、23:10 に出した依頼 5 本の答え・新しい当たり・新しい plausible は無い（**未確認（答え待ち）**のまま：polygon 0x1458a8d2 の深掘り、base 3 組・bsc 1 組、research の候補 16 件）。
- DefiLlama 調査の Arbitrum 61〜182 行（122 行）を仕分けた（notes/protocols/arbitrum-llama-20261219-2315.md）：候補ありは UFarm Digital の 1 行だけで、中身は Uniswap v3 の NFT 係（0xc36442b4）で自分の LP の手数料を受け取る利用者（USDC +0.001448／2 回）＝取れない。候補なし 2・触らない（法律）3・イベント無しなど 116。まねる相手 0。
- この回に仕分けた件数：プロトコル 122 行。次に作る上位 5 件：無し（変わらず）。
- テスト：839 通過・2 失敗。失敗はこの回の変更（ノートだけ）と無関係で、オーナーの limits.yaml の更新（3887ece5）の後から：tests/test_liq_flash_l2.py::test_load_limits_reads_owner_file（テストは ethereum の max_gas_gwei を 0 と決め打ち、今の値は 0.3）と tests/test_relay_live_chains.py::test_real_limits_chains_have_live_provider（limits.yaml に mantle があるが、中継の live レーンに mantle の接続先が無い）。偵察役は limits・deploy・テストに触らないので、直すのは本番運用役・メタ役。mantle の live の接続先が無い間、mantle の本番 bot は中継で読めない見込み（**未確認**）。

## 追記 23:30 JST（scout-pc、読むだけ・wiki 23:18 版）
- 23:10 に出した依頼 5 本の答えはまだ無い（rpc_answers/index.json は 23:00 JST 版・pending 0）。**未確認（答え待ち）**のまま：polygon 0x1458a8d2 の深掘り、base 3 組・bsc 1 組、research の候補 16 件。新しい plausible も無い。
- 流し見の当たりを仕分け直した（tools/scout_batch_hits.py、全期間 76,304 件・11,251 組・42 チェーン。前の回 75,875 件・11,210 組から +429 件・+41 組）。22:48 JST より後の当たり 874 件・481 組は深掘り候補 0。全期間では深掘り候補 6 組で、新しく入ったのは 2 組：base 0x6abea499→0xeb7c90d3（4 回・14.1 時間・流し見の純益 +10.52 ドル、関数 0xc6223fc5・0x95dd87c6）と bsc 0x4f9eb8b7→0x42582479（3 回・28.8 時間・+2.65 ドル、関数 0x9bd09ca4）。どちらも**読んだ数字**で、受領書は依頼した（scout-20261219-2330-cand4-base＝2 件、-cand4-bsc＝1 件）。前の回の 18 組のうち 14 組が両側の売買だったので、これも同じ見込み。
- DefiLlama 調査の Arbitrum 183〜239 行（57 行）を仕分けた（notes/protocols/arbitrum-llama-20261219-2330.md）：候補ありは Krystal と Saffron Vaults の 2 行で、どちらも Uniswap v3 の NFT 係（0xc36442b4）の利用者が自分の LP の手数料を受け取っているだけ（同じ送り主・同じ数字を二重に数えている）＝取れない。触らない（法律）3、残り 52 はイベント無し・読めないなど。index.json：list_rows_seen 4,407 → 4,464/5,126、候補あり 89 → 91、tvl_share_done 0.8382、今も Arbitrum（239/1,081 行）。
- この回に仕分けた件数：当たり 874 件（481 組）＋プロトコル 57 行。**まねる相手 0**、保留 1（polygon 0x1458a8d2、変わらず）。次に作る上位 5 件：無し。
- 提案（偵察役は道具を直さない）：tools/llama_survey.py が各チェーンの NonfungiblePositionManager（Arbitrum は 0xc36442b4…）を共有の契約として飛ばせば、UFarm・Krystal・Saffron のような「LP の利用者を候補と数える」行が出なくなる。

## 追記 23:40 JST（scout-pc、調査専用の単位・wiki 23:18 版）
- 調査専用の単位（research: 1）は wiki の runner_ds.scoreboard.json に 23 本（前の回 11 本 → 見た単位 23、新しく見た 12 本）。新しい 12 本のうち候補があったのは 3 本・拾った候補は取引 6 件・アドレス 5 個、残り 9 本は結果が空（ds_scout_liq_aave_wide・l2_comet_auction・liq_katana・liq_aave_sonic・earners_arbitrum_optimism・earners_alt_l2・cross_venue_split・bridge_mint_lag・beefy_harvest_keepers・crash_liq_leftovers・forensics_avalanche・forensics_ethereum・bridged_lag_zksync のうち空のもの）。
  - ds_scout_dex_swap_bnb：bsc 0xe4846280→0xb300000b、1 回・推定 +2.66 ドル（**読んだ数字**）。1 回だけなので稼ぎ手とは言えない。
  - ds_scout_leftover_share：ethereum 0x68119328、Aave v3（0x87870bca）の WBTC 担保の清算 2 件を 1 人で取り、推定 +578 ドル（**読んだ数字**。証拠の取引は 1 件が 2 回書かれている）。Ethereum の Aave 本体は速さ勝負の本場で、台帳の既知の型（清算）。
  - ds_scout_bridged_lag_linea：linea 0x23546c96 は関数 0xa9059cbb（ただの transfer）で推定 +3,007 万ドル/日 ＝ **値段か数え方の間違い**（送金を純益と数えている）。0xce1a4bcb と 0x8efd385a は同じ契約 0x0b64ba23 の 0xad271fa3 で +73.4 ドルずつ（**読んだ数字**）。
- 5 人とも 23:18 JST に notes/earners へ自動で書かれている（earn/harvest の d8b1abfe）ので、値段付きの確かめは u_earner_verify が行う。形（片側か両側か）を見るため受領書も依頼した：scout-20261219-2335-research2-bsc（1）・-ethereum（1）・-linea（4）。受領書でプラスと確かめたもの 0（答え待ち）。
- plausible（u_earner_verify）で台帳に無い送り主は 5 人に増えた（前の回 1 人）：base 0xb8d70514→0xe4a42541（0x42377c20）、ethereum 0x5614c860→0x38b0c12a（0xb1268765）・0x7767fea8→0xbd7d6a9a と 0x7d63a725→0xd322a490（どちらも 0x80500d20）・0xbe30de53→0xd2666ef1（0x1fff991f）。額は流し見の値（**読んだ数字**）。証拠の取引 13 件はどの依頼にも入っていなかったので依頼した：scout-20261219-2340-plausible-base（3）・-ethereum（10）。tx_skim・event_ledger の送り主で台帳に無いものは 0（tools/scout_batch_skim.py）。

## 追記 23:45 JST（scout-pc、読むだけ・wiki 23:32 版）
- 仮説：23:10 に頼んだ 5 本の答えで、保留の polygon 0x1458a8d2 が「ふつうの価格差の裁定」か「プールの計算の穴」か決まる。残りの候補に受け取りの相手がいるか。
- 測定：答え 5 本は 23:17 JST に届いた（受領書 50 件・calls 33）。
  - **polygon 0x1458a8d2→0xcbf4cda6 は「まねない」に変更**（notes/ledger/polygon-0x1458a8d2.md）。相手は Uniswap v3 の USDC.e/DAI（fee 100）と、名前「aUSDC-DAI」の別の AMM（0x9e31214d、残高 2 万ドル×2）。1 取引の中で aUSDC-DAI に流動性を入れて抜く組を 11〜118 回くり返し、最後に Uniswap v3 で 1 回戻す（tx 0x6b43cb7b…・ブロック 99316315・ログ 2,613 件）。受領書 22 件で +25.05 ドル（安定コイン＝1 ドル）・ガス 68.53 POL、もうけは回数にほぼ比例（1 回の出し入れで約 0.03 ドル）。小分けでだけ出るもうけ＝プールの計算のずれに頼る形で、CLAUDE.md 3 章にかかるおそれ（コードは読んでいないので脆弱性とは**未確認**）。
  - 流し見の深掘り候補 6 組（全期間 76,848 件・11,290 組）：まねない（両側の売買）4 組（base 0x1b015b35・0x8afc3a57・0xd105fbbc、bsc 0x12d83450）、答え待ち 2 組（23:30 に頼んだ base 0x6abea499・bsc 0x4f9eb8b7）。notes/ledger/batch-20261219-2345-candcheck.md。
  - research の候補の受領書 16 件：CoW の solver 4 人は決済の契約（0x9008d19f）に残る手数料で本人の受け取りではない＝まねない（係）。ERC-4337 のバンドラー 7 件は ERC20 の出入り 0 で、native のもうけは受領書の要約では**確かめられない**（保留・作らない）。sonic 1 件は KyberSwap の利用者。
  - 23:18 JST より後の当たり 374 件（234 組・22 チェーン）：深掘り候補 0。
  - DefiLlama 調査の Arbitrum 240〜288 行（49 行。notes/protocols/arbitrum-llama-20261219-2345.md）：候補あり 0、触らない（法律）4、利用者だけ 4、イベント無しなど 41。index.json：list_rows_seen 4,464 → 4,513/5,126、候補あり 91（変わらず）、tvl_share_done 0.8382。
- 結論：この回に仕分けたのは受領書 50 件（候補 6 組・research 13 組・polygon 19 件）＋当たり 374 件（234 組）＋プロトコル 49 行。**まねる相手 0、保留 0**（polygon はまねないへ）。23:10 の表の 18 組は答えが出そろい、受け取り（gain・loop_pos）が続く相手は 0。次に作る上位 5 件：無し。台帳に足すべき署名：無し。
- 答え待ち（23:30〜23:40 の依頼 7 本・19 件）：cand4-base・-bsc、research2-bsc・-ethereum・-linea、plausible-base・-ethereum。新しい依頼は出していない。


## 追記 23:50 JST（scout-pc、読むだけ・wiki 23:32 版のまま）
- 仮説：23:30〜23:40 に頼んだ 7 本の答えか、新しい当たり・DefiLlama の行が届いている。
- 測定：wiki は 23:32 JST 版のまま（06c805b2。23:42 JST に 2 回取り直して同じ）。答え 7 本（cand4-base・-bsc、research2-bsc・-ethereum・-linea、plausible-base・-ethereum）は未着。当たりは 56,392 行＋scan 24,147 行で前の回と同じ、llama_survey の index.json も list_rows_seen 4,513/5,126・候補あり 91・Arbitrum 288/1,081 行で同じ。候補ありの 186 行（arbitrum 9・base 34・bsc 8・ethereum 135）を notes/protocols と突き合わせ、名前で当たらない 12 行（Curve DEX・Stake DAO Yield・Orion Pools・Parallel Staking・TempleDAO・UFarm・Krystal）は、どれも親プロトコルの名前か送り主（0xf958627c・0x8d1627dc・0x4c521367 など）で既にノートにあると確かめた。
- 結論：この回に新しく仕分けたもの 0 件（突き合わせ 186 行は確かめ直しだけ）。まねる相手 0、新しい依頼 0。答え待ち 7 本は次の回に読む。


## 追記 23:55 JST（scout-pc、読むだけ・wiki 23:48 版）
- 仮説：23:30〜23:40 に頼んだ 7 本の答えの中に、受領書で受け取りが続く相手がいるか。
- 測定：答えは 5 本届いた（23:30 JST、受領書 9 件）。plausible-base・-ethereum の 2 本（13 件）は pending のまま＝**未確認（答え待ち）**。
  - base 0x6abea499→0xeb7c90d3（関数 0x95dd87c6、ブロック 72495098・72495099）：契約がトークン 0xfb31f85a を 11,550 枚・2,310 枚売って USDC +86.87・+17.39 を受け取る（tx 0xf35bc74e…・0x6c64272f…）＝在庫の売り。**まねない（両側の売買）**。
  - bsc 0x4f9eb8b7→0x42582479（0x9bd09ca4、ブロック 140270601）：契約が USDC +32.48 を受け取りトークン 0x53ec33cd を払う（tx 0x39a6fdeb…）。受領書 1 件で形は売買。残り 2 件は答え待ち。
  - research の bsc 0xe4846280→0xb300000b（tx 0x0fc777b2…）：value 0.0059 BNB を払って USDT +2.687 を受け取る売買。単位の「+2.66 ドル」は受け取った USDT をそのまま純益に数えたもの（native の支払いを引いていない）。道具の表では loop_pos になる（native の出が受領書の要約に無いため）が、**まねない（利用者の売買）**。
  - research の ethereum（tx 0xbb2e4fd2…、ブロック 26660859）：送り主は 0xb18ee231、契約 0x43f3c246（関数 0xcf15df9e）。契約の WETH −5.6167 を払い WBTC +0.19797562 を受け取る、Aave v3 の清算（借り手 0xdd2336db の aWBTC と WETH の借りが消える）。**自己資金（契約の在庫）で払う清算**で、単位が書いた 0x68119328 は送り主でも契約でもない。純益は値段が要るので**未確認**（u_earner_verify 待ち）。Ethereum の Aave 本体＝既知の型・速さ勝負で、新しくまねる相手ではない。
  - research の linea：0x23546c96 は transfer（−42.02）のあと 0x40b977dd で同じトークン 41.98 と別トークン 44.65 を受け取る＝預けて引き出す利用者（+3,007 万ドル/日は数え違い）。0xce1a4bcb・0x8efd385a（契約 0x0b64ba23・0xad271fa3）は、トークン 0x5ec5b1e9 を 3,292〜3,295 払って（大半は 0x0 へ焼く）USDC +0.1838 を受け取るだけ＝利用者。+73.4 ドルは値段の付け違い。**3 人ともまねない**。
  - 23:32 JST より後の当たり 393 件（254 組・20 チェーン。--since-t 1797690720）：台帳にあり 171・台帳にあり（呼び出し先）56・小さい 24・確かめ済み（no_profit）3・深掘り候補 0。
  - 全期間の当たり 77,243 件（11,316 組）の深掘り候補 6 組（notes/ledger/batch-20261219-2355-candcheck.md）：まねない 1（base 0x6abea499）、答え待ち 5。新しく入った 4 組は polygon 0xf9d37c9b→0x1b47e9b1（3 回・+14.91 ドル。関数 0x6a761202＝Safe の execTransaction なので持ち主の操作の見込み）、base 0x03a76cd8→0x136fa001（3 回・+5.37）、bsc 0xad79d89a→0xf09541b6（3 回・+7.25）、hemi 0xe42af614→0xde42a179（3 回・+4.29）。額は**読んだ数字**。
  - **調査専用の単位（research: 1）**：wiki の runner_ds.scoreboard.json（23:44 JST 版）に 65 本（前の回 23 本 → 見た単位 65、新しく見た 42 本）。新しい 42 本のうち earners に候補があったのは 6 本・取引 16 件・送り主 16 人、残り 36 本は結果が空。
    - ds_scout_thin_backrun_bsc 7 人（推定 +1.75〜−4.07 ドル/日、プラスは 3 人でうち 2 人は 0.02 ドル以下）・_plasma 3 人（1 回 0.00001 ドル台）・_fantom 1 人（0.03 ドル/日）・_ethereum 1 人（0x05208eb9、+3.09）＝同じブロックの逆向きの swap。どれも 1 回ずつで額が小さい。
    - ds_scout_bridged_lag_fantom_avalanche：avalanche 0xf8d7467c（1 回 +11.80 ドルを 288 倍して +3,399 ドル/日と書いている＝100 秒の窓の引き伸ばし）、fantom 0x7d699553（関数 0x0e5c011e＝harvest、0.0001 ドル）。
    - ds_scout_liq_emerging：linea 0x2ac721a6→0xc6ff96ae、清算 3 回で +1.00 ドル/日（Aave 型の清算。小さい）。
    - どれも**読んだ数字**。受領書でプラスと確かめたもの 0。エラーの累計が多い単位：ds_scout_bridged_lag_l2 578・ds_scout_liq_minor_l2 375・ds_scout_earners_extra_chains 372・ds_scout_liq_aave_wide 353。
  - DefiLlama 調査の Arbitrum 289〜348 行（60 行。notes/protocols/arbitrum-llama-20261219-2355.md）：読んだ取引 0・候補 0（no_contract_on_chain 43・adapter_unreadable 12・no_address 2・取引所 2・触らない（法律）1）。index.json：list_rows_seen 4,513 → 4,573/5,116、候補あり 91（変わらず）、tvl_share_done 0.8379。
- 結論：この回に仕分けたのは受領書 9 件（候補 2 組・research 5 組）＋当たり 393 件（254 組）＋research の単位 42 本＋プロトコル 60 行。**まねる相手 0**。次に作る上位 5 件：無し。台帳に足すべき署名：無し。
- 出した依頼 10 本（27 件）：scout-20261219-2355-cand5-{base 2・bsc 2・hemi 3・polygon 3}、-research3-{avalanche 1・bsc 7・ethereum 1・fantom 2・linea 2・plasma 3}。答え待ちは 23:40 の plausible 2 本と合わせて 12 本。
- 提案（メタ役・作り手へ）：(1) Arbitrum の 289 行からは 60/60 が読めていない（no_contract_on_chain 43）。Venus Isolated Pools・Clipper など契約があるはずの行も入っているので、アドレスの拾い方の確かめが要る。(2) research の単位が 100〜300 秒の窓の 1 回を 288 倍・864 倍して 1 日の額にしている（avalanche +3,399、linea +3,007 万）。count_window が 1 のものは earners に出さないほうが、偵察の依頼が減る。


## 追記 12-20 00:05 JST（scout-pc、読むだけ・wiki 23:48 版）
- 仮説：23:55 の回のあとに、新しい答え・当たり・research の結果・DefiLlama の行が届いているか。
- 測定：wiki の最新は 23:48 JST 版のまま（00:05 に 2 回 fetch して確認）。status/rpc_answers/index.json は 23:31 JST 版で、答え待ち 12 本（23:40 の plausible 2 本・23:55 の cand5 4 本・research3 6 本）はどれも未着。llama_survey の Arbitrum は 348/1,071 行のまま（348 行まで仕分け済み）。
- 結論：この回に新しく仕分けたもの 0 件、新しい依頼 0。まねる相手 0。答え待ち 12 本は**未確認（答え待ち）**のまま次の回に読む。


## 追記 12-20 00:15 JST（scout-pc、読むだけ・wiki 00:05 版）
- 仮説：00:05 版で届いた答え・当たり・行の中に、受領書で受け取りが続く相手がいるか。
- 測定：
  - 答え 2 本（plausible-base 3 件・-ethereum 10 件、受領書 13 件）：base の 3 件は契約 0xe4a42541（関数 0x42377c20）が自分の USDC・WETH を払ってトークンを受け取る在庫の売買、ethereum の 10 件は Morpho で借りる利用者 2・Aave 型の入口で ETH を引き出す利用者 5・cbBTC→LBTC の売買 3。**13 件ともまねない**（notes/ledger/batch-20261220-0010-plausible-answers.md、測った数字）。
  - 23:48 JST より後の当たり 371 件（236 組・19 チェーン。--since-t 1797691680）：台帳にあり 144・台帳にあり（呼び出し先）78・小さい 13・確かめ済み（no_profit）1・深掘り候補 0。
  - 全期間の深掘り候補 6 組（notes/ledger/batch-20261220-0010-candcheck.md）：6 組とも答え待ち。新しく入ったのは base 0x5cd3de27→0xaf713b07（3 回・+9.81 ドル＝**読んだ数字**。関数 0x414bf389＝exactInputSingle なのでルーターの利用者の見込み）。前の回の base 0x6abea499 は「まねない」が台帳に入って候補から外れた。
  - 調査専用の単位（research: 1）：65 → 77 本（新しく 12 本）。まだ頼んでいない取引を持つ単位 7 本。earners に候補があるのは 3 本：ds_scout_thin_backrun_avalanche（0xdaa418e7、288 秒の窓の 1 回を 300 回/日に引き伸ばして +134.5 ドル/日）、ds_scout_xvenue_l2_stables（arbitrum 0x8309fe2e、5 分の窓を 288 倍して +63 万ドル/日＝数え違いの見込み）、ds_scout_getlogs_fallback（mantle 0x9208b0db、Aave 型の清算 1 回 +0.0125 ドル）。ds_scout_forensics_sonic・ds_scout_bridge_thin_swap_earners の取引は呼び出し先が 0x6131b5fa（KyberSwap のルーター）＝公開の入口の利用者なので頼まない。どれも**読んだ数字**、受領書でプラスと確かめたもの 0。
  - DefiLlama 調査の Arbitrum 349〜408 行（60 行。notes/protocols/arbitrum-llama-20261220-0010.md）：読んだ取引 30・候補 0（no_logs 29・adapter_unreadable 20・no_candidate 5・触らない（法律）3・ほか 3）。index.json：list_rows_seen 4,573 → 4,633/5,126、候補あり 91（変わらず）、tvl_share_done 0.8379。
- 結論：この回に仕分けたのは受領書 13 件（12 組）＋当たり 371 件（236 組）＋research の単位 12 本＋プロトコル 60 行。**まねる相手 0**。次に作る上位 5 件：無し。台帳に足すべき署名：無し。
- 出した依頼 4 本（6 件）：scout-20261220-0010-cand6-base 3、-research4-{avalanche 1・arbitrum 1・mantle 1}。23:55 の 10 本（27 件）は index.json（23:46 JST 版）にまだ載っておらず**未確認（答え待ち）**。

## 追記 12-20 00:20 JST（scout-pc、読むだけ）
- 測定：wiki の最新は 00:05 JST 版のまま（00:14・00:15 に 2 回 fetch して確認）。前の回（00:15 の追記）がこの版を仕分け済み。status/rpc_answers/index.json は 23:46 JST 版（answered_total 558・pending 0）で、23:55 の 10 本（27 件）と 00:10 の 4 本（6 件）は未着。llama_survey の Arbitrum は 408/1,081 行のまま（408 行まで仕分け済み）。
- 結論：この回に新しく仕分けたもの 0 件、新しい依頼 0。まねる相手 0。答え待ち 14 本は**未確認（答え待ち）**のまま次の回に読む。

## 追記 12-20 00:30 JST（scout-pc、読むだけ・wiki 00:24 版）
- 仮説：23:55 に頼んだ 10 本の答えの中に、受領書で受け取りが続く相手がいるか。
- 測定：答えは 10 本とも届いた（00:00 JST、受領書 26 件・19 組。notes/ledger/batch-20261220-0025-answers.md、測った数字）。
  - 候補 4 組は**まねない（両側の売買）**（notes/ledger/batch-20261220-0025-candcheck.md）：polygon 0xf9d37c9b→0x1b47e9b1（Safe の execTransaction 3 件、ブロック 99281150・99288378・99323461。Safe がトークン 0xc011a7e1 を 15,280／9,172／8,820 枚焼いて同じ枚数の USDC.e を 0xc417fd8e から受け取る＝持ち主の 1 対 1 の払い戻し。流し見の +14.91 ドルは値段の付け違い）、base 0x03a76cd8（2 件で USDC −435.2）、bsc 0xad79d89a（2 件で USDT −955.9）、hemi 0xe42af614（3 件とも swap）。
  - research の候補：avalanche 0xf8d7467c（tx 0x963fba1b…、ブロック 103555147）は自分のトークン 0x420fca01 を売って WAVAX +16.43 を受け取る売買（単位の +11.80 ドルは売り上げ）＝まねない。linea 0xf470da5c→0x2ac721a6（2 件、ブロック 32938935・32939006）は契約にトークン 0xe5d7c2a4 が残る清算の形だが額は極小（単位の値で 1 日 +1.00 ドル）。fantom 0x7d699553 は harvest（0x0e5c011e）で呼び手の取り分は極小、0x16a49d81 は wFTM +0.1458・ガス 0.039 FTM の小口の輪。bsc 7 件・plasma 3 件・ethereum 1 件は WBNB +0.0004〜+0.0016、WETH +0.002 などの小口か、増えないもの。**受領書でガスを大きく上回る受け取りが続く相手は 0**。
  - 00:05 JST より後の当たり 294 件（203 組・19 チェーン。--since-t 1797692700）：台帳にあり 122・台帳にあり（呼び出し先）64・小さい 10・確かめ済み 7・深掘り候補 0。全期間 78,277 件（11,399 組）の深掘り候補 6 組は、まねない 4・答え待ち 2（base 0x5cd3de27＝00:10 の cand6 の答え待ち、bsc 0x4f9eb8b7＝受領書 1 件）。
  - 調査専用の単位（research: 1）：runner_ds.scoreboard.json に 91 本（前の回 77 本）。新しい 14 本の中身はこの回では**未確認**（次の回に読む）。
  - DefiLlama 調査：index.json は list_rows_seen 4,633 → 4,693/5,126、候補あり 91（変わらず）、tvl_share_done 0.838、今も Arbitrum。409 行からの仕分けはこの回では**していない**（次の回）。
- 結論：この回に仕分けたのは受領書 26 件（19 組）＋当たり 294 件（203 組）。**まねる相手 0**。次に作る上位 5 件：無し。新しい依頼 0。00:10 の 4 本（6 件）は答え待ち。テストはこの回は回していない（ノートだけの追加）。
