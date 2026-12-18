package com.carcontrol.demo;
import android.os.Handler;import android.os.Looper;
/** Delayed command transport + unsolicited service events. Main-thread confined. */
public final class MockVehicleGateway implements VehicleGateway {
 private final Handler handler=new Handler(Looper.getMainLooper());private final MockVehicleEngine engine=new MockVehicleEngine();private Listener listener;private boolean closed,failNext;private long sequence;private final java.util.Map<String,Long> latest=new java.util.HashMap<>();private final java.util.Map<Integer,Long> moving=new java.util.HashMap<>();
 private final Runnable ticker=new Runnable(){public void run(){if(closed)return;engine.tick();for(java.util.Iterator<java.util.Map.Entry<Integer,Long>> it=moving.entrySet().iterator();it.hasNext();){java.util.Map.Entry<Integer,Long> e=it.next();if(!engine.moving(e.getKey())){engine.record("window:"+e.getKey(),"#"+e.getValue()+" 已完成");it.remove();}}emit();handler.postDelayed(this,200);}};
 public void connect(Listener l){listener=l;emit();handler.postDelayed(ticker,200);}
 private void emit(){if(!closed&&listener!=null)listener.onState(engine.snapshot());}
 public void send(String key,int area,int value){if(closed)return;
 if(key.equals("failNext")){failNext=true;engine.status("下一条指令将模拟超时");emit();return;}
 if(key.equals("external")){engine.command("window",1,50);engine.status("收到外部车窗指令");emit();return;}
 final boolean fail=failNext;failNext=false;
 final boolean window=key.equals("window")||key.equals("stop");final String channel=(window?"window":key)+":"+area;final long id=++sequence;latest.put(channel,id);
 if(window)moving.remove(area);
 engine.record(channel,"#"+id+" 发送中");emit();
 handler.postDelayed(()->{if(closed||!java.util.Objects.equals(latest.get(channel),id))return;
 if(fail){engine.record(channel,"#"+id+" 超时 · 可重试");emit();return;}
 engine.record(channel,"#"+id+" 已接受");emit();engine.command(key,area,value);
 String result=engine.snapshot().commandStatus;boolean error=result.startsWith("失败")||result.startsWith("操作拦截");
 if(window&&!error&&engine.moving(area)){moving.put(area,id);engine.record(channel,"#"+id+" 执行中");}else engine.record(channel,"#"+id+(error?" "+result:" 已完成"));emit();},fail?1800:key.equals("stop")?0:350);
 }
 public void close(){closed=true;handler.removeCallbacksAndMessages(null);listener=null;}
}
