# ds_sonic_0c56_swap_impact（DeepSeek 作り手、2026-12-15 08:52 JST、new_unit）

## なぜ
判定役の指示どおり、sonic の確認済み稼ぎ手 0x0c56d614（plausible・45 件・+1.75 ドル）の swap（0xe4ba0871 の selector 0xc67fe489、USDC.e→wS）が薄いプールに作る価格の歪みを、実測の準備金と約定価格から測る。既存の ds_sonic_0c56_copy_swap は eth_getLogs の失敗で opportunities 0 のままなので、Transfer ログ（from=earner）を主経路にし、失敗時はブロック走査に落として同じ 1 回の swap から戻し（バックラン）の推定純益を出す。

## まねる相手（根拠）
notes/earners/sonic-0x0c56d614.md — address 0x0c56d61464c626d57f5360c865c7bd1edcd09aa3、呼び出し先 0xe4ba08712c404042b8eefc3fdf3b603c977500df、関数 selector 0xc67fe489（swap）／0xf59a7099、USDC.e 0x29219dd4 → wS 0x039e2fb6、証拠 tx 0xde8c557ccb4e88bd6c0f60615d0af4eb897a8d964cbdadca3bd30adf795e7021 ほか。u_earner_follow の判定 plausible（45 件・+1.75 USD・プラス 48.9%）。型は notes/sources/nomipoyo.md の thin-pool-backrun（試験中、バックランのみ）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "head": 84095114, "mode": "getlogs", "earner_txs": 0, "priced": false, "ws_usd": null, "latest_details": []}

```

# ds_sonic_0c56_swap_impact（sonic 0x0c56d614 の swap が作る歪みの計測）

## 仮説
sonic の稼ぎ手 0x0c56d61464c626d57f5360c865c7bd1edcd09aa3（u_earner_follow: plausible・45 件・+1.75 USD・プラス 48.9%）は、0xe4ba08712c404042b8eefc3fdf3b603c977500df に selector 0xc67fe489 の swap を送り、USDC.e(0x29219dd4) を払って wS(0x039e2fb6) を受け取る（notes/earners/sonic-0x0c56d614.md）。この 1 回の swap が薄い USDC.e/wS プールの価格を歪ませ、直後に逆方向（wS→USDC.e）で戻す余地が残るなら、notes/sources/nomipoyo.md の thin-pool-backrun 型（試験中・バックランのみ、フロントラン/サンドイッチはしない）の機会になる。

## 測り方
- 中継 paper/sonic だけを読む（X-QD-Caller: ds_sonic_0c56_swap_impact）。
- earner の USDC.e Transfer（from=earner）を eth_getLogs で直近 600 ブロックから拾う。getLogs が失敗したら 60 ブロックのブロック走査（to=0xe4ba0871 かつ selector 0xc67fe489/0xf59a7099、または from=earner）に落とす（ds_sonic_0c56_copy_swap が getLogs で失敗していたため）。
- receipt の Transfer から送信者の USDC.e / wS の正味増減を出し、約定価格 p_exec（USDC per wS）を計算。
- 同じ receipt が触ったプールのうち V2 系 getReserves が返り token0/token1 が USDC.e と wS の組のものの準備金 (a, b) を読み、取引直後の限界価格 p_post = a/b を取る。
- 定積プールでは約定価格 ≒ sqrt(取引前 × 取引後) なので、取引前の価格 p_fair = p_exec^2 / p_post を逆算し、歪み率 = p_post/p_fair − 1 を得る。
- 戻しの最適量 x* = (sqrt(a·k·b/p_fair) − b)/k（k=1−0.3%）で純益を計算し、プール手数料 0.3%、flashloan 手数料 5bps、ガス（150,000 gas 以上 × effectiveGasPrice × wS 価格）を引く。
- 推定は「取引直後のプール準備金 × 実行価格」からの近似で単一プール経由を仮定する。当方アドレスの eth_call ではないので 1A の判定には使わない（型が生きているかの測定）。

## 見込み
45 件の中央値は −0.002 USD、プラスは 48.9% なので、大半は歪みが往復手数料＋ガスに負けると見込む。正の機会が出るなら、その歪み率（distortion_pct）とプール規模（pool_usdc_usd）がしきい値になる。出なければ、この稼ぎ手の swap は薄いプールを動かしておらず、まねる価値なしと記録する。

## 前後で比べる指標
- 前：ds_sonic_0c56_copy_swap は getlogs_failed で opportunities 0・errors 1（1 run）。
- 後：ds_sonic_0c56_swap_impact の opportunities / positive / est_net_usd / errors / earner_txs。
- 良い印：24 時間で opportunities ≥ 3 かつ positive ≥ 1（est_net_usd > 0）。
- 悪い印：24 時間で opportunities 0、または全件 backrun_net_usd ≤ 0。

## 注意
- 送信・署名・割り込みはしない（paper の読み取りのみ）。「大口の後」のバックランであり、禁止されたフロントラン・サンドイッチではない。
- 清算系の単位ではない（DS の方針どおり作らない）。
