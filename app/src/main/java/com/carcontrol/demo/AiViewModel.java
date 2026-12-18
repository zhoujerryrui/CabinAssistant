package com.carcontrol.demo;
import androidx.lifecycle.*;import org.json.*;import java.net.*;import java.io.*;import java.util.concurrent.*;
public class AiViewModel extends ViewModel {
 public final MutableLiveData<String> status=new MutableLiveData<>("");public final MutableLiveData<JSONObject> result=new MutableLiveData<>();public final MutableLiveData<Boolean> busy=new MutableLiveData<>(false);private final ExecutorService io=Executors.newSingleThreadExecutor();private volatile HttpURLConnection connection;private volatile boolean closed;

 private JSONObject exchange(String path, JSONObject payload) throws Exception {
     HttpURLConnection conn=(HttpURLConnection)new URL("http://127.0.0.1:8766"+path).openConnection();
     connection=conn;
     try {
         conn.setInstanceFollowRedirects(false);
         conn.setConnectTimeout(3000);
         conn.setReadTimeout(payload==null ? 3000 : 60000);
         if (payload!=null) {
             conn.setRequestMethod("POST");
             conn.setDoOutput(true);
             conn.setRequestProperty("Content-Type","application/json");
             try(OutputStream out=conn.getOutputStream()) {
                 out.write(payload.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
             }
         }
         int code=conn.getResponseCode();
         InputStream stream=code==200 ? conn.getInputStream() : conn.getErrorStream();
         if(stream==null) throw new IOException("后端没有返回内容");
         ByteArrayOutputStream bytes=new ByteArrayOutputStream();
         try(InputStream in=stream) {
             byte[] buffer=new byte[4096];
             int n;
             while((n=in.read(buffer))!=-1) {
                 if(bytes.size()+n>100000) throw new IOException("响应过大");
                 bytes.write(buffer,0,n);
             }
         }
         JSONObject response=new JSONObject(bytes.toString("UTF-8"));
         if(code!=200) throw new IOException(response.optString("error","请求失败"));
         return response;
     } finally {
         conn.disconnect();
         connection=null;
     }
 }

 public void loadProviders(java.util.function.Consumer<JSONArray> callback) {
     io.execute(()->{
         try {
             JSONArray options=exchange("/health",null).getJSONArray("providers");
             main.post(()->{if(!closed)callback.accept(options);});
         } catch(Exception e) {
             main.post(()->{if(!closed)callback.accept(null);});
         }
     });
 }

 public void request(String path,JSONObject payload) {
     if(Boolean.TRUE.equals(busy.getValue()))return;
     busy.setValue(true);
     status.setValue("正在处理…");
     io.execute(()->{
         try {
             JSONObject response=exchange(path,payload);
             if(!closed) {
                 response.put("kind",path);
                 result.postValue(response);
             }
         } catch(Exception e) {
             if(!closed)status.postValue("请求失败："+e.getMessage()+"。可继续手动控制。");
         } finally {
             if(!closed)busy.postValue(false);
         }
     });
 }
 public String message="",question="";
 VehicleState initial;
 long created;
 private CabinPlan pending;
 private final android.os.Handler main=new android.os.Handler(android.os.Looper.getMainLooper());
 private boolean sending;
 private final Runnable timeout=()->{
     if(pending!=null) finish(pending.report(this.latest,true));
 };
 private VehicleState latest;

 void dispatch(CabinPlan plan, VehicleViewModel vm) {
     if (pending!=null || closed) return;
     try {
         VehicleState now=vm.state.getValue();
         plan.preflight(now, android.os.SystemClock.elapsedRealtime());
         sending=true;
         busy.setValue(true);
         status.setValue("等待车辆服务逐项回读…");
         pending=plan;
         for(CabinPlan.Step step: plan.steps) {
             if (step.current(now,vm.real)!=step.value) vm.executeAi(step.tool,step.area,step.value);
         }
         sending=false;
         main.postDelayed(timeout,8000);
         feedback(vm.state.getValue());
     } catch(IllegalArgumentException e) {
         finish(sending ? "发送中断，请核对各项实际状态" : e.getMessage());
     }
 }
 void feedback(VehicleState value) {
     latest=value;
     if (pending==null || sending || value==null) return;
     String report=pending.report(value,false);
     if(report!=null) finish(report);
 }
 private void finish(String text) {
     sending=false;
     main.removeCallbacks(timeout);
     pending=null;
     busy.setValue(false);
     status.setValue(text);
 }
 public void consume(){result.setValue(null);}protected void onCleared(){closed=true;main.removeCallbacks(timeout);if(connection!=null)connection.disconnect();io.shutdownNow();}
}
