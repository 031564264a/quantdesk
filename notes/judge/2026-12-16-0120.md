# 判定 2026-12-16 01:20 JST（Opus・判定役／修理役）

01:05 の ChatGPT 判定（notes/judge/2026-12-16-0107.md：promote 0・demote 0、ds_ 8 単位 fix）は確かめた。数字の誤りなし、やり直さない。下は Opus の分（cx_ と既存 bot）。

## 漏斗（00:20 → 01:20）
- scout hits_24h 4,728→4,700。verify 最新回 checked 30・plausible 1→0・overstated 2。
- follow 追跡 179→181・rows 5,322→5,408・no_edge 70・unproven 109・copyable 2（sonic-0x63b7028a・bsc-0xb5a0ff46、変化なし）。
- 清算（u_liq_missed、14 市場）24h 1,605 件、遅い bot でも取れた分 2.63 ドル（Morpho Base 2.53）＝変化なし。
- 詰まり：DeepSeek は 21:31 から止まったまま（P51）。Codex は使用上限が明けて再開（new_unit 1・skip 4）。

## 直した問題（コード 2 件、どちらも本番用 bot の試し打ち側。テスト通過）
- P54（新）liq_morpho_base：試し打ち（paper レーン）は他人の清算を 8,824 ブロックで 2 件しか見ていない（本番 live レーンは 4,700 ブロックで 10 件、Morpho Base は 24h 118 件）。遅れたノードが空のログを返して範囲を飛ばす疑い → 最新から 5 ブロック手前まで読む。logs_calls・logs_nonempty を数える。P47 の市場ごとの見張りは、他人の清算が見えないと働かない（hot_markets 空）。
- P53（2 回目）arb_cycle_polygon：CHUNK 20 でも周の失敗 48%→56%（悪化）。1 まとまりの out of gas で周全体を捨てていた → まとまり単位で捨てて続ける（chunk_errors/chunks）。失敗の中身は Error(string) 45,560＝損の一周で返済できない＝sim_ok 0 は市場の事実寄り。

## 単位（cx_ は Opus）
| 単位 | 判定 | 根拠・値 |
|---|---|---|
| cx_eth_liquidator_unwind（新） | fix | 根拠 (c)：u_liq_missed の Aave Ethereum 清算者 0x40da000e…9a51（24h 22 件）、liquidationCall。ルール違反なし（signing false・broadcast false）。runs 2・errors 2/2：「log query range must not exceed 25 blocks」。直し方：eth_getLogs を 25 ブロックずつに分けて読む。大手の活発な市場なので same_block の割合と slow_catchable も記録する |
| cx_ink/arbitrum_liquidator_mirror | wait | 23:20 から変化なし |
| cx_unichain_own_call・cx_polygon_small_repeat | fix | 23:20 の指示のまま（変化なし） |
| ds_ 8 単位 | fix | ChatGPT 判定どおり（DeepSeek 停止で変化なし） |
| liq_morpho_base | fix | 候補 5,678→5,982・sim_ok 0（SwapShort 10,773・BadRoute 3,129・Panic 0x11 10,305）。P54 の後に他人の清算の捕捉を測る |
| arb_cycle_polygon | fix | sims 192,000→281,760・sim_ok 0。P53 |
| fast_morpho_base・fast_aave_small | fix | ChatGPT の数字どおり（won/tie 0、見張り外 107/107・13/13）。fast_aave_small Arbitrum の 10 ブロック上限は P55 |
demote：なし（新しい cx_ は 2 回しか動いていない）。

## Codex への指示
- cx_eth_liquidator_unwind：ログを 25 ブロックずつに分ける（P55）。同じ清算者の証拠取引 tx を evidence に残す。
- まねる相手は copyable の 2 人（sonic-0x63b7028a・bsc-0xb5a0ff46）と u_liq_missed の (c) 清算者。Base の清算は既存 bot と重なるので作らない（skip は正しい）。

## 本番化（P10）
- 1A に一番近い：liq_morpho_base。足りないもの＝試算の成功（sim_ok 0）と、他人が清算した借り手を見張ること（P47・P54）。
- 有料 RPC：条件未達（slow_catchable 2.63 ドル/日、ただし fast の won/tie 0 で「遅さが原因」の証拠なし）。relay denied：paper 2,438・research 3,195・live 6,337。

## オーナーの判断が要るもの
- P51：DeepSeek の作り手（残高 402／手元 LLM の文脈長）。
- liq_morpho_base 本番 send の再デプロイ・再起動（v2 契約・P47/P50/P54 の修正を入れるため）。
