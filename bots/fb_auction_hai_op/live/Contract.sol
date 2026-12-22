// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// HAI（Optimism）の清算の担保の競売（始まってからの時間で割引が上限まで大きくなる）を、元手なしの 1 取引で落札する契約。
// 流れ：HAI/WETH の Uniswap v3 のプールから HAI を先に受け取る → HAI を中の残高に替えて落札 → 担保を引き出す
//       →（wstETH なら WETH に売る）→ プールに WETH を後払い → 残った WETH を owner へ。
// WETH の残りが minOut に届かない・担保や HAI が残る、のどれでも全部取り消す（失うのはガス代だけ）。
interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 a) external returns (bool);
    function approve(address who, uint256 a) external returns (bool);
}

interface IPool {
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

interface IHouse {
    function getCollateralBought(uint256 id, uint256 bid) external returns (uint256 bought, uint256 adjusted);
    function buyCollateral(uint256 id, uint256 bid) external returns (uint256 bought, uint256 adjusted);
}

interface ISafeEngine {
    function approveSAFEModification(address who) external;
    function denySAFEModification(address who) external;
    function coinBalance(address who) external view returns (uint256);
}

interface IJoin {
    function join(address who, uint256 wad) external;
    function exit(address who, uint256 wad) external;
}

contract HaiAuctionTaker {
    address public owner; // slot 0
    address public hai; // slot 1
    address public weth; // slot 2
    address public safeEngine; // slot 3
    address public coinJoin; // slot 4：HAI を中の残高に替える口
    address public haiPool; // slot 5：HAI/WETH の Uniswap v3 のプール
    address private curPool; // slot 6：いま swap を呼んでいるプール（それ以外からの呼び戻しは断る）

    struct Lot {
        address house; // 担保の競売の契約
        address join; // 担保を引き出す口
        address token; // 担保
        address sellPool; // 担保 → WETH のプール（担保が WETH なら 0）
        uint256 id;
    }

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    error NotOwner();
    error BadCallback();
    error NothingToBuy();
    error Leftover();
    error NotEnough(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _hai, address _weth, address _safeEngine, address _coinJoin, address _haiPool) {
        owner = _owner;
        hai = _hai;
        weth = _weth;
        safeEngine = _safeEngine;
        coinJoin = _coinJoin;
        haiPool = _haiPool;
    }

    /// bid：払う HAI（競売の残りより多ければ、競売の契約が決めた額に減らす）。戻り値は owner に送った WETH。
    function take(Lot calldata lot, uint256 bid, uint256 minOut) external returns (uint256 got) {
        if (msg.sender != owner) revert NotOwner();
        if (curPool != address(0)) revert BadCallback();
        (uint256 bought, uint256 pay) = IHouse(lot.house).getCollateralBought(lot.id, bid);
        if (bought == 0 || pay == 0) revert NothingToBuy();
        bool zeroForOne = weth < hai; // WETH を渡して HAI を受け取る向き
        curPool = haiPool;
        IPool(haiPool).swap(address(this), zeroForOne, -int256(pay), zeroForOne ? MIN_SQRT : MAX_SQRT, abi.encode(lot, pay));
        curPool = address(0);
        if (IERC20(hai).balanceOf(address(this)) != 0 || IERC20(lot.token).balanceOf(address(this)) != 0 && lot.token != weth) revert Leftover();
        if (ISafeEngine(safeEngine).coinBalance(address(this)) > 1e45) revert Leftover(); // 1 HAI（中の残高は 45 桁）より多く残さない
        got = IERC20(weth).balanceOf(address(this));
        if (got < minOut || got == 0) revert NotEnough(got, minOut);
        if (!IERC20(weth).transfer(owner, got)) revert TokenCallFailed();
    }

    function uniswapV3SwapCallback(int256 d0, int256 d1, bytes calldata data) external {
        if (msg.sender != curPool || curPool == address(0)) revert BadCallback();
        uint256 owe = d0 > 0 ? uint256(d0) : uint256(d1);
        if (data.length == 0) {
            // 担保を売っている途中：売ると決めた担保を払う（渡す量は swap の呼び出しで決めた全部）
            address t = IPoolTokens(msg.sender).token0();
            if (d0 <= 0) t = IPoolTokens(msg.sender).token1();
            if (t == weth || t == hai || !IERC20(t).transfer(msg.sender, owe)) revert TokenCallFailed();
            return;
        }
        (Lot memory lot, uint256 pay) = abi.decode(data, (Lot, uint256));
        if (IERC20(hai).balanceOf(address(this)) < pay) revert NothingToBuy(); // プールの HAI が足りない
        if (!IERC20(hai).approve(coinJoin, pay)) revert TokenCallFailed();
        IJoin(coinJoin).join(address(this), pay);
        ISafeEngine(safeEngine).approveSAFEModification(lot.house);
        (uint256 bought,) = IHouse(lot.house).buyCollateral(lot.id, pay);
        ISafeEngine(safeEngine).denySAFEModification(lot.house);
        IJoin(lot.join).exit(address(this), bought);
        if (lot.token != weth) {
            bool z = lot.token < weth;
            curPool = lot.sellPool;
            IPool(lot.sellPool).swap(address(this), z, int256(bought), z ? MIN_SQRT : MAX_SQRT, "");
            curPool = haiPool;
        }
        uint256 have = IERC20(weth).balanceOf(address(this));
        if (have < owe) revert NotEnough(have, owe); // 担保の代金が HAI の代金に足りない（割引がまだ小さい）
        if (!IERC20(weth).transfer(haiPool, owe)) revert TokenCallFailed();
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert TokenCallFailed();
    }
}

interface IPoolTokens {
    function token0() external view returns (address);
    function token1() external view returns (address);
}
