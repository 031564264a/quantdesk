"""RPC 中継：全 bot・全セッションのチェーン読み込みを1か所で受けて振り分ける。
- 提供元ごとに「1秒あたり」「月あたり」の枠を数え、残りの多いところへ回す
- エラーの種類ごとに一定時間その提供元を外す
- 変わらない読み込み（確定ブロック、チェーンID等）はキャッシュで共有
- レーン live > paper > research。枠が減ったら research から断る
起動: python -m quantdesk.agentdesk.cli rpc serve"""
from __future__ import annotations

import json
from pathlib import Path
import os
import re
import sys
import threading
import time
from collections import OrderedDict, defaultdict, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, TimeoutError as JobTimeout, as_completed, wait as wait_jobs      # JobTimeout：Python 3.10 までは TimeoutError と別物
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from quantdesk.agentdesk.pending_feed import answer as feed_answer, start as start_feeds

COOLDOWN = {"rate_limited": 60, "timeout": 20, "server_error": 30, "bad_response": 120, "plan_limited": 3600}
# 提供元の側の都合で断られたエラー（無料枠でそのチェーン・メソッドが使えない、URL が違う等）。
# 以前はこれを呼び出し元へそのまま返していたため、同じチェーンに動く公開 RPC があっても使われなかった
# （2026-12-13 13:00Z：celo「eth_blockNumber does not exist」、mantle「Request timeout on the free plan」、
#  plasma「chain is not available on free plan」、fantom「404」で liq_paper_aave の 4 市場が全件エラー）。
# 12-15 23:20 Opus：-32600「Heavy indexing, filter, debug, and trace methods disabled on public tier」（公開ノードの一つ）も同じ扱い。
# これを呼び出し元へ返していたので、本番の liq_flash_l2（Base）の eth_getLogs が失敗し、見張り 0 人（watching 0、backfill_error）だった。
# 12-19 meta：「method_not_supported」（下線つき）も同じ扱い（研究 notes/proposals/2026-12-19-relay-method-not-supported.md。Ink の getLogs 550 本中 21 本が返されていた）。
# 12-20 paper-judge：Infura の「402 Payment Required」（-32005 を中継が 402 に包んだもの）も同じ扱い（研究 notes/proposals/2026-12-20-infura-402-and-live-polygon.md）。
#  以前は rate_limited にも plan にも当たらず呼び出し元へ返り、fb_liq_aave2_poly_3f4a の errors が runs の 51%（rpc_denied 419）になった。
# 文面の「Pro key を作る（x402 で USDC を払う）」には従わない（支払いはオーナーだけ）。そのメソッドだけ別の提供元に回す。
# 12-23 paper-judge（P143）：-32000「method not available」（is が無い形）も同じ扱い。呼び出し元へそのまま返り、Ethereum の単位 4 本の eth_getLogs が失敗していた。
# 12-23 稼ぎ手（P176）：Ankr の鍵が提供元の側で止められ、文字列のエラー「message: API key disabled, json-rpc code: -32051, rest code: 403」になった。
#  16:19〜16:34 JST から呼び出し元へそのまま返り、単位 20 本以上と本番の liq_flash_l2 の読みが失敗していた。提供元ごと 1 時間外して別へ回す。
# 12-23 18:00：月の無料枠を使い切った提供元の「User monthly free request limit has been reached」（code 37）も同じ扱い。呼び出し元へそのまま返り、
#  本番の liq_flash_l2・送る係・単位の読みが失敗し（成績表の言及 123）、Polygon の見張りの一覧が 69 分更新されなかった。
PLAN_ERR = re.compile(r"free plan|upgrade|not available on|is not available|method not available|does not exist|"
                      r"not[ _]supported|unsupported|method[ _]not[ _]found|not whitelisted|forbidden|unauthori[sz]ed|"
                      # 12-23 稼ぎ手（P178）：そのメソッドだけを止めている提供元（optimism「debug_traceCall method is disabled」、gnosis「the namespace 'Debug' is disabled」、
                      #  avalanche「Method not permitted on public tier」「Trace and debug methods … need a paid plan」）
                      r"method is disabled|namespace '\w+' is disabled|method not permitted|need a paid plan|"
                      r"disabled on public tier|methods disabled|requires an api key|payment required|"
                      r"api key (?:is |has been |was )?(?:disabled|deactivated|suspended|revoked|expired)|"
                      r"monthly (?:free )?(?:request |usage |credit )?(?:limit|quota) (?:has been |is |was )?(?:reached|exceeded|exhausted)", re.I)
PLAN_CODES = {401, 402, 403, 404, -32601}
# 12-31：月の枠を使い切った断り。Chainstack は混雑と同じ番号（-32005）で「You've reached your monthly quota of Request Units (RUs)…」と返す。前は混雑と数えて 10 秒から
# 休ませ直し、点検（relay_doctor）にも名前が出ず、Base でいちばん速い口が 12-27 20:37 から止まったことに気づけなかった。番号より先に文で見分け、提供元ごと 1 時間外す
# （並走の中でも）。1 日の枠（daily …・ARCHIVE_QUOTA_ERR）と毎秒の断りには当てない。文の中の支払いの勧めには従わない（オーナーだけ）
MONTH_OUT_ERR = re.compile(r"(?:reached|exceeded|exhausted|used up) (?:your |the )?monthly (?:\w+ ){0,3}?(?:quota|limit)\b|"
                           r"monthly (?:\w+ ){0,3}?(?:quota|limit) (?:has been |is |was )?(?:reached|exceeded|exhausted)", re.I)
# 要求の形によって一部の提供元だけが断るエラー（allnodes/publicnode の -32701「Please specify an address」）。
# 提供元を止めず、その要求だけ別の提供元に回す（2026-12-13 16:13Z：arb_paper_ink 51 周回中 26、soneium 27 件がこれで失敗。
# 同じチェーンの rpc-gel・dRPC は address 無しの eth_getLogs を受け付ける）。どこも受け付けなければ最後のエラーを返す。
# 2026-12-14 07:02 JST：publicnode の -32602「Archive requests require a personal token」も同じ扱い（少し前のブロックの
# getLogs を archive として拒む。ds_scout_l2_liq_aave の arbitrum が全件これで失敗。同じチェーンの arb1・dRPC 等へ回す）。
# 2026-12-14 12:50 JST：古いブロック（過去の状態・過去のログ）を断る提供元も同じ扱いにする。Base の keyless 提供元は
# 「most recent 10000 blocks only」で断り、liq_paper_euler の Base は借り手を 3 人しか見つけられなかった。
# u_liq_missed の「何秒前から清算できたか」（過去ブロックの eth_call）も同じ理由で読めない。413（要求が大きすぎる）も別の提供元へ。
# 2026-12-16 05:20 JST（P57）：Scroll の一部提供元は address を入れた filter にも「missing required field 'address'」を返す
# （cx_scroll_liquidator_mirror は 04:20 に address を入れた後も同じ文言で errors 13→15）。同じく別の提供元へ回す。
# 12-16 07:00：allnodes の「A maximum of 10 addresses is allowed」（fb_liq_moonwell_base の 21 市場）も別の提供元へ
# 12-20 paper-judge：blockvectra の「-32011 state_window」（少し前のブロックの getLogs を断る）も同じ扱い（研究 notes/proposals/2026-12-20-relay-state-window.md。
#  scout_tx_hits の linea 62%・avalanche 55%・polygon 44% がこれで失敗していた。過去のログを出せる別の提供元へその要求だけ回す）。
REQUEST_SHAPE_ERR = re.compile(r"specify an address|missing required field 'address'|maximum of \d+ addresses|archive requests? require|personal token|most recent \d+ blocks|"
                               r"keyless requests|missing trie node|state (?:is )?not available|pruned|"
                               r"header not found|payload[ _]too[ _]large|state_window|"
                               # 12-23 paper-judge（P146）：次の 4 つは呼び出し元へそのまま返っていた。その要求だけ別の提供元へ回す（提供元は止めない）
                               r"can.?t route your request|"      # 12-23：dRPC の code 12（時刻を進めた試算の 13 件中 7 件がこれで失敗していた）
                               r"not allowed to access (?:blockchain|method)|historical queries outside|node_syncing|endpoint will not serve|"
                               # 12-23 稼ぎ手：時刻の上書き（eth_call の 4 つ目の引数）を知らない提供元（pls）。fb_keeper_liquidloans_pls の 10 回中 10 回がこれで失敗していた
                               r"too many arguments, want at most \d+|state overrides are not served|^\s*parse error\s*$|"
                               # 12-23 09:00 paper-judge（P162）：最新のブロックをまだ持っていない提供元（番号を指定した eth_call。ethereum・celo）
                               r"^\s*block not found: (?:0x)?[0-9a-f]+\s*$|^\s*unknown block\s*$|"
                               # 12-24 paper-judge（P184）：同じく遅れた提供元の「block is out of range」（celo、-32019）。前は eth_getLogs だけ回し、番号を指定した eth_call は呼び出し元へ返していた
                               r"^\s*block is out of range\s*$|"
                               # 12-23 meta（P172）：古い状態を持っていないだけの断り。前は「無料枠切れ」と読んで提供元ごと 1 時間外していた
                               #  （arb_public の「unsupported block number」、pub_polygon_6 の「historical state … is not available」、cro・xrplevm の「height N is not available, lowest height is M」）
                               r"unsupported block number|historical state \S+ is not available|height \d+ is not available, lowest height|"
                               # 12-24 paper-judge（P199）：同じく古い状態を持っていない提供元の「insufficient changesets to revert to block #N」（fraxtal、-32603）
                               r"insufficient changesets to revert|"
                               # 12-30：本番の bot の失敗の文 14 種類が見分けられず、別の提供元なら答えられる読みが失敗として返っていた（notes/2026-12-30-0105-relay-refusals.md）。
                               #  - Sei の「requested fromBlock N is before earliest available block M」「state at height N is unavailable: failed to load state」：
                               #    fb_liq_aave3_sei の名簿が 12-25 の所で止まったまま、一歩も進まなかった（古いログを持つ提供元はほかにある）
                               #  - 遅れた提供元の「upstream does not have the requested block yet」（base・xdc）・「header for number not found」（xdc）
                               #  - 提供元の都合の「no available upstreams to process a request」（avalanche）・「service temporarily unavailable」（linea）・「Internal error」だけの答え（gnosis）
                               #  - 範囲が広いときの「add 'address' or 'topics' to the log filter, or narrow the block range」（bsc。番地は入れてある）
                               r"is before earliest available block|state at height \d+ is unavailable|failed to load state at height|"
                               r"does not have the requested block yet|header for number not found|"
                               r"no available upstreams to process|^\s*service temporarily unavailable\s*$|^\s*internal error\s*$|"
                               r"to the log filter, or narrow the block range|"
                               r"archived blocks queried", re.I)      # 12-23 meta（P152）
# 12-23 paper-judge（P143）：提供元の中での時間切れも、その要求だけ別の提供元へ回す。前は呼び出し元へそのまま返していた。
#  - 「failsafe timeout policy exceeded on network-level after 351ms」（Ethereum の提供元。fb_liq_morpho_eth・fb_peg_frxusd_eth）
#  - eth_getLogs の「execution aborted (timeout = 5s)」（HyperEVM。fb_liq_hyperlend_hyperevm のさかのぼりの幅が 125 のまま戻らない）。
#    eth_call は同じ重い計算を提供元の数だけ繰り返して遅くなるので、回さない
# 12-23 paper-judge（P148）：dRPC の「Request timeout on the free plan, please upgrade to paid plan」は 1 回の時間切れ。前は「無料枠切れ」と読んで
#  提供元ごと 1 時間外していた（avalanche の 2 本が 03:30 に同時に外れた）
SLOW_ERR = re.compile(r"failsafe timeout policy exceeded|request timeout on the free plan", re.I)
ESTIMATE_CAP_ERR = re.compile(r"gas required exceeds: \d+", re.I)      # 残高不足の「gas required exceeds allowance (N)」には当たらない
# 12-30：eth_simulateV1 の 1 回に使えるガスの合計を超えた断り（Polygon の公開ノード 4 本は 5,000 万。残りのガスしか次の 1 本に渡らず「intrinsic gas too low: have 9116, want 28180 (supplied gas 9116)」になる）。
# ほかの口は同じ要求に答えるので回し、大きさを覚えて 1 時間は出さない
SIM_GAS_ERR = re.compile(r"intrinsic gas too low: have (\d+), want \d+ \(supplied gas \1\)", re.I)
SLOW_LOGS_ERR = re.compile(r"execution aborted \(timeout", re.I)
# 12-23 paper-judge（P148）：eth_getLogs だけの断り。その範囲をまだ・もう持っていない提供元なので、その要求だけ別の提供元へ回す（前は呼び出し元へそのまま）。
#  「not found」（avalanche の古いログ）、「block range extends beyond current head block」「block N is beyond the latest block」（数ブロック遅れた提供元）、
#  「Unknown block」（celo）、「block not found for eth_getLogs」（ethereum）、数字の無い「query exceeds block range limit」（berachain）
#  12-23 05:00（P151）：「Unknown state. First available state is 1」（code 27。avalanche・zksync）も同じ
#  12-23 06:00（P153）：「block is out of range」「Block range is too large」（celo）、「only the latest 250 blocks are served」（bsc）、
#   「block range too large; try a block range of at most 1 blocks」（cro。10 未満の上限は分けて読まない）も同じ
#  12-23 08:00（P159）：「eth_getLogs spans at most 10 blocks a call」（pls）も同じ（10 ブロックずつでは 900 ブロックを 40 回に収められない）
#  12-25 paper-judge：「eth_getLogs reaches back at most 100000 blocks, to N」（pls、-32602）も同じ。fb_liq_pai_pls の 77 回中 19 回・審査の依頼 4 件中 1 件がこれで落ちていた
LOGS_MISSING_ERR = re.compile(r"reaches back at most \d+ blocks|^\s*block is out of range\s*$|^\s*block range is too large\s*$|only the latest \d+ blocks are served|"
                              r"block range too large; try a block range of at most \d blocks|eth_getlogs spans at most \d{1,2} blocks a call|^\s*unknown state\b|^\s*not found\s*$|^\s*unknown block\s*$|beyond (?:the )?(?:current head|latest) block|block not found for eth_getlogs|"
                              r"^\s*invalid block range params\s*$|"      # 12-30：遅れた提供元（polygon）。読む範囲の終わりが、その提供元の先頭より先
                              r"^\s*query exceeds block range limit\s*$", re.I)
REQUEST_SHAPE_CODES = {-32701, 413}
# 12-22 meta（P129）：混雑の断りを 429・-32005 以外の番号で返す公開ノード（zan の「cu limit exceeded; Request too fast per second」）。
# 呼び出し元へそのまま返り、本番 liq_flash_l2 の Ethereum がブロックの 11〜28% でエラーになっていた。混雑として別の提供元へ回す。
# 契約の取り消し（revert）の文面に似た語があっても回さない。
RATE_ERR = re.compile(r"rejected due to rate limit|"      # 12-30：Sei の「eth_call rejected due to rate limit: server busy」
                      r"cu limit exceeded|request(?:s)? too fast|too many requests|rate limit(?:ed| exceeded| reached)|exceeded the rate limit", re.I)

# 12-22 meta（P135）：同じ提供元が必ず断る形の eth_getLogs を覚えて、1 時間は先に別の提供元へ回す（断りは前と同じく別の提供元へ回る。むだな 1 回を送らないだけ）。
# 前：bsc_public（毎秒 10 回の一番速い BSC の提供元）の 5,577 回中 2,809 回が「Archive requests require a personal token」、
# pub_somnia_2 は 1,351 回中 1,351 回が「Please specify an address」で、毎秒の枠を使っていた。
OLD_LOGS_ERR = re.compile(r"reaches back at most \d+ blocks|only the latest \d+ blocks are served|archive requests? require|personal token|most recent \d+ blocks|keyless requests|state_window|historical queries outside|^\s*not found\s*$|^\s*unknown state\b|"
                          r"unsupported block number|historical state \S+ is not available|height \d+ is not available, lowest height|"
                          r"insufficient changesets to revert|"
                          r"is before earliest available block|state at height \d+ is unavailable|failed to load state at height|"      # 12-30（sei）
                          r"pruned|archived blocks queried", re.I)
# 12-23 稼ぎ手：過去のブロックを指定しても、断らずに黙って「今」の状態で答える提供元。HyperEVM の公式ノードは、0x3294c49 を指定した
# getBlockNumber() に今の 0x3414d7b を返した。過去の再現・「何ブロック前から清算できたか」が、エラーにならずに間違う（割れていない、に化ける）。
# 最新から LATEST_ONLY_AGE ブロックより前の状態の読みは回さない。ほかに読める提供元が無ければ、間違った答えではなく断りを返す
LATEST_ONLY = ("rpc.hyperliquid.xyz",)
LATEST_ONLY_AGE = 3
STATE_READS = {"eth_call": 1, "eth_estimateGas": 1, "eth_getBalance": 1, "eth_getCode": 1, "eth_getTransactionCount": 1, "eth_getStorageAt": 2}
# 12-23 meta（P152）：同じ提供元が必ず断るのに、覚えずに送り続けていた 3 つ（relay_stats 12-23 05:45 版、約 80 分）。
#  - 「pruned history unavailable: requested N, earliest available M」：pub_base_8（Base の公開ノードで一番使う）の 9,016 回中 1,019 回 → 上の「古いログ」として覚える
#  - 「More than 3000 archived blocks queried in one day」（-32005）：hyperevm_pub0。古いログの 1 日の枠切れを混雑と読み、本番も使う提供元ごと
#    最長 1 時間休ませていた（80 分で 38 回しか使えていない）→ 混雑とみなさず、古いログだけ別へ回す
#  - 「API key is not allowed to access blockchain」：ankr の 5 チェーン（optimism・scroll・zksync・linea・mantle）は 2,215 回すべて断り → そのメソッドだけ 1 時間外す
ARCHIVE_QUOTA_ERR = re.compile(r"archived blocks queried", re.I)
#  - 12-23 稼ぎ手（P178）：「API key is not allowed to access method」（-32053）：flr・celo の debug_traceCall。呼び出し元へそのまま返り、送る直前の確認が
#    flr で 3 回中 3 回失敗していた（別の公開ノードは答える）→ 同じく、そのメソッドだけ 1 時間外して別へ回す
KEY_CHAIN_ERR = re.compile(r"not allowed to access (?:blockchain|method)", re.I)
NO_ADDR_ERR = re.compile(r"specify an address|missing required field 'address'", re.I)
# 12-23 meta（P155）：覚えるのが eth_getLogs だけだったので、同じ文面の断りが別のメソッドで続いていた（relay_stats 12-23 06:43 版、約 11 分）。
#  - 古いブロックの eth_getBlockReceipts・eth_getBlockByNumber など：hyperevm_pub0 は 481 回中 160 回、pub_polygon_2 は 854 回中 99 回 → メソッドごとに古さを覚える
#  - 番地の無い eth_getLogs の「missing required field 'address'」：pub_base_2 は 632 回中 68 回 → 上の NO_ADDR_ERR に足す
#  - 413 Payload Too Large：pub_arbitrum_8 は 458 回中 233 回 → 断られた一番小さい大きさを覚える
BLOCK_ARG = {"eth_getBlockReceipts": 0, "eth_getBlockByNumber": 0, **STATE_READS}
QUOTA_MIN_AGE = LATEST_ONLY_AGE + 1      # 1 日の枠切れは一時的な遅れではないので、128 ブロックより新しくても覚える
# 12-24 paper-judge（P204）：「Archive, Debug and Trace requests are not available on your current plan」（chainstack_base、Base で一番枠の大きい毎秒 22 回）。
# 古いブロックの eth_call 1 回の断りで、最新の eth_call まで 1 時間外れ、paper:base の断りが 0（12:13）→ 142（12:31）に増えていた
ARCHIVE_PLAN_ERR = re.compile(r"archive|only serves recent blocks", re.I)
OLD_LOGS_MIN_AGE = 128   # これより新しいブロックの断りは一時的なものとみなし、覚えない
REFUSE_SEC = 3600
# 12-24 meta（P208）：数の上限も覚える。前は断られるたびに同じ提供元へ送り直していた（relay_stats 16:50 版、中継の起動から約 24 分）：
#  - 番地の数「A maximum of 10 addresses is allowed」「exceeds the maximum of 10 addresses per request」：polygon_public（Polygon で一番大きい口）の 8,671 回中 297 回の断り
#  - 引数の数「too many arguments, want at most 3」（時刻の上書き付きの eth_call）：avax_official の 1,549 回中 97 回の断り
COUNT_ERR = {"addrs": re.compile(r"maximum of (\d+) addresses", re.I), "args": re.compile(r"too many arguments, want at most (\d+)", re.I)}


def shape_counts(method, params) -> dict:
    """要求の「数」：引数の数と、eth_getLogs の番地の数。"""
    out = {"args": len(params)}
    if method == "eth_getLogs" and params and isinstance(params[0], dict) and isinstance(params[0].get("address"), list):
        out["addrs"] = len(params[0]["address"])
    return out



METHOD_BLOCK_SEC = 3600
# 12-25 meta（P235）：P204 の続き。古さを数えられない「Archive ... not available」1 回で、chainstack_base（Base で一番大きい毎秒 22 回の口）の
# eth_call が 1 時間外れていた。12-25 17:28 の 1 回の後、使った回数は 1 分 約 400 → 30 回、unit:base の eth_call が空きを待った回数は 1 分 約 15 → 380 回
ARCHIVE_BLOCK_SEC = 60
# 12-22（オーナー「RPC が頻繁に詰まっているので定期的に対策するように」）：詰まりへの自動の対策。
# 前：429 のたびに 60 秒外し、戻ると同じ速さで送ってまた 429（bsc の公開ノード 9 本が 57 分で 52〜57 回ずつ＝毎分）。
# 枠の切れた alchemy は 77 回中 77 回断られても毎分送り続けていた。時間切れの多い提供元（pub_ethereum_7 227 回・1 回最大 8 秒）も優先順位が同じだった。
# 今：429 なら速さを半分にして短く外し、続けば外す時間を倍々に伸ばす。1 分無事なら速さを少しずつ戻す。失敗の多い提供元は後回しにする。
# 12-25 meta（P222）：403 で HTML の画面（提供元の前に立つ Cloudflare などの一時の断り）は、無料枠切れではない。前は 1 回で 1 時間外し、
# Polygon でいちばん大きい口 polygon_public が 02:21〜03:20 止まって、本番に出た単位の列の 35〜58% が 0.5 秒を超えた。60 秒から始め、続けば倍々で 1 時間まで外す
# 12-30 cut：呼び出し元が決めた短い時間（X-QD-Cut）で見切っただけのとき。固まったとは限らないので 3 秒から
BACKOFF_FIRST = {"rate_limited": 10, "timeout": 20, "server_error": 30, "blocked_page": 60, "cut": 3}
BACKOFF_MAX = {"rate_limited": 3600, "timeout": 900, "server_error": 900, "blocked_page": 3600, "cut": 120}
RATE_MIN = 1.0
RATE_UP_SEC = 60.0
# 12-23 meta（P172 の polygon）：めったに断らない提供元まで、1 回の 429 で速さを半分にしていた。polygon_public（毎秒 10）は 9,908 回中 12 回（0.12%）の
# 断りで、9 回の版の速さが平均 4.8（1.13〜10）。戻りは 1 分に 1 ずつなので、数分に 1 回の断りで下がったままになる。
# 断りが 0.5% 以下の提供元は 2 割だけ下げ、もとの半分より下げない。3 回続けて断られたら、または 0.5% を超えたら、今までどおり半分ずつ。外す秒数は変えない。
RARE_REFUSAL = 0.005
RARE_MIN_CALLS = 200
# 12-23 16:00 meta（P172 の続き）：速さは戻ったが live:polygon の待ちは 0.31 のまま。待ちの 26〜29% は polygon_public が 1 回の 429 で 10 秒休んでいる間、
# 残りは本番に出た単位（unit）が同じ polygon_public・drpc を先に使い切っている間だった。
# ① めったに断らない提供元の最初の 1 回は 3 秒だけ外す（続けば今までどおり倍々）。② 本番が空きに困ったチェーンでは、その後 60 秒、unit は
# 本番の第一候補（live の付いた pub_ 以外）を最後に使う。模擬は notes/meta/2026-12-23-1600.md
RARE_COOLDOWN = 3.0
UNIT_YIELD_SEC = 60.0
# 12-25 meta（P224）：一覧の公開ノード（pub_）の毎秒 4 回は、こちらで決めた一律の値。断られれば下がるが、断りが 0 件でも上がらなかった
# （pub_arbitrum_2 は約 23 分で 4,733 回・429 が 0・枠の 86% を使い、同じ間に unit:arbitrum は 10,276 回寝て待っていた）。
# 枠を使い切っていて、失敗がほとんど無い間だけ、1 分ごとに 0.5 ずつ、設定の 1.5 倍まで上げる。
# 断り・時間切れなどの失敗が 1 回でもあれば設定の値へ戻す。QD_RELAY_GROW=1 で前の動き（上げない）に戻る（中継の再起動で効く）
# 12-25 10 時 meta（P224 の続き）：戻した後は一律 6 時間上げなかったが、pub_arbitrum_2 は毎秒 6 回で約 1 時間・1 万回を断り 0 で動いた後、
# 1 回の 429（5 万回に 1 回）で残りの時間ずっと毎秒 4 回だった。上げない時間は 15 分から倍々（6 時間まで）。1 時間もてば数え直す
GROW_MAX = float(os.environ.get("QD_RELAY_GROW", "1.5"))
GROW_STEP = 0.5
GROW_MIN_CALLS = 500
GROW_FULL_SEC = 2.0
GROW_HOLD_FIRST, GROW_HOLD_SEC, GROW_OK_SEC = 900.0, 6 * 3600.0, 3600.0
FAIL_ALPHA = 0.05        # 失敗の割合（指数平均）の重み
FAIL_HALF_SEC = 600.0    # 使われない間は 10 分で半分に忘れる（後回しのまま戻れなくなるのを防ぐ）
FAIL_DEMOTE = 0.12       # これを超えたら、ほかの提供元より後に使う
# 12-16 06:30 Opus：eth_getLogs の範囲の上限のエラー（提供元ごとに 25〜10,000 ブロック）。
# 以前は呼び出し元へそのまま返し、各 bot が自分で分けていた（P55：cx_eth の「25 blocks」、cx_ink の「500」、fast_aave_small の Arbitrum）。
# 中継が上限を覚え、要求をその幅に分けて読み、結果をつないで返す。
# 12-20 meta（P116・研究 09:40）：dRPC の「ranges over 100 blocks are not supported on free plan」が当たらず plan_limited で
# 提供元ごと 1 時間外れていた（dRPC 45 本中 29 本）。「ranges」「over N blocks」も範囲の上限として読む。
RANGE_ERR = re.compile(r"(?=.*\b(?:ranges?|blocks?)\b)(?=.*\b(?:exceed\w*|max\w*|limit\w*|up to|over \d+ blocks)\b)", re.I | re.S)


# 12-30：上限の数がはっきり書いてある文。前は上の RANGE_ERR に当たらず、呼び出し元へそのまま返っていた。
#  「Free API key required for heavy anonymous eth_getLogs (>50 blocks) or large batches (>2 calls) … 10 req/s」（xrpc.cl。4 チェーンの本番の bot 14 本）
#  「query spans 125000 blocks (A to B), but only 100000 are allowed for this request」（arbitrum）
# 一番小さい数を取ると、関係のない「10 req/s」を上限と読むので、書いてある所の数だけを取る。登録や支払いの勧めには従わない。
RANGE_EXACT = re.compile(r"\(>\s*(\d+) blocks\)|but only (\d+) are allowed", re.I)
# 数の無い「Block range limit exceeded」（chainstack。base の本番の bot 3 本）。断られた幅の半分を上限として覚え、次からは狭い時だけ使う
RANGE_NO_NUM = re.compile(r"^\s*block range limit exceeded", re.I)


def range_limit(msg: str):
    """範囲の上限のエラーなら、その上限（ブロック数）を返す。文中の 10〜100,000 の数のうち一番小さいもの（ブロック番号は除く）。"""
    m = RANGE_EXACT.search(msg)
    if m:
        n = int(m.group(1) or m.group(2))
        return n if 10 <= n <= 100_000 else None
    if not RANGE_ERR.search(msg):
        return None
    nums = [int(x) for x in re.findall(r"\d+", msg.replace(",", "")) if 10 <= int(x) <= 100_000]
    return min(nums) if nums else None


def range_limit_err(err: dict):
    """12-19 meta（P92・研究 19:30）：blockvectra は文に数を書かず data に {"reason": "logs_range_too_large", "max": 100} を入れる。
    data.max を先に読み、無ければ文から読む。"""
    data = err.get("data") if isinstance(err, dict) else None
    if isinstance(data, dict) and "range" in str(data.get("reason", "")).lower():
        try:
            m = int(data.get("max"))
            if 10 <= m <= 100_000:
                return m
        except (TypeError, ValueError):
            pass
    return range_limit(str(err.get("message", ""))) if isinstance(err, dict) else None


MAX_SPLIT_CHUNKS = 40
# 12-23 meta（P160）：前は、幅を制限しない提供元が一瞬混んでいるだけでも、すぐに分けていた。分ける幅は、eth_getLogs を断って外されている提供元の上限からも
# 取っていた。bsc では pub_bsc_9 の 25 で、fb_liq_aavefork_bsc_cb06 の 1,000 ブロックが 40 本になり、2,000 ブロックは「40 chunks of 25」のエラーになっていた。
SPLIT_AFTER_WAITS = 10   # 0.2 秒 × この回数（2 秒）待っても空かなければ分ける
# 12-23 meta（P164）：research は急がないので 5 秒待つ。hyperevm では、一度も断っていない pn1 が 2 秒混んだだけで drpc の 100 ブロックずつに分かれ、
# 1 回の読みが 10 回以上になって、同じ 1 秒の枠を自分で食いつぶしていた
SPLIT_AFTER_RESEARCH = 25
# 結果が変わらないメソッド（ブロック番号やハッシュが固定されている場合）
IMMUTABLE = {"eth_chainId", "net_version", "eth_getTransactionReceipt", "eth_getTransactionByHash",
             "eth_getBlockByHash"}
# 12-24 meta（P205）：公開ノードが、ある取引の受領書を「無い」（null）と答えることがある。前はその null を「変わらない答え」として控え、
# 聞き直しても控えから null が返っていた（u_earner_verify：ethereum 175 件中 87 件・base 43 件中 16 件が null）。
# null は控えない。急がない列（paper・research）では、別の提供元に最大 2 回まで聞き直す
NULL_RETRY = {"eth_getTransactionReceipt", "eth_getTransactionByHash"}
NULL_RETRY_MAX = 2
LANE_RANK = {"live": 0, "paper": 1, "research": 2}
# キャッシュの上限。以前は期限切れの項目も消さずに溜め続け、eth_getLogs の大きな結果で中継が 400MB 近くまで膨らみ
# OOM で落ちていた（2026-12-13 12:37Z・12:48Z）。ログはキャッシュせず、件数と大きさに上限を設けて古い順に捨てる。
RACE_N = 3             # 並走で聞く数
RACE_KEEP_SEC = 600    # 速さの実測を使う秒数（過ぎたら平均に戻して、もう一度試す）
RACE_OK = frozenset({"eth_call", "eth_estimateGas", "eth_simulateV1", "eth_getBalance", "eth_getTransactionCount", "eth_getBlockByNumber", "eth_maxPriorityFeePerGas"})
SEND_POOL = ThreadPoolExecutor(max_workers=96)      # 送信を複数の提供元に同時に出す。12-23：24 → 96（RAIN は 0.6 秒に 8 本 × 9 か所。遅い提供元が 3 つあると、最後の 1 本が 0.2 秒待たされた）
NO_CACHE = {"eth_getLogs", "eth_estimateGas", "eth_sendRawTransaction"}
PINNED_READS = {"eth_call", "eth_getBalance", "eth_getCode", "eth_getStorageAt"}
CACHE_MAX_ENTRIES = 2000
CACHE_MAX_ITEM_BYTES = 64_000


# 12-22 オーナー指示「paper を優先していたら本番を優先するように」。全チェーン・全提供元で同じ決まりにする（前は rps 15 以上の 1 本だけ 3 割）：
# 1) 本番が直前 LIVE_ACTIVE_SEC 秒に使ったチェーンでは、本番も使う提供元の毎秒の窓の 4 割を paper・research に使わせない
# 2) 本番が空きを待っている間は、本番も使う提供元を paper・research に渡さない（paper 専用の提供元は使える）
LIVE_RPS_SHARE = 0.4
LIVE_ACTIVE_SEC = 10.0
# 12-22：本番に出た作り手の単位（live/ai_deployed.json）は runner で動き、中継の paper の列を使う。本番優先のせいで後回しになっていたので、
# 中継の中だけの列「unit」に移す：本番の次に優先（4 割の取り分けを受けない・空きを待つ間は paper・research に渡さない・待ちは 0.05 秒刻み）
UNIT_LANE = "unit"
# 12-24（オーナー指示 Phase 2「常駐本番 bot 専用の RPC 利用枠を確保する」）：本番 bot（live）が動いているチェーンでは、本番に出た作り手の単位（unit）も
# 本番の第一候補の提供元（公開ノードの一覧 pub_ 以外で、live に使えるもの）の毎秒の枠の 3 割を空けておく。前は unit が全部使えた
# （Polygon の polygon_public は unit 2,183 回・live 1,625 回で、live の空き待ちの理由が「polygon_public=rps」だった）。
# 公開ノード（pub_）は空けない：空けると unit の待ちが大きく伸びる（模擬：notes/2026-12-24-0500-rpc-feeds.md）。
# 0 で前の動きに戻る（中継の再起動で効く）
UNIT_LIVE_ROOM = float(os.environ.get("QD_RELAY_UNIT_ROOM", "0.3"))
# 12-26：確定前（Flashblocks）の窓口で本番の確認に残す割合。確認が使うのは 1 回の送信で 3 本だけなので、残りは見張りに使う。
# 前：0.3 を残し毎秒 20 本のうち 14 本だけで、見張りの約 4 割（6,000 回中 2,690 回）がふつうの最新に回っていた
PEND_LIVE_ROOM = 0.15
# 12-24（同「同一条件の重複 RPC リクエストを統合する」）：同じ列・同じチェーン・同じメソッド・同じ引数の要求が、先の 1 本の往復の途中に来たら、
# その答えを待って一緒に受け取る（提供元への往復は 1 本）。答えが出た後に来た要求は一緒にしない（それは下のキャッシュの話）。
# 速さ・新しさが要る要求（live・unit の列、X-QD-Fresh）は、先の 1 本が出てから 0.05 秒以内のときだけ一緒にする＝ほぼ同時だけ。
# 送信・番号（nonce）・ガスの見積もり・送る直前の試算は一緒にしない（1 本ずつ提供元に聞く）
JOIN_MAX_AGE_FRESH = 0.05
# 2027-01-01：Base の公式の「条件つきの送信」（署名した取引を、売り場の値段などの条件がそろったブロックでだけ入れてもらう。live/comet_wait.py が使う）。
# live の列からだけ、公式の送信の口 1 つだけに出す（_wait_send）
WAIT_SEND, WAIT_REST = "base_sendRawTransactionValidity", 60.0      # WAIT_REST：続けて SEND_DOOR_TRIES 回返事が無い時に、この送り方だけを休ませる秒数（いつもの送信の口は休ませない）
NO_JOIN = {"eth_sendRawTransaction", WAIT_SEND, "eth_sendTransaction", "eth_getTransactionCount", "eth_estimateGas", "eth_simulateV1", "debug_traceCall"}
JOIN_ON = os.environ.get("QD_RELAY_JOIN", "1") != "0"
JOIN_WAIT_SEC = 12.0
# 12-24（同「安全に共有可能な情報をキャッシュする」）：番号で指定した古いブロック（最新より PINNED_MIN_DEPTH 以上前）の読み取りは、
# 答えが変わらないので長く共有する。新しいブロックは付け替わること（reorg）があるので、前と同じ 2 秒のまま
PINNED_MIN_DEPTH = 256
PINNED_TTL = 600.0
LIVE_WAIT_SPLIT = 4    # 12-22：live の空き待ちは 0.2 秒を 4 つに刻む（空いたらすぐ送る。待てる長さの合計は同じ）
# 12-20 meta（研究 notes/proposals/2026-12-20-live-base-after-share.md の 2）：live の呼び出しでは公開ノード（pub_）の時間切れを短く。
# 前：pub_base_2 は calls 1,257 のうち timeout 446（35%）で、live の見張りが 8 秒待たされていた（liq_flash_l2 base watch_mc_ms p90 3,268 ms）。
LIVE_PUB_TIMEOUT = float(os.environ.get("QD_RELAY_LIVE_PUB_TIMEOUT", "2.0"))
SEND_TIMEOUT = 8.0


def lane_ok(lane: str, p) -> bool:
    """その列が使える提供元か。本番に出た作り手の単位（unit）は、本番用と paper 用の両方を使える。"""
    if p.race_only or not p.day_ok():         # 送る直前の確かめ（race）だけの口・今日の上限を使い切った口
        return False
    return ("live" in p.lanes or "paper" in p.lanes) if lane == UNIT_LANE else lane in p.lanes


DEPLOYED_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "live", "ai_deployed.json")
_DEPLOYED = {"at": -1e18, "units": frozenset()}


def deployed_units(now=None) -> frozenset:
    """本番に出ている作り手の単位の名前（live/ai_live.py が書く台帳。60 秒に 1 回だけ読む。読めなければ前のまま）。"""
    now = time.monotonic() if now is None else now
    if now - _DEPLOYED["at"] >= 60:
        _DEPLOYED["at"] = now
        try:
            with open(DEPLOYED_FILE, encoding="utf-8") as f:
                _DEPLOYED["units"] = frozenset(k for k, v in json.load(f).items() if v)
        except (OSError, ValueError, AttributeError):
            pass
    return _DEPLOYED["units"]


# 12-31：契約を置く前に、置いた後と同じ列で速さを測る単位。paper の列は見張りに譲るので、Base では読み取り 1 本に平均 1.4 秒かかり（unit の列は 0.1 秒）、
# 練習が 4 回とも最後まで行かず、見込みの票に書く「自分の遅れ」を測れなかった。契約を置けば deployed_units() に入るので、ここからは消す
MEASURE_UNITS = frozenset()      # 2027-01-01 空に：fb_sweep_comet は契約を置いたので、deployed_units() に入る


def effective_lane(lane: str, caller: str, method: str) -> str:
    """paper の列に来た、本番に出ている単位（と、置く前に速さを測っている単位）の読み取りだけを unit に移す（送信の命令は移さない）。"""
    if lane == "paper" and not method.startswith("eth_send") and (caller == "runner_heads" or caller in MEASURE_UNITS or caller in deployed_units()):
        return UNIT_LANE
    return lane


def send_timeout(lane: str, p) -> float:
    """キー付きの提供元と paper・research は 8 秒のまま。live が公開ノードへ送るときだけ短くする。"""
    if lane == "live" and str(getattr(p, "name", "")).startswith(("pub_", "seq_")):
        return LIVE_PUB_TIMEOUT
    return SEND_TIMEOUT


def cut_of(v) -> float:
    """X-QD-Cut：呼び出し元が決める、1 つの提供元を待つ長さの上限（秒。0.3〜8）。過ぎたら次の提供元に聞く。無い・形が違えば今までどおり。
    12-30：公開ノードでない提供元は live でも 8 秒待っていた。1 つ固まると、急落のブロックで最初の送信が約 11 秒遅れる（手元の再現。1 秒で見切ると 1.6 秒）。"""
    return max(0.3, float(v)) if re.fullmatch(r"\d(\.\d)?", v or "") else SEND_TIMEOUT


class Cut(TimeoutError):
    """cut_of の秒数で見切った。"""


# 12-30：見切っても 1 回では休ませず、同じ所にすぐ 1 回だけ聞き直す。それにも答えが無いときだけ、休ませて次の所へ回す。
# 実測：Polygon の主な所は 88.8 万回で 8 秒答えなかったのが 26 回だけで、遅い返事はほとんど 1 本きり（聞き直せば 0.02〜0.03 秒で返る）。
# 1 回で 3 秒休ませると、返事が 1 本 1.7 秒かかっただけで、まとめた試算に一番速く答える所を失い、割れた 12 人のうち 2 人にしか出せなかった（手元の再現。notes/2026-12-30-0800-polygon-crash-day.md）
CUT_AGAIN = 1.5      # 聞き直した分を待つ長さ（cut の何倍か。いつもより重いだけなら、これで答えが間に合う）
# 聞き直しても cut を超えた（＝たまたまではなく、いつも遅い）所は、そのメソッドだけ SLOW_SEC の間は後回しにする。前は毎回「見切り 0.8 ＋ 聞き直し 1.0 秒」をくり返し、1 人にも間に合わなかった
SLOW_SEC = 30.0


def send_within(lane, cut, send=None):
    """提供元に 1 回聞く関数を返す。cut 秒（その提供元の上限の方が短ければそちら）まで待つ。longer：同じ所に聞き直すとき用。quick：呼び出し元が急いでいる印。"""
    def within(sec):
        def out(p, body):
            whole = send_timeout(lane, p)
            try:
                return (send or http_send)(p, body, timeout=min(sec, whole))
            except TimeoutError as e:
                raise (Cut() if sec < whole else e) from None
        return out
    out = within(cut)
    out.longer, out.quick, out.sec = within(min(SEND_TIMEOUT, cut * CUT_AGAIN)), cut < SEND_TIMEOUT, cut
    return out


def utc_day() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


@dataclass
class Provider:
    name: str
    chains: list
    url: str
    rps: float
    monthly: int
    lanes: list
    used_month: int = 0
    window: deque = field(default_factory=deque)
    cooldown_until: float = 0.0
    errors: dict = field(default_factory=lambda: defaultdict(int))
    calls: int = 0
    latency_ms_sum: float = 0.0
    bad_methods: dict = field(default_factory=dict)   # method -> この時刻まで使わない
    # 12-16 06:30 Opus（オーナー指示「稼ぎ手の抽出・RPC の設計を見直す」）：提供元ごとの能力を自動で覚える
    log_range: dict = field(default_factory=dict)     # chain -> eth_getLogs の最大ブロック幅（範囲エラーの文面から）
    heads: dict = field(default_factory=dict)         # chain -> この提供元が返した最新ブロック（遅れている提供元を避ける）
    lat_ew: float = 0.0     # eth_call の速さ（ms、指数平均。0＝まだ測っていない）
    ages: list = field(default_factory=lambda: [0, 0.0])     # 見張りに答えた状態の古さ（回数, 秒の合計）。提供元どうしの平均の差＝新しさの差
    lates: int = 0          # 新しいブロックの知らせの後の読み取り（X-QD-Head）に答えた回数
    late_ew: float = 0.0    # そのうち、知らせのブロックより古い状態を答えた割合（最近の平均）。12-26：秒の単位の時刻より細かく比べられる
    age_ew: float = 0.0     # 同じ値の最近の平均（秒。返事の時間も入る）。見張りの行き先を選ぶのに使う
    stale_at: dict = field(default_factory=dict)      # chain -> 見張りに古い状態を答えた時刻（STALE_SEC）
    behind_at: dict = field(default_factory=dict)     # chain -> 大きく遅れた先頭を答えた時刻（BEHIND_BLOCKS）。新しい先頭を答えたら消える
    spare: bool = False     # 12-26：見張り（X-QD-Fresh の eth_call）と本番の確認のために空けておく。ほかの読み取りは、よそが埋まっているときだけ使う
    pending: bool = False   # 12-20：「pending」の状態（Base の Flashblocks＝ブロックの途中の確定済みの取引）を正しく返す提供元
    too_big: dict = field(default_factory=dict)       # chain -> (413 で断られた一番小さい要求の文字数, 覚えた時刻)
    old_logs: dict = field(default_factory=dict)      # chain（eth_getLogs 以外は「chain|メソッド」） -> (断られた一番新しい古さ（最新から何ブロック前か）, 覚えた時刻)
    no_addr: dict = field(default_factory=dict)       # chain -> 番地の無い eth_getLogs を断った時刻
    max_count: dict = field(default_factory=dict)     # 「chain|メソッド|addrs か args」 -> (断りの文面にあった上限の数, 覚えた時刻)
    logs_ok: dict = field(default_factory=dict)       # chain -> eth_getLogs で中身のある答えを返した最後の時刻（ログを出せる提供元の証拠）
    # 12-20 meta（研究 notes/proposals/2026-12-20-live-base-keyed-cooldown.md の 1）：冷ましの原因の文面を残す。
    # chainstack_base が plan_limited 1 回で 1 時間外れていたが文面が残っておらず、メソッドだけ外すべきか分からなかった
    last_err: dict = field(default_factory=dict)      # kind -> {code, message（鍵らしい長い文字列は伏せる）, method, at}
    cuts: int = 0                 # 12-30：答えが 1 つも無いまま、短い時間（X-QD-Cut）で続けて見切った回数
    cut_at: float = -1e18         # 最後に数えた時刻
    slow: dict = field(default_factory=dict)      # メソッド -> この時刻までは後回し（急ぎの呼び出しで、cut を超えてやっと答えた所）
    # 12-31：月の枠の小さい、いちばん速い口（chainstack_base）を月の途中で使い切らないように。used_month は入れ直しのたびに 0 に戻るので歯止めにならず
    # （枠切れの直前でも「残り 88.6%」）、84% を見張り（unit）が使って 7.4 日分の速さで減っていた。config の 2 つの印を消せば前の動きに戻る
    race_only: bool = False       # 送る直前の確かめ（X-QD-Race の並走）だけに使う。署名済みの取引の送信は今までどおり
    daily: int = 0                # 1 日（UTC）の上限。0 は無し
    day: str = ""                 # 数えている日
    day_from: int = 0             # その日の始まりの calls（入れ直す前に使った分だけ、小さくしておく）
    month_out: bool = False       # 月の枠切れと断られてから、まだ 1 度も答えていない
    lag_ms: float = 0.0           # 12-31：返事は速いのに状態が古い口（arb_public）を、見張りの行き先の順で後ろに回す分（ms）。古さを測れた後は、測った方を使う。送る直前の並走（race）でも最後
    any_ew: float = 0.0           # 12-31：ログのほかの読み取り全部の往復（ならした値、ms）。計画に添える読み取り（HURRY_CHAINS）の行き先を選ぶ
    ping: dict = field(default_factory=lambda: {"n": 0, "bad": 0, "up": True, "ms": None})      # 公式の送信の口だけ：接続を開けておく空の GET の数・続けて答えなかった数・最後に答えたか・往復

    def day_used(self) -> int:
        today = utc_day()
        if self.day != today:
            self.day, self.day_from = today, self.calls
        return self.calls - self.day_from

    def day_ok(self) -> bool:
        return not self.daily or self.day_used() < self.daily

    def resolved_url(self) -> str:
        return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), self.url)

    def remaining_frac(self) -> float:
        return max(0.0, 1 - self.used_month / self.monthly)

    # 12-22：自動の対策の状態
    rate_now: float = 0.0        # 今の毎秒の上限（0＝rps のまま）
    rate_at: float = 0.0         # 速さを最後に変えた時刻
    streak: int = 0              # 続けて失敗した回数（成功で 0）
    fail: float = 0.0            # 失敗の割合（指数平均）
    fail_at: float = 0.0
    extra: float = 0.0           # 断りの無い公開ノードに足した毎秒の回数（P224）
    grow_at: float = 0.0         # 最後に足した時刻
    grow_hold: float = 0.0       # この時刻まで足さない
    grow_from: float = 0.0       # 今の足した状態が始まった時刻
    grow_drops: int = 0          # 足した後に続けて戻された回数
    full_at: float = -1e18       # 毎秒の窓が最後にいっぱいだった時刻

    def eff_rps(self) -> float:
        return self.rate_now or self.rps + self.extra

    def grow(self, now: float):
        """窓がいっぱいで、断りの無い公開ノードの上限を少し上げる。成功したときだけ呼ぶ。"""
        if (not self.name.startswith("pub_") or self.rate_now or now < self.grow_hold or now - self.grow_at < RATE_UP_SEC
                or now - self.full_at > GROW_FULL_SEC or self.calls < GROW_MIN_CALLS or self.fail_score(now) > 0.01):
            return
        if not self.extra:
            self.grow_from = now
        self.extra = max(0.0, min(self.rps * (GROW_MAX - 1), self.extra + GROW_STEP))
        self.grow_at = now

    def fail_score(self, now: float) -> float:
        return self.fail * 0.5 ** (max(0.0, now - self.fail_at) / FAIL_HALF_SEC)

    def note_result(self, now: float, failed: bool):
        self.fail = self.fail_score(now) * (1 - FAIL_ALPHA) + (FAIL_ALPHA if failed else 0.0)
        self.fail_at = now
        if failed:
            if self.extra:
                if now - self.grow_from >= GROW_OK_SEC:
                    self.grow_drops = 0
                self.extra, self.grow_hold = 0.0, now + min(GROW_HOLD_SEC, GROW_HOLD_FIRST * 2 ** min(20, self.grow_drops))
                self.grow_drops += 1
            return
        self.streak, self.month_out = 0, False
        self.grow(now)
        if self.rate_now and now - self.rate_at >= RATE_UP_SEC:
            self.rate_now = min(self.rps, self.rate_now + max(0.5, self.rps * 0.1))
            self.rate_at = now
            if self.rate_now >= self.rps:
                self.rate_now = 0.0

    def back_off(self, now: float, kind: str) -> float:
        """外す秒数を返す。同時に飛んでいた要求がまとめて断られても 1 回と数える。"""
        rare = False
        if now >= self.cooldown_until:
            self.streak += 1
            if kind == "rate_limited":
                now_rps = self.eff_rps()
                rare = self.calls >= RARE_MIN_CALLS and self.errors["rate_limited"] <= self.calls * RARE_REFUSAL
                if rare and self.streak <= 2:
                    self.rate_now = min(now_rps, max(self.rps / 2, now_rps * 0.8))
                else:
                    self.rate_now = max(min(RATE_MIN, self.rps), now_rps / 2)
                self.rate_at = now
            if rare and self.streak == 1:
                return RARE_COOLDOWN
        return min(BACKOFF_MAX[kind], BACKOFF_FIRST[kind] * 2 ** min(20, max(0, self.streak - 1)))

    def rps_ok(self, now: float, room: int = 0) -> bool:
        """毎秒の窓に空きがあるか。room は本番（live）に残しておく数。"""
        while self.window and now - self.window[0] > 1.0:
            self.window.popleft()
        if len(self.window) >= self.eff_rps():
            self.full_at = now
        return len(self.window) < self.eff_rps() - room


# 12-24 paper-judge（P196）：pub_monad_9 は先頭が 約 589 万ブロック（約 20 日）遅れたまま。番号を指定した読みでは heads で避けられるので、
# 使った数がほかより少ないまま残り、「残り枠が一番多い提供元」を選ぶ pick が、最新を聞く読み（eth_blockNumber・latest）を毎回ここへ送っていた。
# ほかの 2 本以上の先頭よりこれだけ遅れた答えは返さずに聞き直し、その提供元は新しい先頭を答えるまで、ほかに送り先が無いときだけ使う。
# 幅は広く取る（heads は聞いた時の値で古いことがあるが、ほかの heads は必ず本当の先頭以下なので、遅れていないものを誤って外すことはない）
BEHIND_BLOCKS = 3000
# 12-26（0.4 秒へ）：見張り（X-QD-Fresh の eth_call）だけは、残りの枠の多い順ではなく速い順に選ぶ。
# 前：Base の見張りは 24〜34 ms の所があるのに 90〜470 ms の公開ノードへ回り、読み取りの p50 93・p95 340 ms だった
FAST_READS = frozenset({"eth_call"})
FAST_QUOTA = 10_000_000      # 月の枠がこれ以上の提供元を先に使う（枠の小さい提供元は、本番の送る前の確認のために残す）
# 12-31：呼び出し元が X-QD-Fast: 1 を付けた、見張り以外の読み取り（計画に添えるガスの値段・残高）も、このチェーンでは速い口から選ぶ（unit の列だけ。1 本ごとの順は pick の side）。
# 前：割引買いの計画の 4 本が、残りの枠の多い順＝均等に散り、平均 113〜211 ms の口 5 つのどれかをほぼ毎回待っていた（計画の中央 219 ms。試算だけなら 1 往復 約 80 ms）
HURRY_CHAINS = frozenset({"arbitrum"})
# 12-31：単位が X-QD-Hot: 1 を付けた読み取り（割引買いの単位が、値段が動いている間と、黒字の線の近くに大きい在庫がある間だけ付ける）が来ている間は、ほかの単位の読み取りには、
# いちばん新しい口（spare の印。Base は publicnode）を、ほかに空いた口が無い時だけ、1 秒の枠の HOT_SPARE_ROOM を残して使わせる。公開ノードの枠も HOT_PUB_ROOM 本ずつ残す。急ぎの読み取りと、送る直前の確かめ（並走）が、新しくて速い口を使えるように。
# 前：Base の見張り 3 本が毎秒 約 45 回読んで枠を使い切り、ほかの単位の 3 回に 1 回は 0.4〜0.7 秒古い口へ、確かめの 7 本のうち後の 2〜3 本は 0.1〜0.24 秒かかる口へ回っていた
# （割引買いは、入るのが 0.4 秒なら 約 11,000 ドル・0.8 秒なら 約 2,200 ドル。12-03〜05 の再現、notes/2026-12-31-2100-base-fast-path.md）。印が HOT_SEC 来なければ、元の配り方に戻る
HOT_CHAINS, HOT_SEC, HOT_PUB_ROOM, HOT_SPARE_ROOM = frozenset({"base"}), 3.0, 2, 0.7
# 12-31：観測（research の列）の eth_getLogs は、本番の見張りが空きを待っている間は順番が来ない。Base で幅の広いログを答えられるのは spare の口だけなので、10 秒待っては断られ、
# きょうの清算が 13 時間ぶん読めていなかった。このチェーンでは、待っている見張りがいても、この秒数に 1 本だけ通す（3 時間ぶんを読むのに 約 15 本）
LOG_TRICKLE = {"base": 2.0}
# 12-31：送る直前の試算（eth_simulateV1）が「中で取り消し」と答えた後、ほかの口の成功を待つ秒数。取り消しも「成功」の形で返るので、状態の古い口が先に答えると、出たばかりの機会を捨ててしまう。
# 表に無いチェーンは、前と同じく最初の答えをすぐ返す
SIM_WAIT = {"base": 0.3, "arbitrum": 0.3}
# 12-26：状態の古さを測れた提供元（この回数以上）は、返事の速さではなく古さの小さい順に選ぶ（古さには返事の時間も入っている）。
# 前：Base の見張りの 4 割が返事の速い mainnet-preconf（19 ms）へ行っていたが、状態は平均 0.754 秒前で、publicnode（0.324 秒前）より 0.43 秒古かった。
# 新しいと測れた公開ノード（pub_）は、枠が小さくても先の組に入れる
AGE_MIN_N = 20
LATE_COST_MS = 200           # 12-26：古い答え 1 回の損（聞き直しの時間）。返事の時間＋古い割合 × これ、の小さい順に使う


def age_rank(p) -> float:
    """見張りの行き先の順（小さいほど先）：状態の古さを 0.25 秒刻みで比べ、同じなら返事の速い方。
    12-26 の確認：ブロックの時刻は秒の単位なので、同じ新しさの提供元でも測った古さに 0.1〜0.2 秒の差が出る。その差で順を決めない。"""
    if p.lates >= AGE_MIN_N:      # 12-26：古い割合を 0.1 刻みで比べると、5% を超えただけで 4 倍遅い所に負けていた
        return p.lat_ew + p.late_ew * LATE_COST_MS
    return round(p.age_ew / 0.25) * 1000 + p.lat_ew


def sim_failed(res) -> bool:
    """eth_simulateV1 の答えの中で、試した取引が取り消しになっているか（答えそのものは「成功」の形で返る）。"""
    raw = res.get("_raw")
    if raw is not None:
        return b'"status":"0x0"' in raw or b'"status": "0x0"' in raw
    try:
        return any(c.get("status") == "0x0" for b in res["result"] for c in b["calls"])
    except (AttributeError, KeyError, TypeError):
        return False


def head_of(v):
    """X-QD-Head: 「語の位置,ブロック番号」→ (位置, 番号)。形が違えば None。"""
    m = re.fullmatch(r"(-1|\d{1,4}),(\d{1,12})", v or "")
    return (int(m[1]), int(m[2])) if m and int(m[2]) else None


def word_at(res, at):
    """答えの at 語目（32 バイトごと。-1 は最後）の数。読めなければ None。"""
    try:
        r = (res["result"] if "_raw" not in res else json.loads(res["_raw"])["result"])[2:]
        return int(r[64 * at:64 * (at + 1)] if at >= 0 else r[-64:], 16)
    except (KeyError, TypeError, ValueError, IndexError):
        return None


LAG_BLOCKS = 100             # 「ここまでしか実行していない」と自分で言った番号が、これより遅れていれば外す
LAG_ERR = re.compile(r"latest executed:? *#?(\d+)", re.I)
# 12-26（オーナー「はい」：専用の入口が値段の更新に気づくのが遅い件）：見張りの答えの中のブロックの時刻（X-QD-Time-At＝何語目か）がこれより古ければ、
# 使わずに別の提供元へ聞き直し、その提供元は STALE_KEEP_SEC の間、見張りと送る前の並走に使わない。
# 前：初めて気づいた 38 回のうち 7 回が 90〜280 秒前の状態だった（提供元は遅れていてもエラーを出さず、古い状態を「最新」として答える）
STALE_SEC, STALE_KEEP_SEC = 3.0, 120
FAN_KEEP_SEC = 3.0          # 続けて送る取引（X-QD-Fan）を、同じ口に出し続ける時間（2 ブロック分）
FAN_SLOW_MS = 150.0       # 続けて送るとき、ふだんの答え（eth_call の均した値）がこれより遅い口は後回し。Polygon の実測（12-30）は 39・19・86・99 ／ 169・196・224・302・1,532 ミリ秒
SEND_KNOWN = re.compile(r"already known|known transaction|already imported|already in mempool", re.I)      # もう届いている（送れている）
BEHIND_RETRY_SEC = 600      # この間隔で eth_blockNumber を 1 回だけ送り、追いついたかを確かめる


class Router:
    def __init__(self, providers: list[Provider], reserve_for_live: float = 0.2,
                 research_reserve_block: float = 0.5, cache_ttl: float = 2.0, clock=time.monotonic,
                 sleep=time.sleep, max_waits: int = 50):
        self.providers = providers
        self._by_chain, self._by_chain_n = {}, -1
        self.reserve = reserve_for_live
        self.research_block = research_reserve_block
        self.cache_ttl = cache_ttl
        self.cache: OrderedDict = OrderedDict()   # key -> (時刻, 結果, ttl)
        self.cache_inserts = 0
        self.clock = clock
        self.sleep = sleep
        self.max_waits = max_waits
        self.trickle_at = defaultdict(lambda: -1e18)      # チェーン -> 観測のログの読み取りに、いちばん新しい口を最後に使わせた時刻（LOG_TRICKLE）
        self.hot_seen, self.hot_now = {}, threading.local()      # チェーン -> X-QD-Hot の読み取りを最後に受けた時刻、いまの要求がその印付きか（HOT_CHAINS）
        self.live_short = {}                 # チェーン -> 本番が最後に「空きの提供元が無い」に当たった時刻
        self.live_seen = {}                  # チェーン -> 本番が最後に呼んだ時刻
        self.unit_waiting = defaultdict(int)  # 同じく、本番に出た作り手の単位の待ち
        self.live_waiting = defaultdict(int)  # チェーン -> いま空きを待っている本番の呼び出しの数
        self.lock = threading.Lock()
        self.usage = defaultdict(int)       # (lane, provider) -> calls
        self.denied = defaultdict(int)      # lane -> denied
        self.denied_by = defaultdict(int)   # "lane:chain" -> denied（12-17 19:30 P61：どのチェーンで断っているかを見る）
        # 12-21 live-ops（P125）："lane:chain:method" -> denied。live:base の断りが送る直前の守り（eth_simulateV1・debug_traceCall）か
        # 見張りの eth_call かを切り分ける。denied_last はチェーンごとの最後の 1 件（method・その時に試した提供元）
        self.denied_by_method = defaultdict(int)
        self.denied_last = {}
        # 12-17 20:30 P61：pick が空を返した回数（待つ・遅れを許して選び直す・分ける、の途中も含む）。
        # denied / denied_by は呼び出し元に「no capacity」を返した回数だけにする（前は途中の空振りも数えていた）
        self.pick_miss_by = defaultdict(int)
        # 12-20 meta（研究 live-base-after-share の 1）：実際に 0.2 秒寝た回数。pick_miss は「候補が空」の回数で、待ちの回数ではなかった
        self.rps_wait_by = defaultdict(int)
        # 12-23 meta（P167）：待ちに入った要求 1 件につき 1 回、提供元ごとに「なぜ使えなかったか」を数える。"lane:chain:method" -> {"提供元=理由": 回数}
        self.wait_why = defaultdict(lambda: defaultdict(int))
        self.sent_first = defaultdict(int)         # 12-23：同時に出した送信に、どの提供元が最初に答えたか
        self.cache_hits = 0
        self.split_calls = 0
        self.empty_logs_caught = 0
        self.refusal_skips = 0      # 12-22 meta（P135）：断ると分かっている提供元に送らずに済ませた回数
        self.pending_fallback = defaultdict(int)   # 12-20：pending を Flashblocks の提供元で読めず、ふつうの提供元に戻した回数
        self.race_ms, self.race_n = {}, defaultdict(float)      # 並走：（提供元, メソッド）→ 速さのならし・数（12-26）
        self.callers = defaultdict(int)   # (呼び出し元, レーン, チェーン) -> 回数。bot は X-QD-Caller ヘッダで名乗る
        # 12-24（Phase 2）
        self.live_real = {}                  # チェーン -> 本番 bot（live の列そのもの。unit は含めない）が最後に呼んだ時刻
        self.head_seen = {}                  # チェーン -> 提供元が返した一番新しいブロック番号
        self.inflight = {}                   # (列, fresh, チェーン, メソッド, 引数) -> [始めた時刻, Event, 答え]
        self.join_lock = threading.Lock()
        self.joined = defaultdict(int)       # "列:メソッド" -> 先の 1 本と一緒に答えを受け取った回数（提供元への往復を省いた数）
        self.join_miss = 0                   # 一緒に待ったが答えが使えず、自分で聞き直した回数
        self.null_rescued = 0                # null の受領書を、別の提供元で読めた回数（P205）
        self.pinned_hits = 0                 # 古いブロックの読み取りを長いキャッシュから返した回数
        # 12-24（送信経路の担当の頼み。数えるだけで、配り方は変えない）：送信の道をチェーンごと・口ごとに比べる
        self.send_n = defaultdict(lambda: {"broadcasts": 0, "targets": 0, "ok": 0, "first_ms_sum": 0.0, "first": defaultdict(int), "door_only": 0})   # チェーン -> …
        self.fan_last = {}               # チェーン -> (続けて送った時刻, 使った口の名前)
        self.send_by = defaultdict(lambda: {"sent": 0, "ok": 0, "ok_ms_sum": 0.0, "refused": 0})                                      # (チェーン, 口) -> …
        self.wait_rest = {}              # チェーン -> [条件つきの送信（_wait_send）に続けて返事が無い回数, 休む期限]。いつもの送信の数え方（口の streak・cooldown_until）とは混ぜない
        self.send_doors = {}             # チェーン -> 公式の送信の口（SEND_DOOR の説明）。providers には入れない＝読み取りの行き先には決して選ばれない
        self.door_pools, self.door_warm = {}, {}      # (チェーン, 用) -> その口だけの小さい置き場（door_pool）、チェーン -> 送る前に開けている途中の接続（warm）

    def on_chain(self, chain) -> list:
        """そのチェーンを持つ提供元だけ。12-22：前は 1 回の選択で全 581 個を何度も見ていた（1 回 0.049 → 0.018 ms）。"""
        if self._by_chain_n != len(self.providers):
            idx = defaultdict(list)
            for p in self.providers:
                for c in p.chains:
                    idx[c].append(p)
            self._by_chain, self._by_chain_n = dict(idx), len(self.providers)
        return self._by_chain.get(chain, [])

    def _cache_key(self, chain, method, params, pk=None):
        pk = json.dumps(params, sort_keys=True) if pk is None else pk
        if method in IMMUTABLE:
            return (chain, method, pk), None
        if method == "eth_getBlockByNumber" and params and params[0] not in ("latest", "pending", "safe", "finalized"):
            return (chain, method, pk), None
        if method in PINNED_READS:
            need = self._block_need(method, params)[0]
            head = self.head_seen.get(chain)
            if need is not None and head is not None and head - need >= PINNED_MIN_DEPTH:
                return (chain, method, pk), PINNED_TTL
        return (chain, method, pk), self.cache_ttl  # 短時間だけ共有

    def pick(self, lane: str, chain: str, method: str | None = None, skip=(), need_block: int | None = None,
             span: int | None = None, fast: bool = False, quick: bool = False, side: bool = False) -> Provider | None:
        now = self.clock()
        cands = []
        top = lane in ("live", UNIT_LANE)
        live_on = not top and now - self.live_seen.get(chain, -1e18) <= LIVE_ACTIVE_SEC
        aside = lane == UNIT_LANE and now - self.live_short.get(chain, -1e18) <= UNIT_YIELD_SEC
        unit_room = lane == UNIT_LANE and now - self.live_real.get(chain, -1e18) <= LIVE_ACTIVE_SEC   # 本番 bot が動いているチェーンだけ
        yields = lane == UNIT_LANE and chain in HOT_CHAINS and now - self.hot_seen.get(chain, -1e18) <= HOT_SEC and not getattr(self.hot_now, "on", False)      # 急ぎの読み取り（HOT_CHAINS）に譲る
        for p in self.on_chain(chain):
            if not lane_ok(lane, p) or now < p.cooldown_until:
                continue
            shared = live_on and "live" in p.lanes
            if lane == UNIT_LANE and self.live_waiting[chain] and "live" in p.lanes:
                continue                      # 清算の本番 bot が待っていれば先に譲る
            room = int(p.eff_rps() * LIVE_RPS_SHARE) if shared else int(p.eff_rps() * (PEND_LIVE_ROOM if p.pending else UNIT_LIVE_ROOM)) if unit_room and "live" in p.lanes and not p.name.startswith("pub_") else 0
            if yields and (p.spare or p.name.startswith("pub_")):
                room = max(room, int(p.eff_rps() * HOT_SPARE_ROOM) if p.spare else min(HOT_PUB_ROOM, int(p.eff_rps() / 2)))
            trickle = lane == "research" and method == "eth_getLogs" and p.spare and chain in LOG_TRICKLE and now - self.trickle_at[chain] >= LOG_TRICKLE[chain]
            if trickle:
                room = 0
            elif shared and (self.live_waiting[chain] or self.unit_waiting[chain]):
                continue
            if not p.rps_ok(now, room):
                continue
            if p.name in skip or (method and p.bad_methods.get(method, 0) > now):
                continue
            # 12-16 06:30：要るブロックより遅れている提供元は使わない（P54：遅れた提供元が「まだ無いブロック」のログを空で返していた）
            if need_block is not None and p.heads.get(chain) is not None and p.heads[chain] < need_block:
                continue
            # 範囲の上限を知っている提供元に、それより広い eth_getLogs を送らない（他に回す。どこも無ければ中継が分ける）
            if span is not None and p.log_range.get(chain) is not None and span > p.log_range[chain]:
                continue
            rem = p.remaining_frac()
            if lane not in ("live", UNIT_LANE) and rem <= self.reserve:
                continue                      # 残り枠の一部は live 専用
            if lane == "research" and rem < self.research_block:
                continue                      # 枠が減ったら research から断る
            keyed = 0 if (lane == "live" and p.name.startswith("pub_")) else 1   # live はキー付きの提供元を先に
            if (aside or shared) and "live" in p.lanes and not p.name.startswith("pub_"):
                keyed = 0                     # 本番の第一候補は最後に使う（ほかが空いていなければ使う）。shared：本番が動いているチェーンの、急がない列（paper・research）も同じ
            sound = 0 if p.fail_score(now) > FAIL_DEMOTE else 1   # 12-22：失敗の多い提供元は後回し
            if p.spare and not fast and lane != "live":
                sound = -1
            if quick and p.slow.get(method, 0.0) > now:
                sound = min(sound, 0)         # ほかに空いた所があれば、そちらへ
            if quick and not keyed:
                rem = -(p.lat_ew or 300.0)    # 呼び出し元が急いでいる：公開ノードの中では、残りの枠ではなく、いつも早く答える所から
            if fast:                              # 見張り：枠の大きい提供元の中で、いちばん速い所（測っていない所は先に 1 回試す）
                known = max(p.ages[0], p.lates) >= AGE_MIN_N
                keyed, rem = (1 if p.monthly >= FAST_QUOTA or (known and p.name.startswith("pub_")) else 0), -(age_rank(p) if known else p.lat_ew + p.lag_ms)
                if side:                      # 計画に添える読み取り（HURRY_CHAINS）：枠の大きい提供元の 1 秒の枠は在庫と試算に残し、公開ノードの速い所から（まだ測っていない所は後回し）
                    keyed, rem = 1 if p.name.startswith("pub_") else 0, -((p.any_ew or 300.0) + p.lag_ms)
            cands.append((not (yields and p.spare), sound, keyed, rem, p))      # 急ぎに譲る間は、いちばん新しい口を最後に
        if not cands:
            self.pick_miss_by[f"{lane}:{chain}"] += 1
            if lane == "live":
                self.live_short[chain] = now
            return None
        cands.sort(key=lambda c: c[:4], reverse=True)
        if lane == "research" and method == "eth_getLogs" and cands[0][-1].spare:
            self.trickle_at[chain] = now
        return cands[0][-1]

    def _only_rps_blocked(self, lane, chain, method=None, skip=()) -> bool:
        """枠・クールダウンは問題なく、1秒あたりの上限だけで断られているか。"""
        now = self.clock()
        for p in self.on_chain(chain):
            if not lane_ok(lane, p) or now < p.cooldown_until:
                continue
            if p.name in skip or (method and p.bad_methods.get(method, 0) > now):
                continue
            rem = p.remaining_frac()
            if lane not in ("live", UNIT_LANE) and rem <= self.reserve:
                continue
            if lane == "research" and rem < self.research_block:
                continue
            return True
        return False

    def _note_wait(self, lane, chain, method, tried, need, span, age, no_addr, size):
        """数えるだけで、選び方は変えない。理由は pick と同じ順ではなく、直し方の違うものを先に見る。"""
        now, key, out = self.clock(), self._age_key(chain, method), self.wait_why[f"{lane}:{chain}:{method}"]
        live_on = lane not in ("live", UNIT_LANE) and now - self.live_seen.get(chain, -1e18) <= LIVE_ACTIVE_SEC
        unit_room = lane == UNIT_LANE and now - self.live_real.get(chain, -1e18) <= LIVE_ACTIVE_SEC
        for p in self.on_chain(chain):
            if not lane_ok(lane, p) or p.pending:
                continue
            o, big = p.old_logs.get(key), p.too_big.get(chain)
            shared = live_on and "live" in p.lanes
            if now < p.cooldown_until:
                why = "cooldown"
            elif p.bad_methods.get(method, 0) > now:
                why = "method"
            elif big and size >= big[0] and now - big[1] <= REFUSE_SEC:
                why = "size"
            elif o and age is not None and age >= o[0] and now - o[1] <= REFUSE_SEC:
                why = "old"
            elif no_addr and now - p.no_addr.get(chain, -1e18) <= REFUSE_SEC:
                why = "no_addr"
            elif p.name in tried:
                why = "tried"
            elif span is not None and p.log_range.get(chain) is not None and span > p.log_range[chain]:
                why = "span"
            elif need is not None and p.heads.get(chain) is not None and p.heads[chain] < need:
                why = "head"
            elif shared and (self.live_waiting[chain] or self.unit_waiting[chain]):
                why = "yield"
            elif not p.rps_ok(now, int(p.eff_rps() * LIVE_RPS_SHARE) if shared else int(p.eff_rps() * (PEND_LIVE_ROOM if p.pending else UNIT_LIVE_ROOM)) if unit_room and "live" in p.lanes and not p.name.startswith("pub_") else 0):
                why = "rps"
            else:
                why = "other"
            out[f"{p.name}={why}"] += 1

    def _split_plan(self, lane, chain, method, tried, refusers, span, need=None):
        """（分ける幅, 分けずに読める提供元が毎秒の上限で混んでいるだけか）。分けても読める先が無ければ幅は None。"""
        now, lims, wide = self.clock(), [], False
        for q in self.on_chain(chain):
            if not lane_ok(lane, q) or now < q.cooldown_until or q.bad_methods.get(method, 0) > now or q.name in refusers:
                continue
            rem = q.remaining_frac()
            if (lane not in ("live", UNIT_LANE) and rem <= self.reserve) or (lane == "research" and rem < self.research_block):
                continue
            lim = q.log_range.get(chain)
            if lim and lim < span:
                lims.append(lim)                  # いま断られて上限を覚えた提供元（tried の中）も、狭い幅でなら読める
            elif q.name not in tried and not (need is not None and q.heads.get(chain) is not None and q.heads[chain] < need):   # 遅れている提供元は待っても使えない
                wide = True
        return (max(lims) if lims else None), wide

    def report_error(self, p: Provider, kind: str, err=None, method=None, only=None):
        """失敗した口を休ませる。only に書いたメソッドがあれば、口ごとではなく、そのメソッドだけを休ませる。"""
        p.errors[kind] += 1
        with self.lock:
            now = self.clock()
            if only:
                p.bad_methods[only] = max(p.bad_methods.get(only, 0), now + COOLDOWN.get(kind, 30))
            else:
                p.note_result(now, True)
                sec = p.back_off(now, kind) if kind in BACKOFF_FIRST else COOLDOWN.get(kind, 30)
                p.cooldown_until = max(p.cooldown_until, now + sec)
        if err is not None:
            note_last_err(p, kind, err, method, self.clock())

    def _month_out(self, p: Provider, err, method):
        """月の枠切れ：提供元ごと 1 時間外す（毎秒の速さは下げない。戻ったらすぐ元の速さで使う）。"""
        p.month_out = True
        self.report_error(p, "plan_limited", err, method)

    def report_cut(self, p: Provider, since: float) -> bool:
        """短い時間（X-QD-Cut）で見切った。すぐ同じ所に聞き直してよければ True。
        since に聞き始めた 1 本が、前に見切った後のものなら（続けて 2 回、答えが無い）、固まったとみなして休ませる。"""
        with self.lock:
            now = self.clock()
            p.errors["cut"] += 1
            if since < p.cut_at:              # 同じ詰まりの中で一緒に待っていた分は数えない。ほかの 1 本が様子を見ている間は、ほかの所へ
                return not p.cuts and now >= p.cooldown_until
            p.cuts, p.cut_at = p.cuts + 1, now
            if p.cuts >= 2:
                p.note_result(now, True)
                p.cooldown_until = max(p.cooldown_until, now + p.back_off(now, "cut"))
            return p.cuts == 1

    def _is_behind(self, p, chain, head) -> bool:
        """ほかの提供元 2 本以上が、head より BEHIND_BLOCKS を超えて先の番号を答えているか（1 本だけ狂って高い値に引きずられない）。"""
        return sum(1 for q in self.on_chain(chain) if q is not p and q.heads.get(chain, 0) > head + BEHIND_BLOCKS) >= 2

    def _behind(self, chain, method) -> set:
        """大きく遅れていると分かっている提供元の名前。eth_blockNumber だけは、間隔を空けて確かめ直しに使う。"""
        now = self.clock()
        return {q.name for q in self.on_chain(chain) if chain in q.behind_at
                and not (method == "eth_blockNumber" and now - q.behind_at[chain] > BEHIND_RETRY_SEC)}

    def _stale(self, chain) -> set:
        """少し前に、見張りへ古い状態を答えた提供元の名前。"""
        now = self.clock()
        return {q.name for q in self.on_chain(chain) if now - q.stale_at.get(chain, -1e18) <= STALE_KEEP_SEC}

    @staticmethod
    def _state_age(res, at):
        """答えの at 語目（32 バイトごと）に入っているブロックの時刻が、いまより何秒前か。読めなければ None（止めない）。"""
        try:
            r = res["result"] if "_raw" not in res else json.loads(res["_raw"])["result"]
            t = int(r[2 + 64 * at:2 + 64 * (at + 1)], 16)
        except (KeyError, TypeError, ValueError, IndexError):
            return None
        return time.time() - t if t > 1_500_000_000 else None

    @staticmethod
    def _block_need(method, params):
        """要求が要るブロック番号と、eth_getLogs の幅（数字で指定されたときだけ）。"""
        def num(x):
            return int(x, 16) if isinstance(x, str) and x.startswith("0x") else None
        try:
            if method == "eth_getLogs" and params and isinstance(params[0], dict):
                f, t = num(params[0].get("fromBlock")), num(params[0].get("toBlock"))
                return t, (t - f + 1 if f is not None and t is not None else None)
            if method in ("eth_call", "eth_getBalance", "eth_getCode", "eth_getStorageAt") and len(params) >= 2:
                return num(params[1]), None
            if method == "eth_getBlockByNumber" and params:
                return num(params[0]), None
        except Exception:  # noqa: BLE001
            pass
        return None, None

    def _log_shape(self, chain, method, params):
        """（最新から何ブロック前を読むか, eth_getLogs で番地が無いか）。分からなければ None・False。"""
        i = BLOCK_ARG.get(method)
        if i is not None:
            tag = params[i] if len(params) > i else None
            heads = [q.heads[chain] for q in self.on_chain(chain) if q.heads.get(chain) is not None]
            if not heads or not isinstance(tag, str) or not re.fullmatch(r"0x[0-9a-fA-F]{1,16}", tag):   # latest・ブロックのハッシュなど
                return None, False
            return max(heads) - int(tag, 16), False
        if method != "eth_getLogs" or not params or not isinstance(params[0], dict):
            return None, False
        heads = [q.heads[chain] for q in self.on_chain(chain) if q.heads.get(chain) is not None]
        f = params[0].get("fromBlock")
        try:
            age = max(heads) - int(f, 16) if heads and isinstance(f, str) and f.startswith("0x") else None
        except ValueError:
            age = None
        return age, not params[0].get("address") and "blockHash" not in params[0]

    def _latest_only(self, chain, method, params) -> set:
        """過去の状態の読みのとき、今の状態で答えてしまう提供元の名前（LATEST_ONLY）。最新の読みでは空。"""
        i = STATE_READS.get(method)
        if i is None or len(params) <= i:
            return set()
        tag = params[i]
        if isinstance(tag, dict):
            tag = tag.get("blockNumber") or "0x0"          # blockHash の指定は、番号が分からないので過去とみなす
        if not (isinstance(tag, str) and tag.startswith("0x")):
            return set()                                   # latest・pending など
        qs = [q for q in self.on_chain(chain) if any(h in q.url for h in LATEST_ONLY)]
        if not qs:
            return set()
        heads = [q.heads[chain] for q in self.on_chain(chain) if q.heads.get(chain) is not None]
        try:
            if heads and max(heads) - int(tag, 16) <= LATEST_ONLY_AGE:
                return set()
        except ValueError:
            return set()
        return {q.name for q in qs}

    @staticmethod
    def _age_key(chain, method):
        return chain if method == "eth_getLogs" else f"{chain}|{method}"

    def _known_refusers(self, chain, age, no_addr, method="eth_getLogs", size=0, counts=None) -> set:
        """この形の要求を 1 時間以内に断った提供元の名前。"""
        now, out, key = self.clock(), set(), self._age_key(chain, method)
        for q in self.on_chain(chain):
            o, big = q.old_logs.get(key), q.too_big.get(chain)
            if o and age is not None and age >= o[0] and now - o[1] <= REFUSE_SEC:
                out.add(q.name)
            if no_addr and now - q.no_addr.get(chain, -1e18) <= REFUSE_SEC:
                out.add(q.name)
            if big and size >= big[0] and now - big[1] <= REFUSE_SEC:
                out.add(q.name)
            sim = q.too_big.get(f"{chain}|{method}") if method == "eth_simulateV1" else None
            if sim and size >= sim[0] and now - sim[1] <= REFUSE_SEC:
                out.add(q.name)
            for kind, n in (counts or {}).items():
                m = q.max_count.get(f"{chain}|{method}|{kind}")
                if m and n > m[0] and now - m[1] <= REFUSE_SEC:
                    out.add(q.name)
        return out

    def _learn_refusal(self, p, chain, age, no_addr, msg, method="eth_getLogs", size=0, code=None, counts=None):
        for kind, n in (counts or {}).items():
            m = COUNT_ERR[kind].search(msg)
            if m and n > int(m.group(1)):          # 上限の内側なのに断られたときは覚えない（文面と実際が違う）
                p.max_count[f"{chain}|{method}|{kind}"] = (int(m.group(1)), self.clock())
                return
        def keep_min(d, key, v):
            o = d.get(key)
            fresh = o and self.clock() - o[1] <= REFUSE_SEC
            d[key] = (min(v, o[0]) if fresh else v, self.clock())
        if (code == 413 or re.search(r"payload[ _]too[ _]large", msg, re.I)) and size:
            keep_min(p.too_big, chain, size)
        elif method == "eth_simulateV1" and SIM_GAS_ERR.search(msg):
            keep_min(p.too_big, f"{chain}|{method}", size)
        elif no_addr and NO_ADDR_ERR.search(msg):
            p.no_addr[chain] = self.clock()
        elif age is not None and OLD_LOGS_ERR.search(msg) and age >= (QUOTA_MIN_AGE if ARCHIVE_QUOTA_ERR.search(msg) else OLD_LOGS_MIN_AGE):
            keep_min(p.old_logs, self._age_key(chain, method), age)

    def _keep_age(self, p, chain, method, age):
        """この提供元が、このメソッドで断った一番新しい古さを 1 時間覚える（_known_refusers が読む）。"""
        key = self._age_key(chain, method)
        o = p.old_logs.get(key)
        p.old_logs[key] = (min(age, o[0]) if o and self.clock() - o[1] <= REFUSE_SEC else age, self.clock())

    def _split_logs(self, lane, chain, params, limit, send, depth):
        """eth_getLogs を limit ブロックずつに分けて読み、結果をつなぐ。"""
        q = dict(params[0])
        f, t = int(q["fromBlock"], 16), int(q["toBlock"], 16)
        if (t - f + 1 + limit - 1) // limit > MAX_SPLIT_CHUNKS:
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32005,
                    "message": f"log range {t - f + 1} needs more than {MAX_SPLIT_CHUNKS} chunks of {limit}; ask for a smaller range"}}
        out = []
        b = f
        while b <= t:
            e = min(t, b + limit - 1)
            r = self.call(lane, chain, "eth_getLogs", [{**q, "fromBlock": hex(b), "toBlock": hex(e)}], send, _depth=depth + 1)
            if "error" in r:
                return r
            out += r.get("result") or []
            b = e + 1
        with self.lock:
            self.split_calls += 1
        return {"jsonrpc": "2.0", "id": 1, "result": out}

    def call(self, lane: str, chain: str, method: str, params: list, send, fresh: bool = False, _depth: int = 0, time_at: int | None = None, head=None, fan: int = 0, hurry: bool = False) -> dict:
        """send(provider, payload) -> (json, latency_ms) を注入（テスト・実HTTP共通）。
        fresh=True はキャッシュを読まない（X-QD-Fresh: 1。速さが要る bot 用。2 秒のキャッシュは 0.5 秒以内の反応を壊す）。
        12-24：同じ要求が往復の途中にあれば、その答えを一緒に受け取る（JOIN_MAX_AGE_FRESH・NO_JOIN の説明）。"""
        if _depth or not JOIN_ON or method in NO_JOIN or method.startswith("qd_"):
            return self._call(lane, chain, method, params, send, fresh, _depth, None, time_at, head, fan, hurry)
        try:
            pk = json.dumps(params, sort_keys=True)
        except (TypeError, ValueError):
            return self._call(lane, chain, method, params, send, fresh, _depth, None, time_at, head, hurry=hurry)
        jk = (lane, fresh, chain, method, pk)
        strict = fresh or lane in ("live", UNIT_LANE)
        mine = None
        with self.join_lock:
            now, ent = self.clock(), self.inflight.get(jk)
            if ent is not None and strict and now - ent[0] > JOIN_MAX_AGE_FRESH:
                ent = None                    # 先の 1 本は少し前に出た：新しさが要る要求は自分で聞く（次に来る要求は、この新しい 1 本と一緒にする）
            if ent is None:
                mine = self.inflight[jk] = [now, threading.Event(), None]
        if ent is not None:
            ent[1].wait(JOIN_WAIT_SEC)
            res = ent[2]
            if isinstance(res, dict) and "result" in res:
                with self.lock:
                    self.joined[f"{lane}:{method}"] += 1
                    self.callers_live(lane, chain)
                return dict(res)              # 呼び出し元が id を書き換えるので、写しを渡す
            if isinstance(res, dict) and (res.get("error") or {}).get("code") == -32005 and str(res["error"].get("message", "")).startswith("no capacity"):
                return dict(res)              # 先の 1 本が空きを待ちきれなかった：同じだけ待ち直さず、同じ答えを返す
            with self.lock:
                self.join_miss += 1           # 先の 1 本が失敗・断り・時間切れ：自分で聞く
            return self._call(lane, chain, method, params, send, fresh, _depth, pk, time_at, head, hurry=hurry)
        try:
            res = self._call(lane, chain, method, params, send, fresh, _depth, pk, time_at, head, hurry=hurry)
            if mine is not None:
                mine[2] = res
            return res
        finally:
            if mine is not None:
                with self.join_lock:
                    if self.inflight.get(jk) is mine:
                        del self.inflight[jk]
                mine[1].set()

    def callers_live(self, lane, chain):
        """本番の列が動いていることを覚える（lock の中で呼ぶ）。"""
        now = self.clock()
        if lane in ("live", UNIT_LANE):
            self.live_seen[chain] = now
        if lane == "live":
            self.live_real[chain] = now

    def _call(self, lane: str, chain: str, method: str, params: list, send, fresh: bool = False, _depth: int = 0, pk=None, time_at=None, head=None, fan=0, hurry=False) -> dict:
        if method == "eth_sendRawTransaction" and lane == "live":
            out = self._broadcast(chain, params, send, fan)
            if out is not None:
                return out
        if method == WAIT_SEND:
            return self._wait_send(chain, params, send) if lane == "live" else {"jsonrpc": "2.0", "id": 1, "error": {"code": -32601, "message": "live only"}}
        key, ttl = self._cache_key(chain, method, params, pk)
        with self.lock:
            self.callers_live(lane, chain)
            hit = self.cache.get(key) if method not in NO_CACHE and not fresh else None
            if hit and (ttl is None or self.clock() - hit[0] <= ttl):
                self.cache_hits += 1
                if ttl == PINNED_TTL:
                    self.pinned_hits += 1
                return hit[1]
        tried = set()
        # 12-20（要因 1「利益の 8 割は同じブロックで取られる」）：「pending」を指す呼び出しは、pending を正しく返す提供元
        # （Flashblocks）に先に回す。他の提供元は pending を最新のブロックと同じに返すので、ブロックの途中の値段の更新が見えない。
        # そこが空いていなければ、ふつうの提供元に戻る（pending_fallback で数える）
        pend_skip = set()
        if "pending" in params:
            pend = [q for q in self.on_chain(chain) if q.pending and lane_ok(lane, q)]
            if pend:
                pend_skip = {q.name for q in self.on_chain(chain) if not q.pending}
                tried |= pend_skip
        elif not (fresh and lane == UNIT_LANE and method in FAST_READS):   # pending の窓口の枠は pending の呼び出しに残す（見張りだけは latest でも使う）
            tried |= {q.name for q in self.on_chain(chain) if q.pending}
        fast = fresh and lane == UNIT_LANE and (method in FAST_READS or hurry)
        side = fast and method not in FAST_READS
        waits, split = 0, LIVE_WAIT_SPLIT if lane in ("live", UNIT_LANE) else 1
        last_plan_err = None
        need, span = self._block_need(method, params)
        with self.lock:
            age, no_addr = self._log_shape(chain, method, params)
            size = len(json.dumps(params))
            counts = shape_counts(method, params)
            refusers = self._known_refusers(chain, age, no_addr, method, size, counts) - (tried - pend_skip)
            self.refusal_skips += len(refusers)
            refusers |= (self._behind(chain, method) | (self._stale(chain) if fast else set())) - (tried - pend_skip)
        tried |= refusers
        with self.lock:
            tried |= self._latest_only(chain, method, params)
        late_res = None                      # 12-26：知らせのブロック（head＝(語の位置, 番号)）より古い答え。1 回だけ別の提供元に聞き直す
        behind_res = None                    # 大きく遅れた先頭の答え（ほかに答える提供元が無いときだけ返す）
        empty_res, empty_from = None, None   # 12-16 07:20：空の eth_getLogs を 1 回だけ別の提供元で確かめる
        null_res, nulls = None, 0            # 12-24（P205）：null の受領書を別の提供元で確かめる
        quick, cut, again, ask = getattr(send, "quick", False), set(), False, send
        while True:
            with self.lock:
                p = self.pick(lane, chain, method, tried, need, span, fast, quick, side)
                if p is None and pend_skip:   # Flashblocks の提供元が空いていない：待たずにふつうの提供元へ（速さが目的なので）
                    tried = (tried - pend_skip) | refusers      # 12-26：前は遅れている・断ると分かっている提供元まで戻していた
                    pend_skip = set()
                    self.pending_fallback[chain] += 1
                    p = self.pick(lane, chain, method, tried, need, span, fast, quick, side)
                if p is None and cut and not again:      # 12-30：ほかに答えられる所が無い：見切った所に 1 回だけ聞き直す
                    again, ask, tried = True, send.longer, tried - cut
                    p = self.pick(lane, chain, method, tried, need, span, fast, quick, side)
                # 12-16 06:40：本番での挙動が確かめきれていないので、QD_RELAY_LOG_SPLIT=0 で分割を止められる（中継の再起動で効く）
                if p is None and method == "eth_getLogs" and span and _depth < 2 and os.environ.get("QD_RELAY_LOG_SPLIT", "1") != "0":
                    # 幅のせいで誰にも送れない：いまログを読める提供元の、一番広い上限で分ける。
                    # 幅を制限しない提供元が毎秒の上限で混んでいるだけなら、先に少し待つ（P160）
                    lim, wide = self._split_plan(lane, chain, method, tried, refusers, span, need)
                    fits = lim and (span + lim - 1) // lim <= MAX_SPLIT_CHUNKS
                    if lim and (not wide or (fits and waits >= (SPLIT_AFTER_RESEARCH if lane == "research" else SPLIT_AFTER_WAITS) * split)):
                        p = ("split", lim)
                if p is None and need is not None and _depth < 2 and any(q.heads.get(chain) is not None
                                                                          and q.heads[chain] < need for q in self.on_chain(chain)):
                    p = self.pick(lane, chain, method, tried, None, span)   # 全員遅れていれば、最新に近い提供元で試す
                if p is None and waits < self.max_waits * split and self._only_rps_blocked(lane, chain, method, tried):
                    p = "wait"
                elif p is None and refusers:           # ほかに送れる先が無い：断ると分かっている提供元にも前と同じく送ってみる
                    tried -= refusers
                    refusers = set()
                    continue
                elif p is None:
                    if empty_res is not None:          # 確かめる先が無い：最初の空の答えを返す
                        return empty_res
                    if null_res is not None:           # 聞き直す先が無い：null をそのまま返す（控えない）
                        return null_res
                    if late_res is not None:
                        return late_res
                    if behind_res is not None:
                        return behind_res
                    if last_plan_err is not None:      # どの提供元でも断られた：最後のエラーをそのまま返す
                        return last_plan_err
                    self.denied[lane] += 1
                    self.denied_by[f"{lane}:{chain}"] += 1
                    self.denied_by_method[f"{lane}:{chain}:{method}"] += 1
                    self.denied_last[f"{lane}:{chain}"] = {"method": method, "at": round(self.clock(), 1),
                                                           "tried": sorted(tried), "waits": waits}
                    return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32005, "message": f"no capacity for lane {lane}"}}
            if late_res is not None and (p == "wait" or not isinstance(p, Provider)):
                return late_res              # 空くのを待つより、いまの答えを返す（見張りは次のブロックでまた読む）
            if isinstance(p, tuple):
                return self._split_logs(lane, chain, params, p[1], send, _depth)
            if p == "wait":                      # 1秒あたりの上限だけが理由なら、少し待って送る
                waits += 1
                if waits == 1 and lane != "research":
                    with self.lock:
                        self._note_wait(lane, chain, method, tried, need, span, age, no_addr, size)
                if waits % split == 1 or split == 1:      # 数え方は前と同じ「0.2 秒を 1 回」（前後を比べるため）
                    with self.lock:
                        self.rps_wait_by[f"{lane}:{chain}"] += 1
                waiting = {"live": self.live_waiting, UNIT_LANE: self.unit_waiting}.get(lane)
                if waiting is not None:
                    with self.lock:
                        self.live_seen[chain] = self.clock()
                        waiting[chain] += 1
                try:
                    self.sleep(0.2 / split)
                finally:
                    if waiting is not None:
                        with self.lock:
                            waiting[chain] -= 1
                continue
            with self.lock:
                tried.add(p.name)
                p.window.append(self.clock())
                p.used_month += 1
                p.calls += 1
                self.usage[(lane, p.name)] += 1
            # 観測のログを見張りの口に少しだけ通す所（LOG_TRICKLE）では、重いログ 1 本の失敗で口ごと休ませない（本番の見張りと、送る直前の確かめまで、いちばん新しい口を失う）
            only = method if lane == "research" and method == "eth_getLogs" and p.spare and chain in LOG_TRICKLE else None
            since, out, ask = self.clock(), ask, send
            if quick and out is send and p.slow.get(method, 0.0) > since:
                out = send.longer      # いつも遅い所しか空いていない：はじめから長く待つ
            try:
                res, ms = out(p, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            except Cut:
                cut.add(p.name)
                if self.report_cut(p, since) and not (again or p.name.startswith("pub_")):      # 遅い返事 1 本だけなら、同じ所に聞き直すのが一番速い
                    again, ask, tried = True, send.longer, tried - {p.name}
                continue
            except TimeoutError:
                self.report_error(p, "timeout", only=only)
                continue
            except Exception:
                self.report_error(p, "server_error", only=only)
                continue
            p.cuts = 0
            if quick and out is not send:
                p.slow[method] = self.clock() + SLOW_SEC if ms > send.sec * 1000 else 0.0
            p.latency_ms_sum += ms
            if method in FAST_READS:
                p.lat_ew = ms if not p.lat_ew else p.lat_ew * 0.9 + ms * 0.1
            if method != "eth_getLogs":
                p.any_ew = ms if not p.any_ew else p.any_ew * 0.9 + ms * 0.1
            err = res.get("error") if isinstance(res, dict) else None
            lag = LAG_ERR.search(str(err.get("message", ""))) if isinstance(err, dict) else None
            if lag and self.head_seen.get(chain, 0) - int(lag.group(1)) > LAG_BLOCKS:      # 遅れている：古い残高や状態を「最新」として答えるので外す
                with self.lock:
                    p.behind_at[chain] = self.clock()
                    p.errors["behind"] += 1
            if err is not None and not isinstance(err, dict):   # 文字列のエラーを返す提供元への備え（07:23 JST の AttributeError: str has no get の候補）
                err = {"code": None, "message": str(err)}
            # 12-22：BSC の公開ノード（bsc-dataseed 系）は eth_getLogs だけを、1 ブロックでも -32005「limit exceeded」で断る（eth_call は通る）。
            # 混雑と取り違えてノードごと休ませ、速さも半分にしていて、bsc は 10 本が同時に止まり待ちが 85〜94% になっていた。そのメソッドだけ外す
            if err and method == "eth_getLogs" and err.get("code") == -32005 and str(err.get("message", "")).strip().lower() == "limit exceeded":
                with self.lock:
                    p.errors["logs_refused"] += 1
                    note_last_err(p, "logs_refused", err, method, self.clock())
                    p.bad_methods[method] = self.clock() + METHOD_BLOCK_SEC
                last_plan_err = res
                continue
            if err and is_month_out(err):
                self._month_out(p, err, method)
                last_plan_err = res
                continue
            if err and is_rate_error(err):
                self.report_error(p, "rate_limited", err, method, only)
                continue
            if err and is_blocked_page(err):
                self.report_error(p, "blocked_page", err, method)
                last_plan_err = res
                continue
            lim = range_limit_err(err) if err and method == "eth_getLogs" and span else None
            if err and lim is None and method == "eth_getLogs" and span and RANGE_NO_NUM.search(str(err.get("message", ""))):
                lim = max(10, span // 2)
            if lim:
                with self.lock:
                    p.errors["log_range"] += 1
                    if 10 <= lim < span:
                        p.log_range[chain] = lim
                last_plan_err = res
                continue
            if err and (err.get("code") in REQUEST_SHAPE_CODES or REQUEST_SHAPE_ERR.search(str(err.get("message", ""))) or is_slow_error(err, method)):
                with self.lock:
                    p.errors["request_shape"] += 1
                    self._learn_refusal(p, chain, age, no_addr, str(err.get("message", "")), method, size, err.get("code"), counts)
                    if KEY_CHAIN_ERR.search(str(err.get("message", ""))):
                        p.bad_methods[method] = self.clock() + METHOD_BLOCK_SEC
                    note_last_err(p, "request_shape", err, method, self.clock())   # 12-22：bsc_public の 11% がこれ。文面を残す
                last_plan_err = res
                continue
            if err and is_plan_error(err):
                with self.lock:
                    p.errors["plan_limited"] += 1
                    note_last_err(p, "plan_limited", err, method, self.clock())
                    if ARCHIVE_PLAN_ERR.search(str(err.get("message", ""))) and "plan_limited" in p.last_err:
                        p.last_err["plan_limited"]["age"] = age      # 何ブロック前の読みで断られたか（None は番号の無い読み）
                    # 12-20 meta（P115）：chainstack_base の文面は「Archive, Debug and Trace requests are not available on your current plan」
                    # （method eth_getLogs）。古いブロックの読みだけの断りなので、eth_call など本番 bot の読みまで 1 時間失わないようメソッドだけ外す
                    if age is not None and age >= OLD_LOGS_MIN_AGE and ARCHIVE_PLAN_ERR.search(str(err.get("message", ""))):
                        # 12-24 paper-judge（P204）：番号を指定した古いブロックの読みなら、メソッドごとではなく「その古さより前」だけ別へ回す
                        self._keep_age(p, chain, method, age)
                    elif ARCHIVE_PLAN_ERR.search(str(err.get("message", ""))) and (method == "eth_getLogs" or method in BLOCK_ARG):
                        # 12-25 meta（P235）：古さが分からない・128 ブロックより新しい読みの断り。最新の読みは通るので、1 時間ではなく短く外す
                        p.bad_methods[method] = self.clock() + ARCHIVE_BLOCK_SEC
                    elif err.get("code") == -32601 or re.search(r"method|does not exist|requires an api key|archive|debug|trace|core evm requests", str(err.get("message", "")), re.I):
                        # 12-16 02:20 Opus（P55）：swiftnodes 等の「eth_getLogs requires an API key」はそのメソッドだけ外す
                        # （cx_scroll/ink_liquidator_mirror が毎回この文言で失敗していた。提供元ごと外すと他のメソッドまで失う）
                        p.bad_methods[method] = self.clock() + METHOD_BLOCK_SEC   # そのメソッドだけ外す
                    else:
                        p.cooldown_until = self.clock() + COOLDOWN["plan_limited"]  # 提供元ごと外す
                last_plan_err = res
                continue
            if not isinstance(res, dict) or ("result" not in res and not err):
                self.report_error(p, "bad_response", only=only)
                continue
            with self.lock:
                p.note_result(self.clock(), False)
            if method == "eth_getLogs" and isinstance(res.get("result"), list):
                # 12-16 07:20 Opus（fb_liq_moonwell_base・P54）：オーナーの確認で、Moonwell Base の 2 市場の 1,500 ブロックが
                # 「全イベント」でも 0 件だった。ログを出さない・遅れた公開ノードが、エラーではなく空の [] を返している。
                # 50 ブロック以上の空の答えは、その提供元が 1 時間以内に中身のある答えを返した実績が無ければ、別の提供元で 1 回確かめる。
                # 別の提供元が中身を返したら、最初の提供元の eth_getLogs を 1 時間外す。
                now = self.clock()
                if res["result"]:
                    with self.lock:
                        p.logs_ok[chain] = now
                    if empty_from is not None:
                        with self.lock:
                            empty_from.bad_methods["eth_getLogs"] = now + METHOD_BLOCK_SEC
                            empty_from.errors["empty_logs"] += 1
                            self.empty_logs_caught += 1
                    return res
                if empty_res is None and span and span >= 50 and now - p.logs_ok.get(chain, -1e18) > 3600 and _depth < 2:
                    empty_res, empty_from = res, p
                    continue
                return res
            if method == "eth_blockNumber" and isinstance(res.get("result"), str):
                try:
                    with self.lock:
                        p.heads[chain] = h = int(res["result"], 16)
                        behind = self._is_behind(p, chain, h)
                        if behind:
                            p.behind_at[chain] = self.clock()
                            p.errors["behind"] += 1
                        else:
                            p.behind_at.pop(chain, None)
                        if h > self.head_seen.get(chain, 0):
                            self.head_seen[chain] = h
                    if behind:
                        behind_res = res
                        continue
                except ValueError:
                    pass
            if res.get("result", 0) is None:
                if method in NULL_RETRY and lane in ("paper", "research") and not fresh and nulls < NULL_RETRY_MAX:
                    null_res, nulls = res, nulls + 1
                    continue
                if ttl is None:
                    return res                # 「まだ無い」は変わる答えなので、ずっと残る控えには入れない
            elif nulls:
                with self.lock:
                    self.null_rescued += 1
            if time_at is not None and "result" in res:
                old = self._state_age(res, time_at)
                if old is not None and old > STALE_SEC:
                    with self.lock:
                        p.stale_at[chain] = self.clock()
                        p.errors["stale"] += 1
                    behind_res = res
                    continue
                if old is not None and "latest" in params:
                    with self.lock:
                        p.ages[0] += 1
                        p.ages[1] += old
                        w = max(0.02, 1 / p.ages[0])       # はじめは普通の平均、50 回からは最近の値に寄せる
                        p.age_ew += (old - p.age_ew) * w
            if head is not None and "latest" in params and (n := word_at(res, head[0])):
                late = n < head[1]
                with self.lock:
                    p.lates += 1
                    p.late_ew += (late - p.late_ew) * max(0.02, 1 / p.lates)
                if late and late_res is None:
                    late_res = res
                    continue
                if late and (word_at(late_res, head[0]) or 0) > n:
                    return late_res
            if "result" in res and method not in NO_CACHE:
                self._cache_put(key, res, ttl)
            return res

    def _race_score(self, p, method, now):
        """小さいほど速い（ms）。並走での実測があればそれ、無い・古い（RACE_KEEP_SEC）ときは提供元の平均。"""
        hit = self.race_ms.get((p.name, method))
        if hit and now - hit[1] <= RACE_KEEP_SEC:
            return hit[0]
        return p.latency_ms_sum / p.calls if p.calls else 100.0

    def race(self, lane, chain, method, params, send):
        """12-26 オーナー指示「0.4秒になるまで改善」：同じ読み取りを速い順に RACE_N か所へ同時に出し、最初の成功を返す（X-QD-Race: 1、live の列だけ）。
        前は 1 か所にだけ聞き、選び方が「残りの枠の多い順」だったので、遅い所（150〜750 ms）に当たると確認の全部がそれを待っていた。
        取り消し（revert）などの断りは、ほかの所の成功を待ってから返す。誰も答えなければ None（ふつうの道へ）。
        12-31：状態が古いと分かっている口（lag_ms。arb_public）は最後。eth_simulateV1 は、取り消しも「成功」の答えの中に入って返るので、古い口が先に答えると、出たばかりの在庫を「無い」と見て送らずに終わる。"""
        now = self.clock()
        with self.lock:
            self.live_seen[chain] = self.live_real[chain] = now
            skip = self._behind(chain, method) | self._stale(chain)
            ps = [p for p in self.on_chain(chain) if lane in p.lanes and p.day_ok() and not p.pending and now >= p.cooldown_until and p.name not in skip
                  and p.bad_methods.get(method, 0) <= now and p.fail_score(now) <= FAIL_DEMOTE and p.rps_ok(now)]
            ps = sorted(ps, key=lambda p: (p.lag_ms > 0, self._race_score(p, method, now)))[:RACE_N]
            if len(ps) < 2 and not (ps and ps[0].race_only):      # 12-31：確かめ専用の口が空いていれば、ほかが埋まっていても、そこに聞く
                return None
            for p in ps:
                p.window.append(now)
                p.used_month += 1
                p.calls += 1
                self.usage[(lane, p.name)] += 1
            self.race_n["races"] += 1

        def one(p):
            t = self.clock()
            try:
                res, ms = send(p, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            except Exception as e:  # noqa: BLE001
                if isinstance(e, Cut):
                    self.report_cut(p, t)
                else:
                    self.report_error(p, "timeout" if isinstance(e, TimeoutError) else "server_error")
                with self.lock:
                    self.race_ms[(p.name, method)] = (max(1000.0, (self.clock() - t) * 1000), self.clock())
                return p, None
            p.latency_ms_sum += ms
            err = res.get("error") if isinstance(res, dict) else None
            if isinstance(res, dict) and ("result" in res or "_raw" in res) and not err:
                with self.lock:
                    old = self.race_ms.get((p.name, method))
                    self.race_ms[(p.name, method)] = (ms if old is None else old[0] * 0.7 + ms * 0.3, self.clock())
                    p.note_result(self.clock(), False)
                return p, res
            if isinstance(err, dict) and (err.get("code") == 3 or "revert" in str(err.get("message", "")).lower()):
                return p, res                      # 契約の取り消し：提供元のせいではない
            if isinstance(err, dict) and is_month_out(err):
                self._month_out(p, err, method)
            elif isinstance(err, dict) and is_rate_error(err):
                self.report_error(p, "rate_limited", err, method)
            else:                                  # そのメソッドに答えない所は、しばらく並走に入れない（ふつうの道の選び方は変えない）
                with self.lock:
                    p.errors["race_refused"] += 1
            with self.lock:
                self.race_ms[(p.name, method)] = (5000.0, self.clock())
            return p, None
        said, left, until, ready = None, {SEND_POOL.submit(one, p) for p in ps}, None, []
        while ready or left:
            if not ready:
                done, left = wait_jobs(left, None if until is None else max(0.0, until - time.monotonic()), FIRST_COMPLETED)
                ready = [*done]
                if not ready:                      # 「中で取り消し」の後に待つのは、ここまで
                    break
            p, res = ready.pop().result()
            if res is None:
                continue
            if not res.get("error") and method == "eth_simulateV1" and chain in SIM_WAIT and sim_failed(res):
                said = res if said is None or said.get("error") else said      # 12-31：古い状態の口が先に「取り消し」と答えただけかもしれない。ほかの口の成功を少し待つ
                until = until or time.monotonic() + SIM_WAIT[chain]
                continue
            if not res.get("error"):
                with self.lock:
                    self.race_n["ok"] += 1
                    self.race_n["first:" + p.name] += 1
                    self.race_n["ms_sum"] += (self.clock() - now) * 1000
                return res
            said = said or res
        return said

    def door_pool(self, chain, use):
        """公式の送信の口だけが使う小さい置き場（口ごと・用ごと。use は send か ping）。口が固まっても、つかまるのはここの SEND_DOOR_JOBS 本だけで、今までの口と並走が使う SEND_POOL は埋まらない。"""
        with self.lock:
            if (chain, use) not in self.door_pools:
                self.door_pools[(chain, use)] = ThreadPoolExecutor(SEND_DOOR_JOBS[use], f"door-{use}")
            return self.door_pools[(chain, use)]

    def _door_send(self, chain, door, send, body):
        """公式の送信の口へ 1 本出し、SEND_DOOR_SEC だけ待つ。HTTP の時間切れは「1 回の受け取りごと」なので、答えを 1 文字ずつ送り続ける口は、それだけでは切れない。
        待ち切れなければ TimeoutError（返事なし）。置き場が埋まっていて、まだ出ていなかった分は捨てて NotSent（古い取引が後から出ないように）。"""
        f = self.door_pool(chain, "send").submit(send, door, body)
        try:
            return f.result(timeout=SEND_DOOR_SEC)
        except JobTimeout:
            if f.cancel():
                raise NotSent from None
            if f.done():                          # 口の側の時間切れ（中の TimeoutError）か、ちょうど今終わった
                return f.result()
            raise

    def _wait_send(self, chain, params, send):
        """条件つきの送信（WAIT_SEND）を、公式の送信の口 1 つだけに出し、答えも断りもそのまま返す。ほかの口には出さない（この命令を知らない口が、条件を外して流すことが無いように）。
        口が無い・休ませている・つながらなかった：1 本も出ていないので、ふつうの断り。出した後に返事が無い・読めない：no_answer（届いているかもしれない）。"""
        no = lambda text, **k: {"jsonrpc": "2.0", "id": 1, "error": {"code": -32000, "message": text, **k}}  # noqa: E731
        door = self.send_doors.get(chain)
        with self.lock:
            rest = self.wait_rest.setdefault(chain, [0, 0.0])
            if door is None or self.clock() < rest[1] or not door.ping["up"]:
                return no("official door: none")
            door.calls += 1
            self.usage[("live", door.name)] += 1
        res, why = None, None
        try:
            res, ms = self._door_send(chain, door, send, {"jsonrpc": "2.0", "id": 1, "method": WAIT_SEND, "params": params})
            if not isinstance(res, dict) or not (isinstance(res.get("result"), str) or isinstance(res.get("error"), dict)):
                raise ValueError("odd answer")
        except Exception as e:  # noqa: BLE001
            why = no(f"official door: {type(e).__name__}", **({} if never_left(e) else {"data": "no_answer"}))
        with self.lock:
            b = self.send_by[(chain, door.name + "_wait")]      # 口ごとの数。いつもの送信と混ぜない
            b["sent"] += 1
            b["ok" if not why and "error" not in res else "refused"] += 1
            if why:
                rest[0] += 1
                if rest[0] >= SEND_DOOR_TRIES:
                    rest[:] = [0, self.clock() + WAIT_REST]
            else:
                rest[0], door.latency_ms_sum = 0, door.latency_ms_sum + ms
                b["ok_ms_sum"] += 0.0 if "error" in res else ms
        return why or res

    def _broadcast(self, chain, params, send, fan=0, official=True):
        """12-23（速さ）：署名済みの取引を、本番用の提供元の全部に同時に出し、最初の成功を返す。
        前は読み取りと同じ「毎秒の上限」の空きを待ち（0.05 秒刻み）、1 つの提供元にだけ出していた。
        同じ取引なので何か所に出しても 1 件にしかならない。提供元が 1 つも無ければ None（ふつうの道へ）。全部が断れば最初のエラー。
        12-30 fan（X-QD-Fan。本番 bot が続けて何本も出すときだけ付ける）：枠の空いている順に fan か所だけに出す。1 本ごとに全部の口の 1 秒の枠を 1 つずつ使うので、
        8 本続けると次の確認の問い合わせが 1 秒待たされていた。絞った口が全部断る・答えないときは、残りの口にも出す。
        FAN_KEEP_SEC 以内の続きは、枠を超えても同じ口に出す：番号の続く取引が別々の口に散ると、前の番号が届くまで、その口は後の番号を隣に配らない（ノードの決まり）。
        12 本続けると、前の番号が全部そろった口は 9 か所のうち 2 か所だけだった。遅れている口・古い状態を答えた口は後回し。
        12-30：いつも答えの遅い口（FAN_SLOW_MS を超える・まだ測っていない）も後回し。枠の空いた順だけで選ぶと、空いているのは遅い口（0.2〜1.5 秒）ばかりで、
        大きい清算の波の 2 本目からが、届くのに 0.2 秒ほど余計にかかっていた。
        12-31：公式の送信の口（send_doors）があれば、今までの口に足して、いつも一緒に出す（fan で絞る時も）。"""
        door = self.send_doors.get(chain) if official else None
        want = raw_hash(params) if door is not None else None
        with self.lock:
            now = self.clock()
            self.live_seen[chain] = now
            ps = [p for p in self.on_chain(chain) if "live" in p.lanes and p.bad_methods.get("eth_sendRawTransaction", 0) <= now]
            ps = [p for p in ps if now >= p.cooldown_until] or ps
            rest = []
            if 0 < fan < len(ps):
                for p in ps:
                    while p.window and now - p.window[0] > 1.0:      # 1 秒より前の分を窓から外す
                        p.window.popleft()
                at, same = self.fan_last.get(chain, (-1e18, ()))
                same = same if now - at < FAN_KEEP_SEC else ()
                ps = sorted(ps, key=lambda p: (p.name not in same, chain in p.behind_at or now - p.stale_at.get(chain, -1e18) <= STALE_KEEP_SEC,
                                               (p.lat_ew or 300.0) > FAN_SLOW_MS, len(p.window) / max(p.eff_rps(), 0.1), p.fail_score(now)))
                ps, rest = ps[:fan], ps[fan:]
                self.fan_last[chain] = (now, tuple(p.name for p in ps))
            for p in ps:
                p.window.append(now)
                p.used_month += 1
                p.calls += 1
                self.usage[("live", p.name)] += 1
            if not ps or want is None or now < door.cooldown_until or not door.ping["up"]:      # 公式の口が無い・休ませている・取引の形をしていない：今までの口だけ
                door = None
            else:
                door.calls += 1
                self.usage[("live", door.name)] += 1
                ps = [door, *ps]
        if not ps:
            return None
        body = {"jsonrpc": "2.0", "id": 1, "method": "eth_sendRawTransaction", "params": params}
        t0 = self.clock()
        with self.lock:
            self.send_n[chain]["broadcasts"] += 1
            self.send_n[chain]["targets"] += len(ps)
        took = []                                    # 答えの出た口ごとに、受けた（もう知っている、も含む）なら口の名前、でなければ None

        def told(p, ok):
            """（lock の中で）全部の口の答えが出そろった時、受けたのが公式の口だけなら数える：中身を確かめずに受ける口なら、入らない取引まで「送れた」と読んでしまう。"""
            took.append(p.name if ok else None)
            if door is not None and len(took) == len(ps) and [n for n in took if n] == [door.name]:
                self.send_n[chain]["door_only"] += 1

        def one(p):
            try:
                res, ms = send(p, dict(body)) if p is not door else self._door_send(chain, door, send, dict(body))
                p.latency_ms_sum += ms
                if p is door:
                    if not isinstance(res, dict) or not (str(res.get("result")).lower() == want or isinstance(res.get("error"), dict)):
                        raise ValueError("odd answer")      # この取引の番号でも断りでもない答え：送れた証拠にせず、返事が無いのと同じに扱う
                    p.streak = 0
                ok = isinstance(res, dict) and isinstance(res.get("result"), str)
                with self.lock:                      # 最初の 1 本より後に答えた口もここで数える（口ごとの速さを比べるため）
                    b = self.send_by[(chain, p.name)]
                    b["sent"] += 1
                    b["ok" if ok else "refused"] += 1
                    if not ok and chain in self.fan_last and not SEND_KNOWN.search(str(res)):      # 断った口には、この番号が無い：続きを出す先から外す
                        self.fan_last[chain] = (self.fan_last[chain][0], tuple(n for n in self.fan_last[chain][1] if n != p.name))
                    b["ok_ms_sum"] += ms if ok else 0.0
                    told(p, ok or SEND_KNOWN.search(str(res)))
                return p, res
            except Exception as e:  # noqa: BLE001
                with self.lock:
                    self.send_by[(chain, p.name)]["sent"] += 1
                    self.send_by[(chain, p.name)]["refused"] += 1
                    told(p, False)
                    if p is door:
                        p.streak += 1
                        if p.streak >= SEND_DOOR_TRIES:
                            p.streak, p.cooldown_until = 0, self.clock() + SEND_DOOR_REST
                if p is door and never_left(e):      # つながらなかった＝取引は出ていない：「届いたかもしれない」とは言わない（今までの口の答えだけで決まる）
                    return p, {"error": {"code": -32000, "message": f"official door: {type(e).__name__}"}}
                return p, {"error": {"code": -32000, "message": f"{type(e).__name__}", "data": "no_answer"}}
        errs, known, last = [], False, []
        for f in as_completed([SEND_POOL.submit(one, p) for p in ps]):
            p, res = f.result()
            if isinstance(res, dict) and isinstance(res.get("result"), str):
                with self.lock:
                    self.sent_first[p.name] += 1
                    n = self.send_n[chain]
                    n["ok"] += 1
                    n["first"][p.name] += 1
                    n["first_ms_sum"] += (self.clock() - t0) * 1000
                return res
            err = (res or {}).get("error") if isinstance(res, dict) else None
            msg = str(err.get("message") if isinstance(err, dict) else err)
            with self.lock:
                p.errors["send_refused"] += 1
                note_last_err(p, "send_refused", err if isinstance(err, dict) else {"message": msg}, "eth_sendRawTransaction", self.clock())
            known |= bool(SEND_KNOWN.search(msg))
            (last if p is door else errs).append(err if isinstance(err, dict) else {"code": -32000, "message": msg})
        errs += last                                # 公式の口の断りは最後に置く：呼び出し元に返す断りの文は、今までの口のもの
        if rest and not known:
            res = self._broadcast(chain, params, send, official=False)      # 公式の口には 1 回目に出してある
            lost = next((e for e in errs if e.get("data") == "no_answer"), None)
            return {"jsonrpc": "2.0", "id": 1, "error": lost} if lost and isinstance(res, dict) and res.get("error") else res      # 1 回目に返事の無かった口には届いているかもしれない
        if known:                                   # 別の口から先に届いていた＝送れている
            return {"jsonrpc": "2.0", "id": 1, "result": raw_hash(params)}
        # 1 か所でも返事が無ければ、届いているかもしれない：断りよりも先に伝える（送る係が、送れなかったことにしないように）
        return {"jsonrpc": "2.0", "id": 1, "error": next((e for e in errs if e.get("data") == "no_answer"), errs[0])}

    def _cache_put(self, key, res, ttl):
        if "_raw" in res:                         # 大きな結果は共有しない（下の上限と同じ理由）
            return
        r = res.get("result")
        if isinstance(r, (str, list, dict)) and len(r if isinstance(r, str) else json.dumps(r)) > CACHE_MAX_ITEM_BYTES:
            return                                # 大きな結果は共有しない（メモリを守る）
        with self.lock:
            now = self.clock()
            self.cache[key] = (now, res, ttl)
            self.cache.move_to_end(key)
            self.cache_inserts += 1
            if self.cache_inserts % 200 == 0:     # 期限切れをまとめて捨てる
                for k in [k for k, v in self.cache.items() if v[2] is not None and now - v[0] > v[2]]:
                    del self.cache[k]
            while len(self.cache) > CACHE_MAX_ENTRIES:
                self.cache.popitem(last=False)

    def send_stats(self) -> dict:
        """チェーンごと：本番用の口の数（今使える数）と、同時に出した送信で最初に答えた口・口ごとの成功と速さ。"""
        now, out = self.clock(), {}
        with self.lock:
            for chain in {c for p in self.providers if "live" in p.lanes for c in p.chains}:
                ps = [p for p in self.on_chain(chain) if "live" in p.lanes]
                ok = [p for p in ps if p.bad_methods.get("eth_sendRawTransaction", 0) <= now]
                n = self.send_n.get(chain) or {"broadcasts": 0, "targets": 0, "ok": 0, "first_ms_sum": 0.0, "first": {}}
                out[chain] = {"live_providers": len(ps), "can_send": len(ok), "ready_now": sum(1 for p in ok if now >= p.cooldown_until),
                              "names": sorted(p.name for p in ps),
                              "broadcasts": n["broadcasts"], "ok": n["ok"],
                              "targets_avg": round(n["targets"] / n["broadcasts"], 1) if n["broadcasts"] else None,
                              "first_ms_avg": round(n["first_ms_sum"] / n["ok"], 1) if n["ok"] else None,
                              "first": dict(n["first"]),
                              "by": {name: {"sent": b["sent"], "ok": b["ok"], "refused": b["refused"],
                                            "ok_ms_avg": round(b["ok_ms_sum"] / b["ok"], 1) if b["ok"] else None}
                                     for (c, name), b in self.send_by.items() if c == chain}}
                door = self.send_doors.get(chain)
                if door is not None:      # 公式の送信の口：いま使えるか・ほかの口が 1 つも受けず、ここだけが受けた送信の本数・接続を開けておく空の GET の数と往復
                    out[chain]["official"] = {"name": door.name, "ready": door.ping["up"] and now >= door.cooldown_until, "only": n.get("door_only", 0), **door.ping}
        return out

    def stats(self) -> dict:
        return {
            "live_send": self.send_stats(),
            "race": {k: round(v, 1) for k, v in self.race_n.items()},
            "providers": [{"name": p.name, "calls": p.calls, "remaining": round(p.remaining_frac(), 3),
                           "errors": dict(p.errors), "avg_ms": round(p.latency_ms_sum / p.calls, 1) if p.calls else None,
                           "log_range": dict(p.log_range), "heads": dict(p.heads), "behind": sorted(p.behind_at), "call_ms": round(p.lat_ew, 1), "age": [p.ages[0], round(p.ages[1] / p.ages[0], 3) if p.ages[0] else None, round(p.age_ew, 3)], "late": [p.lates, round(p.late_ew, 3)], "last_err": dict(p.last_err),
                           "chains": list(p.chains), "rps": p.rps, "rps_now": round(p.eff_rps(), 2), "streak": p.streak,
                           "cooldown_sec": round(max(0.0, p.cooldown_until - self.clock()), 1),
                           "fail": round(p.fail_score(self.clock()), 3),
                           **({"daily": {"used": p.day_used(), "day": p.day, "max": p.daily, "out": p.month_out}} if p.daily else {})}      # restore_day が読み戻す
                          for p in self.providers],
            "sent_first": dict(self.sent_first),
            "usage": {f"{l}:{n}": c for (l, n), c in self.usage.items()},
            "keyed_probe": KEYED_PROBE, "denied": dict(self.denied), "denied_by": dict(self.denied_by), "denied_by_method": dict(self.denied_by_method), "denied_last": dict(self.denied_last), "pick_miss_by": dict(self.pick_miss_by), "rps_wait_by": dict(self.rps_wait_by), "wait_why": {k: dict(v) for k, v in list(self.wait_why.items())}, "cache_hits": self.cache_hits, "log_splits": self.split_calls, "empty_logs_caught": self.empty_logs_caught, "refusal_skips": self.refusal_skips, "cache_entries": len(self.cache),
            "callers": {f"{c}:{l}:{n}": v for (c, l, n), v in self.callers.items()},
            "chains": sorted({c for p in self.providers for c in p.chains}),
            "handler_ms": handler_ms_stats(),
            "handler_by": {k: {**v, "sum": round(v["sum"], 1)} for k, v in list(HANDLER_BY.items())},
            "pending_fallback": dict(self.pending_fallback),
            "joined": dict(self.joined), "join_miss": self.join_miss, "pinned_hits": self.pinned_hits, "null_rescued": self.null_rescued,
            "http": dict(HTTP_STATS), "cpu_sample": cpu_sample_stats(),
        }


# 12-20：中継の中でかかった時間（待ち・選び直し・提供元の往復を全部含む）をレーンごとに数える。
# 提供元の avg_ms（往復だけ）との差が「中継の中で消えている時間」（研究役の測定では bot から見て約 2.9 秒・提供元まで 0.42 秒）
HANDLER_MS = defaultdict(lambda: {"n": 0, "sum": 0.0, "max": 0.0, "over_2s": 0})


# 12-24 meta（P179）：同じものをレーン・チェーンごとに。rps_wait_by は「0.2 秒寝た回数」（1 回の呼び出しが何度も数えられる）なので、
# 「詰まり」と出た所で bot が実際に何ミリ秒待たされたかが分からなかった
HANDLER_BY = defaultdict(lambda: {"n": 0, "sum": 0.0, "over_500ms": 0, "over_2s": 0})


def note_handler_ms(lane: str, ms: float, chain: str | None = None):
    if chain:
        b = HANDLER_BY[f"{lane}:{chain}"]
        b["n"] += 1
        b["sum"] += ms
        b["over_500ms"] += 1 if ms > 500 else 0
        b["over_2s"] += 1 if ms > 2000 else 0
    h = HANDLER_MS[lane]
    h["n"] += 1
    h["sum"] += ms
    h["max"] = max(h["max"], ms)
    h["over_2s"] += 1 if ms > 2000 else 0


def handler_ms_stats() -> dict:
    return {k: {"n": v["n"], "avg_ms": round(v["sum"] / v["n"], 1) if v["n"] else None, "max_ms": round(v["max"], 1),
                "over_2s": v["over_2s"]} for k, v in HANDLER_MS.items()}


_SECRETISH = re.compile(r"[A-Za-z0-9_\-]{20,}")


def note_last_err(p, kind: str, err, method, at: float):
    """提供元の最後のエラーの文面を kind ごとに 1 件残す（relay_stats に出る。wiki は公開なので鍵らしい文字列は伏せる）。"""
    try:
        if not isinstance(err, dict):
            err = {"code": None, "message": str(err)}
        msg = _SECRETISH.sub("<redacted>", str(err.get("message", "")))[:160]
        p.last_err[kind] = {"code": err.get("code"), "message": msg, "method": method, "at": round(at, 1)}
    except Exception:
        pass


def is_slow_error(err: dict, method: str) -> bool:
    """提供元の中での時間切れか、その範囲のログを持っていない断りで、別の提供元なら答えられる見込みのあるものか。"""
    msg = str(err.get("message", ""))
    # 12-23 11:00 paper-judge（P168）：blockvectra は eth_getLogs を、理由の分からない「invalid_params」（data.reason も同じ）だけで断る。同じ要求を別の提供元へ回す
    # （1 時間で fb_liq_euler_arb_0a1e 137・fb_liq_fluid_arb 24・fb_liq_silo1_all_arb 20 件が失敗していた）。本当に引数が悪ければ、次の提供元の断りが返る
    if method == "eth_getLogs" and err.get("code") == -32602 and msg.strip().lower() == "invalid_params":
        return True
    # 12-23 23:14 稼ぎ手：説明の無い「Invalid parameters」（-32602、Ethereum）。同じ形の試算がほとんどの回は通るのに、一部の提供元だけが断り、
    # fb_liq_morpho_eth（12 分で 24 回中 9 回）など 7 単位の試算・読みが落ちていた。別の提供元へ回す。本当に引数が悪ければ、最後の断りが返る
    if err.get("code") == -32602 and msg.strip().lower().rstrip(".") == "invalid parameters":
        return True
    # 12-25 paper-judge：PulseChain の一部の提供元は、試算の仮置き（3 つ目の引数の stateDiff）の値が 0 で始まると「invalid argument 2: hex number with leading zero digits」で断る。
    # 同じ引数にほかの提供元は答える（依頼 judge-20261225-2300-pai-rehearsal：3 回中 1 回は成功、2 回が断り）。0 を落とすと今度はほかの提供元が断るので、引数は変えずに別の提供元へ回す
    if method in ("eth_call", "eth_estimateGas") and err.get("code") == -32602 and "invalid argument 2: hex number with leading zero" in msg.lower():
        return True
    # 12-25：MegaETH の drpc は、ガスの見積もりを 5,000 万までしか試さない（「out of gas: gas required exceeds: 50000000」）。共有の契約を置くには 6,527 万要り、
    # ほかの 2 つの提供元は答える。見積もりのときだけ別の提供元へ回す。どこも答えなければ、最後の断りが返る（notes/2026-12-25-megaeth-estimate.md）
    if method == "eth_estimateGas" and err.get("code") != 3 and ESTIMATE_CAP_ERR.search(msg):
        return True
    if method == "eth_simulateV1" and SIM_GAS_ERR.search(msg):
        return True
    return bool(SLOW_ERR.search(msg)) or (method == "eth_getLogs" and bool(SLOW_LOGS_ERR.search(msg) or LOGS_MISSING_ERR.search(msg)))


def is_month_out(err: dict) -> bool:
    """月の枠を使い切った断りか。混雑と同じ番号で来るので、is_rate_error より先に見る。契約の取り消しは False。"""
    msg = str(err.get("message", ""))
    return err.get("code") != 3 and "revert" not in msg.lower() and bool(MONTH_OUT_ERR.search(msg))


def is_rate_error(err: dict) -> bool:
    """混雑（毎秒の上限など）の断りか。番号が 429・-32005 でなくても文面で見分ける。契約の取り消しは False。"""
    msg = str(err.get("message", ""))
    if ARCHIVE_QUOTA_ERR.search(msg):      # P152：古いログの 1 日の枠切れ。最新の読みはできるので、提供元は休ませない
        return False
    if err.get("code") in (429, -32005):
        return True
    return err.get("code") != 3 and "revert" not in msg.lower() and bool(RATE_ERR.search(msg))


def is_blocked_page(err: dict) -> bool:
    """403 で、JSON でなく HTML の画面が返ったか（一時の断り。鍵や無料枠の断りは JSON か短い文で来る）。"""
    return err.get("code") == 403 and str(err.get("message", "")).lstrip().lower().startswith(("<!doctype", "<html"))


def is_plan_error(err: dict) -> bool:
    """提供元の都合（無料枠・未対応・URL違い）のエラーか。引数の誤り（範囲が大きすぎる等）は False。"""
    if not isinstance(err, dict):
        return False
    msg = str(err.get("message", ""))
    if re.search(r"range|too many|limit exceeded|block range|execution reverted", msg, re.I) and not re.search(r"free plan|upgrade", msg, re.I):
        return False
    return err.get("code") in PLAN_CODES or bool(PLAN_ERR.search(msg))


# 12-22：ブロック丸ごとの大きな答え（数百 KB〜数 MB）は、中継が中身を使わないのに 読む→大きさを測る→書き直す と 3 回変換していた。
# 成功の答え（"result" が配列か物で始まる）と分かるものは、バイト列のまま呼び出し元へ渡す。それ以外は前と同じ
RAW_METHODS = {"eth_getBlockReceipts", "eth_getBlockByNumber"}
RAW_MIN_BYTES = 20_000
RAW_OK = re.compile(rb'\s*\{\s*(?:"jsonrpc"\s*:\s*"2\.0"\s*,\s*|"id"\s*:\s*1\s*,\s*)*"result"\s*:\s*[\[{]')

_SESSION = None
_SESSION_LOCK = threading.Lock()
HTTP_POOLS = int(os.environ.get("QD_RELAY_HTTP_POOLS", "1024"))
HTTP_STATS = defaultdict(int)     # stale_retry：切れていた接続を張り直した回数、fallback：それも失敗して requests に戻した回数


# 12-24（Phase 2「RPC Relay の CPU プロファイルを取得する」）：本番の中継がどこで CPU を使っているかを、動かしたまま数える。
# 0.2 秒に 1 回、全スレッドの「いま実行している行」を見て数えるだけ（1 回 0.1 ms 程度）。GET / の cpu_sample に出る。
# 待っているだけのスレッド（通信の待ち・眠り）も数に入るので、idle の印で分けてある。QD_RELAY_SAMPLE_HZ=0 で止まる
SAMPLE_HZ = float(os.environ.get("QD_RELAY_SAMPLE_HZ", "5"))
_SAMPLE = {"n": 0, "threads": 0, "busy": 0, "by": defaultdict(int), "started": False}
_IDLE = {("socket.py", "readinto"), ("socket.py", "accept"), ("ssl.py", "read"), ("ssl.py", "recv_into"), ("ssl.py", "recv"), ("ssl.py", "do_handshake"),
         ("threading.py", "wait"), ("threading.py", "_wait_for_tstate_lock"), ("selectors.py", "select"), ("socketserver.py", "serve_forever"),
         ("connection.py", "recv_events"), ("thread.py", "_worker"), ("queue.py", "get"), ("messages.py", "get"), ("socket.py", "create_connection")}


def _sample_once(me=None):
    fr = sys._current_frames()
    _SAMPLE["n"] += 1
    _SAMPLE["threads"] += len(fr)
    for tid, f in fr.items():
        if tid == me:
            continue
        c = f.f_code
        leaf = (os.path.basename(c.co_filename), c.co_name)
        if leaf in _IDLE:
            continue
        if leaf == ("rpc_relay.py", "_call") or leaf == ("rpc_relay.py", "call"):
            key = f"{leaf[0]}:{leaf[1]}:{f.f_lineno}"          # 中継の本体は行まで（眠っている行と計算の行を分ける）
        else:
            b = f.f_back
            key = f"{leaf[0]}:{leaf[1]}" + (f" < {os.path.basename(b.f_code.co_filename)}:{b.f_code.co_name}" if b is not None else "")
        _SAMPLE["by"][key] += 1
        _SAMPLE["busy"] += 1
    if len(_SAMPLE["by"]) > 4000:                               # 増えすぎたら少ないものを捨てる
        for k in [k for k, v in _SAMPLE["by"].items() if v <= 1]:
            del _SAMPLE["by"][k]


def start_cpu_sampler():
    if SAMPLE_HZ <= 0 or _SAMPLE["started"]:
        return
    _SAMPLE["started"] = True

    def loop():
        me = threading.get_ident()
        while True:
            time.sleep(1.0 / SAMPLE_HZ)
            try:
                _sample_once(me)
            except Exception:  # noqa: BLE001  数えるだけの係なので、何があっても中継は止めない
                pass
    threading.Thread(target=loop, daemon=True, name="cpu-sample").start()


def cpu_sample_stats(top: int = 40) -> dict:
    n = _SAMPLE["n"]
    by = sorted(list(_SAMPLE["by"].items()), key=lambda x: -x[1])[:top]
    return {"samples": n, "hz": SAMPLE_HZ, "threads_avg": round(_SAMPLE["threads"] / n, 1) if n else None,
            "busy_avg": round(_SAMPLE["busy"] / n, 2) if n else None,       # 待ち以外の行にいたスレッドの平均の数（1 を大きく超えれば、1 プロセスの頭打ち＝GIL 待ち）
            "top": [[k, v, round(v / n, 3)] for k, v in by]}


class _Reply:
    """http_send が使う分だけの答え（requests.Response と同じ名前）。"""
    __slots__ = ("status_code", "content")

    def __init__(self, status_code, content):
        self.status_code, self.content = status_code, content

    @property
    def text(self):
        return self.content.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.content)

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"status {self.status_code}")


class _FastSession:
    """urllib3 を直接使う Session の代わり（12-23 meta、P161）。requests は 1 回ごとに見出し・Cookie・URL を組み直し、中継の CPU を使っていた
    （手元の測定：1 回 0.45〜0.53 → 0.29〜0.30 ms）。例外の種類・証明書・時間切れの数え方は requests と同じにする。"""

    def __init__(self):
        import certifi
        import requests
        import urllib3
        # 12-24（Phase 2「接続プールを最適化する」）：提供元は約 580 個（ホストは約 500）。置き場が 256 だと、あふれたホストの接続が閉じられ、
        # 次の 1 回で TLS の握手をやり直していた。ホストの数より多くする
        # 12-24：証明書の束（certifi）は 1 回だけ読んで全部の接続で使い回す。前は接続を 1 本張るたびに読み直していて、
        # 接続 1 本につき約 0.7 MB と CPU を使っていた（手元の測定：60 本で +51.5 MB → +7.2 MB。中継のメモリが 84 分で 1,104 → 2,107 MB に増えた理由）。
        # 確かめる中身（証明書・ホスト名）は同じ。QD_RELAY_SHARED_TLS=0 で前の形に戻る
        if os.environ.get("QD_RELAY_SHARED_TLS", "1") != "0":
            ctx = urllib3.util.ssl_.create_urllib3_context(cert_reqs=__import__("ssl").CERT_REQUIRED)
            ctx.load_verify_locations(certifi.where())
            self.pool = urllib3.PoolManager(num_pools=HTTP_POOLS, maxsize=32, ssl_context=ctx)
        else:
            self.pool = urllib3.PoolManager(num_pools=HTTP_POOLS, maxsize=32, cert_reqs="CERT_REQUIRED", ca_certs=certifi.where())
        self.headers = {"User-Agent": requests.utils.default_user_agent(), "Accept": "*/*", "Accept-Encoding": "gzip, deflate",
                        "Content-Type": "application/json"}

    def post(self, url, json=None, timeout=None, allow_redirects=True):
        import requests
        import urllib3
        from urllib3 import exceptions as ue
        try:
            r = self.pool.request("POST", url, body=_dumps(json), headers=self.headers, retries=False, redirect=False,
                                  timeout=urllib3.Timeout(connect=timeout, read=timeout))
        except ue.NewConnectionError as e:             # v1 系では ConnectTimeoutError の子なので先に見る
            raise requests.ConnectionError("connect") from e
        except ue.ConnectTimeoutError as e:
            raise requests.ConnectTimeout("connect timeout") from e
        except ue.ReadTimeoutError as e:
            raise requests.ReadTimeout("read timeout") from e
        except ue.HTTPError as e:
            raise requests.ConnectionError(type(e).__name__) from e
        if 300 <= r.status < 400 and allow_redirects:      # 転送はまれ：前と同じ requests に任せる
            return requests.post(url, json=json, timeout=timeout)
        return _Reply(r.status, r.data)


def _dumps(payload) -> bytes:
    return json.dumps(payload, allow_nan=False).encode()


def _session():
    """提供元への接続を使い回す（12-20：前は 1 回ごとに接続を張り直していた＝毎回 TLS の握手。研究役の提案 relay-keepalive・relay-overhead）。
    urllib3 の接続の置き場はスレッド間で使える。QD_RELAY_KEEPALIVE=0 で元の動きに戻せる（中継の再起動で効く）。"""
    global _SESSION
    if os.environ.get("QD_RELAY_KEEPALIVE", "1") == "0":
        return None
    with _SESSION_LOCK:
        if _SESSION is None and os.environ.get("QD_RELAY_FASTHTTP", "1") != "0":   # 0 で requests に戻せる（中継の再起動で効く）
            _SESSION = _FastSession()
        elif _SESSION is None:
            import requests
            from requests.adapters import HTTPAdapter
            s = requests.Session()
            s.trust_env = False   # 12-22：1 回ごとに環境変数・.netrc からプロキシと認証を探し直していた（サーバーでは使っていない）
            ad = HTTPAdapter(pool_connections=256, pool_maxsize=32, max_retries=0)
            s.mount("https://", ad)
            s.mount("http://", ad)
            _SESSION = s
    return _SESSION


# 12-23 オーナー指示（fb_peg_frxusd_eth の改善）：公開の待ち行列に出さない送り先。取り消しになる取引はブロックに入らない＝失敗してもガス代がかからない。
# hint=hash：中身を探し屋に見せない（取引の番号だけ）。/fast：登録された作り手の全部に渡す
PRIVATE_URLS = {"ethereum": "https://rpc.flashbots.net/fast?hint=hash"}


def send_private(chain, params, post=None):
    """署名済みの取引を、非公開の送り先だけに出す。公開の提供元には決して出さない（断られたらエラーを返すだけ）。"""
    url = PRIVATE_URLS.get(chain)
    if not url:
        return {"error": {"code": -32601, "message": f"no private route for {chain}"}}
    import requests
    try:
        j = (post or requests.post)(url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_sendRawTransaction", "params": params}, timeout=8).json()
    except Exception as e:  # noqa: BLE001
        return {"error": {"code": -32000, "message": f"private send: {type(e).__name__}"}}
    if isinstance(j, dict) and isinstance(j.get("result"), str):
        return {"result": j["result"]}
    err = j.get("error") if isinstance(j, dict) else None
    return {"error": err if isinstance(err, dict) else {"code": -32000, "message": str(err)[:200]}}


# 12-31：チェーンの公式の文書に載っている、送信だけを受ける口（config の send_doors。鍵なし・無料）。
#   Arbitrum https://docs.arbitrum.io/build-decentralized-apps/reference/node-providers ／ Base https://docs.base.org/base-chain/quickstart/connecting-to-base
#   ／ Optimism https://docs.optimism.io/op-mainnet/network-information/connecting-to-op
# 今までの口は、受け取った取引をブロックの作り手（sequencer）へ取り次ぐ。公式の口はその作り手に直接つながっている。
# - 出すのは eth_sendRawTransaction だけ。読み取りには決して使わない（Router.providers に入れない）。
# - 接続は SEND_DOOR_EVERY 秒ごとの空の GET で SEND_DOOR_LINES 本開けておく（口は 403・405 で断るが、接続は残る。PC の実測：何もしないと 15 秒、
#   1 回聞いた後は 400 秒で切られる。切れていると、つなぎ直しに Arbitrum 187 ms・Base 184 ms・Optimism 580 ms かかった）。
# - 返事が無い時は、ほかの口と同じく「届いたかもしれない」と伝える（作り手に直接出しているので、ほかの口が「番号が古い」と断るのは、ここから先に入ったからかもしれない）。
#   続けて SEND_DOOR_TRIES 回返事が無ければ SEND_DOOR_REST 秒、空の GET に答えなければ次に答えるまで、使わない（前の形のまま送る）。
# - 送信も空の GET も、口ごとの小さい置き場（SEND_DOOR_JOBS 本）で動かし、壁の時計で SEND_DOOR_SEC・PING_DOOR_SEC だけ待つ。前は今までの口と同じ置き場（SEND_POOL）で動かしていて、
#   答えを 1 文字ずつ送り続ける口だと時間切れにならず、0.4 秒おきに送るまねの 96 本目で、健康な口への送信が 22 秒止まった。
# - 転送（301・307 など）は追わない：同じ取引をもう 1 回、しかも別の番地に出すことになる。返事が無いのと同じに扱う。
# config の send_doors の行を消す・環境変数 QD_RELAY_SEND_DOORS=0 で前の形に戻る（中継の再起動で効く）
SEND_DOOR_EVERY, SEND_DOOR_LINES, SEND_DOOR_TRIES, SEND_DOOR_REST = 60.0, 2, 3, 600.0
SEND_DOOR_SEC, PING_DOOR_SEC, SEND_DOOR_JOBS = 2.5, 4.0, {"send": 4, "ping": 6}


def raw_hash(params):
    """署名済みの取引の番号。取引の形をしていなければ None。"""
    try:
        from Crypto.Hash import keccak
        return "0x" + keccak.new(digest_bits=256, data=bytes.fromhex(params[0][2:])).hexdigest()
    except (ImportError, IndexError, KeyError, TypeError, ValueError):
        return None


class NotSent(Exception):
    """公式の口の置き場が埋まっていて、出さずに捨てた。"""


def never_left(e) -> bool:
    """取引は 1 バイトも出ていないと言い切れる失敗か（つなぐ所で失敗した・出さずに捨てた）。"""
    seen = 0
    while e is not None and seen < 8:
        if type(e).__name__ in ("NewConnectionError", "NameResolutionError", "ConnectTimeout", "ConnectTimeoutError", "NotSent"):
            return True
        e, seen = e.__cause__ or e.__context__, seen + 1
    return False


def ping_door(p, timeout=3.0) -> bool:
    """公式の送信の口への接続を 1 本開けておく。空の GET だけ（取引も読み取りも送らない）。→ 何か答えたか"""
    s, t0 = _session(), time.monotonic()
    if s is None:                      # 接続を使い回さない設定
        return True
    try:
        if isinstance(s, _FastSession):
            s.pool.request("GET", p.resolved_url(), headers={"User-Agent": s.headers["User-Agent"]}, retries=False, redirect=False, timeout=timeout)
        else:
            s.get(p.resolved_url(), timeout=timeout, allow_redirects=False)
    except Exception:  # noqa: BLE001
        return False
    p.ping["ms"] = round((time.monotonic() - t0) * 1000, 1)
    return True


def keep_doors(router, owned, ping=ping_door, sleep=time.sleep, rounds=None):
    """公式の送信の口への接続を開けたままにし、答えなくなった口を外しておく（裏のスレッド）。owned(チェーン)：このプロセスが送る係か。"""
    raw_hash(["0x"])                   # 初めての送信が、部品の読み込み（約 60 ms）を待たないように
    while rounds is None or rounds > 0:
        rounds = None if rounds is None else rounds - 1
        for chain, p in list(router.send_doors.items()):
            try:
                if owned(chain):
                    done, late = wait_jobs([router.door_pool(chain, "ping").submit(ping, p) for _ in range(SEND_DOOR_LINES)], timeout=PING_DOOR_SEC)      # 1 つの口が固まっても、ほかの口の見回りは続く
                    ok = any([f.result() for f in done])
                    for f in late:
                        f.cancel()
                    p.ping.update(n=p.ping["n"] + 1, bad=0 if ok else p.ping["bad"] + 1, up=ok)
            except Exception as e:  # noqa: BLE001  ここが失敗しても、送信は今までの口で続く
                print("[relay] send door", chain, type(e).__name__, flush=True)
        sleep(SEND_DOOR_EVERY)


def warm(router, chain, n=1):
    """そのチェーンの送信の接続を n 本ずつ開いておく（eth_chainId を聞くだけ）。返り値は答えた数。公式の送信の口は空の GET で開け、答えを待たない・数えない。"""
    ps = [p for p in router.on_chain(chain) if "live" in p.lanes]
    door = getattr(router, "send_doors", {}).get(chain)
    if door is not None and door.ping["up"] and all(f.done() for f in router.door_warm.get(chain, ())):      # 前の分にまだ答えていなければ、重ねて聞かない
        router.door_warm[chain] = [router.door_pool(chain, "ping").submit(ping_door, door) for _ in range(max(1, min(int(n), 6)))]

    def one(p):
        try:
            return "result" in http_send(p, {"jsonrpc": "2.0", "id": "warm", "method": "eth_chainId", "params": []}, timeout=3)[0]
        except Exception:  # noqa: BLE001
            return False
    return sum(SEND_POOL.map(one, [p for p in ps for _ in range(max(1, min(int(n), 6)))]))


def http_send(p: Provider, payload: dict, timeout: float = SEND_TIMEOUT):
    import requests
    t0 = time.monotonic()
    door = str(getattr(p, "name", "")).startswith("seq_")      # 公式の送信の口：同じ取引を 2 回出さない（転送を追わない・出し直さない）
    try:
        s = _session()
        try:
            r = (s or requests).post(p.resolved_url(), json=payload, timeout=timeout, **({"allow_redirects": False} if door else {}))
        except requests.Timeout:
            raise
        except requests.ConnectionError:
            if s is None or door:      # 1 本目が届いていると、2 本目の「番号が古い」を「送れなかった」と読み違える
                raise
            # 使い回した接続が相手に切られていた：張り直して 1 回だけ。12-24：前は requests.post で 1 回きりの接続を作って捨てていた
            # （次の要求がまた握手）。置き場（s）でやり直せば、新しい接続がそのまま残る。それも駄目なら前と同じ requests
            HTTP_STATS["stale_retry"] += 1
            try:
                r = s.post(p.resolved_url(), json=payload, timeout=timeout)
            except requests.Timeout:
                raise
            except requests.ConnectionError:
                HTTP_STATS["fallback"] += 1
                r = requests.post(p.resolved_url(), json=payload, timeout=timeout)
    except requests.Timeout as e:
        raise TimeoutError from e
    if door and 300 <= r.status_code < 400:
        raise requests.HTTPError(f"status {r.status_code}")
    if r.status_code == 429:
        return {"error": {"code": 429, "message": "rate limited"}}, (time.monotonic() - t0) * 1000
    if 400 <= r.status_code < 500:   # 範囲が大きすぎる等の要求側の誤り: 提供元を止めずに呼び出し元へ返す
        try:
            body = r.json()
        except ValueError:
            body = {"error": {"code": r.status_code, "message": r.text[:200]}}
        if "error" not in body:
            body = {"error": {"code": r.status_code, "message": str(body)[:200]}}
        return body, (time.monotonic() - t0) * 1000
    r.raise_for_status()
    ms = (time.monotonic() - t0) * 1000
    if payload.get("method") in RAW_METHODS and len(r.content) > RAW_MIN_BYTES and RAW_OK.match(r.content[:200]) and r.content.rstrip().endswith(b"}"):
        return {"result": True, "_raw": r.content}, ms
    return r.json(), ms


def providers_from_chains(existing: list) -> list:
    """config/chains.json（tools/verify_chains.py が確かめたチェーン）から、まだ無いチェーンの提供元を足す。
    dRPC は環境変数 DRPC_TEMPLATE の {net} をネットワーク名に置き換える。チェーン名は dRPC のネットワーク名。"""
    path = Path(__file__).resolve().parents[2] / "config" / "chains.json"
    if not path.exists():
        return []
    have = {c for p in existing for c in p.chains}
    tpl = os.environ.get("DRPC_TEMPLATE", "")
    out = []
    for c in json.loads(path.read_text()):
        net = c["net"]
        if net in have:
            continue
        if c.get("drpc") and tpl:
            out.append(Provider(f"drpc_{net}", [net], tpl.replace("{net}", net), 5, 3_000_000, ["paper", "research"]))
        if c.get("publicnode"):
            out.append(Provider(f"pn_{net}", [net], f"https://{c.get('pn_name', net)}-rpc.publicnode.com", 3, 3_000_000, ["paper", "research"]))
    return out


def live_chains_from_limits(path: Path | None = None) -> set:
    """12-19 meta（P85）：本番で送ってよいチェーン＝live/limits.yaml の max_gas_gwei が 0 より大きいチェーン（読むだけ）。
    以前は {base, arbitrum, polygon} 固定で、limits が許す optimism・scroll・ink の live の呼び出しが
    提供元なしで全部断られていた（12-19 12:30 の relay_stats：live の断り 296＝optimism 148・ink 74・scroll 74）。"""
    base = {"base", "arbitrum", "polygon"}
    path = path or Path(__file__).resolve().parents[2] / "live" / "limits.yaml"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return base
    m = re.search(r"^max_gas_gwei:\s*\{([^}]*)\}", text, re.M)
    if not m:
        return base
    out = set()
    for part in m.group(1).split(","):
        k, _, v = part.partition(":")
        try:
            if float(v.strip()) > 0:
                out.add(k.strip())
        except ValueError:
            continue
    return out or base


LIVE_PUBLIC_CHAINS = live_chains_from_limits()


def live_off_chains(path: Path | None = None) -> set:
    """limits.yaml で 0 と書いたチェーン。ここに無いチェーンは、公開ノードを本番にも使ってよい（12-22 オーナー指示：チェーンの一覧で絞らない）。"""
    path = path or Path(__file__).resolve().parents[2] / "live" / "limits.yaml"
    try:
        m = re.search(r"^max_gas_gwei:\s*\{([^}]*)\}", path.read_text(encoding="utf-8"), re.M)
    except OSError:
        return set()
    return {k.strip() for k, v in re.findall(r"([\w-]+)\s*:\s*([0-9.]+)", m.group(1) if m else "") if float(v) == 0}


LIVE_OFF_CHAINS = live_off_chains()


def providers_from_public(existing: list) -> list:
    """config/public_rpcs.json（tools/build_public_rpcs.py が確かめた公開ノード）を提供元に足す。
    1チェーンに複数の接続先を持たせ、空いているところへ振り分ける（note の中継と同じ考え方）。"""
    path = Path(__file__).resolve().parents[2] / "config" / "public_rpcs.json"
    if not path.exists():
        return []
    urls = {p.url for p in existing}
    out = []
    for c in json.loads(path.read_text()):
        for i, e in enumerate(c["endpoints"]):
            if e["url"] in urls:
                continue
            # 16:40：1 秒 2→4 回。断られたら（429）中継がその提供元を冷ます（cooldown）ので、上限は少し攻めてよい
            # 20:30 Opus：本番 bot（liq_flash_l2）のチェーンは、公開ノードも live の予備にする（Base の live がキー付き 2 つだけで、
            # 両方 plan_limited で 1 時間冷まされ「no capacity for lane live」でデプロイできなかった）。live ではキー付きを先に使う
            lanes = ["paper", "research"] + (["live"] if c["name"] not in LIVE_OFF_CHAINS else [])
            out.append(Provider(f"pub_{c['name']}_{i}", [c["name"]], e["url"], 4, 5_000_000, lanes))
    return out


# 12-18 16:30 オーナー指示「鍵付きの無料枠をそれぞれ対応している全チェーンに広げる」。
# 中継のチェーン名 -> (chainId, Alchemy の名前, Infura の名前, Ankr の名前, dRPC の名前)。None はその提供元が無い。
# 名前が違っていても、起動時に eth_chainId を確かめて合わないものは使わない（probe_keyed）。
KEYED_CHAINS = {
    "ethereum": (1, "eth-mainnet", "mainnet", "eth", "ethereum"),
    "arbitrum": (42161, "arb-mainnet", "arbitrum-mainnet", "arbitrum", "arbitrum"),
    "base": (8453, "base-mainnet", "base-mainnet", "base", "base"),
    "optimism": (10, "opt-mainnet", "optimism-mainnet", "optimism", "optimism"),
    "polygon": (137, "polygon-mainnet", "polygon-mainnet", "polygon", "polygon"),
    "avalanche": (43114, "avax-mainnet", "avalanche-mainnet", "avalanche", "avalanche"),
    "bsc": (56, "bnb-mainnet", "bsc-mainnet", "bsc", "bsc"),
    "gnosis": (100, "gnosis-mainnet", None, "gnosis", "gnosis"),
    "scroll": (534352, "scroll-mainnet", "scroll-mainnet", "scroll", "scroll"),
    "linea": (59144, "linea-mainnet", "linea-mainnet", "linea", "linea"),
    "zksync": (324, "zksync-mainnet", "zksync-mainnet", "zksync_era", "zksync"),
    "mantle": (5000, "mantle-mainnet", "mantle-mainnet", "mantle", "mantle"),
    "celo": (42220, "celo-mainnet", "celo-mainnet", "celo", "celo"),
    "unichain": (130, "unichain-mainnet", "unichain-mainnet", "unichain", "unichain"),
    "sonic": (146, "sonic-mainnet", "sonic-mainnet", "sonic_mainnet", "sonic"),
    "fantom": (250, "fantom-mainnet", None, "fantom", "fantom"),
    "blast": (81457, "blast-mainnet", "blast-mainnet", "blast", "blast"),
    "zora": (7777777, "zora-mainnet", None, None, "zora"),
    "ink": (57073, "ink-mainnet", None, "ink", "ink"),
    "soneium": (1868, "soneium-mainnet", None, "soneium", "soneium"),
    "worldchain": (480, "worldchain-mainnet", None, None, "worldchain"),
    "berachain": (80094, "berachain-mainnet", None, "berachain", "berachain"),
    "arbitrum-nova": (42170, "arbnova-mainnet", None, "arbitrumnova", "arbitrum-nova"),
    "metis": (1088, "metis-mainnet", None, "metis", "metis"),
    "abstract": (2741, "abstract-mainnet", None, None, "abstract"),
    "apechain": (33139, "apechain-mainnet", None, None, "apechain"),
    "ronin": (2020, "ronin-mainnet", None, None, "ronin"),
    "rsk": (30, "rootstock-mainnet", None, "rootstock", "rootstock"),
    "fraxtal": (252, "frax-mainnet", None, None, "fraxtal"),
    "story": (1514, "story-mainnet", None, "story", "story"),
    "sei": (1329, "sei-mainnet", None, None, "sei"),
    "hyperevm": (999, "hyperliquid-mainnet", None, None, "hyperliquid"),
    "monad": (143, "monad-mainnet", None, "monad_mainnet", "monad"),
    "plasma": (9745, "plasma-mainnet", None, None, "plasma"),
    "katana": (747474, "katana-mainnet", None, None, "katana"),
    "taiko": (167000, "taiko-mainnet", None, "taiko", "taiko"),
    "mode": (34443, "mode-mainnet", None, None, "mode"),
    "manta": (169, None, None, None, "manta-pacific"),
    "kava": (2222, None, None, "kava_evm", "kava"),
    "core": (1116, None, None, "core", "core"),
    "moonbeam": (1284, None, None, "moonbeam", "moonbeam"),
    "cro": (25, "cronos-mainnet", None, None, "cronos"),      # 12-19：オーナーが Alchemy のアプリで全ネットワークを有効にした
    "bob": (60808, "bob-mainnet", None, None, "bob"),
    "opbnb": (204, "opbnb-mainnet", None, None, "opbnb"),
    "flr": (14, None, None, "flare", "flare"),
    "chiliz": (88888, None, None, "chiliz", "chiliz"),
    "shape": (360, "shape-mainnet", None, None, "shape"),
    "megaeth": (4326, "megaeth-mainnet", None, None, "megaeth"),
    # 12-19：Alchemy の一覧にあるチェーンを追加。起動時に eth_chainId が合うものだけ使う（合わなければ足されないだけ）
    "xlayer": (196, "xlayer-mainnet", None, None, "xlayer"),
    "astar": (592, "astar-mainnet", None, None, "astar"),
    "boba": (288, "boba-mainnet", None, None, "boba"),
    "lens": (232, "lens-mainnet", None, None, "lens"),
}
# 提供元ごと：テンプレートの環境変数（{net} を差し替える。start_relay.sh が Secrets Manager の鍵から作る）・1 秒の回数・月の上限・レーン
KEYED_FAMILIES = [
    ("alchemy", 1, "ALCHEMY_TEMPLATE", 10, 3_000_000, ["paper", "research"]),
    ("infura", 2, "INFURA_TEMPLATE", 2, 90_000, ["paper", "research"]),
    ("ankr", 3, "ANKR_TEMPLATE", 3, 70_000, ["paper", "research"]),
    ("drpc", 4, "DRPC_TEMPLATE", 5, 3_000_000, ["paper", "research"]),
]


KEYED_PROBE: dict = {}


def providers_from_keys(existing: list) -> list:
    """鍵付きの無料枠を、対応している全チェーンに足す（同じ提供元・同じチェーンがすでにあれば足さない）。"""
    have = {(p.name.split("_")[0], c) for p in existing for c in p.chains}
    out = []
    for fam, col, env, rps, monthly, lanes in KEYED_FAMILIES:
        tpl = os.environ.get(env, "")
        if "{net}" not in tpl:
            continue
        for chain, row in KEYED_CHAINS.items():
            net = row[col]
            if not net or (fam, chain) in have:
                continue
            out.append(Provider(f"{fam}_{chain}", [chain], tpl.replace("{net}", net), rps, monthly, lanes))
    return out


def probe_keyed(ps: list, send=None, timeout=6.0) -> list:
    """足した鍵付きの提供元に eth_chainId を 1 回ずつ（並べて）聞き、chainId が合うものだけ残す。答えない・違うものは外す。"""
    from concurrent.futures import ThreadPoolExecutor

    def _send(url):
        # 12-18：urllib（Python-urllib の UA）では Alchemy・Infura が全部落ちた（足せたのは Ankr の 6 本だけ）。中継と同じ requests で聞く
        import requests
        r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}, timeout=timeout)
        return r.json()
    send = send or _send

    def ok(p):
        # 理由は種類と番号だけ残す（例外の文には鍵入りの URL が入りうる。relay_stats.json は公開の wiki に出る）
        try:
            j = send(p.resolved_url())
        except Exception as e:  # noqa: BLE001
            return type(e).__name__
        if not isinstance(j, dict) or "result" not in j:
            err = j.get("error") if isinstance(j, dict) else None
            return f"rpc_error {err.get('code')}" if isinstance(err, dict) else "no_result"
        try:
            got = int(j["result"], 16)
        except (TypeError, ValueError):
            return "bad_result"
        return True if got == KEYED_CHAINS[p.chains[0]][0] else f"chainId {got}"
    if not ps:
        return []
    with ThreadPoolExecutor(max_workers=24) as ex:
        res = list(ex.map(ok, ps))
    kept = [p for p, g in zip(ps, res) if g is True]
    KEYED_PROBE.clear()
    KEYED_PROBE.update({"added": len(kept), "tried": len(ps),
                        "failed": {p.name: g for p, g in zip(ps, res) if g is not True}})   # relay_stats.json の keyed_probe に出す
    print(f"[relay] keyed providers: added {len(kept)}/{len(ps)}", flush=True)
    return kept


DAY_FILE = Path(__file__).resolve().parents[2] / "wiki" / "status" / "relay_stats.json"      # GET / の写し（qd-sync が 3〜15 分ごとに書く）


def restore_day(ps: list, path=None) -> None:
    """1 日の上限のある提供元だけ、入れ直す前に今日使った回数と、枠切れの印を読み戻す。読めない・形が違うときは 0 から数える。"""
    if not any(p.daily for p in ps):
        return
    try:
        was = {q["name"]: q["daily"] for q in json.loads(Path(path or DAY_FILE).read_text(encoding="utf-8"))["providers"] if q.get("daily")}
        for p in ps:
            d = was.get(p.name) if p.daily else None
            if d:
                p.month_out = bool(d.get("out"))      # 1 度答えるまでは枠切れのまま（入れ直すたびに消えて、知らせが鳴り直さないように）
                if d["day"] == utc_day():
                    p.day, p.day_from = d["day"], p.calls - max(0, int(d["used"]))
    except Exception as e:  # noqa: BLE001
        print("[relay] restore_day:", type(e).__name__, flush=True)


def build_router(cfg: dict, mine=None) -> Router:
    """mine（チェーン名 → この係の担当か）を渡すと、担当のチェーンの提供元だけで作る（分けた係。Shards の説明）。"""
    rc = cfg["rpc"]
    keep = (lambda ps: ps) if mine is None else (lambda ps: [p for p in ps if any(mine(c) for c in p.chains)])
    ps = keep([Provider(d["name"], d["chains"], d["url"], d["rps"], d["monthly"], d["lanes"], pending=bool(d.get("pending")), spare=bool(d.get("spare")), race_only=bool(d.get("race_only")), daily=int(d.get("daily") or 0), lag_ms=float(d.get("lag_ms") or 0))
               for d in rc["providers"]])
    ps += keep(providers_from_chains(ps))
    if os.environ.get("QD_RELAY_KEYED", "1") != "0":
        ps += probe_keyed(keep(providers_from_keys(ps)))
    ps += keep(providers_from_public(ps))
    for p in ps:   # 12-22 オーナー指示：dRPC は本番で送ってよいチェーンでは本番にも使う（前は paper・research だけで、本番は混む公開ノードに頼っていた）
        if p.name.startswith("drpc_") and "live" not in p.lanes and not set(p.chains) & LIVE_OFF_CHAINS:
            p.lanes = ["live", *p.lanes]
    ps = [p for p in ps if p.resolved_url()]   # 19:15：キーが入っていない提供元（Infura・Ankr・Chainstack など）は使わない
    restore_day(ps)
    r = Router(ps, rc["reserve_for_live"], rc["research_reserve_block"], rc["cache_ttl_sec"])
    if os.environ.get("QD_RELAY_SEND_DOORS", "1") != "0":
        r.send_doors = {c: Provider(f"seq_{c}", [c], u, 1000, 10 ** 9, ["live"]) for c, u in (rc.get("send_doors") or {}).items() if mine is None or mine(c)}
    return r


class _Headers(dict):
    """見出しの名前を小文字でそろえた辞書（do_POST と http.server が使う get・[] だけ）。"""

    def get(self, k, d=None):
        return dict.get(self, k.lower(), d)

    def __getitem__(self, k):
        return dict.get(self, k.lower())


# 12-24（Phase 2「RPC Relay の処理負荷を削減する」）：http.server は見出しをメール用の解析器で読み、答えのたびに日付の見出しを作る。
# 中継の入口の CPU（手元で 1 回 約 0.3 ms）の 3〜4 割がそこだった。bot からの要求は形が決まっているので、行を分けるだけにする。
# 形が違う要求は前と同じ読み方に任せる。QD_RELAY_FASTPARSE=0 で前の動きに戻る（中継の再起動で効く）
FAST_PARSE = os.environ.get("QD_RELAY_FASTPARSE", "1") != "0"
MAX_HEADERS = 100


def fast_parse_request(h) -> bool | None:
    """BaseHTTPRequestHandler.parse_request の代わり。None は「前の読み方に任せる」（まだ 1 行目しか読んでいない）。"""
    try:
        line = h.raw_requestline.decode("iso-8859-1").rstrip("\r\n")
    except Exception:  # noqa: BLE001
        return None
    w = line.split(" ")
    if len(w) != 3 or w[2] not in ("HTTP/1.1", "HTTP/1.0") or not w[1].startswith("/"):
        return None
    h.requestline, (h.command, h.path, h.request_version) = line, w
    h.close_connection = w[2] == "HTTP/1.0"
    hd = _Headers()
    for _ in range(MAX_HEADERS + 1):
        ln = h.rfile.readline(65537)
        if len(ln) > 65536:
            h.send_error(431, "Line too long")
            return False
        if ln in (b"\r\n", b"\n", b""):
            break
        k, sep, v = ln.decode("iso-8859-1").partition(":")
        if sep:
            hd[k.strip().lower()] = v.strip()
    else:
        h.send_error(431, "Too many headers")
        return False
    h.headers = hd
    conn = (hd.get("connection") or "").lower()
    if conn == "close":
        h.close_connection = True
    elif conn == "keep-alive":
        h.close_connection = False
    if (hd.get("expect") or "").lower() == "100-continue":
        h.wfile.write(b"HTTP/1.1 100 Continue\r\n\r\n")
    return True


class LaneGate:
    """12-24（Phase 2）：research の列の入口。中継は 1 プロセスで、4 CPU にした後は 1 コアをほぼ使い切っている（0.82〜0.88 コア＋CPU 待ち 0.3）。
    research（流し見・調査。1 秒 31〜60 回＝全体の約 4 分の 1）が多い間は、本番の要求の処理もその分だけ遅れる。
    1 秒あたりの数を超えた research の要求は、入口で少し待たせる（断らない。最長 max_wait 秒）。待っている間は CPU を使わない。"""

    def __init__(self, rps: float, max_wait: float = 2.0, clock=time.monotonic, sleep=time.sleep):
        self.rps, self.max_wait, self.clock, self.sleep = float(rps or 0), max_wait, clock, sleep
        self.next_at, self.lock = 0.0, threading.Lock()
        self.waited, self.wait_sum = 0, 0.0

    def enter(self) -> float:
        if self.rps <= 0:
            return 0.0
        with self.lock:
            now = self.clock()
            at = max(now, self.next_at)
            wait = at - now
            if wait > self.max_wait:          # 並びすぎ：これ以上は待たせない（列を伸ばさない）
                wait = self.max_wait
            else:
                self.next_at = at + 1.0 / self.rps
            if wait > 0:
                self.waited += 1
                self.wait_sum += wait
        if wait > 0:
            self.sleep(wait)
        return wait

    def stats(self) -> dict:
        return {"rps": self.rps, "waited": self.waited, "wait_ms_avg": round(1000 * self.wait_sum / self.waited, 1) if self.waited else None}


# 12-24 オーナー指示「中継を複数プロセスに分けて」：中継は 1 プロセスで 1 コアを使い切っていた（4 CPU にしても 0.90 コア＋CPU 待ち、
# 同時に計算しようとするスレッドが平均 28 本、live の中継内の平均 69.6 → 161 ms）。チェーンごとに担当の係（プロセス）を分ける。
#   - 入口は今までどおり 127.0.0.1:8545 の 1 つ（bot は何も変えない）。入口のプロセス（係 0）は自分の担当のチェーンをその場で処理し、
#     ほかの係のチェーンは、要求をそのまま（読まずに）その係へ渡して答えを返す。係は 127.0.0.1 の 8546 から順に待つ。
#   - 提供元はチェーンごとに別なので、毎秒の枠・冷まし・覚えたことは担当の係の中だけで数えれば足りる（係をまたいで同じ枠を二重に使わない）。
#   - pending の受け口（Polygon）と qd_pending… の答えは入口のプロセスだけが持つ。
#   - 係が起きていない・落ちた・渡すのに失敗したときは、入口のプロセスが自分で処理する（入口は全部のチェーンの提供元を持ったまま）。落ちた係は起こし直す。
#   - 担当：config の relay_pin（チェーン → 係の番号。0 は入口）。書いていないチェーンは名前から決まる係（1〜relay_workers）。
#   - GET / は全部の係の数字を足して返す（係ごとの内訳は shards）。
# config の relay_workers: 0、または環境変数 QD_RELAY_WORKERS=0 で、前の 1 プロセスに戻る。
import zlib  # noqa: E402


def rss_mb():
    """このプロセスが使っているメモリ（MB）。読めない所（Linux 以外）では None。"""
    try:
        with open("/proc/self/statm") as f:
            return round(int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6, 1)
    except Exception:  # noqa: BLE001
        return None


def mem_detail() -> dict:
    """メモリの内訳。py_blocks（Python が今持っている部品の数）と used_mb が増えるなら溜め込み、free_mb だけが増えるなら
    「返ったのに OS へ戻っていない」分（glibc の置き場）。glibc の mallinfo2 が無い所では Python の分だけ。"""
    out = {"py_blocks": sys.getallocatedblocks()}
    try:
        import ctypes

        class Info(ctypes.Structure):
            _fields_ = [(k, ctypes.c_size_t) for k in ("arena", "ordblks", "smblks", "hblks", "hblkhd", "usmblks", "fsmblks", "uordblks", "fordblks", "keepcost")]
        f = ctypes.CDLL(None).mallinfo2
        f.restype = Info
        i = f()
        out.update(used_mb=round((i.uordblks + i.hblkhd) / 1e6, 1), free_mb=round(i.fordblks / 1e6, 1))
    except Exception:  # noqa: BLE001
        pass
    return out


def shard_of(chain: str, workers: int, pin: dict) -> int:
    """このチェーンの担当の係（0 は入口のプロセス）。"""
    if workers <= 0:
        return 0
    v = (pin or {}).get(chain)
    if isinstance(v, int) and 0 <= v <= workers:
        return v
    return 1 + zlib.crc32(chain.encode()) % workers


def _is_feed_method(raw: bytes) -> bool:
    """入口のプロセスが自分で答える要求（pending の受け口）か。qd_warm・qd_sendPrivate は担当の係に渡す。"""
    try:
        m = json.loads(raw).get("method")
    except Exception:  # noqa: BLE001  読めない要求は入口でいつもの断り方をする
        return True
    return not isinstance(m, str) or (m.startswith("qd_") and m not in ("qd_warm", "qd_sendPrivate"))


def merge_stats(own: dict, parts: dict, owned) -> dict:
    """入口のプロセスの数字（own）に、係の数字（parts：番号 → GET / の答え）を足す。owned(チェーン) は入口の担当か。"""
    def add(a, b):
        if isinstance(a, dict) and isinstance(b, dict):
            return {k: (add(a[k], b[k]) if k in a and k in b else a.get(k, b.get(k))) for k in {**a, **b}}
        if isinstance(a, bool) or isinstance(b, bool):
            return a
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a + b
        if isinstance(a, list) and isinstance(b, list):
            return a + b
        return a if a is not None else b
    own = dict(own)
    special = ("providers", "live_send", "chains", "handler_ms", "cpu_sample", "keyed_probe", "research_gate", "pending_feeds", "denied_last", "shards", "rss_mb", "mem")
    out = {k: v for k, v in own.items() if k not in special}
    for st in parts.values():
        out = add(out, {k: v for k, v in st.items() if k not in special})
    # 提供元・送信の道：担当の係の数字だけを使う（入口は全部のチェーンの提供元を持つが、渡した分は数えていない）
    out["providers"] = [p for p in own.get("providers", []) if any(owned(c) for c in p.get("chains", []))] + [p for st in parts.values() for p in st.get("providers", [])]
    out["live_send"] = {**{c: v for c, v in (own.get("live_send") or {}).items() if owned(c)}, **{c: v for st in parts.values() for c, v in (st.get("live_send") or {}).items()}}
    out["chains"] = sorted(set(own.get("chains", [])) | {c for st in parts.values() for c in st.get("chains", [])})
    out["denied_last"] = {**{k: v for st in parts.values() for k, v in (st.get("denied_last") or {}).items()}, **(own.get("denied_last") or {})}
    hm = {}
    for st in [own, *parts.values()]:
        for lane, v in (st.get("handler_ms") or {}).items():
            h = hm.setdefault(lane, {"n": 0, "sum": 0.0, "max_ms": 0.0, "over_2s": 0})
            h["n"] += v.get("n", 0)
            h["sum"] += (v.get("avg_ms") or 0) * v.get("n", 0)
            h["max_ms"] = max(h["max_ms"], v.get("max_ms") or 0)
            h["over_2s"] += v.get("over_2s", 0)
    out["handler_ms"] = {lane: {"n": h["n"], "avg_ms": round(h["sum"] / h["n"], 1) if h["n"] else None, "max_ms": h["max_ms"], "over_2s": h["over_2s"]} for lane, h in hm.items()}
    for k in ("cpu_sample", "keyed_probe", "research_gate", "pending_feeds", "rss_mb", "mem"):
        if k in own:
            out[k] = own[k]
    return out


class Shards:
    """入口のプロセスが持つ：係（子のプロセス）を起こす・見張る・要求を渡す。"""

    def __init__(self, workers: int, pin: dict, base_port: int, spawn=None, clock=time.monotonic):
        import urllib3
        self.n, self.pin, self.base_port, self.clock = workers, dict(pin or {}), base_port, clock
        self.spawn = spawn or self._spawn
        self.proc, self.ready, self.started, self.restarts = {}, {}, {}, defaultdict(int)
        self.forwarded, self.fallback, self.lock = defaultdict(int), defaultdict(int), threading.Lock()
        self.fwd_ms = defaultdict(float)      # 係 -> 渡して答えが返るまでの合計（係の中の時間＋渡す手間。入口から見た時間）
        self.fwd_live = defaultdict(lambda: [0, 0.0])   # 係 -> 本番（live）の要求だけの [回数, 合計 ms]。係の handler_ms.live と比べれば渡す手間が出る
        self.pool = {i: urllib3.HTTPConnectionPool("127.0.0.1", base_port + i, maxsize=128, block=False, retries=False) for i in range(1, workers + 1)}
        self.timeout = urllib3.Timeout(connect=0.5, read=240)

    def owner(self, chain: str) -> int:
        return shard_of(chain, self.n, self.pin)

    def _spawn(self, i: int):
        import subprocess
        env = {**os.environ, "QD_RELAY_SHARD": f"{i}/{self.n}", "QD_RELAY_SHARD_PORT": str(self.base_port + i)}
        return subprocess.Popen([sys.executable, "-m", "quantdesk.agentdesk.cli", "rpc", "serve"], env=env)

    def ping(self, i: int) -> bool:
        try:
            return self.pool[i].request("GET", "/ping", timeout=1.0, retries=False).status == 200
        except Exception:  # noqa: BLE001
            return False

    def tick(self):
        """係を起こす・落ちていたら起こし直す（5 秒は空ける）・答えるようになったら「起きた」にする。"""
        now = self.clock()
        for i in range(1, self.n + 1):
            p = self.proc.get(i)
            if p is None or p.poll() is not None:
                self.ready[i] = False
                if now - self.started.get(i, -1e18) >= 5:
                    if p is not None:
                        self.restarts[i] += 1
                    self.started[i] = now
                    try:
                        self.proc[i] = self.spawn(i)
                    except Exception as e:  # noqa: BLE001
                        print("shard spawn", i, str(e)[:160])
                continue
            ok = self.ping(i)
            if ok != self.ready.get(i):
                print(f"shard {i} {'ready' if ok else 'not answering'}")
            self.ready[i] = ok

    def watch(self):
        def loop():
            while True:
                try:
                    self.tick()
                except Exception as e:  # noqa: BLE001
                    print("shards", str(e)[:160])
                time.sleep(1)
        threading.Thread(target=loop, daemon=True, name="shards").start()

    def forward(self, chain: str, path: str, raw: bytes, headers) -> bytes | None:
        """担当の係に要求をそのまま渡し、答えの本文を返す。入口の担当・係が起きていない・失敗したときは None（入口が自分で処理する）。"""
        i = self.owner(chain)
        if i == 0 or not self.ready.get(i):
            if i:
                self.fallback[i] += 1
            return None
        h = {"Content-Type": "application/json"}
        for k in ("X-QD-Caller", "X-QD-Fresh", "X-QD-Race", "X-QD-Time-At", "X-QD-Fast", "X-QD-Hot", "X-QD-Head", "X-QD-Fan", "X-QD-Cut"):
            v = headers.get(k)
            if v:
                h[k] = v
        t0 = time.perf_counter()
        try:
            r = self.pool[i].urlopen("POST", path, body=raw, headers=h, timeout=self.timeout, retries=False)
            if r.status == 200:
                self.forwarded[i] += 1
                ms = (time.perf_counter() - t0) * 1000
                self.fwd_ms[i] += ms
                if path.startswith("/live/"):
                    f = self.fwd_live[i]
                    f[0] += 1
                    f[1] += ms
                return r.data
        except Exception:  # noqa: BLE001  係が落ちた・固まった：入口が自分で処理する（読み取りは同じ答え、送信は同じ署名済みの取引なので重ねても害が無い）
            pass
        self.fallback[i] += 1
        return None

    def stats(self) -> dict:
        """係ごとの GET / の答え（取れなければ入れない）と、渡した数。"""
        parts = {}
        for i in range(1, self.n + 1):
            if not self.ready.get(i):
                continue
            try:
                parts[i] = json.loads(self.pool[i].request("GET", "/", timeout=5.0, retries=False).data)
            except Exception:  # noqa: BLE001
                pass
        info = {str(i): {"ready": bool(self.ready.get(i)), "port": self.base_port + i, "restarts": self.restarts[i],
                         "forwarded": self.forwarded[i], "fallback": self.fallback[i],
                         "fwd_avg_ms": round(self.fwd_ms[i] / self.forwarded[i], 1) if self.forwarded[i] else None,
                         "fwd_live_n": self.fwd_live[i][0], "fwd_live_avg_ms": round(self.fwd_live[i][1] / self.fwd_live[i][0], 1) if self.fwd_live[i][0] else None,
                         "rss_mb": (parts.get(i) or {}).get("rss_mb"), "mem": (parts.get(i) or {}).get("mem"),
                         "pid": getattr(self.proc.get(i), "pid", None),
                         "cpu_sample": (parts.get(i) or {}).get("cpu_sample"), "handler_ms": (parts.get(i) or {}).get("handler_ms"),
                         "research_gate": (parts.get(i) or {}).get("research_gate"),
                         "chains_pinned": sorted(c for c, v in self.pin.items() if v == i)}
                for i in range(1, self.n + 1)}
        return parts, info


class RelayServer(ThreadingHTTPServer):
    # 12-18 07:15：既定の待ち行列は 5 本。bot が同時に何十本も問い合わせると、あふれた分が「Connection reset by peer」になり、
    # paper の単位で rpc_denied が 1 日数百回（fb_liq_aave2_polygon 796・fb_hold_comp2_sei 530 など）、本番でも約 4% 出ていた
    request_queue_size = 512
    daemon_threads = True
    gone = 0      # 答えを書く前に、相手（bot）が待ちきれずに切った数

    def handle_error(self, request, client_address):
        """12-31：相手が先に切っただけのものは、落ちた記録（Traceback）にしない。入れ直した直後の 90 秒に 21 件出て、本物のエラーと見分けられなかった。数は stats の client_gone。"""
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            type(self).gone += 1
            return
        super().handle_error(request, client_address)


def serve(cfg: dict):
    rc = cfg["rpc"]
    host, port = rc["listen"].split(":")
    workers = int(os.environ.get("QD_RELAY_WORKERS", rc.get("relay_workers", 0)) or 0)
    pin = rc.get("relay_pin") or {}
    me = os.environ.get("QD_RELAY_SHARD", "")            # 係として起こされたとき "番号/全体の数"
    shards = None
    if me:
        idx, workers = int(me.split("/")[0]), int(me.split("/")[1])
        host, port = "127.0.0.1", os.environ["QD_RELAY_SHARD_PORT"]
        router = build_router(cfg, mine=lambda c: shard_of(c, workers, pin) == idx)
        feeds = {}
        parent = os.getppid()

        def orphan():      # 入口のプロセスがいなくなったら、係も終わる
            while True:
                time.sleep(2)
                if os.getppid() != parent:
                    os._exit(0)
        threading.Thread(target=orphan, daemon=True, name="orphan").start()
    else:
        router = build_router(cfg)
        feeds = start_feeds(rc.get("pending_feeds"))   # 12-22：まだ入っていない取引の受け取り（pending_feed.py。読むだけ）
        if workers > 0:
            shards = Shards(workers, pin, int(port))
            shards.watch()
    if getattr(router, "send_doors", None):
        threading.Thread(target=keep_doors, args=(router, lambda c: shards is None or shards.owner(c) == 0), daemon=True, name="send-doors").start()
    gate = LaneGate(rc.get("research_max_rps", 0))
    start_cpu_sampler()

    class H(BaseHTTPRequestHandler):
        # 12-22（速さ）：接続を使い回す（前は 1 回ごとに接続とスレッドを作り直していた）。見出しと本文は 1 回で書き、
        # 小さな書き込みを待たせない（待たせると使い回しで約 40 ms 遅れることがある）。5 分使われない接続は閉じる
        protocol_version = "HTTP/1.1"
        wbufsize = -1
        disable_nagle_algorithm = True
        timeout = 300

        def parse_request(self):
            ok = fast_parse_request(self) if FAST_PARSE else None
            return super().parse_request() if ok is None else ok

        def do_POST(self):
            parts = self.path.strip("/").split("/")
            if len(parts) != 2 or parts[0] not in LANE_RANK:
                self.send_error(404, "use /<live|paper|research>/<chain>")
                return
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            if shards is not None and shards.owner(parts[1]) and not (b"qd_" in raw and _is_feed_method(raw)):
                out = shards.forward(parts[1], self.path, raw, self.headers)      # ほかの係の担当：読まずに渡す
                if out is not None:
                    self._reply(out)
                    return
            body = json.loads(raw)
            caller = (self.headers.get("X-QD-Caller") or "unknown")[:40]
            if not isinstance(body, dict) or not isinstance(body.get("method"), str):
                # 12-23 meta（P163）：まとめた要求（リスト）は受けない。前はここで落ちて、答えずに接続を切っていた
                router.callers[(caller, parts[0], "bad_request")] += 1
                self._reply(json.dumps({"jsonrpc": "2.0", "id": None, "error": {
                    "code": -32600, "message": "send one JSON-RPC object per request (batch is not supported)"}}).encode())
                return
            router.callers[(caller, parts[0], parts[1])] += 1
            fresh = self.headers.get("X-QD-Fresh") == "1"
            t0 = time.perf_counter()
            lane = effective_lane(parts[0], caller, str(body.get("method", "")))
            if body["method"] == "qd_warm":
                res = {"result": warm(router, parts[1], *(body.get("params") or [])[:1])} if parts[0] == "live" else {"error": {"code": -32601, "message": "live only"}}
            elif body["method"] == "qd_sendPrivate":
                res = send_private(parts[1], body.get("params") or []) if parts[0] == "live" else {"error": {"code": -32601, "message": "live only"}}
            elif str(body["method"]).startswith("qd_"):      # 中継が自分で答える（待ち時間は handler_ms に数えない）
                res = feed_answer(feeds, parts[1], body["method"], body.get("params", []))
            else:
                if lane == "research":
                    gate.enter()                 # 待たせた時間は handler_ms に含める（t0 の後）
                out_send = send_within(lane, cut_of(self.headers.get("X-QD-Cut")))
                res = None
                if lane == "live" and self.headers.get("X-QD-Race") == "1" and body["method"] in RACE_OK \
                        and ("pending" not in body.get("params", []) or body["method"] == "eth_getTransactionCount"):      # 確定前の状態は、正しく返す窓口（Flashblocks）だけに聞く
                    res = router.race(lane, parts[1], body["method"], body.get("params", []), out_send)
                    res = dict(res) if res is not None else None
                if res is None:
                    if parts[1] in HOT_CHAINS and lane == UNIT_LANE:
                        router.hot_now.on = self.headers.get("X-QD-Hot") == "1"      # 糸ごと。次の要求で必ず書き直す
                        if router.hot_now.on:
                            router.hot_seen[parts[1]] = router.clock()
                    res = router.call(lane, parts[1], body["method"], body.get("params", []), out_send, fresh=fresh, time_at=int(at) if (at := self.headers.get("X-QD-Time-At") or "").isdigit() else None,
                                      **({"head": h} if (h := head_of(self.headers.get("X-QD-Head"))) else {}),
                                      **({"hurry": True} if parts[1] in HURRY_CHAINS and self.headers.get("X-QD-Fast") == "1" else {}),
                                      **({"fan": int(k)} if len(k := self.headers.get("X-QD-Fan") or "") == 1 and k in "123456789" else {}))
                note_handler_ms(lane, (time.monotonic() - t0) * 1000, parts[1])
            if "_raw" in res and body.get("id", 1) == 1:
                out = res["_raw"]
            else:
                if "_raw" in res:
                    res = json.loads(res["_raw"])
                res["id"] = body.get("id", 1)
                out = json.dumps(res).encode()
            self._reply(out)

        def _reply(self, out):
            if FAST_PARSE:                       # 見出しは決まった 3 行だけ（日付・Server は bot が使っていない）。本文と 1 回で書く
                self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n%s\r\n"
                                 % (len(out), b"Connection: close\r\n" if self.close_connection else b"") + out)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def do_GET(self):
            if self.path == "/ping":
                self._reply(b'{"ok": true}')
                return
            st = {**router.stats(), "research_gate": gate.stats(), "pending_feeds": {c: f.stats() for c, f in feeds.items()}, "rss_mb": rss_mb(), "mem": mem_detail(), "client_gone": RelayServer.gone}
            if shards is not None:
                parts, info = shards.stats()
                st = merge_stats(st, parts, lambda c: shards.owner(c) == 0)
                st["shards"] = info
            self._reply(json.dumps(st, indent=1).encode())

        def log_message(self, *a):
            pass

    print(f"rpc relay on http://{host}:{port}/<lane>/<chain>  (GET / for stats)")
    RelayServer((host, int(port)), H).serve_forever()
