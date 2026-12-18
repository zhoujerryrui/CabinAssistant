import com.carcontrol.demo.*;
import java.util.Arrays;
public class CabinPlanTest {
    static int n;
    static void ok(boolean x) { if(!x)throw new AssertionError("case "+n); n++; }
    static void reject(Runnable r) {
        try {r.run();throw new AssertionError("accepted invalid step");}
        catch(IllegalArgumentException expected){n++;}
    }
    public static void main(String[] args) {
        VehicleState s=new VehicleState();
        CabinPlan.Step t=new CabinPlan.Step("set_temperature",0,23);
        CabinPlan.Step w=new CabinPlan.Step("set_window",1,50);
        CabinPlan p=new CabinPlan(Arrays.asList(t,w),s,false,10);
        p.preflight(s,20);
        ok(p.preview().contains("右前窗"));
        ok(p.report(s,false)==null);
        reject(()->p.preflight(s,70000));
        reject(()->new CabinPlan(Arrays.asList(t,t),s,false,0));
        reject(()->new CabinPlan(Arrays.asList(new CabinPlan.Step("set_temperature",0,23.5)),s,false,0));
        reject(()->new CabinPlan(Arrays.asList(new CabinPlan.Step("set_fan",0,Double.NaN)),s,false,0));
        reject(()->new CabinPlan(Arrays.asList(new CabinPlan.Step("set_window",4,20)),s,false,0));
        s.target=23;
        reject(()->p.preflight(s,100));
        s.commands.put("target:0","#1 已完成");
        ok(p.report(s,false)==null);
        s.commands.put("window:1","#2 超时");
        ok(p.report(s,false).contains("未确认"));
        s.commands.put("window:1","#2 已完成");
        ok(p.report(s,true).contains("结果未知"));
        s.windows[1]=50;
        ok(!p.report(s,false).contains("未知"));
        System.out.println(n+" cabin plan checks passed");
    }
}
