// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;
interface I{function balanceOf(address)external view returns(uint);function approve(address,uint)external returns(bool);function transfer(address,uint)external returns(bool);
function flash(address,uint,uint,bytes calldata)external;function exchange(int128,int128,uint,uint)external returns(uint);function burn(address,uint)external;}
// 予行だけ（デプロイしない）。eth_call の code の置き換えで流す
contract P{
 I constant F=I(0x853d955aCEf822Db058eb8505911ED77F175b99e);I constant X=I(0x76237BCfDbe8e06FB774663add96216961df4ff3);I constant C=I(0xe035e27A8eD6842b478933820f90093D205F7098);
 I constant A=I(0x9A834b70C07C81a9fcD6F22E842BF002fBfFbe4D);I constant B=I(0xc63B0708E2F7e69CB8A1df0e1389A98C35A76D52);I constant U=I(0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48);I constant S=I(0xDcEF968d416a41Cdac0ED8702fAC8128A64241A2);
 function go(uint a,uint b)external returns(uint fr,uint us,uint gasUsed){uint g=gasleft();
  if(a>0)A.flash(address(this),a,0,abi.encode(a,b));else B.flash(address(this),b,0,abi.encode(uint(0),b));
  fr=F.balanceOf(address(this));F.approve(address(S),fr);S.exchange(0,1,fr,0);us=U.balanceOf(address(this));gasUsed=g-gasleft();}
 function uniswapV3FlashCallback(uint f0,uint,bytes calldata d)external{(uint a,uint b)=abi.decode(d,(uint,uint));
  if(msg.sender==address(A)&&b>0)B.flash(address(this),b,0,abi.encode(a,b));
  else{uint t=F.balanceOf(address(this));F.approve(address(C),t);C.exchange(0,1,t,0);X.burn(address(this),X.balanceOf(address(this)));}
  F.transfer(msg.sender,(msg.sender==address(A)?a:b)+f0);}
}
