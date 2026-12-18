package com.carcontrol.demo;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;

/** Pure Java guard shared by preview, confirmation and feedback. */
public final class CabinPlan {
    public static final class Step {
        public final String tool;
        public final int area;
        public final double value;

        public Step(String tool, int area, double value) {
            this.tool = tool;
            this.area = area;
            this.value = value;
        }

        String channel(boolean remote) {
            if ("set_window".equals(tool)) return "window:" + area;
            if ("set_fan".equals(tool)) return "fan:0";
            return (area == 0 ? "target" : "passenger") + (remote ? "Exact" : "") + ":0";
        }

        double current(VehicleState s, boolean remote) {
            switch (tool) {
                case "set_temperature":
                    require(area == 0 || area == 1);
                    if (remote) return area == 0 ? s.driverExact : s.passengerExact;
                    return area == 0 ? s.target : s.passengerTarget;
                case "set_fan":
                    require(area == 0);
                    return s.fan;
                case "set_window":
                    require(area >= 0 && area < 4);
                    return s.windows[area];
                default: throw new IllegalArgumentException("未知工具");
            }
        }

        void check(VehicleState s, boolean remote) {
            double before = current(s, remote);
            require(Double.isFinite(before) && before >= 0 && Double.isFinite(value));
            if ("set_window".equals(tool)) {
                require(value == Math.rint(value) && value >= 0 && value <= 100);
            } else if ("set_temperature".equals(tool)) {
                require(s.hvacAvailable && value >= 16 && value <= 30 && value >= s.tempMin && value <= s.tempMax);
                double units = (value - s.tempMin) / s.tempStep;
                require(Math.abs(units - Math.rint(units)) < .001);
            } else {
                require(s.hvacAvailable && value == Math.rint(value) && value >= 1 && value <= 10
                        && value >= s.fanMin && value <= s.fanMax);
            }
        }

        String label() {
            if ("set_temperature".equals(tool)) return area == 0 ? "主驾目标温度" : "副驾目标温度";
            if ("set_fan".equals(tool)) return "风速";
            return new String[]{"左前窗","右前窗","左后窗","右后窗"}[area];
        }

        String format(double n) {
            String unit = "set_window".equals(tool) ? "%" : "set_fan".equals(tool) ? " 档" : "°C";
            return (n == Math.rint(n) ? String.valueOf((int)n) : String.format(Locale.ROOT, "%.1f", n)) + unit;
        }
    }

    static void require(boolean ok) {
        if (!ok) throw new IllegalArgumentException("操作与当前车辆能力不匹配，请重新生成");
    }

    final List<Step> steps;
    final VehicleState base;
    final boolean remote;
    final long created;

    public CabinPlan(List<Step> items, VehicleState initial, boolean remote, long created) {
        require(initial != null && items.size() >= 1 && items.size() <= 6);
        steps = new ArrayList<>(items);
        base = initial.copy();
        this.remote = remote;
        this.created = created;
        HashSet<String> seen = new HashSet<>();
        for (Step step : steps) {
            step.check(base, remote);
            require(seen.add(step.channel(remote)));
        }
    }

    public String preview() {
        StringBuilder out = new StringBuilder();
        for (Step step : steps) {
            out.append(step.label()).append("    ").append(step.format(step.current(base, remote)))
               .append("  →  ").append(step.format(step.value)).append('\n');
        }
        return out.toString();
    }

    public void preflight(VehicleState now, long time) {
        if (now == null || time - created > 60000) throw new IllegalArgumentException("计划已过期，请重新生成");
        for (Step step : steps) {
            step.check(now, remote);
            String key = step.channel(remote);
            String status = now.commands.getOrDefault(key, "");
            if (step.current(now, remote) != step.current(base, remote)
                    || !status.equals(base.commands.getOrDefault(key, ""))
                    || status.contains("等待") || status.contains("发送中") || status.contains("执行中")
                    || status.contains("已接受")) {
                throw new IllegalArgumentException("车辆状态有变化或指令仍在执行，请重新生成");
            }
        }
    }

    public String report(VehicleState state, boolean expired) {
        StringBuilder out = new StringBuilder();
        boolean waiting = false;
        for (Step step : steps) {
            String key = step.channel(remote);
            String response = state.commands.getOrDefault(key, "");
            double actual = step.current(state, remote);
            boolean arrived = Math.abs(actual - step.value) < .01;
            boolean error = response.matches(".*(失败|拒绝|不可用|超时|中断|替代|未连接|未知).*");
            boolean ack = response.matches(".*(已完成|反馈确认完成|系统回调已确认).*");
            String result;
            if (step.current(base, remote) == step.value) result = arrived ? "已是目标值" : "状态已变化";
            else if (arrived && ack) result = "已确认";
            else if (error && !response.equals(base.commands.get(key))) result = "未确认 · " + response;
            else if (expired) result = "回读超时，结果未知";
            else { waiting = true; result = "等待反馈"; }
            out.append(step.label()).append("  ").append(step.format(step.value)).append("  ").append(result).append('\n');
        }
        return waiting ? null : out.toString().trim();
    }
}
