// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
interface Token {
    function balanceOf(address) external view returns(uint256);
    function approve(address,uint256) external returns(bool);
    function transfer(address,uint256) external returns(bool);
}
interface Market {
    function underlying() external view returns(address);
    function liquidateBorrow(address,uint256,address) external returns(uint256);
    function redeem(uint256) external returns(uint256);
    function balanceOf(address) external view returns(uint256);
}
interface Lender {
    function flashLoan(address,uint256,bytes calldata) external;
}
interface Pool {
    function token0() external view returns(address);
    function token1() external view returns(address);
    function swap(address,bool,int256,uint160,bytes calldata) external returns(int256,int256);
}
contract CbEthDust {
    address public owner;
    address public lender;
    address public debtMarket;
    address public collateralMarket;
    address public weth;
    address public cbeth;
    address public pool;
    uint256 internal phase;
    uint256 internal owing;
    bytes32 internal context;
    constructor(address o,address f,address m,address c,address w,address a,address p) {
        require(o!=address(0) && f.code.length>0);
        require(Market(m).underlying()==w && Market(c).underlying()==a);
        require(Pool(p).token0()==a && Pool(p).token1()==w);
        owner=o;
        lender=f;
        debtMarket=m;
        collateralMarket=c;
        weth=w;
        cbeth=a;
        pool=p;
    }
    function run(address borrower,uint256 amount,uint256 minProfit,uint256 expiry) external returns(uint256 profit) {
        require(msg.sender == owner);
        require(phase==0 && borrower!=address(0) && block.number<=expiry);
        require(amount>0 && amount<=135851003487874 && minProfit>0);
        uint256 beforeW=Token(weth).balanceOf(address(this));
        bytes memory info=abi.encode(borrower,amount);
        context=keccak256(info);
        phase=1;
        Lender(lender).flashLoan(weth,amount,info);
        require(phase==4);
        require(Token(weth).approve(lender,0));
        profit=Token(weth).balanceOf(address(this))-beforeW;
        require(profit>=minProfit);
        require(Token(weth).transfer(owner,profit));
        require(Token(weth).balanceOf(address(this))==beforeW);
        context=bytes32(0);
        phase=0;
    }
    function onMorphoFlashLoan(uint256 assets,bytes calldata info) external {
        require(msg.sender==lender && phase==1 && keccak256(info)==context);
        (address borrower,uint256 amount)=abi.decode(info,(address,uint256));
        require(assets==amount);
        phase=2;
        uint256 beforeC=Market(collateralMarket).balanceOf(address(this));
        uint256 beforeA=Token(cbeth).balanceOf(address(this));
        require(Token(weth).approve(debtMarket,amount));
        require(Market(debtMarket).liquidateBorrow(borrower,amount,collateralMarket)==0);
        require(Token(weth).approve(debtMarket,0));
        uint256 seized=Market(collateralMarket).balanceOf(address(this))-beforeC;
        require(seized>0 && Market(collateralMarket).redeem(seized)==0);
        uint256 received=Token(cbeth).balanceOf(address(this))-beforeA;
        require(received>0 && received<=uint256(type(int256).max));
        owing=received;
        phase=3;
        (int256 x,int256 y)=Pool(pool).swap(address(this),true,int256(received),4295128740,abi.encode(context));
        require(phase==2 && x==int256(received) && y<0 && owing==0);
        require(Token(cbeth).balanceOf(address(this))==beforeA);
        require(Market(collateralMarket).balanceOf(address(this))==beforeC);
        require(Token(weth).approve(lender,amount));
        phase=4;
    }
    function uniswapV3SwapCallback(int256 x,int256 y,bytes calldata info) external {
        require(msg.sender==pool && phase==3);
        require(abi.decode(info,(bytes32))==context);
        require(x>0 && y<0 && uint256(x)==owing);
        phase=2;
        owing=0;
        require(Token(cbeth).transfer(pool,uint256(x)));
    }
}
