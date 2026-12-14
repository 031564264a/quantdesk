# ds_scout_l2_liq_aave（DeepSeek 作り手、2026-12-14 09:31 JST、fix_unit）

## なぜ
判定役 Opus の latest.md（08:20）が #3 で「ds_scout_l2_liq_aave の state.json 書き込みをやめ、runner の state へ」と fix を指示している。判定は builder のプロンプトより優先すると明記されており、新規 scout も禁止されているため、この回は指示された fix を1つ確実に直す。

## まねる相手（根拠）
fix_unit のため earners 根拠の代わりに notes/judge/latest.md（Opus・2026-12-14 08:20）の #3 を根拠にする。元の根拠は Aave v3 Pool の LiquidationCall イベント（arbitrum/base/optimism/polygon の 0x794a61…/0xA238Dd…）で、これを research レーンで読む。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "scanned": {"arbitrum": {"from": 533086467, "to": 533087366, "logs": 0, "liq": 0}, "base": {"from": 70088876, "to": 70089475, "logs": 0, "liq": 0}, "optimism": {"from": 160804147, "to": 160804746, "logs": 0, "liq": 0}, "polygon": {"from": 99001236, "to": 99001835, "logs": 0, "liq": 0}}, "unvalued": 0, "note": "est \u306f\u6e05\u7b97\u62c5\u4fdd\u984d\u00d7coins.llama.fi \u4fa1\u683c\u00d7(1\u2212\u58f2\u5374\u624

```

# ds_scout_l2_liq_aave の fix（2026-12-14 09:15 JST 付近）

## なぜ新規でなく fix か
判定役 Opus の latest.md（08:20）が #1 で「新しい scout を作らない（判定 latest.md が止めている間は builder のプロンプトより優先）」、#3 で「ds_scout_l2_liq_aave の state.json 書き込みをやめ、runner の state へ」と明記。ルール「毎回、判定を読み fix とされた bot から直す」に従い、新規 scout は作らず指示された fix を1つ行う。

## 変更内容
- 自前フォルダへの state.json 書き込みを削除（PermissionError の原因）。runner が渡す `state` dict だけに保存する。
- getLogs を 300 ブロックずつ分割。チェーンごとの WINDOW（arbitrum 900 / base・optimism・polygon 600）で、上限やレート制限に当たりにくくした。
- LiquidationCall を ABI で厳密にデコード（collateralAsset/debtAsset/user は indexed、data の word2 が liquidator）。bond は整数で厳密化。
- 利益＝清算担保額×coins.llama.fi 価格×(1−売却手数料)−返済額×価格−実測ガス。担保・借入の価格が取れない清算は unvalued に分離し、利益は下限として扱う。
- 同一 tx を state.tx_seen で二重計上しない。1 tx 20,000 ドル超は suspect として捨てる。

## 仮説・測定
- 仮説：L2 の Aave 清算は数時間に 1 件。liquidator は同一アドレスが繰り返す。実測利益がガス代を上回る address が earners に出る。
- 測定：errors / analyzed / unvalued / earners 件数を毎回 latest に出す。count_24h と est は state の 24h 実測（初回は下限）。
- 結論の見込み：earners が 24h で同一アドレス 2 回以上＋est がガス代の 3 倍超なら、そのアドレスを清算 bot の「まねる根拠」候補にする（Opus が実額を確認してから）。出なければ L2 清算は競争過多と判断。

## 前後で比べる指標
- errors：前 4 → 0 を目標
- analyzed：前 0 前後 → 3 回連続で >0
- earners 件数：前 0〜1 → 2 件以上（同一アドレスの再出現を含む）

