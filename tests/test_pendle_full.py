import json
import unittest
from copy import deepcopy
from crypto_radar import pendle_chain as chain, pendle_full as p
from test_pendle_chain import fixture


def snapshot(cut=1000):
    original,_=fixture()
    def transport(body,timeout,cap):
        response=json.loads(original(body,timeout,cap))
        if response['id'] in (2,12):
            response['result']['timestamp']=hex(cut)
        return json.dumps(response).encode()
    return chain.observe(transport,clock=lambda:cut+1,tick=lambda:0)


class ProjectionTests(unittest.TestCase):
    def test_projection(self):
        raw=snapshot()
        b=p.project(raw,1000,1001)
        self.assertEqual(b['indicators'],raw['indicators'])
        self.assertEqual(b['receipts'],raw['receipts'])
        self.assertIn('Residual após exclusões: 60','\n'.join(p.lines(b)))

    def test_fail_closed(self):
        for key,value in [('requests',13),('body_bytes',1),('elapsed_s',16),('source','other'),
                          ('authorization_operational',True)]:
            r=snapshot();r[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): p.project(r,1000,1001)
        for key,value in [('chain_id',2),('height','0'),('pit_historical',True),('block_hash','0x'+'b'*64),
                          ('known_at_s',1002),('block_age_s',2),('documented_excluded_share_pct','41')]:
            r=snapshot();r['indicators'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): p.project(r,1000,1001)
        for key,value in [('request_sha256','b'*64),('received_s',999),('id',9),('method','eth_sendRawTransaction')]:
            r=snapshot();r['receipts'][3][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): p.project(r,1000,1001)
        for field in ('raw_uint256','decimal_18'):
            r=snapshot();r['indicators'][field]['residual_after_documented_exclusions']='1'
            with self.assertRaises(ValueError): p.project(r,1000,1001)

    def test_na(self):
        self.assertEqual(p.na(1000)['indicators'],{})
        self.assertIn('nenhum valor anterior','\n'.join(p.lines(p.na(1000))))
