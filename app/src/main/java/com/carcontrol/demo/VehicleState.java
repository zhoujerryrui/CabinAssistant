package com.carcontrol.demo;
public final class VehicleState {
 public float driverExact=22,passengerExact=22,tempMin=16,tempMax=30,tempStep=1;public int fanMin=1,fanMax=5; public java.util.LinkedHashMap<String,String> commands=new java.util.LinkedHashMap<>(); public double passengerTemperature=28; public int[] windows={0,0,0,0}; public int passengerTarget=22; public boolean hvacAvailable=true; public long timestamp; public String commandStatus="就绪"; public boolean door, locked=true, light, ac, recirculate, auto; public int fan=2, mode=0; public int window=0,speed=0,target=22; public double temperature=28; public String message="系统就绪 · 本地模拟模式";
 public VehicleState copy(){VehicleState s=new VehicleState();s.driverExact=driverExact;s.passengerExact=passengerExact;s.tempMin=tempMin;s.tempMax=tempMax;s.tempStep=tempStep;s.fanMin=fanMin;s.fanMax=fanMax;s.commands=new java.util.LinkedHashMap<>(commands);s.passengerTemperature=passengerTemperature;s.windows=windows.clone();s.passengerTarget=passengerTarget;s.hvacAvailable=hvacAvailable;s.timestamp=timestamp;s.commandStatus=commandStatus;s.fan=fan;s.mode=mode;s.recirculate=recirculate;s.auto=auto;s.door=door;s.locked=locked;s.light=light;s.ac=ac;s.window=window;s.speed=speed;s.target=target;s.temperature=temperature;s.message=message;return s;}
 public VehicleState apply(String action,int value){VehicleState s=copy();s.message="操作完成";
 switch(action){
 case "door": if(speed>0||locked)s.message="操作拦截：请停车并解锁后开门";else{s.door=!door;s.message=s.door?"车门已打开":"车门已关闭";}break;
 case "lock": if(door)s.message="操作拦截：车门未关闭";else{s.locked=!locked;s.message=s.locked?"车辆已上锁":"车辆已解锁";}break;
 case "speed": if(door&&value>0)s.message="操作拦截：车门打开时不能行驶";else{s.speed=Math.max(0,Math.min(120,value));s.message="模拟车速已更新";}break;
 case "window":s.window=Math.max(0,Math.min(100,value));s.message="车窗开度已更新";break;
 case "light":s.light=!light;s.message=s.light?"车灯已开启":"车灯已关闭";break;
 case "ac":s.ac=!ac;if(!s.ac)s.auto=false;s.message=s.ac?"空调已开启":"空调已关闭";break;
 case "target":s.target=Math.max(16,Math.min(30,value));s.message="空调目标温度已更新";break;
 case "fan":s.fan=Math.max(1,Math.min(5,value));s.auto=false;s.message="风速已调整";break;
 case "mode":s.mode=Math.max(0,Math.min(2,value));s.message="送风模式已调整";break;
 case "recirculate":s.recirculate=!recirculate;s.message="循环模式已调整";break;
 case "auto":s.auto=!auto;if(s.auto)s.ac=true;s.message="自动模式已调整";break;
 case "tick":if(ac&&auto)s.fan=Math.max(1,Math.min(5,(int)Math.ceil(Math.abs(target-temperature))));double goal=ac?target:28;s.temperature+=Math.signum(goal-temperature)*Math.min(ac?.06*s.fan:.05,Math.abs(goal-temperature));break;
 default:s.message="未知操作";
 }return s;}
}
