import unittest
from copy import deepcopy
from crypto_radar.fet_full import project, na, lines, PATHS


def fixture():
    t='2000-01-01T00:00:01Z'
    i=dict(chain_id='fetchhub-4', height='42', denom='afet', decimals=18, block_time=t, known_at=t,
           pit_real=False, population='NATIVE_FETCHHUB_ONLY', native_supply_afet='100000000000000000000',
           bonded_afet='25000000000000000000', not_bonded_pool_afet='1000000000000000000',
           native_supply_fet='100', bonded_fet='25', not_bonded_pool_fet='1', bonded_share_pct='25',
           bonded_share_ratio=dict(numerator='25000000000000000000',denominator='100000000000000000000'))
    return dict(status='CALCULADO_OBSERVACIONAL',source='fetch-rest.publicnode.com',requests=4,body_bytes=40,
                elapsed_s=1,indicators=i,receipts=[dict(path=p,bytes=10,sha256='a'*64,received_at=t) for p in PATHS])


class FullTests(unittest.TestCase):
    def test_projection(self):
        result=project(fixture(),946684800,946684801)
        self.assertEqual(result['indicators']['bonded_share_pct'],'25')
        self.assertFalse(result['authorization_operational'])
        self.assertFalse(result['pit_historical'])
        self.assertIn('25', '\n'.join(lines(result)))

    def test_rejections(self):
        mutations=[('height','0'),('pit_real',True),('bonded_share_pct','26'),('native_supply_fet','101'),
                   ('not_bonded_pool_afet','100000000000000000000'),('block_time','1999-12-31T23:57:00Z'),
                   ('known_at','2000-01-01T00:00:02Z'),('population','GLOBAL')]
        for key,value in mutations:
            r=fixture(); r['indicators'][key]=value
            with self.subTest(key=key), self.assertRaises(ValueError): project(r,946684800,946684801)
        for key,value in [('requests',5),('body_bytes',39),('elapsed_s',16),('source','other')]:
            r=fixture(); r[key]=value
            with self.subTest(key=key), self.assertRaises(ValueError): project(r,946684800,946684801)
        r=fixture(); r['receipts'][2]['received_at']='1999-12-31T23:59:59Z'
        with self.assertRaises(ValueError): project(r,946684800,946684801)

    def test_na(self):
        result=na(946684800,'NA_ORCAMENTO')
        self.assertEqual(result['indicators'],{})
        self.assertIn('nenhum valor anterior','\n'.join(lines(result)))

if __name__=='__main__': unittest.main()
