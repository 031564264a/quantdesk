# 改善ループ 2026-12-13 21:20（JST、オーナー依頼の手動実行）：作業順 1〜3 を優先

## 判定
- 前回（21:01）から wiki の status は 12:15Z のまま（新しい bot の stats はまだ無い）。判定は前回のノート
  （notes/2026-12-13-2101-loop-keeper-aura-arb-robinhood.md）と同じ。12:15Z の取り込みで qd-relay が再起動中＝前回の push は取り込まれた。
- メモリ：空き 411MB（12:15Z、稼働 bot 4）。前回の2本（keeper_paper_aura・arb_paper_robinhood）は 12:30Z に有効化される見込み。
  今回の2本を足すと推定で空き約 200MB。各 bot に MemoryMax（150M）を付けている。

## 直したこと（qd-sync、1件）
- 原因：12:30Z の status でも稼働 bot が4本のまま（新しい bot が有効化されていない）。調べると、前回（21:01）の修正で
  qd-sync.sh の有効化ループが `systemctl is-enabled -q $n && continue  avail=$(...)` と1行につながっていた（改行が消えた）。
  `continue` に余計な引数が付き、続く `$avail` が未定義になり `set -u` で同期スクリプトがそこで止まる
  → 新 bot の有効化も、最後の中継の再起動（Robinhood の RPC を足した config の反映）も実行されていなかった。前回の自分の誤り。
- 直したこと：
  1. 改行を戻し、`avail` が取れない時も止まらないようにした。
  2. スクリプトは最初に自分を /tmp に複製してから複製を実行する（取り込みの途中でこのファイル自身が書き換わっても、bash が別の行を読まない）。
  3. 取り込みの差分だけでなく「bot のディレクトリ（中継なら config と rpc_relay.py）の最終コミットが、サービスの起動時刻より新しい」時も再起動する。
     途中で止まった周回があっても次の周回で追いつく（今回の ZeroLend 市場追加・morpho の修正・Robinhood の RPC も、これで確実に反映される）。
  4. 新しいサービスを1つ有効化するたびに 20 秒待ってから次の空きメモリを判定する（一度に4本が通ってメモリが足りなくなるのを防ぐ）。
  5. services.txt に中継の状態（ActiveState・再起動回数・直近のログ）、有効化済みの bot 一覧、qd-sync の enabled/skip/restarted を出す。
     12:15Z と 12:30Z の status で qd-relay が activating だった理由（再起動の繰り返しか）を次回これで確かめる。
- 反映の見込み：12:45Z の周回は古いスクリプトで動くので途中で止まる可能性がある。13:00Z の周回から直ったスクリプトで動き、新しい4本の有効化と再起動が行われるはず。

## 作業順 1：liq_paper_morpho の基準と新規の分離
- 前回直した（schema v2）。次の status で baseline の内訳（baseline_bad_debt の比率）と、新規 shot の出たチェーンを見る。

## 作業順 2：Aave 互換フォークの追加（4市場、markets.json 24 → 28）
| id | チェーン | Pool | 出典 |
|---|---|---|---|
| zerolend_zksync | zksync | 0x4d9429246EA989C9CeE203B43F6d1C7D83e3B8F8 | ZeroLend 公式 docs リポジトリ security/deployed-addresses.md |
| zerolend_linea | linea | 0x2f9bB73a8e98793e26Cb2F6C4ad037BDf1C6B269 | 同上 |
| zerolend_base | base | 0x766f21277087E18967c1b10bF602d8Fe56d0c671 | 同上 |
| zerolend_ethereum_lrt | ethereum | 0x3BC3D34C32cc98bf098D832364Df8A222bBaB4c0 | 同上 |
- オンチェーンの確認はこのセッションからはできない（クラウドの作業環境から RPC に出られない）。サーバー上の bot が
  ADDRESSES_PROVIDER → getPriceOracle、Borrow ログを読むので、次回 stats で users > 0・errors が増えないことを確かめ、通らない市場は外す。
- 注意：DefiLlama の ZeroLend の TVL 表示は小さい（数万ドル規模の表示あり）。清算が少ない可能性が高い。数を増やす目的より「競争の少ない市場」かを stats で見る。
- Lendle（Mantle）は Aave v2 系（LendingPool、イベントが違う）なので対象外。Seamless は公式のアドレス一覧を見つけられず見送り。

## 作業順 3a：アトミック裁定の移植（新 bot 2本、arb_paper_robinhood と同じ作り）
### arb_paper_ink
- 仮説：Ink は DEX 出来高が30日 2.43億ドル（Uniswap 1.82億、Aero 4,300万、Nado 1,580万。DefiLlama 2026-12-11）。
  出来高の大きい DEX が並ぶので Uniswap V2/V3 内やプール間に価格差が出る。
- アドレス：Uniswap/sdks sdk-core addresses.ts（V2 factory 0xfe57…0c04、V3 factory 0x6408…3424、QuoterV2 0x96b5…6652）。
- 稼いでいる主体：公開情報では見つからず。bot の B（Swap ログから他者の循環裁定を数える）で測る。
- 未対応：Aero（Slipstream）と Uniswap V4。B で見えない取引が多ければ次に足す。
### arb_paper_soneium
- 仮説：Soneium は MEV-X Homelander（スワップ直後の裁定をプール内で取るフック）が稼働し、DefiLlama で収益が出ている＝この鎖で裁定の利益が実在する。
  ただし Soneium 分は30日の手数料 69 ドル・出来高 1.9万ドルと小さい。Uniswap 側に残る機会を測る。
- アドレス：同 addresses.ts（V2 factory 0x97fe…28ce、V3 factory 0x42ae…e717、QuoterV2 0x3e6c…0aba）。
- 参考：Homelander は Robinhood Chain でも稼働（arb_paper_robinhood の相手の一部はプール内で取られている可能性）。

## 次に確かめること
- 12:30Z 以降の status：keeper_paper_aura（claimable_ok・needs_value・best_net_usd）、arb_paper_robinhood・ink・soneium（pools、multicall3、others_arb_tx）。
- ZeroLend 4市場の users と errors。
- liq_paper_aave の Polygon の open shot（+29.24）の中身。

## 結論
- 取れるか未確定（測定開始）：arb_paper_ink・arb_paper_soneium・ZeroLend 4市場。
- infra不足：なし（どれも速さに頼らず、まず他者の裁定量と残り時間を測る）。

出典：https://github.com/zerolend/docs.zerolend.xyz （security/deployed-addresses.md）、https://github.com/Uniswap/sdks （sdk-core/src/addresses.ts）、
https://defillama.com/dexs/chain/ink 、https://defillama.com/protocol/mev-x-homelander 、https://mev-x-project.github.io/Homelander-docs/executive-summary
