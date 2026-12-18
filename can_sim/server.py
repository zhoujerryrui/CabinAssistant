"""Teaching CAN protocol. No physical CAN or OEM protocol. Standard-library only."""
import json, struct, threading, time, uuid
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 8 bytes: area:u8, value:u16 LE, request token:u32 LE, moving:u8.
IDS = {'window':0x301, 'temperature':0x302, 'fan':0x303, 'power':0x304}
def encode(kind, area, value, token, moving=0):
    limits={'window':(3,0,100),'temperature':(1,160,300),'fan':(0,1,5),'power':(0,0,1)}
    if kind not in limits: raise ValueError('unsupported signal')
    a,lo,hi=limits[kind]
    if any(type(x) is not int for x in (area,value,token,moving)) or not 0<=area<=a or not lo<=value<=hi or not 0<=token<=0xffffffff or moving not in (0,1): raise ValueError('invalid signal')
    return struct.pack('<BHIB',area,value,token,moving)
def decode(can_id, data):
    kind=next((k for k,v in IDS.items() if can_id in (v,v+0x100)),None)
    if kind is None or len(data)!=8: raise ValueError('invalid frame')
    a,v,t,m=struct.unpack('<BHIB',data)
    encode(kind,a,v,t,m)
    return kind,a,v,t,m

class Simulation:
    def __init__(self):
        self.lock=threading.RLock(); self.session=uuid.uuid4().hex
        self.ecu={('window',i):0 for i in range(4)}
        self.ecu.update({('temperature',0):220,('temperature',1):220,('fan',0):2,('power',0):0})
        self.observed={}; self.targets={}; self.requests={}; self.logs=deque(maxlen=300)
        self.drop=False; self.online=True; self.delay=0; self.queue=[]; self.seq=0
    def frame(self, cid, data):
        k,a,v,t,m=decode(cid,data); self.seq+=1
        self.logs.append(dict(seq=self.seq,time=round(time.time(),3),direction='TX' if cid<0x400 else 'RX',id=hex(cid),data=data.hex(' '),signal=f'{k}[{a}]={v}',token=t,moving=m))
        return k,a,v,t,m
    def command(self, obj):
        k,a,v,t=obj['kind'],obj['area'],obj['value'],obj['token']; data=encode(k,a,v,t)
        with self.lock:
            if not self.online: raise ValueError('controller offline')
            key=(k,a)
            if t in self.requests: raise ValueError('duplicate token')
            old=self.targets.get(key)
            if old and old[1] in self.requests and self.requests[old[1]]['status']=='pending': self.requests[old[1]]['status']='superseded'
            self.requests[t]={'status':'pending','started':time.monotonic(),'kind':k,'area':a,'value':v}
            # Virtual bus delivers a serialized frame to the ECU decoder.
            k,a,v,t,_=self.frame(IDS[k],data); self.targets[(k,a)]=(v,t)
            while len(self.requests)>200: del self.requests[next(iter(self.requests))]
    def tick(self, dt=.1):
        with self.lock:
            now=time.monotonic()
            if self.online:
                for key,current in list(self.ecu.items()):
                    goal,token=self.targets.get(key,(current,0)); kind,area=key
                    value=current+max(-5,min(5,goal-current)) if kind=='window' else goal
                    self.ecu[key]=value
                    data=encode(kind,area,value,token,int(value!=goal))
                    if not self.drop: self.queue.append((now+self.delay,IDS[kind]+0x100,data))
            for r in self.requests.values():
                if r['status']=='pending' and now-r['started']>4:r['status']='timeout'
            ready=[x for x in self.queue if x[0]<=now]; self.queue=[x for x in self.queue if x[0]>now]
            for _,cid,data in ready:
                k,a,v,t,m=self.frame(cid,data); self.observed[(k,a)]={'value':v,'at':now}
                r=self.requests.get(t)
                if r and r['status']=='pending' and r['value']==v and not m:
                    r['status']='success';r['latency_ms']=round((now-r['started'])*1000)
            for r in self.requests.values():
                if r['status']=='pending' and now-r['started']>4:r['status']='timeout'
    def snapshot(self):
        with self.lock:
            now=time.monotonic()
            return {'session':self.session,'signals':[{'kind':k,'area':a,'value':v['value'],'fresh':now-v['at']<1.5} for (k,a),v in self.observed.items()], 'requests':{str(k):v for k,v in self.requests.items()},'logs':list(self.logs),'faults':{'drop':self.drop,'online':self.online,'delay':self.delay}}
SIM=Simulation()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,code,obj):
        data=json.dumps(obj).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path=='/state':self.reply(200,SIM.snapshot())
        else:self.reply(404,{'error':'not found'})
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=4096:raise ValueError('invalid body')
            obj=json.loads(self.rfile.read(n))
            if self.path=='/command':SIM.command(obj)
            elif self.path=='/fault':
                with SIM.lock:
                    name=obj['name'];value=obj['value']
                    if name in ('drop','online') and type(value) is bool:setattr(SIM,name,value)
                    elif name=='delay' and type(value) in (int,float) and value in (0,1,5):SIM.delay=value
                    else:raise ValueError('invalid fault')
                    SIM.queue.clear()
            else:raise ValueError('unknown endpoint')
            self.reply(200,{'accepted':True})
        except (ValueError,KeyError,TypeError,struct.error) as e:self.reply(400,{'error':str(e)})
def main():
    def run():
        while True:SIM.tick();time.sleep(.1)
    threading.Thread(target=run,daemon=True).start()
    print('CAN simulation: http://127.0.0.1:8767 (Ctrl+C to stop)',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8767),Handler).serve_forever()
if __name__=='__main__':main()
