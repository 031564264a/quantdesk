// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_sweep_comet.py が anvil に置く、トークン・Comet・集中流動性のプール・工場・まとめ読みのまね（本番では使わない）。

/// ERC20 のまね。deposit・withdraw があるので、包んだ native（WETH）としても使える。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Withdrawal(address indexed src, uint256 wad);

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }

    function withdraw(uint256 a) external {
        balanceOf[msg.sender] -= a;
        emit Withdrawal(msg.sender, a);
        (bool ok,) = msg.sender.call{value: a}("");
        require(ok, "eth");
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        _move(msg.sender, to, a);
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        _move(f, to, a);
        return true;
    }

    function _move(address f, address to, uint256 a) private {
        balanceOf[f] -= a;
        balanceOf[to] += a;
        emit Transfer(f, to, a);
    }
}

/// Comet のまね。値段は 8 桁のドル、資産は 18 桁、割引 5%。base の桁（scale）と値段は作る時に決める。
contract MockComet {
    error InsufficientReserves();
    error NotForSale();

    event BuyCollateral(address indexed buyer, address indexed asset, uint256 baseAmount, uint256 collateralAmount);

    address public baseToken;
    uint256 public baseScale;
    uint256 public basePrice;
    address[] public assets;
    mapping(address => uint256) public getPrice; // 窓口の番地は資産の番地と同じにする
    bool public closed;

    constructor(address b, uint256 scale, uint256 price) {
        (baseToken, baseScale, basePrice) = (b, scale, price);
    }

    function add(address a, uint256 p) external {
        if (getPrice[a] == 0) assets.push(a);
        getPrice[a] = p;
    }

    function setClosed(bool c) external {
        closed = c;
    }

    function numAssets() external view returns (uint8) {
        return uint8(assets.length);
    }

    function getAssetInfo(uint8 i) external view returns (uint8, address, address, uint64, uint64, uint64, uint64, uint128) {
        return (i, assets[i], assets[i], 1e18, 0, 0, 0, 0);
    }

    function getCollateralReserves(address a) public view returns (uint256) {
        return Token(a).balanceOf(address(this));
    }

    function quoteCollateral(address a, uint256 base) public view returns (uint256) {
        return base * basePrice * 1e18 * 100 / (baseScale * getPrice[a] * 95);
    }

    function buyCollateral(address a, uint256 minAmount, uint256 base, address to) external {
        if (closed) revert NotForSale();
        Token(baseToken).transferFrom(msg.sender, address(this), base);
        uint256 q = quoteCollateral(a, base);
        require(q >= minAmount, "slip");
        if (q > getCollateralReserves(a)) revert InsufficientReserves();
        Token(a).transfer(to, q);
        emit BuyCollateral(msg.sender, a, base, q);
    }
}

interface ICLCb {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性のプールのまね：流動性 liquidity が一定の 1 区間（√値段 lo〜hi）だけ。区間の外には流動性が無く、値段だけが止める値段まで動く。
/// 数の向き・符号・順番（値段を先に書き、受け取る分を先に払い、呼び戻しの後に受け取った額を確かめる）と丸めは Uniswap v3 と同じ。
/// kind：0 = uniswapV3SwapCallback（slot0）、1 = algebraSwapCallback（globalState）、2 = pancakeV3SwapCallback（slot0）。
contract MockCLPool {
    address public immutable token0;
    address public immutable token1;
    uint256 private immutable ppm;
    uint8 private immutable kind;
    uint256 private immutable lo;
    uint256 private immutable hi;
    uint128 public liquidity;
    uint160 private sqrtP;
    bool private locked;

    constructor(address a, address b, uint160 p, uint128 l, uint256 f, uint8 k, uint160 lo_, uint160 hi_) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        (sqrtP, liquidity, ppm, kind, lo, hi) = (p, l, f, k, lo_, hi_);
    }

    /// ほかの人の取引で値段が動いたまね
    function set(uint160 p) external {
        sqrtP = p;
    }

    function fee() external view returns (uint24) {
        require(kind != 1);
        return uint24(ppm);
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) {
        require(kind != 1);
        return (sqrtP, 0, 0, 1, 1, 0, !locked);
    }

    /// Algebra：3 番目が手数料
    function globalState() external view returns (uint160, int24, uint16, uint16, uint8, uint8, bool) {
        require(kind == 1);
        return (sqrtP, 0, uint16(ppm), 0, 0, 0, !locked);
    }

    function swap(address to, bool z, int256 amt, uint160 lim, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(!locked, "LOK");
        require(amt != 0, "AS");
        require(z ? lim < sqrtP && lim > 4295128739 : lim > sqrtP && lim < 1461446703485210103287273052203988822378723970342, "SPL");
        locked = true;
        (uint256 paid, uint256 out) = _go(z, amt, lim);
        (a0, a1) = z ? (int256(paid), -int256(out)) : (-int256(out), int256(paid));
        address tin = z ? token0 : token1;
        if (out != 0) Token(z ? token1 : token0).transfer(to, out);
        uint256 b = Token(tin).balanceOf(address(this));
        if (kind == 1) ICLCb(msg.sender).algebraSwapCallback(a0, a1, data);
        else if (kind == 2) ICLCb(msg.sender).pancakeV3SwapCallback(a0, a1, data);
        else ICLCb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(tin).balanceOf(address(this)) >= b + paid, "IIA");
        locked = false;
    }

    /// → (払う量（手数料込み）, 受け取る量)。止める値段に届いたら、そこまで。
    function _go(bool z, int256 amt, uint160 lim) private returns (uint256 paid, uint256 out) {
        uint256 p = sqrtP;
        uint256 l = liquidity;
        uint256 n = l << 96;
        uint256 next;
        uint256 end = z ? (lim > lo ? lim : lo) : (lim < hi ? lim : hi); // 止める値段か、流動性の端
        bool all; // 渡された量を全部使った
        if (amt > 0) {
            uint256 net = uint256(amt) * (1e6 - ppm) / 1e6;
            next = z ? _up(n, n / p + net) : p + (net << 96) / l;
        } else {
            uint256 want = uint256(-amt);
            if (z) next = p > _up(want << 96, l) ? p - _up(want << 96, l) : 0;
            else next = n / p > want ? _up(n, n / p - want) : type(uint256).max;
        }
        all = z ? next >= end : next <= end;
        if (!all) next = end;
        sqrtP = uint160(all ? next : lim);
        uint256 need = z ? _up(n, next) - n / p : _up(l * (next - p), 1 << 96);
        out = z ? l * (p - next) >> 96 : n / p - _up(n, next);
        if (amt < 0 && all) out = uint256(-amt);
        paid = amt > 0 && all ? uint256(amt) : need + _up(need * ppm, 1e6 - ppm);
    }

    function _up(uint256 a, uint256 b) private pure returns (uint256) {
        return a == 0 ? 0 : (a - 1) / b + 1;
    }
}

/// プールの工場のまね：3 つの入口（手数料・刻み・組だけ）
contract MockFactory {
    mapping(bytes32 => address) private at;

    function put(address a, address b, uint256 x, address pool) external {
        (a, b) = a < b ? (a, b) : (b, a);
        at[keccak256(abi.encode(a, b, x))] = pool;
    }

    function getPool(address a, address b, uint24 x) external view returns (address) {
        return at[keccak256(abi.encode(a, b, uint256(x)))];
    }

    function getPool(address a, address b, int24 x) external view returns (address) {
        return at[keccak256(abi.encode(a, b, uint256(int256(x))))];
    }

    function poolByPair(address a, address b) external view returns (address) {
        return at[keccak256(abi.encode(a, b, uint256(0)))];
    }
}

/// まとめ読み（本物の Multicall3 の tryAggregate・getBlockNumber と同じ形）
contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function getBlockNumber() external view returns (uint256) {
        return block.number;
    }

    /// Arbitrum のまね：契約の中から見える番号が本当の番号と違う
    function tenTimesBlockNumber() external view returns (uint256) {
        return block.number * 10;
    }

    function tryAggregate(bool, Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
