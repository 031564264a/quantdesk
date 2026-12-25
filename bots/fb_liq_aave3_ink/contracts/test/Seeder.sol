// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_aave3_ink.py が anvil に置く。本物の Uniswap v4 の PoolManager にプールを作り、流動性を入れるだけ（本番では使わない）。
struct PoolKey { address currency0; address currency1; uint24 fee; int24 tickSpacing; address hooks; }
struct ModifyLiquidityParams { int24 tickLower; int24 tickUpper; int256 liquidityDelta; bytes32 salt; }

interface IManager {
    function initialize(PoolKey memory key, uint160 sqrtPriceX96) external returns (int24);
    function unlock(bytes calldata data) external returns (bytes memory);
    function modifyLiquidity(PoolKey memory key, ModifyLiquidityParams memory p, bytes calldata hookData) external returns (int256, int256);
    function sync(address currency) external;
    function settle() external payable returns (uint256);
}

interface IToken { function transfer(address, uint256) external returns (bool); }

contract Seeder {
    IManager immutable m;
    constructor(address m_) { m = IManager(m_); }

    function seed(address a, address b, uint160 sqrtP, int256 liq, int24 lo, int24 hi) external {
        PoolKey memory k = PoolKey(a, b, 3000, 60, address(0));
        m.initialize(k, sqrtP);
        m.unlock(abi.encode(k, liq, lo, hi));
    }

    function unlockCallback(bytes calldata d) external returns (bytes memory) {
        require(msg.sender == address(m), "m");
        (PoolKey memory k, int256 liq, int24 lo, int24 hi) = abi.decode(d, (PoolKey, int256, int24, int24));
        (int256 delta,) = m.modifyLiquidity(k, ModifyLiquidityParams(lo, hi, liq, 0), "");
        _pay(k.currency0, int128(delta >> 128));
        _pay(k.currency1, int128(delta));
        return "";
    }

    function _pay(address t, int128 owed) private {
        if (owed >= 0) return;
        m.sync(t);
        IToken(t).transfer(address(m), uint256(uint128(-owed)));
        m.settle();
    }
}
