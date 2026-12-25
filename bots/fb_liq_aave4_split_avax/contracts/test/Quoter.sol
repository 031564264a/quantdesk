// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// 試算だけに使う読み取りの道具（state override で置く。チェーンには置かない）
interface IP { function swap(address,bool,int256,uint160,bytes calldata) external returns (int256,int256); }
interface IL { function getSwapOut(uint128,bool) external view returns (uint128,uint128,uint128); }
interface IB { function balanceOf(address) external view returns (uint256); }
contract Quoter {
    error Q(uint256 paid, uint256 got);
    error Bal(uint256 amount);
    uint256 constant CAP = 1_500_000;      // 浅い池に大きい量を聞くと、空の段を延々と進んでガスを使い切る。1 件ずつ上限を付ける
    // v3 型の池：amt を売ると (実際に払う量, 受け取る量)。呼び返しで取り消すので状態は動かない
    function quote(address pool, bool z, uint256 amt) external returns (uint256 paid, uint256 got) {
        try IP(pool).swap{gas: CAP}(address(this), z, int256(amt), z ? 4295128740 : 1461446703485210103287273052203988822378723970341, "") {} catch (bytes memory r) {
            if (r.length == 68 && bytes4(r) == Q.selector) assembly { paid := mload(add(r, 36)) got := mload(add(r, 68)) }
        }
    }
    // LFJ の Liquidity Book：(売れた量, 受け取る量)
    function quoteLB(address pool, bool forY, uint256 amt) external view returns (uint256 paid, uint256 got) {
        try IL(pool).getSwapOut{gas: CAP}(uint128(amt), forY) returns (uint128 left, uint128 out, uint128) { (paid, got) = (amt - left, out); } catch {}
    }
    // 共有の契約の手順の最後に呼ぶ：呼んだ人の残高を取り消しの中身で返す
    function balanceOut(address token) external view { revert Bal(IB(token).balanceOf(msg.sender)); }
    fallback() external {
        (int256 a, int256 b) = abi.decode(msg.data[4:68], (int256, int256));
        a > 0 ? _q(a, b) : _q(b, a);
    }
    function _q(int256 p, int256 g) private pure { revert Q(uint256(p), uint256(-g)); }
}
