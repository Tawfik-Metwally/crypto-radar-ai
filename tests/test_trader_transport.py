"""Focal transport contract tests using the genuine synthetic projector."""
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from crypto_radar import trader_transport as t, trader_view as view
from crypto_radar.strategic_context import canonical_bytes, decode
import test_trader_view as prior


def case(*, label="PULSE"):
    files, a, raw = prior.TraderView.build(prior.TraderView,label)
    repo = {"id":73,"private":True,"full_name":view.REPO}
    workflow = {"id":81,"path":view.WORKFLOW}
    run = dict(id=a.run_id,workflow_id=81,path=view.WORKFLOW,head_sha=a.dispatcher,
               head_branch="main",event="workflow_dispatch",repository=repo,head_repository=repo,
               status="in_progress",conclusion=None,run_attempt=1,created_at=view.utc_text(a.cut-10),
               run_started_at=view.utc_text(a.cut-9),updated_at=view.utc_text(a.cut+15))
    link = dict(id=a.run_id,repository_id=73,head_repository_id=73,head_branch="main",head_sha=a.dispatcher)
    radar = dict(id=83,name=t.RADAR,digest="sha256:"+"9"*64,workflow_run=link,size_in_bytes=1024,
                 created_at=view.utc_text(a.cut+7),expires_at=view.utc_text(a.cut+7+view.DAY),expired=False)
    artifacts = [radar]
    if a.sqlite_sha256:
        artifacts.append({**radar,"id":84,"name":t.HISTORY})
    return SimpleNamespace(files=files,identity=a,policy=raw,workflow=workflow,run=run,artifacts=artifacts,
                           now=a.cut+16,done={**run,"status":"completed","conclusion":"success"})


class TraderTransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prior.TraderView.setUpClass()
        cls.addClassCleanup(prior.TraderView.doClassCleanups)
        cls.data = case()

    def read(self, *, mutate=None, blobs=None, **overrides):
        d = self.data
        source = dict(d.files)
        source[t.RECEIPT] = t.make_receipt(d.identity,source[view.INDEX],source[view.OVERVIEW],
                                         d.workflow,d.run,d.artifacts,d.now)
        selected = t.GitCommit(view.REPO,t.REF,"3"*40,True)
        source.update(blobs or {})
        reader = Mock(side_effect=lambda commit,path: t.GitBlob(commit,path,t.git_oid(source[path]),source[path]))
        if mutate:
            reader.side_effect = mutate(reader.side_effect)
        opts = dict(identity=d.identity,policy_bytes=d.policy,workflow=d.workflow,run=d.done,artifacts=d.artifacts,
                    now=d.now,labels=["report/comparacao"],fixture=True)
        return t.read_committed(selected,reader,**(opts|overrides)),reader

    def test_selective_commit_and_artifact_binding(self):
        result, reads = self.read()
        self.assertEqual(result["report/comparacao"]["data"]["estado"],"NAO_AVALIADO")
        self.assertEqual([call.args[1] for call in reads.call_args_list[:2]],[t.RECEIPT,view.INDEX])
        self.assertEqual(reads.call_count,3)
        self.assertTrue(all(call.args[0]=="3"*40 for call in reads.call_args_list))

    def test_rejects_run_artifact_expiry_and_authority_mismatch(self):
        d = self.data
        for opts in (
            {"run": d.run}, {"run": dict(d.done,run_attempt=2)}, {"run": dict(d.done,head_sha="0"*40)},
            {"workflow":dict(d.workflow,id=99)}, {"now":d.identity.expires_at}, {"fixture":False},
            {"artifacts":[dict(d.artifacts[0],digest="sha256:"+"0"*64)]},
            {"artifacts":[dict(d.artifacts[0],expired=True)]}, {"identity":replace(d.identity,portfolio_head="0"*40)},
        ):
            with self.subTest(keys=sorted(opts)),self.assertRaises(ValueError):
                self.read(**opts)

    def test_rejects_substituted_commit_blob_and_index(self):
        for change in (dict(commit="4"*40),dict(oid="0"*40),dict(path="../index.json")):
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.read(mutate=lambda getter: lambda *args:replace(getter(*args),**change))
        changed = {**decode(self.data.files[view.INDEX]),"producer_status":"SUCCESS"}
        with self.assertRaises(ValueError):
            self.read(blobs={view.INDEX:canonical_bytes(changed)})
