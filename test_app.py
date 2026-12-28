import os, tempfile, unittest
from pathlib import Path
from app import app, setup

class Flow(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        app.config.update(TESTING=True, DB=str(Path(folder.name)/'test.db'))
        with app.app_context():
            setup()
        self.client = app.test_client()

    def post(self, path, **data):
        token = self.client.get('/state').json['csrf']
        return self.client.post(path, json=data, headers={'X-CSRF':token})

    def test_booking(self):
        self.assertEqual(self.post('/register', name='張三',email='test@example.org',contact='0912345678',password='abcdefgh').status_code,200)
        state = self.client.get('/state').json
        slot = state['slots'][0]['slot']
        cart = [dict(id='1',qty=2,option='')]
        self.assertEqual(self.post('/order',slot=slot,items=cart).status_code,200)
        self.assertEqual(self.client.get('/state').json['orders'][0]['total'],240)

    def test_slot_and_kitchen(self):
        self.test_booking()
        order=self.client.get('/state').json['orders'][0]
        slot=order['slot']
        self.assertEqual(self.post('/admin/status',id=order['id']).status_code,403)
        self.post('/logout')
        self.post('/login',email='admin@skipline.local',password='SkipLine-demo')
        self.assertEqual(self.post('/admin/slot',slot=slot,capacity='1').status_code,200)
        self.assertEqual(self.post('/order',slot=slot,items=order['items']).status_code,409)
        self.assertEqual(self.post('/admin/status',id=order['id'],status='製作中').status_code,200)
        self.post('/login',email='test@example.org',password='abcdefgh')
        self.assertEqual(self.post('/order',id=order['id'],cancel=True).status_code,409)
        self.assertEqual(self.client.get('/state').json['orders'][0]['status'],'製作中')

    def test_edit_cancel(self):
        self.test_booking()
        order=self.client.get('/state').json['orders'][0]
        order['items'][0]['qty']=1
        self.assertEqual(self.post('/order',**order).status_code,200)
        self.assertEqual(self.client.get('/state').json['orders'][0]['total'],120)
        self.post('/order',id=order['id'],cancel=True)
        self.assertEqual(self.client.get('/state').json['slots'][0]['used'],0)

    def test_delete_menu(self):
        self.test_booking()
        self.assertEqual(self.post('/admin/delete-menu',id='1').status_code,403)
        self.post('/login',email='admin@skipline.local',password='SkipLine-demo')
        before=self.client.get('/state').json
        self.assertEqual(self.post('/admin/delete-menu',id='1').status_code,200)
        self.assertEqual(self.post('/admin/delete-menu',id='1').status_code,404)
        self.assertEqual(self.post('/admin/menu',id='1',name='舊品項',category='早餐',
                                   price='120',photo='1').status_code,409)
        with app.app_context():
            setup()
        after=self.client.get('/state').json
        self.assertEqual(after['menu'],[x for x in before['menu'] if x['id']!='1'])
        self.assertEqual(after['orders'],before['orders'])
        self.assertEqual(self.post('/order',slot=after['slots'][0]['slot'],
                                   items=[dict(id='1',qty=1)]).status_code,409)

    def test_checkout_requires_login(self):
        self.assertEqual(self.client.get('/checkout').location, '/login')
