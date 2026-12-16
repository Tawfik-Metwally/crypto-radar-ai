"""End-to-end offline proof of coexistence with FET and FULL-only effects."""
from datetime import datetime, timezone
from hashlib import sha256
from inspect import signature
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from crypto_radar import incremental_delivery as delivery
from crypto_radar.f5_integration import collect_f5_local
from test_pendle_full import snapshot
from test_fet_full import fixture as fet_fixture
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
from test_incremental_delivery import NEW_CUT, NEW_REVISIONS, REVISIONS, read, receipt, sqlite_projection, world


class PendleDelivery(unittest.TestCase):
    def test_wrapper(self):
        self.assertEqual(signature(collect_f5_local),signature(delivery.collect_incremental_report))
        hook=Mock()
        with patch.object(delivery,'collect_incremental_report') as spy:
            collect_f5_local(object(),CUT,SETTINGS,SyntheticSpot(),portfolio=Mock(),pendle_capture=hook)
            self.assertIs(spy.call_args.kwargs['pendle_capture'],hook)
            collect_f5_local(object(),CUT,SETTINGS,SyntheticSpot(),portfolio=Mock())
            self.assertNotIn('pendle_capture',spy.call_args.kwargs)
        hook.assert_not_called()

    def test_full_coexistence_and_no_pulse(self):
        # world() freezes the report clock at CUT; timestamps must be within that second.
        raw=snapshot(CUT)
        for row in raw['receipts']: row['received_s']=CUT
        raw['indicators'].update(known_at_s=CUT,block_age_s=0)
        fet=fet_fixture()
        stamp=datetime.fromtimestamp(CUT,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        fet['indicators'].update(block_time=stamp,known_at=stamp)
        for row in fet['receipts']: row['received_at']=stamp
        order=[]
        def f(*_):
            order.append('fet')
            return fet
        def p(*_):
            order.append('pendle')
            return raw
        hook=Mock(side_effect=p)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            results=[]
            for name,callback in [('base',None),('enriched',hook),('na',lambda *_:None),
                                  ('invalid',lambda *_:dict(raw,requests=13))]:
                with world() as calls:
                    results.append(delivery.collect_incremental_report(root/name,CUT,SETTINGS,SyntheticSpot(),
                        portfolio=calls['portfolio'],revisions=REVISIONS,enabled=True,run_id=42,
                        fet_capture=f,pendle_capture=callback))
                    calls['portfolio'].assert_called_once()
            self.assertTrue(all(x==results[0] for x in results))
            self.assertEqual(results[0][1],0)
            self.assertEqual(order,['fet','fet','pendle','fet','fet'])
            base=read(root/'base','radar.json')
            self.assertEqual(base['fet_fundamentals_v1']['state'],'CALCULADO_OBSERVACIONAL')
            for name,state in [('enriched','CALCULADO_OBSERVACIONAL'),('na','NA_DIREITO_OU_ORCAMENTO'),
                               ('invalid','NA_L5D_RESULTADO')]:
                enriched=read(root/name,'radar.json')
                b=enriched.pop('pendle_fundamentals_v1')
                self.assertEqual(b['state'],state)
                self.assertEqual(base,enriched)
                self.assertEqual(sqlite_projection(root/'base'/'historico.sqlite3'),
                                 sqlite_projection(root/name/'historico.sqlite3'))
            m=read(root/'enriched')
            for name in ('radar.json','radar.md'):
                data=(root/'enriched'/name).read_bytes()
                self.assertEqual(m['arquivos'][name],dict(bytes=len(data),sha256=sha256(data).hexdigest()))
            self.assertIn('Fundamentos PENDLE',(root/'enriched'/'radar.md').read_text(encoding="utf-8"))
            with world(NEW_CUT) as calls:
                delivery.collect_incremental_report(root/'pulse',NEW_CUT,SETTINGS,SyntheticSpot(),
                    portfolio=calls['portfolio'],revisions=NEW_REVISIONS,enabled=True,mode='PULSE',
                    run_id=43,verified_full=receipt(root/'enriched'),pendle_capture=hook,fet_capture=f)
            hook.assert_called_once()
            self.assertEqual(order,['fet','fet','pendle','fet','fet'])
            self.assertNotIn('pendle_fundamentals_v1',read(root/'pulse','pulso_privado.json'))
