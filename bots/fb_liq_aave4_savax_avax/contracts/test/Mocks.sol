// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_aave4_savax_avax.py が anvil に置く、Aave V4 の Spoke・貸し手・プールのまね（本番では使わない）。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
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

/// Spoke のまね（オラクルも兼ねる）。資産は番号で指す。取り分 1%。返せるのは借入の全額まで。
contract MockSpoke {
    error HealthFactorNotBelowThreshold();

    struct R {
        address token;
        uint256 dec;
        uint256 price;
    }

    R[] public rs;
    mapping(uint256 => mapping(address => uint256)) public supplied;
    mapping(uint256 => mapping(address => uint256)) public debtOf;
    mapping(address => bool) public unhealthy;

    function add(address token, uint256 dec, uint256 price) external {
        rs.push(R(token, dec, price));
    }

    function set(address u, uint256 c, uint256 camt, uint256 d, uint256 damt, bool bad) external {
        supplied[c][u] = camt;
        debtOf[d][u] = damt;
        unhealthy[u] = bad;
    }

    function getReserveCount() external view returns (uint256) {
        return rs.length;
    }

    function ORACLE() external view returns (address) {
        return address(this);
    }

    function getReserve(uint256 i) external view returns (address, address, uint256, uint256, uint256, uint256, uint256) {
        return (rs[i].token, address(this), i, rs[i].dec, 0, 12, 0);
    }

    function getReservePrice(uint256 i) external view returns (uint256) {
        return rs[i].price;
    }

    function getUserReserveStatus(uint256 i, address u) external view returns (bool, bool) {
        return (supplied[i][u] > 0, debtOf[i][u] > 0);
    }

    function getUserSuppliedAssets(uint256 i, address u) external view returns (uint256) {
        return supplied[i][u];
    }

    function getUserTotalDebt(uint256 i, address u) external view returns (uint256) {
        return debtOf[i][u];
    }

    function getUserAccountData(address u) external view returns (uint256, uint256, uint256, uint256, uint256, uint256, uint256) {
        uint256 d;
        for (uint256 i; i < rs.length; i++) d += debtOf[i][u] * rs[i].price * 1e45 / 10 ** rs[i].dec;
        return (0, 0, unhealthy[u] ? 0.995e18 : 1.5e18, 0, d, 1, 1);
    }

    function liquidationCall(uint256 c, uint256 d, address u, uint256 amount, bool receiveShares) external {
        if (!unhealthy[u]) revert HealthFactorNotBelowThreshold();
        require(!receiveShares, "shares");
        uint256 pay = amount > debtOf[d][u] ? debtOf[d][u] : amount;
        uint256 seize = pay * rs[d].price * 10 ** rs[c].dec * 101 / (rs[c].price * 10 ** rs[d].dec * 100);
        debtOf[d][u] -= pay;
        supplied[c][u] -= seize;
        Token(rs[d].token).transferFrom(msg.sender, address(this), pay);
        Token(rs[c].token).transfer(msg.sender, seize);
    }
}

interface IFlashSimple {
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params) external returns (bool);
}

/// Aave v3 の flashLoanSimple のまね（手数料 0.05%）
contract MockLender {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16) external {
        uint256 premium = amount * 5 / 10000;
        Token(asset).transfer(receiver, amount);
        require(IFlashSimple(receiver).executeOperation(asset, amount, premium, msg.sender, params), "cb");
        Token(asset).transferFrom(receiver, address(this), amount + premium);
    }

    /// 他人が始めたフラッシュローンのまね（initiator が違う）
    function poke(address receiver, address asset) external {
        IFlashSimple(receiver).executeOperation(asset, 1, 0, msg.sender, "");
    }
}

interface ICLCb {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性プールのまね：coll 1e18 個 = rate 個の debt で替える（coll → debt だけ）。
contract MockCLPool {
    address public coll;
    address public debt;
    uint256 public rate;
    bool public algebra; // 呼び戻しの名前が algebraSwapCallback のプール

    constructor(address c, address d, uint256 r, bool alg) {
        (coll, debt, rate, algebra) = (c, d, r, alg);
    }

    function swap(address to, bool zeroForOne, int256 amt, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(zeroForOne == (coll < debt), "dir");
        uint256 out = uint256(amt) * rate / 1e18;
        Token(debt).transfer(to, out);
        (a0, a1) = zeroForOne ? (amt, -int256(out)) : (-int256(out), amt);
        uint256 b = Token(coll).balanceOf(address(this));
        if (algebra) ICLCb(msg.sender).algebraSwapCallback(a0, a1, data);
        else ICLCb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(coll).balanceOf(address(this)) >= b + uint256(amt), "IIA");
    }
}

/// まとめ読み（本物の Multicall3 の tryAggregate と同じ形）
contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool, Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
