// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_aave4_op.py が anvil に置く、Aave V4 の Spoke・貸し手・売り場のまね（本番では使わない）。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint8 public decimals;

    constructor(uint8 d) {
        decimals = d;
    }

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

    // WETH の役
    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }

    function withdraw(uint256 a) external {
        balanceOf[msg.sender] -= a;
        (bool ok,) = msg.sender.call{value: a}("");
        require(ok);
    }

    receive() external payable {}
}

/// Spoke とオラクルのまね。番号でトークンを指す。取り分は 10%。
contract MockSpoke {
    struct Reserve {
        address underlying;
        address hub;
        uint256 assetId;
        uint256 decimals;
        uint256 collateralRisk;
        uint256 flags;
        uint256 dynamicConfigKey;
    }

    Reserve[] private rs;
    uint256[] public price; // 8 桁
    mapping(uint256 => mapping(address => uint256)) public getUserTotalDebt;
    mapping(uint256 => mapping(address => uint256)) public getUserSuppliedAssets;
    mapping(address => uint256) public hf;

    error HealthFactorNotBelowThreshold();
    error MustNotLeaveDust();

    function addReserve(address t, uint256 dec, uint256 p) external {
        rs.push(Reserve(t, address(this), rs.length, dec, 0, 8, 0));
        price.push(p);
    }

    function setUser(address u, uint256 cid, uint256 c, uint256 did, uint256 d, uint256 h) external {
        getUserSuppliedAssets[cid][u] = c;
        getUserTotalDebt[did][u] = d;
        hf[u] = h;
    }

    function getReserveCount() external view returns (uint256) {
        return rs.length;
    }

    function getReserve(uint256 i) external view returns (Reserve memory) {
        return rs[i];
    }

    function ORACLE() external view returns (address) {
        return address(this);
    }

    function getReservePrice(uint256 i) external view returns (uint256) {
        return price[i];
    }

    function getUserReserveStatus(uint256 i, address u) external view returns (bool, bool) {
        return (getUserSuppliedAssets[i][u] > 0, getUserTotalDebt[i][u] > 0);
    }

    function getUserAccountData(address u) external view returns (uint256, uint256, uint256, uint256, uint256, uint256, uint256) {
        uint256 d;
        for (uint256 i; i < rs.length; i++) d += getUserTotalDebt[i][u] * price[i] * 1e18 / 10 ** rs[i].decimals;
        return (0, 0.75e18, hf[u], d * 11 / 10, d * 1e27, 1, 1);
    }

    function liquidationCall(uint256 cid, uint256 did, address u, uint256 pay, bool) external {
        if (hf[u] >= 1e18) revert HealthFactorNotBelowThreshold();
        uint256 owed = getUserTotalDebt[did][u];
        if (pay > owed) pay = owed;
        uint256 left = (owed - pay) * price[did] / 10 ** rs[did].decimals;
        if (left > 0 && left < 1000e8) revert MustNotLeaveDust();
        Token(payable(rs[did].underlying)).transferFrom(msg.sender, address(this), pay);
        uint256 out = pay * price[did] * 10 ** rs[cid].decimals * 11 / (price[cid] * 10 ** rs[did].decimals * 10);
        getUserTotalDebt[did][u] = owed - pay;
        getUserSuppliedAssets[cid][u] -= out;
        Token(payable(rs[cid].underlying)).transfer(msg.sender, out);
    }
}

interface ICb {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params) external returns (bool);
    function unlockCallback(bytes calldata data) external returns (bytes memory);
    function uniswapV3SwapCallback(int256 a, int256 b, bytes calldata d) external;
}

contract MockMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Token(payable(token)).transfer(msg.sender, assets);
        ICb(msg.sender).onMorphoFlashLoan(assets, data);
        Token(payable(token)).transferFrom(msg.sender, address(this), assets);
    }

    // 自分が始めていない呼び戻し
    function poke(address to, bytes calldata data) external {
        ICb(to).onMorphoFlashLoan(1, data);
    }
}

contract MockAave {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16) external {
        uint256 fee = amount * 5 / 10000;
        Token(payable(asset)).transfer(receiver, amount);
        require(ICb(receiver).executeOperation(asset, amount, fee, msg.sender, params), "cb");
        Token(payable(asset)).transferFrom(receiver, address(this), amount + fee);
    }
}

/// 値段の表（1e18 の量あたりの相手の量）で交換する売り場。depth を超えた分は、本物のプールの端と同じように受け取らない。
abstract contract Rates {
    mapping(address => mapping(address => uint256)) public rate; // tokenIn → tokenOut → 受け取り（1e18 あたり）
    mapping(address => uint256) public depth;

    function set(address a, address b, uint256 r, uint256 d) external {
        rate[a][b] = r;
        depth[a] = d;
    }

    function _quote(address a, address b, uint256 x) internal view returns (uint256 used, uint256 out) {
        require(rate[a][b] > 0, "no pool");
        used = x > depth[a] ? depth[a] : x;
        out = used * rate[a][b] / 1e18;
    }
}

/// Uniswap v3 型のプール 1 つのまね（token0・token1 は決め打ち）。
contract MockCL is Rates {
    address public token0;
    address public token1;

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function swap(address to, bool up, int256 x, uint160, bytes calldata) external returns (int256, int256) {
        (address a, address b) = up ? (token0, token1) : (token1, token0);
        (uint256 used, uint256 out) = _quote(a, b, uint256(x));
        Token(payable(b)).transfer(to, out);
        uint256 b0 = Token(payable(a)).balanceOf(address(this));
        ICb(msg.sender).uniswapV3SwapCallback(up ? int256(used) : -int256(out), up ? -int256(out) : int256(used), "");
        require(Token(payable(a)).balanceOf(address(this)) >= b0 + used, "IIA");
        return (0, 0);
    }

    function poke(address to) external {
        ICb(to).uniswapV3SwapCallback(1, 0, "");
    }
}

/// Uniswap v4 の PoolManager のまね（貸し借りが残れば取り消し。native は address(0)）。
contract MockManager is Rates {
    struct PoolKey {
        address currency0;
        address currency1;
        uint24 fee;
        int24 tickSpacing;
        address hooks;
    }

    struct SwapParams {
        bool zeroForOne;
        int256 amountSpecified;
        uint160 sqrtPriceLimitX96;
    }

    bool private open;
    uint256 private nonzero;
    mapping(address => int256) private delta;
    address private synced;
    uint256 private syncedBal;
    bytes32 public want; // 受け付けるプール（fee・tickSpacing）

    function setPool(uint24 fee, int24 ts) external {
        want = keccak256(abi.encode(fee, ts));
    }

    function unlock(bytes calldata data) external returns (bytes memory r) {
        require(!open, "AlreadyUnlocked");
        open = true;
        r = ICb(msg.sender).unlockCallback(data);
        require(nonzero == 0, "CurrencyNotSettled");
        open = false;
    }

    function poke(address to, bytes calldata data) external {
        ICb(to).unlockCallback(data);
    }

    function _add(address c, int256 d) private {
        bool was = delta[c] != 0;
        delta[c] += d;
        bool isNow = delta[c] != 0;
        if (isNow && !was) nonzero++;
        if (was && !isNow) nonzero--;
    }

    function swap(PoolKey memory k, SwapParams memory p, bytes calldata) external returns (int256) {
        require(open && k.currency0 < k.currency1 && k.hooks == address(0) && p.amountSpecified < 0, "bad key");
        require(want == keccak256(abi.encode(k.fee, k.tickSpacing)), "PoolNotInitialized");
        (address a, address b) = p.zeroForOne ? (k.currency0, k.currency1) : (k.currency1, k.currency0);
        (uint256 used, uint256 out) = _quote(a, b, uint256(-p.amountSpecified));
        _add(a, -int256(used));
        _add(b, int256(out));
        (int256 d0, int256 d1) = p.zeroForOne ? (-int256(used), int256(out)) : (int256(out), -int256(used));
        return (d0 << 128) | int256(uint256(uint128(int128(d1))));
    }

    function sync(address c) external {
        synced = c;
        syncedBal = Token(payable(c)).balanceOf(address(this));
    }

    function settle() external payable returns (uint256 paid) {
        if (msg.value > 0) {
            _add(address(0), int256(msg.value));
            return msg.value;
        }
        paid = Token(payable(synced)).balanceOf(address(this)) - syncedBal;
        _add(synced, int256(paid));
    }

    function take(address c, address to, uint256 a) external {
        _add(c, -int256(a));
        if (c == address(0)) {
            (bool ok,) = to.call{value: a}("");
            require(ok, "native");
        } else {
            Token(payable(c)).transfer(to, a);
        }
    }

    receive() external payable {}
}

/// Curve の古い形（coins[0] = native、coins[1] = トークン）のまね。
contract MockCurve is Rates {
    address public coin1;

    constructor(address c) {
        coin1 = c;
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256) external payable returns (uint256 out) {
        require(i == 1 && j == 0, "ij");
        (, out) = _quote(coin1, address(0), dx);
        Token(payable(coin1)).transferFrom(msg.sender, address(this), dx);
        (bool ok,) = msg.sender.call{value: out}("");
        require(ok, "native");
    }

    receive() external payable {}
}

/// Velodrome v2 型のペアのまね（先に送ってもらい、swap で渡す）。
contract MockVelo is Rates {
    address public token0;
    address public token1;

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function getAmountOut(uint256 x, address a) external view returns (uint256 out) {
        (, out) = _quote(a, a == token0 ? token1 : token0, x);
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        if (o0 > 0) Token(payable(token0)).transfer(to, o0);
        if (o1 > 0) Token(payable(token1)).transfer(to, o1);
    }
}
