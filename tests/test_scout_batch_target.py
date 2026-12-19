import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("sbt", os.path.join(HERE, "..", "tools", "scout_batch_target.py"))
sbt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sbt)

S, C, X = "0x" + "a" * 40, "0x" + "c" * 40, "0x" + "e" * 40
U, W = "0x" + "1" * 40, "0x" + "2" * 40


def tx(net, status=1, h="0x1"):
    return {"tx": h, "status": status, "from": S, "to": C, "erc20_net": net}


def test_shape():
    assert sbt.shape(tx({C: {U: "5", W: "-1"}, X: {U: "-5", W: "1"}}))[0] == "inventory_swap"
    assert sbt.shape(tx({S: {U: "5", W: "-1"}}))[0] == "sender_swap"
    assert sbt.shape(tx({C: {U: "5"}}))[0] == "gain"
    assert sbt.shape(tx({S: {U: "-5"}}))[0] == "pay"
    assert sbt.shape(tx({X: {U: "5"}}))[0] == "flat"
    assert sbt.shape(tx({}, status=0))[0] == "fail"


def test_verdict():
    assert sbt.verdict({"inventory_swap": 3, "pay": 1}).startswith("まねない（在庫")
    assert sbt.verdict({"sender_swap": 2}).startswith("まねない（利用者")
    assert sbt.verdict({"gain": 2, "fail": 5}).startswith("深掘り候補")
    assert sbt.verdict({"gain": 1}).startswith("保留")
    assert sbt.verdict({"gain": 1, "pay": 1}) == "保留"


def test_waiting_targets_and_collect():
    table = "| 判定 | チェーン | 送り主 | 呼び出し先 |\n|---|---|---|---|\n" \
            "| 答え待ち | base | 0xaaaaaaaa | 0xcccccccc | 3 |\n| まねない | base | 0xbbbbbbbb | 0xcccccccc | 3 |\n" \
            "| 答え待ち | base | 0xdddddddd |  | 1 |\n"
    t = sbt.waiting_targets(table)
    assert dict(t) == {("base", "0xcccccccc"): ["0xaaaaaaaa"]}
    answers = [("a", {"chain": "base", "txs": [tx({C: {U: "5", W: "-1"}}), {"tx": "0x2", "error": "not found"}]}),
               ("b", {"chain": "polygon", "txs": [tx({}, h="0x3")]})]
    f = sbt.collect(t, answers)
    assert list(f[("base", "0xcccccccc")]["txs"]) == ["0x1"]
