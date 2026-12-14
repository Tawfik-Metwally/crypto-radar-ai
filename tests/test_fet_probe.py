import json
import unittest
from crypto_radar.fet_probe import observe


class TestProbe(unittest.TestCase):
    def test_chain(self):
        t = '2000-01-01T00:00:00Z'
        header = {'chain_id':'fetchhub-4','height':'42','time':t}
        inputs = [
            {'block':{'header':header},'sdk_block':{'header':header}},
            {'params':{'bond_denom':'afet'}},
            {'amount':{'denom':'afet','amount':'100000000000000000000'}},
            {'pool':{'bonded_tokens':'25000000000000000000','not_bonded_tokens':'1000000000000000000'}},
        ]
        paths = ['/cosmos/base/tendermint/v1beta1/blocks/latest',
                 '/cosmos/staking/v1beta1/params',
                 '/cosmos/bank/v1beta1/supply/by_denom?denom=afet',
                 '/cosmos/staking/v1beta1/pool']
        for mismatched in (False, True):
            seen = []
            def get(path, headers, timeout, cap):
                i = len(seen)
                seen.append(path)
                self.assertEqual(path, paths[i])
                self.assertEqual(headers, {} if i == 0 else {'x-cosmos-block-height':'42'})
                self.assertGreater(cap, 0)
                self.assertLessEqual(timeout, 4)
                return json.dumps(inputs[i]).encode(), [('x-cosmos-block-height','43' if mismatched and i == 2 else '42')]
            if mismatched:
                with self.assertRaises(ValueError):
                    observe(get, now=lambda:t, clock=lambda:0)
            else:
                r = observe(get, now=lambda:t, clock=lambda:0)
                self.assertEqual(r['indicators']['bonded_share_pct'],'25')
                self.assertEqual(r['requests'],4)
                self.assertEqual(r['body_bytes'],sum(x['bytes'] for x in r['receipts']))
            self.assertEqual(seen,paths[:3] if mismatched else paths)


if __name__ == '__main__': unittest.main()
