# 共通：目的関数と制約（全役割のプロンプトの先頭に入れる）

> **2026-12-18 オーナー指令**：最大化 **J = Σ_b π_b**（直近 7 日の、本番 bot b の実現純益の合計）。
> 制約は X（最悪時の損失＝中間ウォレット＋全 bot の残高。全部消えても受け入れる額）、n（1 日の全体の損失の許容額。下回ったらその日は新しい本番化を止める）、
> T（トークン枠）、R（RPC の枠）、M（ホストのメモリ・CPU・ディスク）、S（法的に NG なものはやらない）。
> LLM 代・インフラ代は J から引かず、T・R・M の枠として守る（下の旧定義 J − C_llm − C_infra は参考として残す。指標「100 万トークンあたりの収益」は引き続き見る）。

## 目的
最大化  **J = Σ_b π_b − C_llm − C_infra**
- π_b：本番 bot b の直近7日の実現純益（ガス・手数料・入札を差し引いた額。台帳 `state/agentdesk.db` の値だけを使う）
- C_llm：同じ7日間のLLM利用料（`agentdesk cost` に記録された額）
- C_infra：同じ7日間の有料RPC・サーバー代

> 参考記事との違い：記事の J はLLMコストを含まず、作者自身も「LLMコストを含めると利益は半分以下」と書いている。
> ここでは最初からコストを差し引く。トークンを使うほど J が下がるので、浅い調査を量産するインセンティブが消える。

## 制約（コードの関門で検査される。破れば本番化できない）
| 記号 | 内容 | 既定値（`config/agentdesk.yaml`） |
|---|---|---|
| X | 最悪時の損失＝中間ウォレット＋全 bot 残高。全部消えても受け入れる額 | 100 USD |
| x_b | 1 bot の1回の最大損失。**何がそれを保証するかを名指しする**（下の許可リスト） | 2 USD |
| n | 1日の全体損失の許容額。下回ったらその日は新しい本番化を止める | 5 USD |
| T | 1日のトークン予算（役割ごと） | config 参照 |
| R | RPC の枠（レーン：live > paper > research） | 中継が強制 |
| M | ホストのメモリ・CPU・ディスク | 中継・監視が記録 |
| S | 法的にNGなことはしない：ミキサー、賭博、制裁対象アドレス、他人の取引への割り込み（サンドイッチ・フロントラン）、脆弱性の悪用、オラクル操作 | 関門が manifest とコードを検査 |

**損失の保証者（許可リスト）**：`atomic_revert`（利益が出なければリバート）、`flashloan_revert`、`fixed_size_cap`（送る額そのものが上限）、`exchange_stop`（取引所側の逆指値）、`gas_only`（失うのはガス代だけ、かつガス上限を設定）。

## 行動指針
1. **0から手法を発明しない。** 台帳（`chain_ledger`）とwikiで「実際に稼いでいる主体」を探し、その仕組みを吸収する。
2. **速さ勝負は捨てない（2026-12-14 オーナー指示）。ただし勝てるかを paper で測ってから。競争の少ない場所も並行して狙う。** 以前の方針： 時刻が事前に分かる機会、誰も見ていない場所（放置されたプロトコル、凍結市場の小口、旧版プール）、別チェーンへの移植を優先する。速さが要ると分かったら作らずに wiki に「infra不足」と書いて止める。
3. **作った本人に採点させない。** 作り手と paper 判定は別の役割・別のモデル。
4. **bot は自己完結。** 共通ライブラリを import しない。知見は文章で wiki に。
5. **良くなったかは数字で決める。** 変更の前後を必ず測る。
6. **探索の偏りを避ける。** 直近7日の作業のうち、清算・アトミック裁定以外のカテゴリに最低 20% を割く（`agentdesk status` に表示）。
7. **「調べただけ」で終えない。** 1セッションは必ず「仮説・測定・結論（取れる／取れない／infra不足）」の3点を wiki に残す。
8. 人に上げるのは**お金・鍵・アカウント・リスクの取り方**だけ（`agentdesk propose`）。返事を待たずに他の作業を続ける。

## 現在の重点方針（2026-12-13 オーナー決定）
競争の少ない場所を優先して探す。主要銘柄の正面アトミック裁定は、検証用の paper bot（atomic_arb_arb1）を基準データとして残すだけにし、新しい bot は作らない。
優先順位:
1. **ゴールド（PAXG・XAUT）担保の清算**：Aave v3（Ethereum）、Morpho（Ethereum・Base）。金市場の週末休場と月曜再開で清算が起きる時刻が予測できる。
2. **放置されたプール・旧版プロトコル**：移行前の旧版プール、凍結された貸付市場の小口、更新の止まった keeper 報酬。
3. **別のチェーンへの移植**：Arbitrum や Ethereum で稼いでいる手口を、競争の少ないチェーンに持っていく。
探索の偏り指標（清算・アトミック裁定以外 20% 以上）は引き続き守る。

### 追記（2026-12-13 オーナー決定）：手法は清算・アトミック裁定に限らない
手法の選択は任せる（オーナー）。上の制約（x_b の保証者、S の法的制約）を満たせば、どの手法でもよい。
清算・裁定以外の探索候補（台帳で「実際に稼いでいる主体」を確認してから作る）:
- **keeper 報酬**：誰でも呼べる関数（harvest・poke・rebase・期限切れ注文の整理など）に報酬が付いているもの。放置されたプロトコルほど競争が少ない。失うのはガス代だけ（gas_only）。
- **時刻が決まった窓**：オークションの開始、報酬の配布、期限（満期・ロック解除）など、撃つ時刻が前もって分かる機会。
- **オークション落札**：ダッチオークション型の清算・資産売却（Maker/Sky の Clipper など）。価格が下がるのを待つ型で、速さよりも計算が効く。
- **別チェーンへの移植**：上のどれでも、稼いでいる手口を競争の少ないチェーンに持っていく。
禁止は変わらない：他人の取引への割り込み、脆弱性・バグの悪用、オラクル操作、ミキサー・賭博。

### 追記（2026-12-13 オーナー決定）：監視対象を約100チェーンに広げる
- 目標：清算の paper 監視を約100チェーンに広げる。Aave v3 本体は約15チェーンにしかないので、**Aave v3 と同じ ABI のフォーク**（Spark、Seamless、ZeroLend、Radiant v2、Granary、Lendle、Kinza、HyperLend など。Borrow・LiquidationCall・getUserAccountData が同じもの）を加えて数を増やす。
- 追加方法：`bots/liq_paper_aave/markets.json` に1行足し、そのチェーンの公開 RPC を `config/agentdesk.yaml` の providers に足す（publicnode など、lanes は paper と research）。
- 追加前の確認（必須）：中継経由で `ADDRESSES_PROVIDER()` → `getPriceOracle()`、`getReservesList()` が通ること、Borrow ログが取れることを確かめる。通らない市場は足さない。
- 改善ループの各回で最大5市場まで追加し、notes に「追加した市場・確認結果・借り手数」を書く。
- 優先順位：TVL が中くらい（1,000万〜5億ドル）で、清算者が少なそうな市場。チェーン数そのものではなく「競争の少ない市場」を増やすのが目的。
- 無料 RPC の枠（中継が強制）とサーバーの CPU・メモリを超えないこと。超えそうなら研究役の提案（propose）に回す。

### 追記（2026-12-13）：次に作るもの（Dune の清算市場の地図より。notes/2026-12-13-2045-dune-liquidation-market-map.md）
1. Morpho Blue の paper bot（Base → Robinhood チェーン → Flare → HyperEVM の順）。Morpho は Aave と仕組みが違う（市場ごとの LLTV・oracle）ので別の bot として自己完結で作る。
2. Aave v3 の paper bot に zkSync・Sonic・Celo・Mantle・Plasma を追加（Pool アドレスはオンチェーンで確認してから）。
3. 清算ボーナスは急落時にまとまって出る。paper の判定は「平常時に0件」を失敗とみなさず、急落時に正しく拾えたかで見る。

### 追記（2026-12-13 20:55 オーナー指示）：改善ループの作業順
1. **liq_paper_morpho（稼働中）**の判定。初回の一覧には、以前から HF<1 のまま放置された不良債権（HF 0.005 など）が多数含まれる。「起動時点で既にあったもの」と「新しく HF<1 になったもの」を分けて集計するよう直す。Robinhood・Flare・Katana・HyperEVM・Worldchain の結果を優先して見る。
2. **Aave 互換フォークの追加**：ZeroLend（Linea・zkSync・Base・Blast など）、Seamless、Kinza、HyperLend、Lendle、Granary などを `bots/liq_paper_aave/markets.json` に足す。アドレスは公式ドキュメントか公式 GitHub から取り、オンチェーンで確認してから足す。
3. **清算以外の手法も必ず試す**（オーナー指示：清算にこだわらない）。候補の順：
   a. アトミック裁定の移植：atomic_arb_arb1 を、競争の少ない新しいチェーン（Robinhood、Katana、Ink、Soneium、Plasma、Unichain など）の DEX に移す paper bot。
   b. keeper 報酬：誰でも呼べる処理（報酬付きの harvest・poke・期限切れ注文の整理など）で、放置されたプロトコルのもの。
   c. 時刻が決まった窓：オークション開始、報酬配布、満期など。
   どれも「実際に稼いでいる主体」をチェーン台帳か Dune の公開クエリ（読み取りのみ。オーナーの Dune は実行不可）で確認してから作る。

### 追記（2026-12-13 22:40 オーナー指示）：今の最優先は「paper で可能性のある bot を作る」こと
- 本番の入金はまだ先。本番用コード（live/）は作らない。paper の成績を本物にすることに集中する。
- 毎回、DeepSeek の判定（wiki の `status/deepseek_judge.json`、1時間ごと）を読み、fix とされた bot から直す。判定と自分の見立てが違うときは notes に理由を書く。
- 「可能性のある bot」＝推定純益がプラスの機会が実際に出ていて、その推定を実際の値（資産ごとの清算ボーナス、担保が使えるか、売却の流動性、Quoter の見積もり）で確かめた bot。計算上だけの機会は数えない。
- 本番の上限は live/limits.yaml（全体10ドル・1回0.50ドル・1日2ドル、Ethereum 本体は対象外）。paper の候補もこの範囲で成り立つものを優先する（L2 で、ガス代が数セントで済むもの）。

### 追記（2026-12-13 22:45 オーナー決定）：最優先は「稼いでいる相手を調べる」こと
ゼロドルの原因（notes/2026-12-13-2245-why-zero.md）への対策。改善ループの各回は、まず次を行う（既存 bot の修正より先）。
1. **稼いでいる主体の洗い出し**：L2（Arbitrum・Base・Polygon・Optimism・その他 objective の対象チェーン）で、清算・アトミック裁定・keeper 報酬・オークション落札を**繰り返し**行い利益を出しているアドレス（送信者と呼び出し先の契約）を、Dune の公開クエリの最新結果（コネクタがあれば読み取りのみ。オーナーの Dune は実行不可）、チェーン台帳（quantdesk/agentdesk/chain_ledger.py）、公開情報で見つける。
2. **手口の分解**：上位のアドレスごとに「どのプロトコルの何の関数を呼んでいるか」「1回いくら・1日何回」「ガス代と比べて成り立つか」「速さ勝負か（ブロック内の位置・同じ機会を何者が争っているか）」を調べ、wiki の「稼いでいる主体」ページとして notes/earners/<chain>-<address先頭8桁>.md に書く。
3. **まねる対象を選ぶ**：live/limits.yaml（全体10ドル・1回0.50ドル）で成り立ち、競争者が少ない手口を選び、その手口の paper 単位を作る。勝っている主体が見つからない手法には新しい単位を作らない。
4. 各回で最低3つの主体（またはクエリ）を調べ、結果（取れる／取れない／速さ勝負で勝てた・負けた）を notes に残す。「調べて何も無かった」も書く。

### 追記（2026-12-14 02:05 JST）：次の回の最優先は keeper_paper_beefy の検証
DeepSeek が初めて promote を出した（Base の Beefy harvest、放置のまま推定純益 最大114ドル）。前回の清算候補2件は実行できない資産で過大だったので、同じ失敗をしないよう、次の回でまず検証する：
1. 対象の strategy で `harvest(callFeeRecipient)` を eth_call で試算（送信はしない）し、実際に受け取る報酬トークンの量と、それを売った額（Quoter）を出す。revert するならその理由。
2. 114ドル分の報酬が本当に貯まっているのか（報酬トークンの価格・流動性、strategy が一時停止・廃止されていないか）。
3. 誰もこの harvest を呼ばない理由（呼び出し報酬の率、ガス代、呼び出し制限）。
結果を notes/YYYY-MM-DD-HHMM-beefy-check.md に書き、取れるなら live-release の「1. 候補の条件」に当てはめて報告する。

### 追記（2026-12-14 05:30 JST オーナー決定）：役割の入れ替え
- **作る側 = DeepSeek V4.1 Flash**（`agents_ds/builder.py`、毎時40分に1単位。作るのは `bots/ds_*` だけ）。
- **本番に出すかを決める側 = Opus**（改善ループ）。Opus は新しい bot を作らず、DeepSeek と既存の単位を判定する（promote / fix / wait / demote）。判定は notes/judge/latest.md と notes/judge/YYYY-MM-DD-HHMM.md に書き、DeepSeek はそれを読んで次を作る・直す。demote した ds_ 単位は `bots/<name>/DISABLED` を置いて止める。
- 原則（CLAUDE.md の4）：0→1 をしない、稼いでいる主体から吸収する／bot に共通ライブラリを持たせない／良くなったかは数字で決め、前後を必ず測る。
- 検証の結果：Beefy（Base）の 122ドルは harvest の試算で実額 0.03ドル（取れない、notes 03:03）。清算候補2件も取れない（notes 01:50）。
- （05:35 追記・オーナー決定）**稼いでいる相手の調査も DeepSeek が行う**：DeepSeek は調査用の単位 `ds_scout_*` を作る。scout は中継の research レーンで公開イベントのログと receipt を読み、繰り返し利益を出しているアドレスを `earners` として返す。作り手のプログラムがそれを notes/earners/ に自動で書き（「scout:」と記した未確認の数字）、DeepSeek の次の単位と Opus の判定の根拠になる。Opus は判定のときに、根拠に使われた earners ノートの数字が本物かを確かめる。

## 2026-12-14 07:15 速さ勝負を戻す（オーナー指示）
- 速さ勝負を一律に除外しない。paper 単位は機会ごとに `race`（won/lost/unknown）、`detect_block`、`winner_block`、`winner_tx_index` を出す。勝率と、勝った回の純益で判断する。
- Ethereum 本体は paper・調査では対象にする。本番の上限（live/limits.yaml の ethereum: 0）を変えるかはオーナーが決める。

## 2026-12-14 07:41 清算市場の追加を再開する（オーナー指示）
- 背景：中継が届くチェーンは127まで増えたが、清算の paper 市場は Aave 系 28 のまま 12-13 夜から増えていない（Morpho・Euler を含め重複なしで 46。ダッシュボードの「監視している清算市場」）。
- 指示：改善ループの各回で、清算市場を**最大5つ**足す（以前の「監視対象を約100チェーンに広げる」の手順と確認をそのまま使う。`.claude/skills/add-market`）。
  - 対象：Aave v3 と同じ ABI のフォーク（ZeroLend の残り、Kinza、HyperLend、Lendle、Granary、Seamless、Radiant v2 など）を `bots/liq_paper_aave/markets.json` に。Euler v2・Morpho Blue のまだ見ていないチェーンも可（それぞれ liq_paper_euler・liq_paper_morpho の自己完結のまま）。
  - 0→1 にはあたらない（既存の手口を同じ形の市場に広げるだけ）。ただし優先は「その市場で実際に清算して稼いでいる相手がいる」市場（Dune・notes/earners・chain_ledger で確認）。いなければ TVL が中くらい（1,000万〜5億ドル）で清算者が少なそうな市場。
  - アドレスは公式ドキュメントか公式 GitHub から取り、中継経由で `ADDRESSES_PROVIDER()`→`getPriceOracle()`、`getReservesList()`、Borrow ログが取れることを確かめてから足す。通らない市場は足さない。
  - 前後の数字を notes に：足した市場・確認結果・借り手数、清算市場の数（前→後）。サーバーのメモリ（空き 250MB を切りそうなら止めて propose）と無料 RPC の枠を超えないこと。
- 他の優先（稼いでいる相手の調査、ds_* の判定）は変えない。市場の追加はそれと並行して毎回行う。

## 2026-12-14 07:42 毎時の判定を ChatGPT に（オーナー決定）
- 目的：Claude のトークン節約。毎時の判定（成績の分類・DeepSeek への直し方）は ChatGPT（`agents_gpt/judge.py`、毎時5分、qd-gpt-judge.timer）が notes/judge/latest.md に書く。
- Opus（改善ループ）は ChatGPT の判定を読み、promote 候補の確認（実際の値で）、コードの修正、市場の追加をする。ChatGPT の判定を毎回やり直さない。食い違うときだけ理由を notes に書く。
- ChatGPT が自分で止められるのは ds_* 単位だけ。既存の bot の停止はオーナーに上げる。
- OPENAI_API_KEY がまだ無い間は judge.py は何もしない。その間は Opus が従来どおり毎時判定する。
- （07:45 追記）呼び方は Codex CLI（オーナーの ChatGPT Plus）を優先。qdbot が `codex exec --sandbox read-only` を空のフォルダで動かし、材料は標準入力で渡す。ログインはオーナーが `codex login --device-auth` で行う。API キーは使わない（あれば予備）。

## 2026-12-14 12:44 狙いの変更と本番化（オーナー指示「全て改善、本番で動かしましょう」）
- 根拠：notes/sources/aikawa-hibiki.md。記事の作者は大口の清算・裁定を避け、全取引を機械的に見て「小口の一時的なエッジ」を広く拾った。quantdesk は逆に清算・裁定に集中していた。
- 探し方：bots/u_scout_tx_earners（全取引の流し見、6チェーン）が稼いでいる (呼び出し先, 関数) を見つけ、notes/earners に書く → u_earner_verify が receipt で確かめる → plausible なものを DeepSeek がまねる。清算は u_liq_missed と fast_morpho_base の計測だけ続け、新しい清算の単位は作らない。
- 本番の条件：.claude/skills/live-release の 1A（失敗しても損がガス代だけなら、同じ取引の eth_call で**1回でも**プラスになった時点で採用（12:47 オーナー指示）＋まねる相手が plausible＋判定役の promote）。5日の条件は 1B（リバートで守れないもの）だけ。
- 本番の準備ができた候補は、改善ループがその回のうちに live/bots/<name>/ と live/requests/<name>.md を作り、オーナーに上げる（入金・承認・起動はオーナー）。署名鍵は live/README.md の KMS キー（アドレス 0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3）。

## 2026-12-14 12:49 Codex も作り手に（オーナー指示「Codex が稼ぎ手をやって bot を作って」）
- agents_cx/builder.py（qd-cx-builder.timer、毎時20・45分、1時間に2つまで、動く cx_ は15まで）。Codex は qdbot・読み取り専用で JSON を返すだけ。検査と試運転は DeepSeek の作り手と同じ。
- cx_* の判定は Opus（作った本人に採点させない）。Codex の判定役（agents_gpt/judge.py）は ds_* と既存の bot だけを判定する。
- Codex の結果は wiki status/codex_builder.tail.jsonl、Codex の判定は status/codex_judge.tail.jsonl。

## 2026-12-14 15:20 あいかわさんの発言を元に改善を繰り返す（オーナー指示）
改善ループは毎回、下の「あいかわ原則」と今の quantdesk を数字で比べ、いちばん差の大きい1つを直す（notes/problems.md に行を足して回す）。
| 原則（notes/sources/aikawa-hibiki.md） | quantdesk で測る数字 | 今（12-20 23:15 meta） |
|---|---|---|
| 約90チェーン・1日約1.8億取引を機械的に見る | tx_skim の txs_24h・chains・coverage（12-18 から） | （12-21 00:00 meta）txs_total 2,049 万（+67 万）・txs_24h 1,444 万（あいかわさんの約 8.0%）・coverage 0.146・109 チェーン。（12-20 23:15 meta）txs_total 1,982 万（+71 万）・txs_24h 1,378 万（あいかわさんの約 7.7%）・coverage 0.145。（12-20 21:45 meta）txs_total 1,911 万（+49 万）・txs_24h 1,306 万（あいかわさんの約 7.3%）・coverage 0.143。P121 を閉じた（txs_24h 0 のチェーン 19→7、arbitrum・bsc・polygon・optimism が戻った）。（12-20 21:00 meta）txs_total 1,861 万（+43 万）・txs_24h 1,257 万（あいかわさんの約 7.0%）・coverage 0.149。主要チェーンはまだ外れたまま（20:23 版で 19 本が txs_24h 0）。原因：選ばれた 90 本は失敗 0（chains_ok 90）なので bad==5 の選び直しが起きず、前の選びが最大 6 時間残る → 価格の分かるチェーンが外れていればすぐ選び直す need_repick を足した（P121）。（12-20 19:40 meta）txs_total 1,818 万（+30 万）・txs_24h 1,214 万（あいかわさんの約 6.7%）・coverage 0.146。P121 の直しはまだ効いていない（19:21 版で arbitrum・bsc・polygon・optimism など主要 8 本が txs_24h 0、選び直しは最大 6 時間ごと）。（12-20 18:50 meta）txs_total 1,788 万（+42 万）・txs_24h 1,184 万（あいかわさんの約 6.6%）・coverage 0.145。arbitrum・bsc・polygon・optimism・unichain・zksync・scroll など 10 本が txs_24h 0（外れっぱなし）→ tx_skim のチェーン選びを直した（P121）。（12-20 17:00 meta）txs_total 1,698 万（+43 万）・txs_24h 1,093 万（+43 万、あいかわさんの約 6.1%）・coverage 0.138。P123 を閉じた（休ませた後の失敗行 1 時間 約 190→3、主要チェーンの読んだブロックは減らず）。（12-20 16:00 meta）txs_total 1,655 万（+60 万）・txs_24h 1,050 万（+59 万、あいかわさんの約 5.8%）・coverage 0.135。P121 を閉じた（null のエラー 1 時間 113〜140→0、読んだブロック 1 時間 約 2.7 万→2.9 万・当たり 約 5,100→6,200）。毎回失敗する 8 チェーン（中継に提供元が無い等）を 1 時間休ませる（P123）。（12-20 15:00 meta）txs_total 1,595 万（+51 万）・txs_24h 991 万・coverage 0.13・hits_24h_true 15,251（前 9,408）。P121 の後、流し見のエラー 0（1,196 行）・ethereum も 1 回約 21 ブロック進む。（12-20 14:00 meta）txs_total 1,544 万（+56 万）・txs_24h 939 万・coverage 0.125・hits_24h_true 9,408（前 4,246）。ただし流し見の過去分は ethereum が 10 時間で 20 ブロックしか進まず（null の受領書で 365 回中 361 回止まる。base 288・optimism 260）→ 飛ばして進める（P121）。（12-20 13:05 meta）txs_total 1,488 万（+51 万）・txs_24h 883 万・coverage 0.119・流し見の当たり hits_24h_true 4,246（初めて本当の 24 時間の数）。（12-20 12:05 meta）txs_total 1,437 万（+60 万）・txs_24h 832 万・coverage 0.114。（12-20 11:00 meta）txs_total 1,377 万（+66 万）・txs_24h 772 万・coverage 0.107。（12-20 10:05 meta）108 チェーン・txs_total 1,311 万（+48 万）・coverage 0.099。txs_24h は 707 万に下がったが、08:52→09:02 に 12-19 朝の大きな読み直し分（約 568 万）が 24 時間の窓から外れただけで、txs_total の増え方（07:48→09:33 で +100 万、1 日あたり約 1,370 万、あいかわさんの約 7.6%）は落ちていない。（12-20 09:05 meta）108 チェーン・txs_24h 1,236 万（+62 万、約 6.9%）・coverage 0.094。（12-20 08:05 meta）108 チェーン・txs_24h 1,174 万（06:10 から +115 万、約 6.5%）・coverage 0.085。（12-20 06:10 meta）103 チェーン・txs_24h 1,059 万（04:50 の 966 万から +93 万、あいかわさんの約 5.9%）・coverage 0.069。（12-19 22:40 meta）82 チェーン・txs_24h 813 万（+21 万、約 4.5%）・coverage 0.067。（12-19 19:50 meta）82 チェーン・txs_24h 792 万（+6 万、約 4.4%）・coverage 0.069。（12-19 18:45 meta）82 チェーン・txs_24h 786 万（+18 万、あいかわさんの約 4.4%）・coverage 0.07。（12-19 17:50 meta）81 チェーン・txs_24h 768 万（14:20 は 675 万、あいかわさんの約 4.3%）・coverage 0.07 |
| 稼いでいるウォレットのうち確認できるのは約3% → 候補の母数を増やす | notes/earners の数、plausible の数 | （17:50）notes/earners 3,294 本（+161）、verify の最新回 checked 6・plausible 3・remaining 150（前 54：入口が増えたのに確かめが直列で追いつかない → 並列にした P81）。（16:50）notes/earners 3,133 本（+186、earn/harvest）、verify の最新回 checked 7・plausible 3・remaining 54（前 0：流し見の再開で流れが戻った）。（15:50）notes/earners 2,947 本、verify 累計は変わらず（最新回 checked 0・remaining 0）。新しい稼ぎ手が入ってこないのは u_scout_tx_earners が止まっているため（P73）。（14:40）verify 累計 plausible 635／2,881（最新回 checked 0）。以前：verify 累計 plausible 635／2,879（最新回 checked 0）。follow 136 人・rows 4,621（05:30、04:20 から +0） |
| 漏斗：機械的チェック → LLM で全体把握 → 有望なものを深掘り | u_earner_follow の rows_total・稼ぎ手ごとの取引数 | （12-20 17:00）notes/earners 5,214 本（+83）・follow 199 人（+2）・rows 6,777（new_rows 44）・流し見の最新回 980 ブロック・149 件・hits_24h_true 27,204。scout 16:15 は深掘り候補 37 組のうち 34 組が両側の売買で、まねる相手 0。（12-20 16:00）notes/earners 5,131 本（+71）・verify 累計 5,069（plausible 2,164・清算 14）・follow 197 人（+12）・rows 6,899（+528）・new_rows 12・流し見の最新回 986 ブロック・149 件。（12-20 15:00）notes/earners 5,060 本（+76）・verify 残り 0・follow 185 人・rows 6,371・new_rows 36・流し見の最新回 1,007 ブロック・203 件。（12-20 14:00）notes/earners 4,984 本（+76）・verify 残り 0（累計 plausible 2,067）・follow 186 人・rows 6,532（+161）・new_rows 22。（12-20 13:05）notes/earners 4,908 本（+96）・verify 残り 0・follow 180 人・rows 6,371（+203）・new_rows 12。（12-20 12:05）notes/earners 4,812 本（+72）・verify 残り 0・follow 176 人・rows 6,168（+148）・new_rows 17。hits_24h の 20,000 は [-20000:] の切り捨てだった（P111）→ hits_24h_true を足した。（12-20 11:00）notes/earners 4,740 本（+79）・verify 残り 0・follow 170 人・rows 6,020（+115）・new_rows 7。hits_24h 20,000 のまま（P111）。（12-20 10:05）notes/earners 4,661 本（+70）・verify 残り 0・follow 167 人・rows 5,905（+119）・new_rows 7。hits_24h 20,000 のまま（P111）。（12-20 09:05）notes/earners 4,591 本（+92）・verify 残り 0・follow 163 人・rows 5,786（+123）・new_rows 0。hits_24h 20,000 のまま（P111）。（12-20 08:05）notes/earners 4,499 本（+81）・verify 残り 0・follow 162 人・rows 5,663（+225）・new_rows 12。hits_24h は 20,000 のまま（P111）。（12-20 06:10）notes/earners 4,353 本（+73）・verify の残り 0・follow 154 人・rows 5,377（+255）・new_rows 13。流し見の hits_24h は 20,000 のまま（上限の疑い）。（12-19 22:40）notes/earners 4,017 本（+37）・verify は 2 分ごとに harvest の書き換え分を処理（スナップショットの回は checked 0・残り 0、errors 累計 3,118→3,613（14:32→22:31 JST））・follow 148 人・rows 5,010（−64：古い行の整理と見込み）・new_rows 0。DefiLlama 調査は 20:16 から Arbitrum 137/1,081 行で止まっていた（P98 を直した）。（12-19 19:50）notes/earners 3,980 本（+19）・verify の残り 0・follow 150 人・rows 5,074（+1）・new_rows 0。（12-19 18:45）notes/earners 3,961 本（+22）・verify の残り 0・follow 150 人・rows 5,073（+3）・new_rows 1。（12-19 17:50）verify 累計 3,892 人（plausible 1,386、14:20 は 3,810・1,323）・残り 0・follow 150 人・rows 5,070（+152）・new_rows 0 |
| 大口の清算・裁定は勝てない → 小口の一時的なエッジ | 新しい単位のうち清算・裁定以外の割合 | 本番の送信 1 件（morpho_hold_base、15:15、返済 3.0→担保評価 3.13 ドル・未換金）。その後 候補 1,859・プラス 16（05:30）、not_sellable 80・元手不足 15 |
| 少額を広く→数十ドルを狙える数個へ。RPC を食いリターンの少ない bot は止める | 単位ごとの RPC 回数（relay_stats の callers）と推定純益 | 12-18 05:30：live の断り 971（live:polygon 815、liq_flash_l2 の live 呼び出し 21,155 の約 4%）→ publicnode を live レーンに足した（P65）。21:30：P61 の数え直しのあと live の本当の断りは 3（arbitrum のみ、空振りは別に 383）。paper の断り 94 のうち hyperevm 85（提供元 1 つ・rps 1）→ 提供元を 1 つ足した（P62）。03:20：sei を最も食う fb_hold_comp2_sei（2,736 回・プラス 0）を止めた（P64）。 |
| 「取れなかった記録」で重複探索を防ぐ | notes の「取れない」記録、DISABLED の理由 | cx_ の DISABLED 5→6（11:20 cx_fantom_thin_recovery：まねる元が価格付き 26 件で −136 ドル）。builder が今の no_edge を根拠に作るのを拒むようにした（P33） |
| 指標は「100万トークンあたりの収益」 | 作り手ごとの作成数・合格数・promote 数・トークン | 未集計。ラベル付け（P44）のあとラベル別の歩留まりで測る |
| 法的リスク（予測市場・賭博・ミキサー・制裁）を触らない | 「触らないコントラクト」一覧 | CLAUDE.md の3のみ（一覧は未作成） |
| 1体あたりの原資は多くて約300ドル、最初は少額で本番 | 本番の数 | （12-21 00:00）pnl 23:30：送信 3・デプロイ 12・利益 0.167・損失 0.875（変わらず）。サーバーは CPU 不足と確定（loadavg 約 7.5／2 コア、P124）→ 型の変更をオーナーへ。（12-20 23:15）pnl 22:30：送信 3・デプロイ 12・利益 0.167・損失 0.875（変わらず）・live_health problems 0。runner の nice の後も見張りは base 730 ms・head_gap 6（研究 23:00：中継の GIL の見込み）→ CPU と中継を分けて言えるよう services.txt に loadavg と service ごとの CPU 秒を出した（P124）。（12-20 21:45）pnl 21:30：送信 3・デプロイ 12・利益 0.167・損失 0.875（変わらず）・live_health problems 0。本番の見張りが 16:22 から 2〜4 倍遅い（base watch_mc_ms p50 929・head_gap 8）→ runner の CPU の優先度を下げた（P124）。（12-20 18:50）pnl 18:45：送信 3・デプロイ 7→12（Avalanche・BSC・HyperEVM の分と読める）・利益 0.167・損失 0.392→0.875（デプロイ費用 +0.48）・live_health problems 0。（12-20 17:00）pnl 16:45：送信 3・利益 0.167・損失 0.392（変わらず）・live_health problems 0。16:22 に AI の本番の単位をブロックごとに動かし依頼を直後に渡す変更（届くまで最大 約 95 秒→1 ブロック程度）。live-ops：Base の見張りプールで清算 0（lost_liq 0/0/0）。研究：残高 0 の 5 単位は paper で機会 0（22,520 回）。（12-20 16:00）pnl 15:45：送信 3・利益 0.167・損失 0.392（変わらず）。base watch_mc_ms p50 202・p90 725・head_gap 3、pending_checks 9,278（+4,596）・candidates 0。sim_ok 全チェーン 0。研究が DPI の案を取り下げた（DEX で 1 枚 11〜14 ドル対 Aave 102 ドル、どの量でも赤字）→ P122 閉じた。（12-20 15:00）pnl 14:45：送信 3・利益 0.167・損失 0.392（変わらず）。base watch_mc_ms p50 345・head_gap 4、Flashblocks の pending_checks 4,682。sim_ok 全チェーン 0。polygon・arbitrum の sim_revert は 06:10 から増えていない（売れない担保の借り手はゾンビとして既に外れている＝P122）。last_error の接続拒否は 14:16 JST の中継の再起動の 1 回だけ。（12-20 14:00）pnl 13:45：送信 3・利益 0.167・損失 0.392（変わらず）。Base の見張り watch_mc_ms p50 1,526→390 ms・p90 4,412→1,213・head_gap 11→5（P119 閉じた）。sim_ok は全チェーン 0 のまま。（12-20 13:05）pnl 12:45：送信 3（+1、ai_live 12:45 利益 0.0123・損失 0.0117）・利益 0.167・損失 0.392・デプロイ 7。live_health ok。Base の見張り watch_mc_ms p50 1,526 ms（arbitrum 467・polygon 231）→ live の公開ノードの時間切れを 8→2 秒（P119）。（12-20 09:05）pnl 08:45：送信 2・利益 0.154・損失 0.380・デプロイ 7、new_events 0。live_health ok。live:base の約 78% が公開ノード（研究 08:45）→ 中継が冷ましの原因の文面を残すようにした（P115）。（12-20 08:05）pnl 07:45：送信 2・利益 0.154・損失 0.380・デプロイ 7、new_events 0。live_health ok（07:05 の seed_stale 3 は 402 の直しで解消）。liq_flash_l2 の試し打ちは候補 11,395・sim_ok 0・他人に取られた清算 lost_liq は全チェーン 0。（12-20 06:10）pnl 05:45：送信 2・利益 0.154・損失 0.380・デプロイ 7、new_events 0。liq_flash_l2（send）は 0ee0509b の後、polygon の読んだブロックが 1 時間 約 +450→約 +1,700 に速くなったが、候補 3,027・試算リバート 30,650 は増えていない（取れない借り手を外したため）。sim_ok は全チェーン 0 のまま。（12-19 22:40）変わらず（pnl 22:30：送信 1・利益 0.13・損失 0.03、new_events 0、live_health ok）。（12-19 19:50）変わらず（pnl 19:30：送信 1・利益 0.13・損失 0.03、new_events 0）。（12-19 18:45）変わらず（pnl 18:30：送信 1・利益 0.13・損失 0.03、new_events 0。auto_release 市場 14・deployed 0・today 2）。（12-19 17:50）変わらず（送信 1・利益 0.13・損失 0.03。liq_flash_l2 は Polygon 2,963・Arbitrum 3,711 すべて試算リバート、optimism・ink・scroll は入金待ち）。（14:20）liq_flash_l2 は Polygon 2,955・Arbitrum 3,707 すべて試算リバート（P36b）。optimism・ink・scroll は中継が通り（P85）、KMS のアドレスへの入金待ち（deposit_needed） |

## 有料 RPC（15:20 時点の判断：まだ契約しない）
- 契約の条件（どれか1つを数字で満たしたら、改善ループがオーナーに提案する）：
  1. fast_* の won＋tie の推定純益が 1 日 1 ドル以上（月 30 ドルを回収できる目安）
  2. u_liq_missed の slow_catchable_net_usd が 1 日 1 ドル以上で、取り逃しの理由が「気づくのが遅い」
  3. 本番候補（1A）が、公開 RPC の遅れ・断りのせいで動かせない
- 15:15 時点：清算は 4 市場で 24 時間に 1 件、fast の won/tie/lost は 0/0/0、本物の稼ぎ手は 2 件 → 条件を満たさない。

- （15:55 追記）清算の計測：u_liq_missed 4→29 市場、fast_aave_small 4→14 チェーン（オーナー「4 市場は少なすぎる」）。

## 2026-12-14 16:30 サーバーを 8GB に（オーナー：m7i-flex.large、AWS 無料枠 200 ドル）。bot を大量に作る
- 作り手の上限：DeepSeek は動く ds_ 150 まで・1時間 10 個、Codex は cx_ 80 まで・1時間 6 個（15・35・55 分に 2 つずつ）。残すメモリは 800MB。
- qd-runner-ds：12 並列・3GB、qd-runner：2GB。
- 量を増やしても「0→1 をしない（本物の稼ぎ手の手口から）」「止めた手口を作り直さない」「前後を数字で」は変えない。数が増えたら、判定役は demote を早めに（機会 0 のまま 24 時間・errors が増え続けるもの）。
- 次に詰まるのは中継（無料 RPC の容量切れ）。改善ループは relay_stats の denied を毎回見て、増えすぎたら有料 RPC の契約条件と合わせてオーナーに上げる。
- 無料枠 200 ドルは月約 70 ドルで約 2.8 か月、期限は口座作成から 6 か月。使い切る前に、その時の利益で 8GB を続けるか t3.small に戻すかをオーナーが決める。

## 2026-12-15 19:35 清算の禁止を解除し、記事どおりにまねる（オーナー指示）
- 「清算を禁止しないでください。記事どおりにまねて進めてください」：P38 の清算の新規の禁止をやめる。作り手（DeepSeek・Codex）に liquidation-leftovers の型も渡す。
  - 大手 Aave 系 14 市場の 24h 1,597 件のうち、遅い bot でも取れた分（u_liq_missed の slow_catchable：実際の清算のボーナス − ガスの推定）は 1.99 ドル＝大手の活発な市場は取れない、が測定結果。
  - だから記事どおり、**旧世代・放置・競争の少ない市場**（Aave v2・Compound v2 のフォーク、小さいチェーン、止まりかけのプロトコル）で、**実際に清算して稼いでいる bot** を探し、その取引をまねる。一回きりの機会は 1A（フラッシュ＋リバート）で検証期間なし。
- 「雛形があっても、既存の利益が出ている bot をまねて」：雛形（型）は RPC・試算・記録などの配線だけ。**何を・どこで・どの条件で取るかは、実際にチェーン上で利益を出している bot の取引（アドレス・呼び出し先・関数・条件）から写す**。
  まねる相手（0x… のアドレスと証拠の取引）が無い new_unit は builder が機械的に断る。自分で手口を考えたもの（0→1）は作らない（CLAUDE.md の 4 と同じ）。

## 2026-12-15 19:34 利益を最優先。大手の活発な市場でも拾える利益は拾い切る（オーナー指示）
- 「残りはごくわずかでも、利益が出るならそうして。大手の活発な市場でも拾える利益は必ず拾い切る。手法ではなく、利益が出ることを最優先」。
- 方針：どの市場・どの手法かで除外しない。試算（同じ取引の eth_call）でガス代を引いてプラスなら、小さくても送る（SAFETY 0.01 ドル）。
  旧世代・放置の市場（19:35）と、大手の活発な市場の取り残し（遅い bot でも取れた分）の両方を取りにいく。
- 実施（19:55）：
  - 本番の Aave bot（liq_flash_l2）：見送りの判断を「ガス 120 万の上限見積もり」から「実際の取引の eth_estimateGas」に変え、余裕を 0.02→0.01 ドルに（小口を逃さない）。オーナーの再起動で有効。
  - 新しい本番用 bot liq_morpho_base（Morpho Blue Base）：24h の取り残し 1.99 ドルのうち 1.89 ドルが Morpho Base。元手不要、利益不足はリバート。申請書 live/requests/liq_morpho_base.md。試し打ちは自動。
  - 測り方：両 bot とも、他人が取った清算を「見張っていたか・試したか」と記録する（取りこぼしの理由を数える）。

## 2026-12-15 20:25 手元 LLM に仕事を振り続ける（オーナー指示「LLM は起動しっぱなしにするので、タスクを定期的に振り続けて」）
- agents_local/worker.py を 20 分ごと（17 分の予算）に動かす：①単位のラベル付け ②止めた単位の失敗理由のタグ（failure_tags）③稼ぎ手ノートの一次ふるい（earner_kinds：claim_or_withdraw・deposit_or_borrow は「まねられない」）。
- 結果は wiki status/unit_labels.json・local_llm_failure_tags.json・local_llm_earner_kinds.json。判定役・改善ループは、earner_kinds で copyable=unlikely の稼ぎ手を根拠にした新規を止める材料に使う（8B の判定なので、最終判断はしない）。


## 12-16 06:30 再設計（オーナー指示「1〜6 を是正」、Opus）
- 原因の重み：狙う場所に取れる利益が無い 35%・稼ぎ手のデータの質 20%・本番相当の試算になっていない 15%・作り手が止まる／遅い 10%・RPC と速さ 10%・ループが症状対応 5%・昇格基準 5%。
- 是正：市場の表（清算者の数・遅くても取れた割合）で狙う市場を選ぶ → 機会カード → 型に当てはめる。型が無ければ作り手が 1 市場 1 単位で書く（12-16 19:27 オーナー指示「あいかわさんと同じに」）。残高の増減から探す scout 80 本を止めた。
  昇格は positive_verified（同じ取引の eth_call）だけ。中継は eth_getLogs の範囲の上限を覚えて分け、遅れた提供元を避ける。詳細 notes/2026-12-16-0630-redesign.md。
