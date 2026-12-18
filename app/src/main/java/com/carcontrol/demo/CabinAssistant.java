package com.carcontrol.demo;

import android.widget.*;
import android.os.SystemClock;
import androidx.appcompat.app.AlertDialog;
import androidx.lifecycle.ViewModelProvider;
import org.json.*;
import java.util.ArrayList;

final class CabinAssistant {
    private final MainActivity activity;
    private final VehicleViewModel vm;
    private final AiViewModel ai;

    CabinAssistant(MainActivity a) {
        activity = a;
        vm = a.vm;
        ai = new ViewModelProvider(a).get(AiViewModel.class);
        LinearLayout card = a.card("座舱助手");
        TextView summary = a.text("", 14, a.ink);
        summary.setTextIsSelectable(true);
        card.addView(summary);
        LinearLayout row = a.row(card);
        Button plan = a.button("一句话控制", row, () -> ask(false));
        Button manual = a.button("查手册", row, () -> ask(true));
        a.selected(plan, true);
        ai.status.observe(a, text -> summary.setText(text.isEmpty() ? "先预览，再确认。可离线使用。" : text));
        ai.busy.observe(a, busy -> {
            plan.setEnabled(!busy);
            manual.setEnabled(!busy);
        });
        ai.result.observe(a, data -> {
            if (data == null) return;
            ai.consume();
            try { show(data); }
            catch (Exception e) { ai.status.setValue("返回格式或车辆状态不匹配，未执行。"); }
        });
        vm.state.observe(a, ai::feedback);
    }

    private void ask(boolean manual) {
        LinearLayout panel = new LinearLayout(activity);
        panel.setOrientation(LinearLayout.VERTICAL);
        int pad = activity.dp(20);
        panel.setPadding(pad, pad/2, pad, 0);
        EditText input = new EditText(activity);
        input.setMaxLines(4);
        input.setHint(manual ? "车窗开度是什么意思？" : "主驾调到23度，风速调小一档");
        input.setText(manual ? ai.question : ai.message);
        input.setSelection(input.length());
        panel.addView(input);
        Button example = new Button(activity);
        example.setText(manual ? "填入示例 · 风速有几档" : "填入示例 · 双区与车窗");
        example.setOnClickListener(v -> input.setText(manual ? "风速有几档？" : "主驾调到23度，副驾调到24度，右前窗开到50%"));
        panel.addView(example);
        Spinner provider = new Spinner(activity);
        ArrayList<String> ids = new ArrayList<>();
        ids.add("");
        ArrayAdapter<String> options = new ArrayAdapter<>(activity, android.R.layout.simple_spinner_item);
        options.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        options.add("离线模式");
        provider.setAdapter(options);
        provider.setEnabled(false);
        provider.setMinimumHeight(activity.dp(44));
        panel.addView(provider);
        TextView notice = activity.text("正在读取服务端模型配置…",12,activity.muted);
        panel.addView(notice);
        ai.loadProviders(list -> {
            if (activity.isFinishing() || activity.isDestroyed()) return;
            if (list == null) {
                notice.setText("无法读取模型列表，请检查后端及端口转发。");
                return;
            }
            for (int i=0; i<list.length(); i++) {
                JSONObject item=list.optJSONObject(i);
                if (item==null || item.optString("id").isEmpty()) continue;
                ids.add(item.optString("id"));
                options.add(item.optString("label")+" · "+item.optString("model"));
            }
            provider.setEnabled(ids.size()>1);
            notice.setText(ids.size()==1 ? "当前仅离线，请在后端启用模型。"
                    : manual ? "选择模型会向对应服务发送问题和手册摘录。"
                    : "选择模型会向对应服务发送指令和座舱参数。");
        });
        new AlertDialog.Builder(activity).setTitle(manual ? "查询操作手册" : "描述座舱操作")
            .setView(panel).setNegativeButton("取消", null)
            .setPositiveButton(manual ? "查询" : "预览计划", (d,w) -> {
                String message = input.getText().toString().trim();
                if (message.isEmpty()) return;
                try {
                    int selected = provider.getSelectedItemPosition();
                    JSONObject request = new JSONObject().put("message",message).put("online",selected>0);
                    if (selected>0) request.put("provider",ids.get(selected));
                    if (manual) ai.question = message;
                    else {
                        ai.message = message;
                        ai.initial = vm.state.getValue().copy();
                        ai.created = SystemClock.elapsedRealtime();
                        request.put("state", snapshot(ai.initial));
                    }
                    ai.request(manual ? "/manual" : "/plan", request);
                } catch (Exception e) { ai.status.setValue("尚未取得座舱状态，请检查连接。"); }
            }).show();
    }

    private JSONObject snapshot(VehicleState s) throws JSONException {
        double left = vm.real ? s.driverExact : s.target;
        double right = vm.real ? s.passengerExact : s.passengerTarget;
        return new JSONObject().put("driver", Double.isFinite(left) ? left : JSONObject.NULL)
                .put("passenger", Double.isFinite(right) ? right : JSONObject.NULL)
                .put("fan",s.fan).put("fan_min",s.fanMin).put("fan_max",s.fanMax)
                .put("temp_min",s.tempMin).put("temp_max",s.tempMax).put("step",s.tempStep)
                .put("hvac",s.hvacAvailable).put("windows",new JSONArray(s.windows));
    }

    private void show(JSONObject data) throws JSONException {
        if ("/manual".equals(data.getString("kind"))) {
            StringBuilder out = new StringBuilder(data.getString("answer"));
            JSONArray sources = data.getJSONArray("sources");
            for (int i=0; i<sources.length(); i++) {
                JSONObject source = sources.getJSONObject(i);
                out.append("\n\n").append(source.getString("source"));
                if (!source.getString("text").equals(data.getString("answer"))) out.append("\n").append(source.getString("text"));
            }
            ai.status.setValue(data.getString("answer"));
            new AlertDialog.Builder(activity).setTitle("rag".equals(data.optString("mode")) ? "手册问答" : "手册原文")
                .setMessage(out.toString()).setPositiveButton("关闭", null).show();
            return;
        }
        String q = data.getString("clarification");
        if (!q.isEmpty()) { ai.status.setValue(q); return; }
        JSONArray actions = data.getJSONArray("actions");
        ArrayList<CabinPlan.Step> steps = new ArrayList<>();
        for (int i=0;i<actions.length();i++) {
            JSONObject action = actions.getJSONObject(i);
            if (!(action.get("area") instanceof Integer) || !(action.get("value") instanceof Number))
                throw new JSONException("invalid number");
            steps.add(new CabinPlan.Step(action.getString("tool"),action.getInt("area"),action.getDouble("value")));
        }
        CabinPlan plan = new CabinPlan(steps,ai.initial,vm.real,ai.created);
        plan.preflight(vm.state.getValue(), SystemClock.elapsedRealtime());
        ai.status.setValue("计划已生成，尚未执行。");
        new AlertDialog.Builder(activity).setTitle("核对操作 · " + (vm.can ? "CAN 仿真" : vm.real ? "AAOS" : "本地演示"))
            .setMessage(plan.preview() + "\n各项独立执行，部分失败不会回滚。调温不会自动开启空调。")
            .setNegativeButton("取消", (d,w) -> ai.status.setValue("已取消，未发送指令。"))
            .setPositiveButton("确认执行", (d,w) -> ai.dispatch(plan,vm)).show();
    }
}
