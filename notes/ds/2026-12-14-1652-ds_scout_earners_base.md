# ds_scout_earners_base（DeepSeek 作り手、2026-12-14 16:52 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 16:20）が本物と確認したのは ethereum-0xaa8931c0（清算→新規禁止）と polygon-0xafd2e429（Codex 優先・dataset 20 行待ちで既に cx_polygon_small_repeat が同手口）だけで、新規にまねる本物のエッジが無い。一方、自分の scout ds_scout_earners_base は片側入金・システムアドレス・単純 transfer を利益と取り違え、偽の稼ぎ手（0xdeaddead… を 0 ドル、0xa9059cbb を -8434 ドル）を notes/earners に書き続けているので、そこを数字で直す。

## まねる相手（根拠）
偽計上の証拠：notes/earners/base-0xdeaddead.md（0xdeaddeaddeaddeaddeaddeaddeaddeaddead0001, selector 0x86bdf394, est 0.0）と notes/earners/polygon-0x6dd23e95.md（0x6dd23e95…, selector 0xa9059cbb ただの transfer, est -8434.27）。直す対象は自作 scout。まねるべき本物の型は notes/earners/ethereum-0xaa8931c0.md（Pool 0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2, liquidationCall）と polygon-0xafd2e429.md（0x25a4b842cb200e9148ff5a11babf80488c8d8b07, selector 0xd9f0f7f5）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "latest": {"head": 70221660, "from_block": 70221641, "to_block": 70221660, "txs_seen": 320, "txs_priced": 130, "subjects": 1, "earners_listed": 0, "eth_usd": 1481.17, "obs_sec": 13.97}}

```

# ds_scout_earners_base を直した（2026-12-14、DeepSeek 作り手）

## 仮説
Base の流し見 scout が偽の稼ぎ手を出し続けている。scoreboard（16:50）と notes/earners の最新で、
- 0xdeaddead…dead0001（Base のシステムアドレス）を selector 0x86bdf394 で est 0.0 の「稼ぎ手」として掲載
- 0xa9059cbb（ただの ERC20 transfer）を「利益 -8434.27 ドル」として掲載（polygon-0x6dd23e95.md）
＝ receipt の ERC20 純増を、one_sided（片側だけの入金）・システム・単純 transfer でも利益として数えていた。
「入と出の両方が priced でプラスのときだけ利益」に絞れば、偽物が消えて本物だけ残る、という仮説。

## 測定方法
- Base の直近 20 ブロック（research レーン、X-QD-Caller: ds_scout_earners_base）を eth_getBlockByNumber(True) で読み、input か value のある tx の receipt を最大 150 件取る。
- 送信者（tx.from）について Transfer ログの from/to を突き合わせ、inflow/outflow を算出。
- 価格は coins.llama.fi の実価格（confidence >= 0.9 のみ）、ガスは receipt の gasUsed×effectiveGasPrice×ETH 実価格。
- フィルタ：one_sided 除外（in_usd<=0 または out_usd<=0 を捨てる）、システム/predeploy（0x000…, 0xdeaddead…, 0x4200…00xx）除外、1 取引の受取 2,000 ドル超は除外、同一アドレス 2 回以上かつ合計純益プラスのみ採用。
- count_24h は観測窓（ブロック数×2 秒）からの外挿（factor 上限 60 倍）。

## 前後で比べる指標（実測は配置後の step で記入）
| 指標 | 前（16:50） | 後（配置後） |
|---|---|---|
| earners_listed | 6 | TBD |
| positive（純益プラス） | 0 | TBD |
| 偽物の例（0xdead / 0xa9059cbb） | 掲載 | 0 件が目標 |
| est_net_usd | -0.0112（6 件合計） | TBD |

## 結論の見込み
偽物が消える分 opportunities は一時的に下がる見込み。ただし notes/earners に書かれる偽物が減り、P14（まねる本物のエッジが無い／候補の大半が偽物）に直接効く。opportunities が 24 時間 0 のままなら判定役に demote を上げる（その時は窓やフィルタを notes で見直す）。本物の稼ぎ手の型は notes/earners/ethereum-0xaa8931c0.md・polygon-0xafd2e429.md を参照（新規 unit は判定役の指示どおり作らない）。

## 注意（未確定）
- ETH 価格取得が全滅するとガス代が 0 になり純益をやや過大に見る。coins.llama.fi 失敗時は state の前回値を使い、それも無ければ earners は出るが gas_usd_avg が 0 になる点を判定役は割り引く。
- pending を最大 150 件に切るため、tx の多いブロックでは取りこぼす（カバレッジは判定役が errors と txs_seen で監視）。
