package com.carcontrol.demo;
/** Deterministic service model, independent from Android and UI. */
public final class MockVehicleEngine {
 private int ticks;private VehicleState state=new VehicleState();private final int[] destinations={0,0,0,0};
 public void record(String key,String text){state.commands.put(key,text);}
 public boolean moving(int area){return destinations[area]!=state.windows[area];}
 public VehicleState snapshot(){return state.copy();}
 public void status(String text){state.commandStatus=text;}
 public void command(String key,int area,int value){
 if(key.equals("window")||key.equals("stop")){if(area<0||area>3){status("失败：无效车窗区域");return;}destinations[area]=key.equals("stop")?state.windows[area]:Math.max(0,Math.min(100,value));status(key.equals("stop")?"车窗已停止":"车窗执行中");return;}
 if(key.equals("availability")){state.hvacAvailable=!state.hvacAvailable;if(!state.hvacAvailable){state.ac=false;state.auto=false;}status(state.hvacAvailable?"空调服务已恢复":"空调服务不可用");return;}
 boolean climate=key.equals("ac")||key.equals("auto")||key.equals("fan")||key.equals("target")||key.equals("passenger")||key.equals("mode")||key.equals("recirculate");
 if(climate&&!state.hvacAvailable){status("失败：空调服务不可用");return;}
 if(key.equals("passenger")){state.passengerTarget=Math.max(16,Math.min(30,value));status("副驾温度已确认");return;}
 state=state.apply(key,value);status(state.message.startsWith("操作拦截")?state.message:"车辆已确认");
 }
 public void tick(){boolean moving=false;for(int i=0;i<4;i++){int delta=destinations[i]-state.windows[i];if(delta!=0){moving=true;state.windows[i]+=Integer.signum(delta)*Math.min(5,Math.abs(delta));}}state.window=state.windows[0];if(moving){boolean remaining=false;for(int i=0;i<4;i++)remaining|=destinations[i]!=state.windows[i];status(remaining?"车窗执行中":"车窗已到位");}if(++ticks%5==0){state=state.apply("tick",0);double goal=state.ac?state.passengerTarget:28;state.passengerTemperature+=Math.signum(goal-state.passengerTemperature)*Math.min(state.ac?.06*state.fan:.05,Math.abs(goal-state.passengerTemperature));}state.timestamp=System.nanoTime();}
}
