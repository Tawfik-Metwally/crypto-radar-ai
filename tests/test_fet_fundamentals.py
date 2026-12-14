import unittest
from crypto_radar.fet_fundamentals import calculate


def fixture():
    t = '2000-01-01T00:00:00Z'
    block = {'result':{'block':{'header':{'chain_id':'fetchhub-4','height':'42','time':t}}}}
    h = [('Grpc-Metadata-X-Cosmos-Block-Height','42')]
    p = ({'params':{'bond_denom':'afet'}}, h.copy(), t)
    s = ({'amount':{'denom':'afet','amount':'100000000000000000003'}}, h.copy(), t)
    k = ({'pool':{'bonded_tokens':'25000000000000000000','not_bonded_tokens':'1000000000000000000'}},h.copy(),t)
    return [block,p,s,k], {'observed_at':t,'cut':t}


class TestNativeFundamentals(unittest.TestCase):
    def test_snapshot(self):
        args, kw = fixture()
        r = calculate(*args, **kw)
        self.assertEqual(r['native_supply_fet'], '100.000000000000000003')
        self.assertEqual(r['bonded_fet'], '25')
        self.assertEqual(r['not_bonded_pool_fet'], '1')
        self.assertEqual(r['bonded_share_pct'], '24.9999999999999999992500')
        self.assertFalse(r['pit_real'])

    def test_reject_inconsistent_observations(self):
        mutations = [
            lambda x: x[0]['result']['block']['header'].update(chain_id='wrong'),
            lambda x: x[1][1].clear(),
            lambda x: x[2][1].append(('x-cosmos-block-height','43')),
            lambda x: x[2][0]['amount'].update(denom='other'),
            lambda x: x[1][0]['params'].update(bond_denom='other'),
            lambda x: x[2][0]['amount'].update(amount='0'),
            lambda x: x[3][0]['pool'].update(bonded_tokens='100000000000000000004'),
            lambda x: x[3][0]['pool'].update(not_bonded_tokens='1.0'),
            lambda x: x[0]['result']['block']['header'].update(time='2000-01-02T00:00:00Z'),
            lambda x: x[0]['result']['block']['header'].update(time='2000-01-01T00:00:00.000000001Z'),
        ]
        for i, mutate in enumerate(mutations):
            with self.subTest(i=i):
                args, kw = fixture()
                mutate(args)
                with self.assertRaises(ValueError): calculate(*args, **kw)

    def test_reject_receipt_after_cut(self):
        args, kw = fixture()
        args[3] = (*args[3][:2], '2000-01-01T00:00:01Z')
        with self.assertRaises(ValueError): calculate(*args, **kw)


if __name__ == '__main__': unittest.main()
