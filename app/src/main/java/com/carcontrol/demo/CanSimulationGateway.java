package com.carcontrol.demo;

import android.os.Handler;
import android.os.Looper;
import org.json.*;
import java.net.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

/** HTTP transports commands to a separate, byte-frame based virtual bus and ECU. */
public final class CanSimulationGateway implements VehicleGateway {
 private final Handler main=new Handler(Looper.getMainLooper());
 private final ScheduledExecutorService io=Executors.newSingleThreadScheduledExecutor();
 private final VehicleState state=new VehicleState();
 private final Map<Integer,String> pending=new LinkedHashMap<>();
 private final Map<Integer,Long> deadlines=new LinkedHashMap<>();
 private Listener listener;private volatile boolean closed;private int token=new Random().nextInt(1000000000);private String session="";
 public static volatile String trace="等待 CAN 仿真服务连接";
 public void connect(Listener l){listener=l;state.tempStep=0.1f;invalidate();io.scheduleWithFixedDelay(this::poll,0,250,TimeUnit.MILLISECONDS);}
 private JSONObject request(String path,JSONObject body)throws Exception{
  HttpURLConnection c=(HttpURLConnection)new URL("http://127.0.0.1:8767"+path).openConnection();
  c.setConnectTimeout(1000);c.setReadTimeout(1000);
  try{if(body!=null){c.setRequestMethod("POST");c.setDoOutput(true);c.setRequestProperty("Content-Type","application/json");try(OutputStream o=c.getOutputStream()){o.write(body.toString().getBytes(StandardCharsets.UTF_8));}}
   if(c.getResponseCode()!=200)throw new IOException("服务拒绝请求");
   try(InputStream in=c.getInputStream()){ByteArrayOutputStream b=new ByteArrayOutputStream();byte[] buf=new byte[4096];int n;while((n=in.read(buf))!=-1)b.write(buf,0,n);return new JSONObject(b.toString("UTF-8"));}
  }finally{c.disconnect();}
 }
 private void invalidate(){state.hvacAvailable=false;Arrays.fill(state.windows,-1);state.driverExact=Float.NaN;state.passengerExact=Float.NaN;state.fan=0;}
 private void emit(){VehicleState snapshot=state.copy();main.post(()->{if(!closed)listener.onState(snapshot);});}
 private void poll(){if(closed)return;try{
  JSONObject data=request("/state",null);String next=data.getString("session");
  if(!session.isEmpty()&&!session.equals(next)){for(String key:pending.values())state.commands.put(key,"服务重启，结果未知");pending.clear();deadlines.clear();}session=next;
  invalidate();JSONArray signals=data.getJSONArray("signals");int climate=0;
  for(int i=0;i<signals.length();i++){JSONObject s=signals.getJSONObject(i);if(!s.getBoolean("fresh"))continue;int a=s.getInt("area"),v=s.getInt("value");switch(s.getString("kind")){
   case "window":state.windows[a]=v;break;
   case "temperature":if(a==0){state.driverExact=v/10f;state.target=v/10;}else{state.passengerExact=v/10f;state.passengerTarget=v/10;}climate++;break;
   case "fan":state.fan=v;climate++;break;case "power":state.ac=v==1;climate++;break;
  }}state.hvacAvailable=climate==4;
  JSONObject requests=data.getJSONObject("requests");Iterator<Map.Entry<Integer,String>> it=pending.entrySet().iterator();
  while(it.hasNext()){Map.Entry<Integer,String> p=it.next();JSONObject r=requests.optJSONObject(p.getKey().toString());String status=r==null?"pending":r.getString("status");
   if(status.equals("success")){state.commands.put(p.getValue(),"反馈确认完成 · "+r.optInt("latency_ms")+" ms");deadlines.remove(p.getKey());it.remove();}
   else if(!status.equals("pending")||System.currentTimeMillis()>deadlines.get(p.getKey())){state.commands.put(p.getValue(),status.equals("superseded")?"已被新目标替代":"反馈超时，结果未确认");deadlines.remove(p.getKey());it.remove();}
  }
  state.commandStatus=state.hvacAvailable?"CAN 仿真已连接":"反馈中断 / 已过期";
  JSONArray logs=data.getJSONArray("logs");StringBuilder b=new StringBuilder("教学仿真协议 · 非真实车辆总线\n");for(int i=Math.max(0,logs.length()-70);i<logs.length();i++){JSONObject f=logs.getJSONObject(i);b.append(f.getString("direction")).append(" ").append(f.getString("id")).append("  ").append(f.getString("data")).append("\n").append(f.getString("signal")).append("  #").append(f.getInt("token")).append("\n");}trace=b.toString();
 }catch(Exception e){invalidate();state.commandStatus="CAN 服务断开 · 等待重连";for(String key:pending.values())state.commands.put(key,"连接中断，结果未知");pending.clear();deadlines.clear();}emit();}
 public void send(String property,int area,int value){if(closed)return;io.execute(()->{String key=property+":"+area;try{
  String kind;int v=value,a=area;
  switch(property){case "window":kind="window";break;case "targetExact":kind="temperature";a=0;break;case "passengerExact":kind="temperature";a=1;break;case "fan":kind="fan";break;case "ac":kind="power";v=state.ac?0:1;break;default:throw new IllegalArgumentException("当前模式不支持此操作");}
  int id=++token;request("/command",new JSONObject().put("kind",kind).put("area",a).put("value",v).put("token",id));
  Iterator<Map.Entry<Integer,String>> it=pending.entrySet().iterator();while(it.hasNext()){Map.Entry<Integer,String> p=it.next();if(p.getValue().equals(key)){deadlines.remove(p.getKey());it.remove();}}
  pending.put(id,key);deadlines.put(id,System.currentTimeMillis()+4500);state.commands.put(key,"等待控制器反馈");
 }catch(Exception e){state.commands.put(key,"发送失败 / 不支持此操作");}emit();});}
 public void fault(String name,Object value){io.execute(()->{try{request("/fault",new JSONObject().put("name",name).put("value",value));}catch(Exception e){state.commandStatus="故障设置失败，请检查连接";emit();}});}
 public void close(){closed=true;io.shutdownNow();main.removeCallbacksAndMessages(null);}
}
