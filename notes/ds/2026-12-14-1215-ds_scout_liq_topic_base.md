# ds_scout_liq_topic_base（DeepSeek 作り手、2026-12-14 12:15 JST、new_scout）

## なぜ
Base の清算は Aave・Morpho・Comet をアドレス指定で見る scout ばかりで、Moonwell・Silo・Fluid など未登録市場の清算者が抜けている。keccak で作った topic0 でアドレス非依存に getLogs を引けば、既知プロトコルに縛られず「繰り返し利益を出している清算者」を拾え、次の paper 単位の根拠にできる。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に記載。既存ノートの記録: notes/earners/mode-0x96fc3ca1.md（Aave 系フォークの清算を 24h に 20 回、呼び出し先 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8 の LiquidationCall）、notes/earners/linea-0xffffc97b.md（同一 tx 内の複数 Swap）。どちらも scout の未確認値なので、本 scout は topic0 と receipt の実測で確かめ直す。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "error_detail": [], "earners": [], "scanned": {"base": {"from": 70137876, "to": 70138875, "chunks": 1, "events": 0, "sampled_tx": 0, "block_time_sec": 0.2, "factor": 50.0, "unpriced_tokens": 0, "calls_ok": 4}}, "eth_usd": 1476.63, "sec": 0.75, "note": "Base \u306e\u6e05\u7b97\u30a4\u30d9\u30f3\u30c8(LiquidationCall/LiquidateBorrow/Liquidate/AbsorbDebt)\u3092 topic0 \u3067\u30a2\u30c9\u30ec\u30b9\u975e\u4f9d\u5b58\u306b\u8d70\u6

```

# ds_scout_liq_topic_base（Base・topic0 全走査の清算 scout）

## 仮説
- Base の清算者のうち、Aave v3 Pool・Morpho Blue・Comet だけが既存 scout の対象になっている。Moonwell・Silo・Fluid・Extra などアドレスを登録していない市場の清算者は、アドレス指定の getLogs では永久に見つからない。
- 清算イベントの topic0 は keccak で自分で作れる（Crypto.Hash は許可済み）。address を与えず topic0 だけで getLogs を引けば、未知のプロトコルの清算も拾える。
- 清算は自分で手法を発明する余地がなく「実在の清算者をまねる」対象そのもの。ここで見つけたアドレスと関数が、次の paper 単位（liq 系）の earner_evidence になる。

## 測定方法（実際の値だけ）
- 走査：research レーンで Base の直近 1,000 ブロック×2 チャンク（Base は中継の上限 1,000 ブロックに合わせる）。topic0 は Aave 系 `LiquidationCall(address,address,address,uint256,uint256,address,bool)`、Compound 系 `LiquidateBorrow(address,address,uint256,address,uint256)`、Morpho Blue `Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)`、Comet `AbsorbDebt(address,address,uint256,uint256)`。
- 利益：
  - Aave 型はイベントの `liquidatedCollateralAmount`×api.llama.fi 価格 − `debtToCover`×同価格 − 実測ガス。aToken の価格が引けない場合でも正しく出る。
  - それ以外は receipt の ERC20 Transfer を送信者と呼び出し先の契約について純増し、llama 価格で評価 − 実測ガス（gasUsed×effectiveGasPrice×ETH 価格、ETH は Base の WETH 価格で代用）。
  - 価格の取れないトークンは 0 と数え、`unpriced_tokens` に件数を出す（下限）。
- 24h 換算：観測ブロック幅×実測ブロック秒（先頭と head の timestamp から算出）で外挿。上限 50 倍。サンプルは最大 8 tx なので件数・利益とも下限。
- 速さ勝負：清算は同一ブロック内で競合するが、本 scout は勝敗を観測しないので `speed_race: unknown`。勝率を測るのは paper 単位（race/detect_block/winner_block）の仕事。

## 結論の見込み
- 清算者の送信者の多くは bot の EOA。1 日 20〜200 回の清算を回しているアドレスが出れば、その `contract` が呼び出し先の清算関数（Aave v3 なら `liquidationCall`）で、手口の分解がそのまま paper 単位の設計になる。
- Base はガスが 1 セント未満なので、1 回の清算利益が 0.1 ドルでも黒字になりうる。全件マイナスなら「清算者の取り分＜ガス」＝この市場は狙わない、と判断できる。

## 前後で比べる指標（manifest と同じ）
- earners 件数（前回→今回）
- est_profit_usd_24h の中央値（前回→今回）
- errors 件数と error_detail の中身（address 無し getLogs が拒まれていないか）
- 1 step の所要秒（sec）

## 注意
- 送信・署名・鍵・ファイル操作はしない。読むのは中継の research レーンと api.llama.fi だけ。
- 出てくる数字は scout の未確認値。Opus の判定で実額を確かめるまで、そのまま paper 単位の根拠にしない。
- 既存 scout との重なり：Aave/Compound/Morpho/Comet の「アドレス既知」の分は重複するが、アドレス非依存の走査で見つかる未知プロトコル分が新しい。重なりが邪魔なら次の回で topic を絞る。

