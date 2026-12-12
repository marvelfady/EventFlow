"""Exercise multiple C++ decorators and add-on snapshots against an isolated SQLite database."""
import datetime, unittest
from test_eventflow import Integration

class AddonTest(Integration):
 def test_addons(self):
  admin=self.client();customer=self.client()
  self.act(admin,'login',email='admin@example.test',password='test-admin-password')
  self.act(customer,'register',name='Addon guest',email='addons@example.test',password='test-customer-password')
  fields=dict(name='Add-on showcase',category='Music',venue_id=1,starts=(datetime.datetime.now()+datetime.timedelta(days=30)).isoformat(timespec='minutes'),description='Test',standard='450',vip='750',discount=10,service='0',image='music.jpg',addon_parking='100',addon_refreshments='75',addon_merchandise='0')
  self.act(admin,'event',**fields)
  eid=next(e['id'] for e in self.req(admin)['events'] if e['name']==fields['name'])
  data=dict(event=eid,seats=['S1-1','V1-1'],addons=['parking','refreshments'])
  q=self.act(customer,'quote',**data);self.assertEqual(q['total'],143000);self.assertEqual(q['items'],[['Standard',58000],['VIP',85000]])
  self.assertEqual(q['addons'],{'parking':10000,'refreshments':7500})
  self.assertEqual(self.act(customer,'quote',event=eid,seats=['S1-1'])['total'],40500)
  for invalid in [['parking','parking'],['merchandise'],['fake'],[{'price':1}]]:self.act(customer,'quote',400,event=eid,seats=['S1-1'],addons=invalid)
  self.act(customer,'event',403,**fields)
  self.act(customer,'book',400,**data,expected_total=q['total'],expected_addons={'parking':1},payment='success')
  self.act(customer,'book',400,**data,payment='failure')
  b=self.act(customer,'book',**data,expected_total=q['total'],expected_addons=q['addons'],payment='success');self.assertEqual(b['total'],143000)
  self.act(admin,'event',**dict(fields,id=eid,addon_parking='200'))
  order=next(x for x in self.req(customer)['bookings'] if x['id']==b['booking']);self.assertEqual(order['addons'],q['addons']);self.assertEqual(order['total'],143000)
  self.act(admin,'cancel_event',id=eid);order=next(x for x in self.req(customer)['bookings'] if x['id']==b['booking']);self.assertEqual(order['refund_amount'],143000)
  self.assertEqual(order['addons'],q['addons'])

if __name__=='__main__':unittest.main(verbosity=2)
