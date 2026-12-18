package com.carcontrol.demo;
/** App-owned abstraction. Area indices are local IDs, NOT Android VehicleArea IDs. */
public interface VehicleGateway {
 interface Listener {void onState(VehicleState snapshot);}
 void connect(Listener listener);
 void send(String property,int area,int value);
 void close();
}
