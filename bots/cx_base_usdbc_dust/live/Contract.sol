// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

interface Token {
    function balanceOf(address) external view returns (uint256);
    function approve(address,uint256) external returns (bool);
    function transfer(address,uint256) external returns (bool);
}
interface Market {
    function liquidateBorrow(address,uint256,address) external returns (uint256);
    function redeem(uint256) external returns (uint256);
    function balanceOf(address) external view returns (uint256);
    function underlying() external view returns (address);
}
interface Lender {
    function flashLoan(address,uint256,bytes calldata) external;
}
interface Pool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address,bool,int256,uint160,bytes calldata) external returns (int256,int256);
}

contract BaseDust {
    address private owner;
    address private lender;
    address private debtMarket;
    address private collateralMarket;
    address private usdc;
    address private usdbc;
    address private weth;
    address private buyPool;
    address private sellPool;
    uint256 private phase;
    bytes32 private plan;
    uint256 private paymentLimit;
    uint160 private constant LIMIT = 4295128740;

    constructor(address owner_,address m,address d,address c,address u,address b,address w,address p,address q) {
        require(owner_ != address(0) && m.code.length != 0);
        require(Market(d).underlying() == b && Market(c).underlying() == w);
        require(Pool(p).token0() == u && Pool(p).token1() == b);
        require(Pool(q).token0() == w && Pool(q).token1() == u);
        owner = owner_;
        lender = m;
        debtMarket = d;
        collateralMarket = c;
        usdc = u;
        usdbc = b;
        weth = w;
        buyPool = p;
        sellPool = q;
    }

    function run(address borrower,uint256 repay,uint256 loan,uint256 minProfit,uint256 expiry) external returns (uint256 gain,uint256 used) {
        uint256 start = gasleft();
        require(msg.sender == owner);
        require(phase == 0 && block.timestamp <= expiry);
        require(borrower != address(0) && repay > 0 && repay <= 209887);
        require(loan > 0 && loan <= 212000 && minProfit > 0);
        uint256 beforeBalance = Token(usdc).balanceOf(address(this));
        bytes memory payload = abi.encode(borrower,repay,loan);
        plan = keccak256(payload);
        phase = 1;
        Lender(lender).flashLoan(usdc,loan,payload);
        require(phase == 5);
        require(Token(usdc).approve(lender,0));
        gain = Token(usdc).balanceOf(address(this)) - beforeBalance;
        require(gain >= minProfit);
        require(Token(usdc).transfer(owner,gain));
        require(Token(usdc).balanceOf(address(this)) == beforeBalance);
        plan = bytes32(0);
        phase = 0;
        used = start - gasleft();
    }

    function onMorphoFlashLoan(uint256 amount,bytes calldata payload) external {
        require(msg.sender == lender && phase == 1 && keccak256(payload) == plan);
        (address borrower,uint256 repay,uint256 loan) = abi.decode(payload,(address,uint256,uint256));
        require(amount == loan);
        uint256 originalB = Token(usdbc).balanceOf(address(this));
        phase = 2;
        paymentLimit = loan;
        (int256 spend,int256 receiveB) = Pool(buyPool).swap(address(this),true,-int256(repay),LIMIT,abi.encode(uint256(2)));
        require(phase == 3 && spend > 0 && uint256(spend) <= loan && receiveB == -int256(repay));
        require(Token(usdbc).balanceOf(address(this)) == originalB + repay);
        uint256 received = liquidateAndRedeem(borrower,repay);
        require(Token(usdbc).balanceOf(address(this)) == originalB);
        require(received > 0 && received <= uint256(type(int256).max));
        phase = 4;
        paymentLimit = received;
        (int256 sold,int256 bought) = Pool(sellPool).swap(address(this),true,int256(received),LIMIT,abi.encode(uint256(4)));
        require(phase == 5 && sold == int256(received) && bought < 0);
        require(Token(usdc).approve(lender,loan));
    }

    function liquidateAndRedeem(address borrower,uint256 repay) private returns (uint256) {
        uint256 prior = Market(collateralMarket).balanceOf(address(this));
        uint256 oldW = Token(weth).balanceOf(address(this));
        require(Token(usdbc).approve(debtMarket,repay));
        require(Market(debtMarket).liquidateBorrow(borrower,repay,collateralMarket) == 0);
        require(Token(usdbc).approve(debtMarket,0));
        uint256 seized = Market(collateralMarket).balanceOf(address(this)) - prior;
        require(seized > 0 && Market(collateralMarket).redeem(seized) == 0);
        require(Market(collateralMarket).balanceOf(address(this)) == prior);
        return Token(weth).balanceOf(address(this)) - oldW;
    }

    function uniswapV3SwapCallback(int256 delta0,int256 delta1,bytes calldata payload) external {
        require((phase == 2 && msg.sender == buyPool) || (phase == 4 && msg.sender == sellPool));
        require(abi.decode(payload,(uint256)) == phase);
        require(delta0 > 0 && delta1 < 0 && uint256(delta0) <= paymentLimit);
        address asset = phase == 2 ? usdc : weth;
        phase += 1;
        paymentLimit = 0;
        require(Token(asset).transfer(msg.sender,uint256(delta0)));
    }
}
