package com.carcontrol.demo;
import androidx.lifecycle.*;
public class VehicleViewModel extends AndroidViewModel {
 private final VehicleRepository repository;
 public final boolean real; public final boolean can; private final VehicleGateway gateway;
 public final LiveData<VehicleState> state;
 public VehicleViewModel(android.app.Application app){super(app);String mode=app.getSharedPreferences("vehicle",0).getString("mode","auto");can=mode.equals("can");real=can||(!mode.equals("mock")&&app.getPackageManager().hasSystemFeature("android.hardware.type.automotive"));gateway=can?new CanSimulationGateway():real?new AaosVehicleGateway(app):new MockVehicleGateway();repository=new VehicleRepository(gateway);state=repository.state();}
 private int driverDesired=22,passengerDesired=22;private float desiredLeft=22,desiredRight=22;
 public void adjustTemperature(boolean passenger,int delta){VehicleState s=state.getValue();if(!s.hvacAvailable)return;if(real){String key=passenger?"passengerExact":"targetExact";String message=s.commands.getOrDefault(key+":0","");boolean pending=message.contains("发送中")||message.contains("等待");float base=pending?(passenger?desiredRight:desiredLeft):(passenger?s.passengerExact:s.driverExact);if(Float.isNaN(base))return;float goal=Math.max(s.tempMin,Math.min(s.tempMax,base+delta*s.tempStep));if(passenger)desiredRight=goal;else desiredLeft=goal;repository.send(key,0,Math.round(goal*10));return;}String key=passenger?"passenger":"target";String status=s.commands.get(key+":0");boolean pending=status!=null&&(status.contains("发送中")||status.contains("已接受"));int current=pending?(passenger?passengerDesired:driverDesired):(passenger?s.passengerTarget:s.target);int value=Math.max(16,Math.min(30,current+delta));if(passenger)passengerDesired=value;else driverDesired=value;repository.send(key,0,value);}
 public void executeAi(String tool,int area,double value){VehicleState s=state.getValue();if(!Double.isFinite(value))throw new IllegalArgumentException();switch(tool){case "set_temperature":if(area<0||area>1||!s.hvacAvailable||value<s.tempMin||value>s.tempMax)throw new IllegalArgumentException();repository.send(real?(area==0?"targetExact":"passengerExact"):(area==0?"target":"passenger"),0,(int)Math.round(value*(real?10:1)));break;case "set_fan":if(area!=0||!s.hvacAvailable||value<s.fanMin||value>s.fanMax||value!=(int)value)throw new IllegalArgumentException();repository.send("fan",0,(int)value);break;case "set_window":if(area<0||area>3||value<0||value>100||value!=(int)value)throw new IllegalArgumentException();window(area,(int)value);break;default:throw new IllegalArgumentException();}}
 public void fault(String name,Object value){if(can)((CanSimulationGateway)gateway).fault(name,value);}
 public void act(String key,int value){repository.send(key,0,value);}
 public void window(int area,int value){repository.send("window",area,value);}
 public void stop(int area){repository.send("stop",area,0);}
 protected void onCleared(){repository.close();}
}
