import json
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app, QUIZ, MENU, REWARDS


class TestGameRewards(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        password = secrets.token_urlsafe(24)
        with patch.dict(os.environ, RESTAURANT_PASSWORD=password):
            app = create_app(Path(temp.name) / 'test.db')
        app.testing = True
        self.c = app.test_client()
        self.staff = app.test_client()
        self.staff.get('/ops/login')
        with self.staff.session_transaction() as session:
            self.staff_csrf = session['csrf']
        self.staff.post('/ops/login', data=dict(csrf=self.staff_csrf, password=password))
        self.staff.get('/ops/floor')
        with self.staff.session_transaction() as session:
            self.staff_csrf = session['csrf']
        self.url = self.c.get('/m/1').location
        self.c.get(self.url+'?view=extras')
        with self.c.session_transaction() as session:
            self.csrf = session['csrf']

    def action(self, name, oid, **kwargs):
        r = self.staff.post(f'/ops/action/{name}/{oid}', data=dict(csrf=self.staff_csrf, **kwargs))
        self.assertEqual(r.status_code, 302)
        self.assertNotIn('login', r.location)

    def wallet(self):
        return self.c.get(self.url+'/games/standings?seating=seating-0').json

    def play(self, game, moves, seed=0, status=200):
        r = self.c.post(self.url+'/games/standings', data=dict(csrf=self.csrf, seating='seating-0',
            game=game, moves=json.dumps(moves), seed=seed, points=100, bonus=999))
        self.assertEqual(r.status_code, status)
        return r.json

    def win_all(self):
        for i, q in enumerate(QUIZ):
            r = self.c.post(self.url+'/quiz', data=dict(csrf=self.csrf, visit='seating-0',
                nickname='Guest', round=i, answer=q[2]))
            self.assertEqual(r.status_code, 302)
        self.assertEqual(self.wallet()['balance'], 20)
        pattern = [0,1,3,2,1,2,1,2]
        rounds = [
            ('pairs', [0,1,2,3,4,5,6,7,8,9,10,11,2,7,3,11,4,8,5,10,6,9], 3775123),
            ('duel', [1,0,4,8,2,6,7,3], 0),
            ('photo', [0,3,6,7,1], 0),
            ('echo', sum([pattern[:i] for i in range(1,9)], []), 0),
            ('words', ['MASALA','NAAN','KULFI','BIRYANI','SAMOSA'], 256772412),
        ]
        for args in rounds:
            self.assertEqual(self.play(*args)['bonus'], 20)
            self.assertEqual(self.play(*args)['bonus'], 0)
        self.assertEqual(self.wallet()['balance'], 120)

    def redeem(self, item, request_id=None, status=302):
        data = dict(csrf=self.csrf, visit='seating-0', reward=item,
                    request_id=request_id or secrets.token_urlsafe(), cost=0)
        r = self.c.post(self.url+'/redeem', data=data)
        self.assertEqual(r.status_code, status)
        if status == 302:
            self.assertIn('view=orders', r.location)

    def test_awards(self):
        self.play('pairs',[1,1],status=400)
        self.assertEqual(self.play('echo',[1])['bonus'], 0)
        self.assertEqual(self.play('duel',[0,0,3,1,4,2])['bonus'], 0)
        self.assertEqual(self.wallet()['balance'], 0)
        self.win_all()
        self.redeem(6,status=400)
        self.redeem(5,status=409)
        req = secrets.token_urlsafe()
        self.redeem(8,req)
        self.redeem(8,req)
        self.assertEqual(self.wallet()['balance'],20)
        self.action('decline',1)
        self.action('decline',1)
        self.assertEqual(self.wallet()['balance'],120)
        self.redeem(8)
        self.action('close',1)
        self.play('echo',[1],status=409)
        new = self.c.get(self.url+'/games/standings?seating=seating-1').json
        self.assertEqual(new['balance'],120)
        self.assertEqual(new['wins'],{})

    def test_catalog_and_payment_lock(self):
        cart = [dict(id=5, qty=20, size='Regular', spice='Mild')]
        r = self.c.post(self.url+'/order', data=dict(csrf=self.csrf, visit='seating-0', guests=4,
            request_id=secrets.token_urlsafe(), cart=json.dumps(cart)))
        self.assertEqual(r.status_code,302)
        self.action('send',1)
        for state in ['Queued','Preparing']:
            self.action('ticket',1,station='Drinks',current=state)
        self.action('serve',1)
        self.assertEqual(self.wallet()['balance'],240)
        self.assertIn('Food<strong>240 pts', self.staff.get('/ops/rewards').text)
        for oid,(key,cost) in enumerate(REWARDS.items(),2):
            self.redeem(key)
            self.assertEqual(self.wallet()['balance'],240-cost)
            self.assertIn(MENU[key][0]+' (reward)',self.c.get(self.url+'?view=orders').text)
            self.action('decline',oid)
            self.assertEqual(self.wallet()['balance'],240)
        r = self.c.post(self.url+'/pay', data=dict(csrf=self.csrf,visit='seating-0',split=1,method='Cash'))
        self.assertEqual(r.status_code,302)
        self.redeem(8,status=409)
        self.assertEqual(self.wallet()['balance'],240)

    def test_staff_rewards(self):
        self.assertEqual(self.c.get('/ops/rewards').status_code, 302)
        self.assertIn('No rewards activity yet', self.staff.get('/ops/rewards').text)
        self.win_all()
        html = self.c.get(self.url+'?view=extras').text
        code = html.split('Rewards ID · ')[1].split('<')[0]
        self.redeem(8)
        other = self.staff.application.test_client()
        other.get(self.url+'?view=extras')
        with other.session_transaction() as other_session:
            csrf = other_session['csrf']
        self.assertEqual(other.post(self.url+'/games/standings',data=dict(game='photo',
            seed=0, moves='[0,3,6,7,1]', csrf=csrf, seating='seating-0')).status_code, 200)
        desk = self.staff.get('/ops/rewards').text
        self.assertEqual(desk.count('class="panel ledger-entry"'), 2)
        self.assertIn('Points earned<strong>140</strong>', desk)
        detail = self.staff.get('/ops/rewards?q='+code.lower()).text
        self.assertEqual(detail.count('class="panel ledger-entry"'),1)
        for expected in ['Guest',code,'Masala Chai','Awaiting staff','Games<strong>120 pts',
                         'Pending<strong>100 pts','Available balance</small><strong>20 pts']:
            self.assertIn(expected, detail)
        self.assertIn('No matching customers',self.staff.get('/ops/rewards?table=2').text)
        self.action('decline',1)
        self.action('close',1)
        history = self.staff.get('/ops/rewards?scope=closed&q=guest').text
        self.assertIn('Refunded',history)
        self.assertIn('Redeemed<strong>0 pts',history)
        self.assertIn('Available balance</small><strong>120 pts',history)
        self.assertIn('No matching customers',self.staff.get('/ops/rewards?scope=open').text)

    def test_reward_order(self):
        self.win_all()
        self.redeem(8)
        self.action('send',1)
        for state in ['Queued','Preparing']:
            self.action('ticket',1,station='Drinks',current=state)
        self.action('serve',1)
        self.assertIn('Redeemed<strong>100 pts', self.staff.get('/ops/rewards').text)
        self.assertIn('Free items served<strong>1', self.staff.get('/ops/rewards').text)
        bill = self.c.get(self.url+'?view=bill').text
        self.assertIn('Masala Chai (reward)',bill)
        self.assertIn('No payment is needed',bill)
        self.assertEqual(self.wallet()['balance'],20)
        self.action('close',1)
        self.assertEqual(self.c.get(self.url+'/games/standings?seating=seating-1').json['balance'],20)


if __name__ == '__main__':
    unittest.main()

