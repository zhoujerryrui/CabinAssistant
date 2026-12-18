import unittest,time
from unittest.mock import patch
from server import Simulation,encode,decode
class SimulationTests(unittest.TestCase):
 def test_codec(self):
  frame=encode('temperature',1,235,123)
  self.assertEqual(frame.hex(),'01eb007b00000000')
  self.assertEqual(decode(0x402,frame),('temperature',1,235,123,0))
 def test_reject(self):
  for args in [('window',4,0,1),('window',0,101,1),('temperature',0,150,1),('fan',0,2.5,1),('power',0,True,1)]:
   with self.assertRaises(ValueError):encode(*args)
  with self.assertRaises(ValueError):decode(0x999,b'12345678')
  with self.assertRaises(ValueError):decode(0x301,b'')
 def test_window_closed_loop(self):
  s=Simulation();s.command(dict(kind='window',area=1,value=50,token=1))
  self.assertNotIn(('window',1),s.observed)
  s.tick();self.assertEqual(s.ecu[('window',1)],5);self.assertEqual(s.requests[1]['status'],'pending')
  for _ in range(9):s.tick()
  self.assertEqual(s.requests[1]['status'],'success');self.assertEqual(s.observed[('window',1)]['value'],50)
 def test_latest_target(self):
  s=Simulation();s.command(dict(kind='window',area=1,value=100,token=1));s.tick()
  s.command(dict(kind='window',area=1,value=0,token=2));s.tick()
  self.assertEqual(s.requests[1]['status'],'superseded');self.assertEqual(s.requests[2]['status'],'success')
 def test_timeout_and_recovery(self):
  s=Simulation();s.drop=True
  with patch('server.time.monotonic',return_value=10):s.command(dict(kind='fan',area=0,value=4,token=1));s.tick()
  with patch('server.time.monotonic',return_value=15):s.tick()
  self.assertEqual(s.requests[1]['status'],'timeout');self.assertEqual(s.ecu[('fan',0)],4);self.assertNotIn(('fan',0),s.observed)
  s.drop=False;s.tick();self.assertEqual(s.observed[('fan',0)]['value'],4)
  self.assertEqual(s.requests[1]['status'],'timeout')
 def test_delayed_feedback(self):
  s=Simulation();s.delay=1
  with patch('server.time.monotonic',return_value=10):s.command(dict(kind='power',area=0,value=1,token=1));s.tick()
  self.assertEqual(s.requests[1]['status'],'pending')
  with patch('server.time.monotonic',return_value=11.1):s.tick()
  self.assertEqual(s.requests[1]['status'],'success')
 def test_late_feedback_stays_timeout(self):
  s=Simulation();s.delay=5
  with patch('server.time.monotonic',return_value=10):s.command(dict(kind='fan',area=0,value=4,token=1));s.tick()
  with patch('server.time.monotonic',return_value=15.1):s.tick()
  self.assertEqual(s.requests[1]['status'],'timeout')
  self.assertEqual(s.observed[('fan',0)]['value'],4)
 def test_offline_stale(self):
  s=Simulation()
  with patch('server.time.monotonic',return_value=10):s.tick()
  s.online=False
  with patch('server.time.monotonic',return_value=12):self.assertTrue(all(not x['fresh'] for x in s.snapshot()['signals']))
  with self.assertRaises(ValueError):s.command(dict(kind='fan',area=0,value=2,token=1))
if __name__=='__main__':unittest.main()
