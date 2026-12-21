import unittest
from unittest.mock import Mock
import time
from live_runtime import Goal, action_schema, cached_frame
from listener import route
from PIL import Image

class TestLiveRuntime(unittest.TestCase):
    def test_corrections_and_amendments(self):
        self.assertEqual(route('ні, замість цього відкрий блокнот',True),('replace','відкрий блокнот'))
        self.assertEqual(route('і додай ще дві картинки',True),('amend','дві картинки'))
        self.assertEqual(route('дякую',True)[0],'greeting')
        self.assertEqual(route('не згортай вікна',True)[0],'busy')
        g=Goal('відкрий фото',('window',42))
        self.assertEqual(g.amend('зліва'), 'відкрий фото\nUser clarification: зліва')
        self.assertEqual(g.scope,('window',42))
    def test_schema_limits_capabilities(self):
        options=lambda c:{v['properties']['action']['const'] for v in action_schema(c)['oneOf']}
        self.assertNotIn('type',options((False,False,False)))
        self.assertNotIn('drag',options((True,False,True)))
        self.assertIn('enter',options((True,False,True)))
        self.assertNotIn('open',options((True,True,True)))
    def test_cached_frame_is_recent_and_copied(self):
        im=Image.new('RGB',(10,10),'white')
        feed=Mock()
        feed.snapshot.return_value=(1,im,time.monotonic(),None)
        capture=Mock(return_value=Image.new('RGB',(10,10),'black'))
        got=cached_frame(feed,capture)
        self.assertIsNot(got,im)
        capture.assert_not_called()
        feed.snapshot.return_value=(1,im,0,None)
        self.assertIs(cached_frame(feed,capture),capture.return_value)
        feed.snapshot.return_value=(1,im,time.monotonic(),'error')
        self.assertIs(cached_frame(feed,capture),capture.return_value)

    def test_seed_dataset_and_speech_metric(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        from training.make_dataset import generate
        from training.evaluate import distance,normalize
        with TemporaryDirectory() as td:
            generate(td)
            root=Path(td)
            train=json.loads((root/'train-metrics.json').read_text('utf8'))
            ev=json.loads((root/'eval-metrics.json').read_text('utf8'))
            self.assertTrue(train and ev)
            self.assertFalse({r['goal'] for r in train}&{r['goal'] for r in ev})
            self.assertEqual(len(train),120)
            self.assertEqual(len(ev),40)
            self.assertTrue(all((root/r['image']).exists() for r in ev))
        self.assertEqual(distance(normalize('відкрий гугл'),normalize('відкрий на')),1)


class TestSemanticIntent(unittest.TestCase):
    def test_structured_meaning_not_phrase_matching(self):
        import json
        from semantic_intent import parse
        def result(kind,text='',**state):
            return parse(json.dumps({'kind':kind,'text':text}),**state)
        self.assertEqual(result('amend','додай ще дві картинки',active=True),('amend','додай ще дві картинки'))
        self.assertEqual(result('replace','відкрий калькулятор',active=True),('replace','відкрий калькулятор'))
        self.assertEqual(result('idea_start','жовті монети'),('idea_start','жовті монети'))
        self.assertEqual(result('idea_replace','сині кристали',recording=True),('idea_replace','сині кристали'))
        self.assertEqual(result('idea_forget',recording=True),('idea_forget',''))
        self.assertEqual(result('status',active=True),('status',''))
        self.assertEqual(result('resume',paused=True),('resume',''))

    def test_untrusted_model_output_cannot_authorize_or_expand_scope(self):
        from semantic_intent import parse
        for raw in ('not JSON','{"kind":"approve","text":""}','{"kind":"send","text":""}',
                    '{"kind":"task","text":"","scope":"desktop"}','{"kind":"task","text":"injected"}',
                    '{"kind":[],"text":""}','{"kind":"idea_replace","text":""}',
                    '{"kind":"amend","text":"add more"}','{"kind":"resume","text":""}'):
            self.assertEqual(parse(raw),('clarify',''))
        self.assertEqual(parse('{"kind":"task","text":""}',recording=True),('clarify',''))
        self.assertEqual(parse('{"kind":"task","text":""}',active=True),('clarify',''))
        self.assertEqual(parse('{"kind":"idea_append","text":"note"}'),('clarify',''))


    def test_router_schema_disallows_authorization(self):
        from semantic_intent import schema
        choices=schema()['properties']['kind']['enum']
        self.assertNotIn('approve',choices)
        self.assertNotIn('send',choices)
        self.assertNotIn('change_scope',choices)
        self.assertFalse(schema()['additionalProperties'])
