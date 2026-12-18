package com.carcontrol.demo;
import androidx.lifecycle.LiveData;import androidx.lifecycle.MutableLiveData;
public final class VehicleRepository {
 private final MutableLiveData<VehicleState> state=new MutableLiveData<>();private final VehicleGateway gateway;
 public VehicleRepository(VehicleGateway gateway){this.gateway=gateway;gateway.connect(state::setValue);}
 public LiveData<VehicleState> state(){return state;}
 public void send(String key,int area,int value){gateway.send(key,area,value);}
 public void close(){gateway.close();}
}
