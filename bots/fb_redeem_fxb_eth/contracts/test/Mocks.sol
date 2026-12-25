// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。tests/test_fb_redeem_fxb_eth.py が anvil の、設定に書いてある実際の番地に置く。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public totalSupply;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
        totalSupply += a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

// 満期つきの券：満期の後だけ、burn で同じ枚数の FRAX を渡す（券の契約が持つ FRAX から）
contract Bond {
    error NotRedeemable();

    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public totalSupply;
    address public frax;
    uint256 public MATURITY_TIMESTAMP;

    function init(address f, uint256 m) external {
        frax = f;
        MATURITY_TIMESTAMP = m;
    }

    function isRedeemable() public view returns (bool) {
        return block.timestamp >= MATURITY_TIMESTAMP;
    }

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
        totalSupply += a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function burn(address to, uint256 a) external {
        if (!isRedeemable()) revert NotRedeemable();
        balanceOf[msg.sender] -= a;
        totalSupply -= a;
        Token(frax).transfer(to, a);
    }
}

// Curve の池のまね：coin i を売ると、入る額 × num[i] / den[i] の相手のトークンを、池の持ち分から出す
contract Pool {
    address[2] public coins;
    uint256[2] public num;
    uint256[2] public den;

    function set(address a, address b, uint256 n0, uint256 d0, uint256 n1, uint256 d1) external {
        coins = [a, b];
        num = [n0, n1];
        den = [d0, d1];
    }

    function balances(uint256 k) external view returns (uint256) {
        return Token(coins[k]).balanceOf(address(this));
    }

    function get_dy(int128 i, int128 j, uint256 dx) public view returns (uint256) {
        require((i == 0 || i == 1) && j == 1 - i, "bad index");
        uint256 k = uint256(uint128(i));
        return dx * num[k] / den[k];
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256 minOut) external returns (uint256 out) {
        out = get_dy(i, j, dx);
        require(out >= minOut, "slippage");
        Token(coins[uint256(uint128(i))]).transferFrom(msg.sender, address(this), dx);
        Token(coins[uint256(uint128(j))]).transfer(msg.sender, out);
    }
}

interface IFlashBack {
    function uniswapV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external;

    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
}

// Uniswap v3 の池のうち、flash と値段の読み取りだけ。範囲内の流動性が 0 なら "L" で断る（本物と同じ）
contract V3 {
    address public token0;
    uint128 public liquidity;
    uint24 public fee;
    uint160 public sqrtP;

    function set(address t0, uint128 l, uint24 f, uint160 s) external {
        token0 = t0;
        liquidity = l;
        fee = f;
        sqrtP = s;
    }

    function token1() external pure returns (address) {
        return address(0);
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) {
        return (sqrtP, 0, 0, 0, 0, 0, true);
    }

    function flash(address to, uint256 a0, uint256 a1, bytes calldata data) external {
        require(liquidity > 0, "L");
        require(a1 == 0, "token1");
        uint256 f0 = (a0 * fee + 999_999) / 1_000_000;
        uint256 b = Token(token0).balanceOf(address(this));
        Token(token0).transfer(to, a0);
        IFlashBack(msg.sender).uniswapV3FlashCallback(f0, 0, data);
        require(Token(token0).balanceOf(address(this)) >= b + f0, "F0");
    }
}

// Morpho Blue のうち、flashLoan だけ（手数料なし。呼び返しの後に承認された分を引き取る）
contract Morpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Token(token).transfer(msg.sender, assets);
        IFlashBack(msg.sender).onMorphoFlashLoan(assets, data);
        Token(token).transferFrom(msg.sender, address(this), assets);
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool, Call[] calldata calls) external returns (Result[] memory out) {
        out = new Result[](calls.length);
        for (uint256 i; i < calls.length; ++i) (out[i].success, out[i].returnData) = calls[i].target.call(calls[i].callData);
    }
}
