// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_redeem_base_6b29.py が手元の EVM に置く、トークン・貸し手・プール・TroveManager のまね（本番では使わない）。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint8 public decimals;

    event Transfer(address indexed from, address indexed to, uint256 value);

    constructor(uint8 d) {
        decimals = d;
    }

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
        emit Transfer(address(0), to, a);
    }

    /// Liquity の LUSDToken.burn のまね（TroveManager が償還者から焼く）。
    function burn(address from, uint256 a) external {
        balanceOf[from] -= a;
        emit Transfer(from, address(0), a);
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        emit Transfer(msg.sender, to, a);
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        emit Transfer(f, to, a);
        return true;
    }
}

/// 包んだ ETH のまね（deposit だけ）。
contract MockWETH is Token(18) {
    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
        emit Transfer(address(0), msg.sender, msg.value);
    }
}

interface IMorphoCb {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
}

/// Morpho Blue の flashLoan のまね（手数料なし。貸して、呼び戻して、引き取る）。
contract MockMorpho {
    event FlashLoan(address indexed caller, address indexed token, uint256 assets);

    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        emit FlashLoan(msg.sender, token, assets);
        Token(token).transfer(msg.sender, assets);
        IMorphoCb(msg.sender).onMorphoFlashLoan(assets, data);
        Token(token).transferFrom(msg.sender, address(this), assets);
    }
}

/// Uniswap v2 型のペアのまね（0.3%）。
contract MockPair {
    address public token0;
    address public token1;
    uint256 private r0;
    uint256 private r1;

    event Swap(address indexed sender, uint256 amount0In, uint256 amount1In, uint256 amount0Out, uint256 amount1Out, address indexed to);

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function getReserves() public view returns (uint112, uint112, uint32) {
        return (uint112(r0), uint112(r1), 0);
    }

    function sync() external {
        r0 = Token(token0).balanceOf(address(this));
        r1 = Token(token1).balanceOf(address(this));
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 in0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 in1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 1000 - in0 * 3) * (b1 * 1000 - in1 * 3) >= r0 * r1 * 1000000, "K");
        r0 = b0;
        r1 = b1;
        emit Swap(msg.sender, in0, in1, o0, o1, to);
    }
}

/// Solidly 型のペアのまね（Aerodrome の旧プール）：決まった比率で替える。出る量は getAmountOut が答え、swap はそれ以下しか出さない。
contract MockSolidlyPair {
    address public token0;
    address public token1;
    uint256 public rate; // token0 1 個 = rate/1e18 個の token1

    event Swap(address indexed sender, address indexed to, uint256 amount0In, uint256 amount1In, uint256 amount0Out, uint256 amount1Out);

    constructor(address a, address b, uint256 rateAtoB) {
        if (a < b) {
            (token0, token1, rate) = (a, b, rateAtoB);
        } else {
            (token0, token1, rate) = (b, a, 1e36 / rateAtoB);
        }
    }

    uint256 private seen0;
    uint256 private seen1;

    function sync() external {
        seen0 = Token(token0).balanceOf(address(this));
        seen1 = Token(token1).balanceOf(address(this));
    }

    function getAmountOut(uint256 amountIn, address tokenIn) public view returns (uint256) {
        return tokenIn == token0 ? amountIn * rate / 1e18 : amountIn * 1e18 / rate;
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        uint256 in0 = Token(token0).balanceOf(address(this)) - seen0;
        uint256 in1 = Token(token1).balanceOf(address(this)) - seen1;
        require(o1 <= getAmountOut(in0, token0) && o0 <= getAmountOut(in1, token1), "K");
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        seen0 = Token(token0).balanceOf(address(this));
        seen1 = Token(token1).balanceOf(address(this));
        emit Swap(msg.sender, to, in0, in1, o0, o1);
    }
}

interface ICLCb {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性プールのまね：決まった比率（token0 1 個 = rate/1e18 個の token1）で全量を替える。
/// cb は呼び戻しの名前（0 = Uniswap v3、1 = Algebra、2 = Pancake v3）。
contract MockCLPool {
    address public token0;
    address public token1;
    uint256 public rate;
    uint8 public cb;

    event Swap(address indexed sender, address indexed recipient, int256 amount0, int256 amount1, uint160 sqrtPriceX96, uint128 liquidity, int24 tick);

    constructor(address a, address b, uint256 rateAtoB, uint8 cb_) {
        if (a < b) {
            (token0, token1, rate) = (a, b, rateAtoB);
        } else {
            (token0, token1, rate) = (b, a, 1e36 / rateAtoB);
        }
        cb = cb_;
    }

    function setRate(address a, uint256 rateAtoB) external {
        rate = a == token0 ? rateAtoB : 1e36 / rateAtoB;
    }

    function _back(int256 a0, int256 a1, bytes calldata data) private {
        if (cb == 0) ICLCb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        else if (cb == 1) ICLCb(msg.sender).algebraSwapCallback(a0, a1, data);
        else ICLCb(msg.sender).pancakeV3SwapCallback(a0, a1, data);
    }

    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1)
    {
        uint256 amtIn = uint256(amountSpecified);
        if (zeroForOne) {
            uint256 out = amtIn * rate / 1e18;
            Token(token1).transfer(recipient, out);
            (amount0, amount1) = (int256(amtIn), -int256(out));
            uint256 b = Token(token0).balanceOf(address(this));
            _back(amount0, amount1, data);
            require(Token(token0).balanceOf(address(this)) >= b + amtIn, "IIA");
        } else {
            uint256 out = amtIn * 1e18 / rate;
            Token(token0).transfer(recipient, out);
            (amount0, amount1) = (-int256(out), int256(amtIn));
            uint256 b = Token(token1).balanceOf(address(this));
            _back(amount0, amount1, data);
            require(Token(token1).balanceOf(address(this)) >= b + amtIn, "IIA");
        }
        emit Swap(msg.sender, recipient, amount0, amount1, 0, 0, 0);
    }
}

/// Liquity v1 の PriceFeed のまね。
contract MockPriceFeed {
    uint256 public lastGoodPrice;

    constructor(uint256 p) {
        lastGoodPrice = p;
    }

    function setPrice(uint256 p) external {
        lastGoodPrice = p;
    }

    function fetchPrice() external returns (uint256) {
        lastGoodPrice = lastGoodPrice; // 本物は状態を書く関数
        return lastGoodPrice;
    }
}

/// Liquity v1 の TroveManager ＋ SortedTroves のまね。償還の式（ヒントの検査・一部償還の取り消し・手数料）は本物と同じ。
/// 並び（担保率の低い方から）は足した順に持つだけで、並べ直しはしない。
contract MockTroveManager {
    struct Trove {
        uint256 debt; // ガス補償を含む
        uint256 coll;
        bool open;
    }

    uint256 public constant MCR = 1100000000000000000;
    uint256 public constant LUSD_GAS_COMPENSATION = 200e18;
    uint256 public constant MIN_NET_DEBT = 1800e18;

    Token public lusdToken;
    MockPriceFeed public priceFeed;
    uint256 public rate; // 償還の手数料（1e18 = 100%）
    mapping(address => Trove) public troves;
    address[] public order; // 0 番が担保率の最も低い Trove

    event Redemption(uint256 _attemptedLUSDAmount, uint256 _actualLUSDAmount, uint256 _ETHSent, uint256 _ETHFee);

    constructor(address lusd, address feed, uint256 rate_) {
        lusdToken = Token(lusd);
        priceFeed = MockPriceFeed(feed);
        rate = rate_;
    }

    receive() external payable {}

    function sortedTroves() external view returns (address) {
        return address(this);
    }

    function addTrove(address who, uint256 debt, uint256 coll) external {
        troves[who] = Trove(debt, coll, true);
        order.push(who);
    }

    function setRate(uint256 r) external {
        rate = r;
    }

    function _index(address who) private view returns (uint256) {
        for (uint256 i = 0; i < order.length; i++) {
            if (order[i] == who) return i;
        }
        return type(uint256).max;
    }

    function _next(uint256 i) private view returns (address) {
        for (uint256 j = i + 1; j < order.length; j++) {
            if (troves[order[j]].open) return order[j];
        }
        return address(0);
    }

    function getLast() public view returns (address) {
        if (order.length == 0) return address(0);
        return troves[order[0]].open ? order[0] : _next(0);
    }

    /// 1 つ上（担保率が高い側）の Trove。
    function getPrev(address who) public view returns (address) {
        uint256 i = _index(who);
        return i == type(uint256).max ? address(0) : _next(i);
    }

    function getCurrentICR(address who, uint256 price) public view returns (uint256) {
        Trove memory t = troves[who];
        return t.debt == 0 ? type(uint256).max : t.coll * price / t.debt;
    }

    function getEntireDebtAndColl(address who) external view returns (uint256, uint256, uint256, uint256) {
        return (troves[who].debt, troves[who].coll, 0, 0);
    }

    function getRedemptionRateWithDecay() external view returns (uint256) {
        return rate;
    }

    function _validFirst(address hint, uint256 price) private view returns (bool) {
        if (hint == address(0) || !troves[hint].open || getCurrentICR(hint, price) < MCR) return false;
        uint256 i = _index(hint);
        for (uint256 j = 0; j < i; j++) {
            if (troves[order[j]].open && getCurrentICR(order[j], price) >= MCR) return false;
        }
        return true;
    }

    function redeemCollateral(uint256 amount, address firstHint, address, address, uint256 partialNICR, uint256 maxIterations, uint256 maxFee)
        external
    {
        require(maxFee >= 5e15 && maxFee <= 1e18, "Max fee percentage must be between 0.5% and 100%");
        require(amount > 0, "TroveManager: Amount must be greater than zero");
        require(lusdToken.balanceOf(msg.sender) >= amount, "TroveManager: Requested redemption amount must be <= user's LUSD token balance");
        uint256 price = priceFeed.fetchPrice();
        address cur = firstHint;
        if (!_validFirst(firstHint, price)) {
            cur = getLast();
            while (cur != address(0) && getCurrentICR(cur, price) < MCR) cur = getPrev(cur);
        }
        if (maxIterations == 0) maxIterations = type(uint256).max;
        uint256 remaining = amount;
        uint256 totalEth;
        while (cur != address(0) && remaining > 0 && maxIterations > 0) {
            maxIterations--;
            address nxt = getPrev(cur);
            Trove storage t = troves[cur];
            uint256 lot = remaining < t.debt - LUSD_GAS_COMPENSATION ? remaining : t.debt - LUSD_GAS_COMPENSATION;
            uint256 ethLot = lot * 1e18 / price;
            uint256 newDebt = t.debt - lot;
            uint256 newColl = t.coll - ethLot;
            if (newDebt == LUSD_GAS_COMPENSATION) {
                t.open = false;
                t.debt = 0;
                t.coll = 0;
            } else {
                uint256 nicr = newColl * 1e20 / newDebt;
                if (nicr != partialNICR || newDebt - LUSD_GAS_COMPENSATION < MIN_NET_DEBT) break; // 一部償還の取り消し
                t.debt = newDebt;
                t.coll = newColl;
            }
            totalEth += ethLot;
            remaining -= lot;
            cur = nxt;
        }
        require(totalEth > 0, "TroveManager: Unable to redeem any amount");
        uint256 fee = totalEth * rate / 1e18;
        require(fee * 1e18 / totalEth <= maxFee, "Fee exceeded provided maximum");
        lusdToken.burn(msg.sender, amount - remaining);
        emit Redemption(amount, amount - remaining, totalEth, fee);
        (bool ok,) = msg.sender.call{value: totalEth - fee}("");
        require(ok, "ActivePool: sending ETH failed");
    }
}

/// まねる相手のまね：手持ちの WETH でステーブルを買い（集中流動性のプール）、償還する。pool が 0 なら償還だけ。
contract MockRedeemer {
    address private cur;

    receive() external payable {}

    function go(address pool, address weth, address stable, uint256 amountWeth, address tm, uint256 amount, address first, address prev, uint256 nicr)
        external
    {
        if (pool != address(0)) {
            cur = weth;
            MockCLPool(pool).swap(address(this), weth < stable, int256(amountWeth), 0, "");
        }
        MockTroveManager(payable(tm)).redeemCollateral(amount, first, prev, prev, nicr, 10, 1e18);
    }

    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata) external {
        Token(cur).transfer(msg.sender, a0 > 0 ? uint256(a0) : uint256(a1));
    }
}

/// Multicall3 の tryAggregate のまね（単位のふるいが使う）。
contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool requireSuccess, Call[] calldata calls) external returns (Result[] memory r) {
        r = new Result[](calls.length);
        for (uint256 i = 0; i < calls.length; i++) {
            (r[i].success, r[i].returnData) = calls[i].target.call(calls[i].callData);
            require(r[i].success || !requireSuccess, "mc");
        }
    }
}
