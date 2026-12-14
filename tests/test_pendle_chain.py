import json
import unittest
from crypto_radar import pendle_chain as p


def fixture(mutation=None):
    calls = []
    block = dict(hash='0x'+'a'*64,number='0x42',timestamp='0x3e8')
    unit = 10**18
    values = [18,18,100*unit,20*unit,21*unit,10*unit,3*unit,2*unit,4*unit]
    def transport(body,timeout,cap):
        r = json.loads(body)
        calls.append(r)
        i = r['id']
        if i == 1:
            result = '0x1'
        elif i in (2,12):
            result = dict(block)
        else:
            assert r['method']=='eth_call'
            assert r['params'][1]==dict(blockHash=block['hash'],requireCanonical=True)
            result = '0x'+format(values[i-3],'064x')
        out = dict(jsonrpc='2.0',id=i,result=result)
        if mutation:
            mutation(i,out)
        return json.dumps(out).encode()
    return transport,calls


class PendleChainTests(unittest.TestCase):
    def test_full_snapshot(self):
        t,calls=fixture()
        r=p.observe(t,clock=lambda:1010,tick=lambda:0)
        self.assertEqual(r['requests'],12)
        self.assertEqual(r['indicators']['decimal_18']['residual_after_documented_exclusions'],'60')
        self.assertEqual(r['indicators']['decimal_18']['spendle_backing_minus_token_supply'],'1')
        self.assertEqual(r['indicators']['documented_excluded_share_pct'],'40')
        self.assertFalse(r['authorization_operational'])
        self.assertFalse(r['indicators']['pit_historical'])
        self.assertEqual([x['params'][0]['to'] for x in calls[2:11]],[p.PENDLE,p.SPENDLE,p.PENDLE,p.SPENDLE]+[p.PENDLE]*5)
        self.assertEqual([x['params'][0]['data'][-40:] for x in calls[6:11]],[a[2:] for a in p.EXCLUDED.values()])

    def test_fail_closed(self):
        for step,key,value in ((1,'result','0x2'),(2,'result',None),(3,'result','0x12'),(4,'result','0x'+'0'*64),
                               (5,'id',99),(6,'result','0x'+'f'*64),(7,'result','0x'+'f'*64),
                               (8,'error',{'code':-32000}),(12,'result',dict(hash='0x'+'b'*64,number='0x42',timestamp='0x3e8'))):
            def mutation(i,row):
                if i==step: row[key]=value
            t,calls=fixture(mutation)
            with self.subTest(step=step,key=key),self.assertRaises(ValueError):
                p.observe(t,clock=lambda:1010,tick=lambda:0)
            self.assertLessEqual(len(calls),12)
        with self.assertRaises(ValueError): p.observe()
        t,_=fixture()
        with self.assertRaises(ValueError): p.observe(t,clock=lambda:1201,tick=lambda:0)

    def test_exact_arithmetic_and_invalid_population(self):
        self.assertEqual(p.exact(10**18+1),'1.000000000000000001')
        with self.assertRaises(ValueError): p.calculate(100,1,{})
        with self.assertRaises(ValueError): p.calculate(100,1,dict.fromkeys(p.EXCLUDED,21))
        with self.assertRaises(ValueError): p.calculate(100,2,dict.fromkeys(p.EXCLUDED,1))

if __name__=='__main__': unittest.main()
