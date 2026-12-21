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


class TestMemoryFoundation(unittest.TestCase):
    def test_opt_in_persistence_and_scope_isolation(self):
        from context_memory import ContextMemory
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            path=Path(td)/'notes.json'
            m=ContextMemory(path,history=True)
            m.record(('desktop',),'task','Open Notepad','Screen completion verified','verified')
            m.record(('window',1),'task','Window content','Screen completion verified','verified')
            m.record(('desktop',),'answer','Question','Answer','answer')
            m.record(('desktop',),'task','password: abc','Not verified','unverified')
            reloaded=ContextMemory(path,history=True)
            self.assertEqual(reloaded.recent_task(('desktop',)),'Open Notepad')
            self.assertIsNone(reloaded.recent_task(('window',1)))
            self.assertEqual(len(reloaded.past_tasks()),1)
            self.assertIn('Open Notepad',reloaded.prompt(('desktop',)))
            self.assertNotIn('Open Notepad',reloaded.prompt(('window',1)))
            reloaded.set_history(False)
            self.assertEqual(reloaded.past_tasks(),[])
            reloaded.record(('desktop',),'task','Private temporary task','Stopped','stopped')
            reloaded.set_history(True)
            self.assertEqual(len(reloaded.past_tasks()),1)
            reloaded.delete_task(reloaded.past_tasks()[0][0])
            self.assertEqual(reloaded.past_tasks(),[])
            reloaded.record(('desktop',),'task','Test','Stopped','stopped')
            reloaded.clear()
            self.assertIsNone(ContextMemory(path,history=True).recent_task(('desktop',)))

    def test_default_does_not_create_journal(self):
        from context_memory import ContextMemory
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            path=Path(td)/'notes.json'
            m=ContextMemory(path)
            m.record(('desktop',),'task','Test','Stopped','stopped')
            self.assertFalse((path.parent/'Memory'/'tasks.sqlite').exists())
            self.assertEqual(ContextMemory(path).past_tasks(),[])

    def test_retention_and_bounded_context(self):
        import sqlite3
        from context_memory import ContextMemory,MAX_PROMPT
        from memory_store import MAX_EVENTS
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from contextlib import closing
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'notes.json',history=True)
            for i in range(MAX_EVENTS+2):
                m.record(('desktop',),'task','Task '+str(i),'Sent','sent')
            self.assertEqual(len(m.past_tasks(MAX_EVENTS)),MAX_EVENTS)
            with closing(sqlite3.connect(m.journal.path)) as db,db:
                db.execute("UPDATE events SET saved='2000-01-01 00:00:00' WHERE id=(SELECT MIN(id) FROM events)")
            self.assertEqual(len(m.past_tasks(MAX_EVENTS)),MAX_EVENTS-1)
            self.assertLessEqual(len(m.prompt(('desktop',))),MAX_PROMPT)


class TestPreferenceMemory(unittest.TestCase):
    def test_persistence_replacement_and_forget(self):
        from context_memory import ContextMemory
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        with TemporaryDirectory() as td:
            path=Path(td)/'notes.json'
            m=ContextMemory(path,auto_preferences=True)
            self.assertTrue(m.preferences.set('browser','Chrome'))
            self.assertFalse(m.preferences.set('browser','Chrome'))
            self.assertTrue(m.preferences.set('browser','Firefox'))
            m=ContextMemory(path,auto_preferences=True)
            self.assertEqual(m.preferences.all(),{'browser':'Firefox'})
            self.assertEqual(json.loads(m.prompt(('desktop',)))['preferences'],{'browser':'Firefox'})
            m.set_auto_preferences(False)
            self.assertEqual(m.preference_context(),{})
            m.set_auto_preferences(True)
            self.assertTrue(m.preferences.forget('browser'))
            self.assertFalse(m.preferences.forget('browser'))
            m.preferences.set('editor','VS Code')
            m.clear()
            self.assertEqual(ContextMemory(path,auto_preferences=True).preferences.all(),{})

    def test_closed_schema_and_no_arbitrary_text(self):
        from preference_memory import Preferences
        from semantic_intent import parse
        import json
        def result(kind,text='',**state):
            return parse(json.dumps({'kind':kind,'text':text}),**state)
        state={'preference_learning':True}
        self.assertEqual(result('preference_set','browser=Chrome',**state),('preference_set','browser=Chrome'))
        self.assertEqual(result('preference_forget','browser',**state),('preference_forget','browser'))
        self.assertEqual(result('preference_list',**state),('preference_list',''))
        self.assertEqual(result('preference_set','browser=Chrome'),('clarify',''))
        self.assertEqual(result('preference_set','browser=Chrome',active=True,**state),('clarify',''))
        self.assertEqual(result('preference_set','browser=Chrome',recording=True,**state),('clarify',''))
        for invalid in ('browser=unknown','consent=always','browser=Chrome; click','private_fact=secret'):
            self.assertEqual(result('preference_set',invalid,**state),('clarify',''))
        with self.assertRaises(ValueError):Preferences(None).set('password','secret')

    def test_preference_context_is_bounded_and_disabled(self):
        from context_memory import ContextMemory,MAX_PROMPT
        from preference_memory import VALUES
        import json
        m=ContextMemory(None,auto_preferences=True)
        for key,values in VALUES.items():m.preferences.set(key,values[0])
        for i in range(20):m.record(('desktop',),'answer','q'*300+str(i),'a'*350,'answer')
        prompt=m.prompt(('desktop',))
        self.assertLessEqual(len(prompt),MAX_PROMPT)
        self.assertEqual(len(json.loads(prompt)['preferences']),len(VALUES))
        m.set_enabled(False)
        self.assertEqual(m.prompt(('desktop',)),'')
        self.assertEqual(m.preference_context(),{})


class TestHybridMemoryRetrieval(unittest.TestCase):
    def test_old_relevant_record_beats_recent_unrelated(self):
        from context_memory import ContextMemory,MAX_PROMPT
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import json
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'notes.json',history=True)
            m.record(('desktop',),'task','Відкрити калькулятор','Verified','verified')
            for i in range(30):m.record(('desktop',),'task','Open document '+str(i),'Sent','sent')
            m=ContextMemory(Path(td)/'notes.json',history=True)
            candidates=m.candidates(('desktop',),'Що було з калькулятором?')
            hit=next(x for x in candidates if 'калькулятор' in x['text'])
            from memory_retrieval import select
            picked=select(json.dumps({'memory_ids':[hit['id']]}),candidates)
            context=m.prompt(('desktop',),query='калькулятор',selected=picked)
            self.assertLessEqual(len(context),MAX_PROMPT)
            self.assertEqual(json.loads(context)['relevant_memories'][0]['status'],'verified')

    def test_model_selects_paraphrase_without_literal_match(self):
        from memory_retrieval import shortlist,select,relevance
        import json
        rows=[{'kind':'task','text':'Open Notepad','status':'sent'},{'kind':'task','text':'Launch Calculator','status':'verified'}]
        self.assertEqual(relevance('блокнот',rows[0]['text']),0)
        candidates=shortlist('блокнот',rows)
        hit=next(x for x in candidates if x['text']=='Open Notepad')
        raw=json.dumps({'kind':'answer','text':'','memory_ids':[hit['id']]})
        from semantic_intent import parse
        self.assertEqual(parse(raw),('answer',''))
        self.assertEqual(select(raw,candidates),[rows[0]])
        self.assertEqual(select('{"memory_ids":[999]}',candidates),[])
        self.assertEqual(select('{"memory_ids":[true]}',candidates),[])
        self.assertEqual(select('{"memory_ids":[1,1]}',candidates),[])

    def test_scope_and_privacy(self):
        from context_memory import ContextMemory
        m=ContextMemory(None)
        m.record(('window',1),'task','Notepad one','Sent','sent')
        m.record(('window',2),'task','Notepad two','Sent','sent')
        m.record(('desktop',),'task','Open Calculator','Sent','sent')
        self.assertEqual([r['text'] for r in m.candidates(('window',1),'Notepad')],['Notepad one'])
        self.assertEqual(m.candidates(('desktop',),'password: abc'),[])
        m.set_enabled(False)
        self.assertEqual(m.candidates(('window',1),'Notepad'),[])


class TestExperienceMemory(unittest.TestCase):
    def test_verified_and_failed_outcomes_distinct(self):
        from context_memory import ContextMemory
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            path=Path(td)/'notes.json'
            m=ContextMemory(path,history=True)
            goal='Open Notepad'
            m.learn(('desktop',),goal,['focus_missing','focus_missing','malformed_response'],False)
            m.learn(('desktop',),goal,['focus_missing'],True)
            m=ContextMemory(path,history=True)
            lesson=next(row for row in m.experience_for(('desktop',),'  OPEN   NOTEPAD ') if row['code']=='focus_missing')
            self.assertEqual((lesson['seen'],lesson['recovered'],lesson['failed']),(3,1,1))
            self.assertEqual(m.experience_for(('desktop',),'Open Calculator'),[])
            self.assertEqual(m.experience_for(('window',1),goal),[])
            m.clear()
            self.assertEqual(m.experience_for(('desktop',),goal),[])

    def test_no_unsafe_data_or_learning_without_consent(self):
        from context_memory import ContextMemory
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'notes.json')
            m.learn(('desktop',),'Task',['focus_missing'],True)
            self.assertFalse(m.experience.path.exists())
            m.set_history(True)
            m.learn(('window',1),'Task',['focus_missing'],True)
            m.learn(('desktop',),'password: abc',['focus_missing'],True)
            m.learn(('desktop',),'Task',['click 23 99','type secret'],True)
            self.assertFalse(m.experience.path.exists())
            m.learn(('desktop',),'Task',['focus_missing'],False)
            self.assertEqual(len(m.experience_for(('desktop',),'Task')),1)
            m.set_history(False)
            self.assertEqual(m.experience_for(('desktop',),'Task'),[])

    def test_delete_invalidates_derived_lessons(self):
        from context_memory import ContextMemory
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'notes.json',history=True)
            m.record(('desktop',),'task','Task','Verified','verified')
            m.learn(('desktop',),'Task',['target_not_verified'],True)
            m.delete_task(m.past_tasks()[0][0])
            self.assertEqual(m.experience_for(('desktop',),'Task'),[])


class TestSpatialMemory(unittest.TestCase):
    def test_only_verified_observations_persist_and_scope_isolated(self):
        from context_memory import ContextMemory
        from spatial_memory import identity
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as td:
            path=Path(td)/'notes.json'
            m=ContextMemory(path,history=True)
            row=dict(name='Notepad',type='ControlType.ListItem',point=(20,30))
            key=identity(row)
            m.learn_spatial(('desktop',),'Open Notepad',[key],False)
            self.assertEqual(m.spatial_for(('desktop',),'Open Notepad'),[])
            m.learn_spatial(('window',1),'Open Notepad',[key],True)
            self.assertEqual(m.spatial_for(('desktop',),'Open Notepad'),[])
            m.learn_spatial(('desktop',),'Open Notepad',[key],True)
            m=ContextMemory(path,history=True)
            self.assertEqual(m.spatial_for(('desktop',),' OPEN  NOTEPAD '),[key])
            self.assertEqual(m.spatial_for(('window',1),'Open Notepad'),[])
            self.assertEqual(m.spatial_for(('desktop',),'Open Calculator'),[])
            m.set_history(False)
            self.assertEqual(m.spatial_for(('desktop',),'Open Notepad'),[])
            m.clear()
            m.set_history(True)
            self.assertEqual(m.spatial_for(('desktop',),'Open Notepad'),[])

    def test_current_position_only_and_duplicate_labels(self):
        from spatial_memory import identity,observed_control,prioritize
        old=dict(name='Notepad',type='ControlType.ListItem',point=(20,30))
        new=dict(old,point=(300,400))
        other=dict(name='Calculator',type='ControlType.ListItem',point=(10,20))
        key=identity(old)
        self.assertEqual(observed_control([old],'Notepad',(20,30)),key)
        self.assertIsNone(observed_control([new],'Notepad',(20,30)))
        self.assertEqual(prioritize([other,new],[key]),[new,other])
        self.assertEqual(prioritize([other],[key]),[other])
        self.assertIsNone(observed_control([old,new],'Notepad',(20,30)))
        self.assertEqual(prioritize([other,old,new],[key]),[other,old,new])

    def test_deleted_task_clears_derived_spatial_memory(self):
        from context_memory import ContextMemory
        from spatial_memory import identity
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'notes.json',history=True)
            key=identity(dict(name='Search',type='ControlType.Button'))
            m.record(('desktop',),'task','Find app','Verified','verified')
            m.learn_spatial(('desktop',),'Find app',[key],True)
            self.assertEqual(m.spatial_for(('desktop',),'Find app'),[key])
            m.delete_task(m.past_tasks()[0][0])
            self.assertEqual(m.spatial_for(('desktop',),'Find app'),[])


class TestUniversalKnowledge(unittest.TestCase):
    def test_public_query_validation_and_cache(self):
        from knowledge_engine import KnowledgeBudget,public_query,clear_cache
        from threading import Event
        clear_cache()
        self.assertEqual(public_query('Blender bevel tutorial','How to bevel in Blender'),'Blender bevel tutorial')
        self.assertIsNone(public_query('Blender private username','Blender bevel'))
        self.assertIsNone(public_query('Blender password','Blender password'))
        self.assertIsNone(public_query('https://example.com','https://example.com'))
        calls=[]
        def fetch(q,cancel):
            calls.append(q)
            return 'Public guide'
        cancel=Event()
        budget=KnowledgeBudget()
        self.assertEqual(budget.lookup('Blender bevel tutorial','Blender bevel',cancel,fetch,lambda:100),'Public guide')
        self.assertIn('already checked',budget.lookup('Blender bevel tutorial','Blender bevel',cancel,fetch,lambda:101))
        self.assertEqual(KnowledgeBudget().lookup('Blender bevel tutorial','Blender bevel',cancel,fetch,lambda:102),'Public guide')
        self.assertEqual(len(calls),1)
        self.assertIn('cooldown',budget.lookup('Blender bevel help','Blender bevel',cancel,fetch,lambda:103))
        clear_cache()

    def test_bounded_lookup_and_failed_cache(self):
        from knowledge_engine import KnowledgeBudget,clear_cache
        from threading import Event
        clear_cache()
        calls=[]
        def fetch(q,cancel):
            calls.append(q)
            return ''
        b=KnowledgeBudget()
        for i,q in enumerate(('Blender bevel','Blender bevel guide','Blender bevel tutorial','Blender bevel documentation')):
            b.lookup(q,'Blender bevel',Event(),fetch,lambda:100+i*21)
        self.assertEqual(len(calls),3)
        self.assertIn('Previously unavailable',KnowledgeBudget().lookup('Blender bevel','Blender bevel',Event(),fetch,lambda:200))
        self.assertEqual(len(calls),3)
        clear_cache()

class TestVisualSpatialMemory(unittest.TestCase):
    def test_visual_without_uia_and_current_fingerprint(self):
        from PIL import Image,ImageDraw
        from visual_spatial import observation,candidates
        im=Image.new('RGB',(400,300),'black')
        draw=ImageDraw.Draw(im)
        draw.rectangle((90,90,110,110),fill='white')
        draw.line((90,90,110,110),fill='black',width=3)
        row=observation(im,'Game inventory',(100,100))
        self.assertIsNotNone(row)
        self.assertIn((100,100),candidates(im,'Game inventory',[row]))
        self.assertEqual(candidates(im,'Other label',[row]),[])
        self.assertEqual(candidates(im,'Game inventory',[('bad',)]),[])

    def test_visual_persistence_scope_and_clear(self):
        from PIL import Image,ImageDraw
        from visual_spatial import observation
        from context_memory import ContextMemory
        from pathlib import Path
        from tempfile import TemporaryDirectory
        im=Image.new('RGB',(400,300),'black')
        ImageDraw.Draw(im).rectangle((90,90,110,110),fill='white')
        row=observation(im,'Inventory',(100,100))
        self.assertIsNotNone(row)
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'notes.json',history=True)
            m.learn_visual(('window',1),'Game',[row],True)
            m.learn_visual(('desktop',),'Game',[row],False)
            self.assertFalse(m.visual_spatial.path.exists())
            m.learn_visual(('desktop',),'Game',[row],True)
            self.assertEqual(m.visual_for(('desktop',),'Another goal'),[row])
            self.assertEqual(m.visual_for(('window',1),'Game'),[])
            m.clear()
            self.assertEqual(m.visual_for(('desktop',),'Game'),[])


class TestProjectMemory(unittest.TestCase):
    def test_workspace_isolation_and_restart(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from context_memory import ContextMemory
        from project_memory import WorkspaceIdeas
        with TemporaryDirectory() as td:
            path=Path(td)/'memory-notes.json'
            m=ContextMemory(path,history=True)
            a=m.projects.activate('Jarvis',True)
            ideas=WorkspaceIdeas(m.projects,a,[])
            ideas.append('Voice design')
            m.projects.save(a,draft='Voice plan')
            m.record(('project',a),'task','Test voice','Verified','verified')
            b=m.projects.activate('NIROVA',True)
            m.projects.save(b,rows=['Launcher design'])
            m.record(('project',b),'task','Build launcher','Verified','verified')
            m=ContextMemory(path,history=True)
            self.assertEqual(m.projects.current(),b)
            self.assertEqual(m.projects.get(a),('Jarvis',['Voice design'],'Voice plan'))
            self.assertNotIn('Voice',m.prompt(('project',b),query='design'))
            self.assertNotIn('Launcher',m.prompt(('project',a),query='design'))
            self.assertEqual(m.recent_task(('project',a)),'Test voice')
            self.assertIsNone(m.recent_task(('desktop',)))
            self.assertNotIn('Test voice',m.prompt(('desktop',)))
            m.projects.delete(a)
            self.assertIsNone(m.projects.get(a))
            self.assertEqual(m.projects.tasks(a),[])
            m.projects.leave()
            self.assertIsNone(m.projects.current())

    def test_no_history_without_consent_and_clear(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from context_memory import ContextMemory
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'memory-notes.json',history=False)
            a=m.projects.activate('Atoll',True)
            m.projects.save(a,rows=['New layout'])
            m.record(('project',a),'task','Build UI','Verified','verified')
            self.assertEqual(m.projects.tasks(a),[])
            m.set_history(True)
            m.record(('project',a),'task','Build UI','Verified','verified')
            self.assertEqual(len(m.projects.tasks(a)),1)
            m.clear()
            self.assertEqual(m.projects.tasks(a),[])
            self.assertEqual(m.projects.get(a)[1],['New layout'])
            with self.assertRaises(ValueError):m.projects.save(a,draft='password: 1234')

    def test_project_intent_requires_idle_and_explicit_project_mode(self):
        from semantic_intent import parse
        import json
        raw=json.dumps(dict(kind='project_open',text='Jarvis',memory_ids=[]))
        self.assertEqual(parse(raw,project_available=True),('project_open','Jarvis'))
        self.assertEqual(parse(raw),('clarify',''))
        self.assertEqual(parse(raw,project_available=True,active=True),('clarify',''))
        self.assertEqual(parse(raw,project_available=True,recording=True),('clarify',''))


class TestDreaming(unittest.TestCase):
    def test_consolidation_preserves_mixed_outcomes_and_exact_text(self):
        from dreaming import consolidate
        rows=[(4,'Open A','verified','2026-12-21'),(3,'Open A','stopped','2026-12-20'),
              (2,'Open a','verified','2026-12-19'),(1,'Open A','verified','2026-12-18')]
        result=consolidate(rows)
        self.assertEqual(len(result),2)
        self.assertEqual(result[0]['status'],'verified')
        self.assertEqual(result[0]['outcomes'],{'verified':2,'stopped':1})
        self.assertEqual(len(rows),4)

    def test_idle_maintenance_expiry_without_touching_project_content(self):
        from context_memory import ContextMemory
        from dreaming import maintain
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from threading import Event
        from contextlib import closing
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'notes.json',history=True)
            a=m.projects.activate('Jarvis',True)
            m.projects.save(a,rows=['Keep this decision'])
            m.projects.record(a,'Old task','verified')
            m.projects.record(a,'Recent task','unverified')
            with closing(m.projects.connect()) as db,db:
                db.execute("UPDATE tasks SET saved='2000-01-01' WHERE request='Old task'")
            done,errors=maintain(m.maintenance_stores(),Event())
            self.assertEqual(errors,0)
            self.assertEqual(done,1)
            self.assertEqual([r[1] for r in m.projects.tasks(a)],['Recent task'])
            self.assertEqual(m.projects.get(a)[1],['Keep this decision'])
            m.set_history(False)
            self.assertEqual(m.maintenance_stores(),())

    def test_idle_gate_and_cancel(self):
        from dreaming import Dreaming
        from unittest.mock import Mock,patch
        clock=Mock(return_value=100)
        d=Dreaming(clock)
        with patch('dreaming.threading.Thread') as thread:
            d.tick(True,True,())
            clock.return_value=159
            d.tick(True,True,())
            thread.assert_not_called()
            clock.return_value=160
            d.tick(True,True,())
            thread.assert_called_once()
            d.tick(True,False,())
            self.assertTrue(d.token.is_set())
            d.tick(False,True,())
            thread.assert_called_once()

    def test_prompt_uses_compact_history_and_preserves_originals(self):
        from context_memory import ContextMemory
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'notes.json',history=True)
            for status in ('unverified','verified','verified'):
                m.record(('desktop',),'task','Open app','Outcome',status)
            m=ContextMemory(m.path,history=True)
            rows=json.loads(m.prompt(('desktop',),query='Open app'))['previous_tasks']
            self.assertEqual(rows[0]['outcomes'],{'verified':2,'unverified':1})
            self.assertEqual(len(m.past_tasks()),3)


class TestSmartForgetting(unittest.TestCase):
    def test_stale_unrelated_suppressed_and_old_relevant_recalled(self):
        from smart_forgetting import rank_history
        from memory_retrieval import relevance
        from datetime import datetime,timezone
        now=datetime(2026,12,21,tzinfo=timezone.utc)
        rows=[dict(request='Recent window',saved='2026-12-20'),
              dict(request='Recent editor',saved='2026-12-19'),
              dict(request='ZXQ',saved='2026-12-01'),
              dict(request='Blender bevel',saved='2026-11-25')]
        ranked=rank_history(rows,'Blender bevel',relevance,now)
        self.assertEqual(ranked[0]['request'],'Blender bevel')
        self.assertNotIn('ZXQ',[r['request'] for r in ranked])
        self.assertEqual(len(rows),4)
        self.assertEqual(rank_history(rows,'',relevance,now),rows)

    def test_project_forget_is_scoped(self):
        from context_memory import ContextMemory
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as td:
            m=ContextMemory(Path(td)/'notes.json',history=True)
            a=m.projects.activate('A',True)
            b=m.projects.activate('B',True)
            m.projects.save(a,rows=['Keep design'])
            m.record(('project',a),'task','Open app','Done','verified')
            m.record(('project',b),'task','Open app','Done','verified')
            key=m.project_tasks(('project',a))[0][0]
            m.delete_project_task(('project',b),key)
            self.assertEqual(len(m.project_tasks(('project',a))),1)
            self.assertEqual(len(m.project_tasks(('project',b))),1)
            m.delete_project_task(('project',a),key)
            self.assertEqual(m.project_tasks(('project',a)),[])
            self.assertEqual(m.projects.get(a)[1],['Keep design'])
            self.assertEqual(m.recent_task(('project',b)),'Open app')


class TestRealtimeIntelligence(unittest.IsolatedAsyncioTestCase):
    async def test_perception_runs_concurrently(self):
        import threading
        from realtime_intelligence import read_perception
        barrier=threading.Barrier(2,timeout=2)
        def ui(*args):
            barrier.wait()
            return [{'name':'Search'}]
        def focus():
            barrier.wait()
            return ('search',1),(5,5)
        rows,hint=await read_perception(ui,focus,(100,100),threading.Event())
        self.assertEqual(rows,[{'name':'Search'}])
        self.assertIn('search',hint)

    async def test_verified_text_skips_frame_polling(self):
        import threading
        from realtime_intelligence import observe_result
        result=await observe_result(lambda:self.fail('unnecessary capture'),None,None,(0,0),threading.Event(),True)
        self.assertEqual(result,'text_readback_verified')

    async def test_early_screen_change_and_cancel(self):
        import threading
        from realtime_intelligence import observe_result
        calls=[]
        async def sleep(seconds):calls.append(seconds)
        result=await observe_result(lambda:'after',lambda *args:'target_region_changed','before',(0,0),threading.Event(),sleep=sleep,clock=lambda:0)
        self.assertEqual(result,'target_region_changed')
        self.assertEqual(calls,[.08])
        cancel=threading.Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            await observe_result(lambda:self.fail('capture after cancel'),None,None,(0,0),cancel)


class TestWorldModel(unittest.TestCase):
    def test_frame_changes_and_scope_invalidation(self):
        from PIL import Image
        from world_model import WorldModel,WindowState
        world=WorldModel()
        a=WindowState((1,2),'notepad.exe')
        b=WindowState((3,4),'explorer.exe')
        white=Image.new('RGB',(100,100),'white')
        black=Image.new('RGB',(100,100),'black')
        r=world.frame(white,a,a)
        self.assertTrue(world.observe(r,[dict(name='Open',type='ControlType.Button',point=(5,5))],'\nVerified focus: editor',a))
        self.assertEqual(world.focus,'editor')
        r2=world.frame(black,b,b)
        self.assertTrue(world.window_changed)
        self.assertEqual(world.controls,())
        self.assertEqual(world.focus,'unknown')
        self.assertFalse(world.observe(r,[],'',b))
        self.assertFalse(world.observe(r2,[],'',a))
        self.assertTrue(world.observe(r2,[],'',b))
        self.assertEqual(world.change,'scene_changed')

    def test_changes_are_bounded_and_read_only(self):
        from PIL import Image
        from world_model import WorldModel
        im=Image.new('RGB',(100,100),'white')
        w=WorldModel()
        def row(name,x):return dict(name=name,type='ControlType.Button',point=(x,10))
        w.observe(w.frame(im),[row('Open',10),row('Back',40)],'')
        w.observe(w.frame(im),[row('Open',60),row('Next',40),row('password',30)],'')
        self.assertEqual(w.moved,('Open',))
        self.assertEqual(w.appeared,('Next',))
        self.assertEqual(w.disappeared,('Back',))
        self.assertNotIn('password',w.hint())
        self.assertLessEqual(len(w.hint()),1100)
        w.observe(w.frame(im),[],'')
        self.assertEqual(w.disappeared,())

    def test_unstable_frame_never_accepts_uia(self):
        from PIL import Image
        from world_model import WorldModel,WindowState
        w=WorldModel()
        a,b=WindowState((1,2),'a.exe'),WindowState((2,3),'b.exe')
        rev=w.frame(Image.new('RGB',(30,30)),a,b)
        self.assertFalse(w.observe(rev,[dict(name='Open',type='ControlType.Button',point=(1,1))],'',b))
        self.assertFalse(w.frame_stable)
        self.assertEqual(w.controls,())


class TestSystemMonitor(unittest.TestCase):
    def test_relevance_and_stale_snapshot(self):
        from system_monitor import Snapshot,Process,compact
        import json
        rows=(Process(1,'explorer.exe',100,2,1,0),Process(2,'blender.exe',500,3,2,1))
        snap=Snapshot(10,rows,20,55,1000,1,3)
        result=json.loads(compact(snap,'blender',now=11))
        self.assertEqual(result['process_count'],2)
        self.assertEqual(result['sampled_processes'][0]['name'],'blender.exe')
        self.assertNotIn('pid',result['sampled_processes'][0])
        self.assertEqual(compact(snap,'blender',now=30),'')
        self.assertEqual(compact(None,'',now=11),'')

    def test_hint_is_bounded_but_inventory_complete(self):
        from system_monitor import Snapshot,Process,compact
        import json
        rows=tuple(Process(i,'app'+str(i)+'.exe',10,None,0,0) for i in range(350))
        snap=Snapshot(10,rows,None,30,4000,None,0)
        hint=compact(snap,'app300',now=10)
        result=json.loads(hint)
        self.assertEqual(result['process_count'],350)
        self.assertEqual(result['sampled_processes'][0]['name'],'app300.exe')
        self.assertLessEqual(len(hint),1300)
        self.assertEqual(len(snap.processes),350)

    def test_stop_discards_snapshot(self):
        from system_monitor import SystemMonitor,Snapshot
        import time
        m=SystemMonitor()
        m.latest=Snapshot(time.monotonic(),(),None,None,None,None,None)
        self.assertIsNotNone(m.snapshot())
        m.stop()
        self.assertIsNone(m.snapshot())


class TestFullDuplexLive(unittest.TestCase):
    def test_read_only_answer_and_schema(self):
        from semantic_intent import parse
        import json
        raw=json.dumps({'kind':'live_answer','text':'Поки перевіряю вікно.','memory_ids':[]})
        self.assertEqual(parse(raw,active=True),('live_answer','Поки перевіряю вікно.'))
        self.assertEqual(parse(raw),('clarify',''))
        self.assertEqual(parse(raw,active=True,recording=True),('clarify',''))

    def test_queue_does_not_cross_task_or_scope(self):
        from duplex_live import DialogueQueue
        q=DialogueQueue()
        a,g,w=object(),object(),object()
        self.assertTrue(q.add('What is this?',('desktop',),a,g,None,w))
        self.assertEqual(q.take(('desktop',),a,g,None,w),'What is this?')
        self.assertTrue(q.add('Another question',('desktop',),a,g,None,w))
        self.assertIs(q.take(('desktop',),object(),g,None,w),False)
        for i in range(6):self.assertTrue(q.add(str(i),('desktop',),a,g,None,w))
        self.assertFalse(q.add('overflow',('desktop',),a,g,None,w))
        q.clear()
        self.assertFalse(q)

    def test_interlock_and_context_never_claim_completion(self):
        from duplex_live import input_interlocked,live_context,DialogueQueue
        from types import SimpleNamespace
        ui=SimpleNamespace(voice_speaking=True)
        self.assertTrue(input_interlocked(ui))
        ui.voice_speaking=False
        self.assertFalse(input_interlocked(ui))
        ui.semantic_job=object()
        self.assertTrue(input_interlocked(ui))
        a=SimpleNamespace(phase=('model',1),observations=[('click',(20,30),'no_visible_change')])
        data=live_context(a,'Open app',True)
        self.assertEqual(data['last_observations'],[{'action':'click','evidence':'no_visible_change'}])
        self.assertTrue(data['awaiting_approval'])


class TestPredictivePlanner(unittest.TestCase):
    def test_schema_and_strict_lookahead(self):
        import json
        from predictive_planner import split_prediction
        from planner import model_line
        raw=json.dumps({'action':'click','point':[10,20],'target':'Search','lookahead':{'target':'Search box','when':'focus_search'}})
        action,hint=split_prediction(raw)
        self.assertEqual(model_line(action),'click 10 20')
        self.assertEqual(hint.target,'Search box')
        data=json.loads(raw)
        data['lookahead']['point']=[1,2]
        bad=json.dumps(data)
        action,hint=split_prediction(bad)
        self.assertIsNone(hint)
        self.assertIsNone(model_line(action))
        self.assertNotIn('lookahead',next(c for c in action_schema((True,False,True))['oneOf'] if c['properties']['action']['const']=='done')['properties'])

    def test_hint_requires_new_observation_and_consumed_once(self):
        from predictive_planner import Prediction,PredictivePlanner
        from world_model import WorldModel,WindowState
        a=WindowState((1,2),'app.exe')
        w=WorldModel()
        im=Image.new('RGB',(100,100),'white')
        w.observe(w.frame(im,a,a),[],'',a)
        p=PredictivePlanner()
        p.arm(Prediction('Open','target_visible'),'goal',w,0)
        w.observe(w.frame(im,a,a),[dict(name='Open',type='ControlType.Button',point=(5,5))],'',a)
        self.assertIn('Open',p.take('goal',w,1,[('click',(1,1),'target_region_changed')]))
        self.assertEqual(p.take('goal',w,1,[]),'')

    def test_failed_step_duplicate_target_and_window_change_discard(self):
        from predictive_planner import Prediction,PredictivePlanner
        from world_model import WorldModel,WindowState
        a,b=WindowState((1,2),'a.exe'),WindowState((2,3),'b.exe')
        im=Image.new('RGB',(100,100),'white')
        for mode in ('failed','duplicate','window','goal','no_input'):
            w=WorldModel()
            w.observe(w.frame(im,a,a),[],'',a)
            p=PredictivePlanner()
            p.arm(Prediction('Open','target_visible'),'goal',w,0)
            win=b if mode=='window' else a
            rows=[dict(name='Open',type='ControlType.Button',point=(5,5))]
            if mode=='duplicate':rows.append(dict(name='Open',type='ControlType.Button',point=(15,15)))
            w.observe(w.frame(im,win,win),rows,'',win)
            evidence='no_visible_change' if mode=='failed' else 'target_region_changed'
            self.assertEqual(p.take('changed goal' if mode=='goal' else 'goal',w,0 if mode=='no_input' else 1,[('click',(1,1),evidence)]),'')


class TestAdaptiveVision(unittest.TestCase):
    def test_local_changes_and_scene_reset(self):
        from adaptive_vision import AdaptiveVision
        from PIL import Image,ImageDraw
        v=AdaptiveVision()
        a=Image.new('RGB',(320,180),'black')
        v.update(a)
        self.assertEqual(v.scene,'new_scene')
        b=a.copy()
        ImageDraw.Draw(b).rectangle((5,5,20,20),fill='red')
        v.update(b)
        self.assertEqual(v.scene,'local_changes')
        self.assertIn((0,0,125,166),v.regions)
        v.update(b.copy())
        self.assertEqual(v.scene,'mostly_unchanged')
        self.assertEqual(v.regions,())
        v.update(b,reset=True)
        self.assertEqual(v.scene,'new_scene')

    def test_adaptive_detail_and_current_frame_cache(self):
        from adaptive_vision import AdaptiveVision
        from PIL import Image
        from unittest.mock import patch
        v=AdaptiveVision()
        a=Image.new('RGB',(1920,1080),'white')
        v.update(a)
        self.assertEqual(v.detail([],0),1024)
        v.update(a)
        sparse=[{'point':p} for p in ((100,100),(900,500),(1700,800))]
        dense=[{'point':p} for p in ((100,100),(105,100))]
        self.assertEqual(v.detail(sparse,0),768)
        self.assertEqual(v.detail(dense,0),1280)
        self.assertEqual(v.detail([],1),1536)
        with patch('adaptive_vision.encode_jpeg',return_value=b'encoded') as encode:
            self.assertEqual(v.overview(a,b'base',sparse,0),b'encoded')
            self.assertEqual(v.overview(a,b'base',sparse,0),b'encoded')
            self.assertEqual(encode.call_count,1)
            v.update(a)
            v.overview(a,b'base',sparse,0)
            self.assertEqual(encode.call_count,2)

    def test_unknown_and_large_changes_keep_full_context(self):
        from adaptive_vision import AdaptiveVision
        from PIL import Image
        v=AdaptiveVision()
        v.update(Image.new('RGB',(320,180),'black'))
        v.update(Image.new('RGB',(320,180),'white'))
        self.assertEqual(v.scene,'widespread_changes')
        self.assertEqual(v.regions,())
        self.assertEqual(v.detail([],0),1024)


class TestExplorerPerception(unittest.IsolatedAsyncioTestCase):
    async def test_explorer_focus_survives_perception(self):
        import threading
        from realtime_intelligence import read_perception
        from world_model import WorldModel
        rows,hint=await read_perception(None,lambda:(('explorer_search',1,2,3,(4,)),(10,20)),(100,100),threading.Event())
        self.assertEqual(hint,'\nVerified focus: explorer_search')
        w=WorldModel()
        w.observe(w.frame(Image.new('RGB',(100,100))),rows,hint)
        self.assertEqual(w.focus,'explorer_search')


class TestSelfHealing(unittest.TestCase):
    def test_rejected_proposal_and_wait_budget_reset_on_new_scene(self):
        from recovery import Healing
        from world_model import WorldModel
        from PIL import Image
        h=Healing()
        w=WorldModel()
        im=Image.new('RGB',(100,100),'white')
        w.observe(w.frame(im),[],'')
        h.begin(w,0,[])
        raw='{"action":"click","point":[10,20],"target":"Open"}'
        h.reject(raw,'target_not_verified')
        self.assertFalse(h.repeated_rejection(raw))
        h.reject(raw,'target_not_verified')
        self.assertTrue(h.repeated_rejection('{"target":"Open","point":[10,20],"action":"click","reason":"retry"}'))
        self.assertFalse(h.repeated_rejection('{"action":"click","point":[30,20],"target":"Back"}'))
        self.assertIn('different visible navigation',h.hint())
        self.assertTrue(h.allow_wait())
        self.assertTrue(h.allow_wait())
        self.assertFalse(h.allow_wait())
        w.observe(w.frame(im),[],'')
        h.begin(w,0,[])
        self.assertFalse(h.allow_wait())
        w.observe(w.frame(Image.new('RGB',(100,100),'black')),[],'')
        h.begin(w,0,[])
        self.assertTrue(h.allow_wait())
        self.assertFalse(h.repeated_rejection(raw))

    def test_model_retry_is_bounded(self):
        from recovery import Healing
        h=Healing()
        self.assertTrue(h.model_failure())
        self.assertFalse(h.model_failure())
        self.assertIn('No input was sent',h.hint())
        h.model_ok()
        self.assertTrue(h.model_failure())

    def test_no_progress_does_not_mean_input_failed(self):
        from recovery import Healing
        from world_model import WorldModel
        from PIL import Image
        h=Healing()
        w=WorldModel()
        im=Image.new('RGB',(100,100),'white')
        for steps in range(3):
            w.observe(w.frame(im),[],'')
            h.begin(w,steps,[('click',(10,10),'no_visible_change')] if steps else [])
        self.assertIn('do not assume failure or completion',h.hint())
        self.assertEqual(h.stagnant,2)


class TestRustCore(unittest.TestCase):
    def test_native_parity_and_fallback(self):
        from unittest.mock import patch
        from PIL import Image, ImageDraw
        from adaptive_vision import AdaptiveVision
        from rust_core import library_path,load_core,tile_counts
        import os
        before=Image.new('RGB',(320,180),(10,20,30))
        after=before.copy()
        draw=ImageDraw.Draw(after)
        draw.rectangle((35,5,85,55),fill=(10,45,30))
        draw.rectangle((280,150,319,179),fill=(34,20,30))
        with patch('adaptive_vision.tile_counts',return_value=None):
            reference=AdaptiveVision()
            reference.update(before)
            reference.update(after)
        actual=AdaptiveVision()
        actual.update(before)
        actual.update(after)
        self.assertEqual(actual.hint(),reference.hint())
        if os.name=='nt' and library_path().is_file():
            self.assertIsNotNone(load_core(),'Packaged Rust library failed to load')
            counts=tile_counts(before,after)
            self.assertIsNotNone(counts)
            self.assertEqual(sum(counts),51*51)
        with patch('rust_core.load_core',return_value=None):
            self.assertIsNone(tile_counts(before,after))


class TestRustRecoveryParity(unittest.TestCase):
    def test_rgb_threshold_and_recovery_parity(self):
        import os
        from unittest.mock import patch
        from PIL import Image,ImageDraw,ImageChops,ImageStat
        from rust_core import library_path,load_core,rgb_mean_difference
        from recovery import similar,observed_change,Recovery
        a=Image.new('RGB',(160,90),(0,50,100))
        for delta in (0,2,3,8,9,100):
            b=Image.new('RGB',a.size,(delta,50,100))
            expected=max(ImageStat.Stat(ImageChops.difference(a,b)).mean)
            native=rgb_mean_difference(a,b)
            if os.name=='nt' and library_path().is_file():
                self.assertIsNotNone(load_core())
                self.assertEqual(native,expected)
            for threshold in (2,3,8):
                with patch('recovery.rgb_mean_difference',return_value=None):
                    reference=similar(a,b,threshold)
                self.assertEqual(similar(a,b,threshold),reference)
        b=a.copy()
        ImageDraw.Draw(b).rectangle((60,30,100,60),fill=(255,0,0))
        with patch('recovery.rgb_mean_difference',return_value=None):
            reference=observed_change(a,b,(80,45))
        self.assertEqual(observed_change(a,b,(80,45)),reference)
        r=Recovery()
        r.record('click',(80,45),a)
        self.assertTrue(r.repeated('click',(80,45),a))
        self.assertFalse(r.repeated('click',(80,45),b))
        with patch('rust_core.load_core',return_value=None):
            self.assertIsNone(rgb_mean_difference(a,b))

    def test_unsupported_modes_and_geometry(self):
        from PIL import Image
        from recovery import similar
        from rust_core import rgb_mean_difference
        a=Image.new('L',(10,10),10)
        b=Image.new('L',(10,10),18)
        self.assertIsNone(rgb_mean_difference(a,b))
        self.assertTrue(similar(a,b,8))
        self.assertFalse(similar(a,b,7))
        self.assertFalse(similar(a,Image.new('L',(11,10)),8))


class TestVirtualCursorSemanticParity(unittest.TestCase):
    def test_exact_echo_only_is_accepted(self):
        from semantic_intent import parse
        raw='{"kind":"task","text":"Відкрий Google"}'
        self.assertEqual(parse(raw,utterance='Відкрий Google'),('task',''))
        self.assertEqual(parse(raw,utterance='Відкрий блокнот'),('clarify',''))
        self.assertEqual(parse(raw,utterance='Відкрий Google',active=True),('clarify',''))
        self.assertEqual(parse(raw,utterance='Відкрий Google',recording=True),('clarify',''))

    def test_whole_desktop_memory_shared_but_window_isolated(self):
        from app import Freefall
        from types import SimpleNamespace
        for scope,expected in [(('desktop',),('desktop',)),(('virtual-desktop',),('desktop',)),(('window',1,2,3),('window',1,2,3))]:
            ui=SimpleNamespace(scope=lambda:scope,project_id=None)
            self.assertEqual(Freefall.memory_context_scope(ui),expected)


class TestVirtualNavigationPlanner(unittest.TestCase):
    def test_virtual_scope_navigation_capability(self):
        from planner import FullPlanner
        a=FullPlanner(None,'Open website','uk',True,lambda:None,window_input=True,can_enter=True,can_drag=True)
        self.assertTrue(a.can_enter)
        self.assertTrue(a.can_drag)
        b=FullPlanner(None,'Open website','uk',True,lambda:None,window_input=True)
        self.assertFalse(b.can_enter)


class TestSemanticRecovery(unittest.TestCase):
    @staticmethod
    def state(text,**changes):
        return dict(active=False,recording=False,paused=False,preference_learning=False,
                    project_available=False,utterance=text)|changes

    def test_calculator_and_google_survive_malformed_model_output(self):
        import threading
        from semantic_intent import resolve_request,parse
        for text in ('відкрий калькулятор','Відкрий Google'):
            ask=Mock(side_effect=['invalid JSON','{"kind":"clarify"}'])
            raw,source=resolve_request(ask,'{}','uk',threading.Event(),self.state(text))
            self.assertEqual(source,'visual_review')
            self.assertEqual(parse(raw,**self.state(text)),('task',''))
            self.assertEqual([c.args[3] for c in ask.call_args_list],['semantic','intent'])

    def test_compact_classifier_can_recover_new_goals(self):
        import threading
        from semantic_intent import resolve_request,parse
        text='перетягни синій ярлик праворуч'
        ask=Mock(side_effect=['{"kind":"clarify","text":""}','{"kind":"task"}'])
        raw,source=resolve_request(ask,'{}','uk',threading.Event(),self.state(text))
        self.assertEqual(source,'visual_review')
        self.assertEqual(parse(raw,**self.state(text)),('task',''))
        self.assertEqual(ask.call_args.args[0],text)

    def test_recovery_does_not_override_active_or_recording_or_negation(self):
        import threading
        from semantic_intent import resolve_request
        for text,state in [('відкрий калькулятор',{'active':True}),
                           ('відкрий Google',{'recording':True}),
                           ('відкрий Google',{'paused':True}),
                           ('не відкрий калькулятор',{})]:
            ask=Mock(return_value='invalid JSON')
            self.assertEqual(resolve_request(ask,'{}','uk',threading.Event(),self.state(text,**state))[1],'unresolved')
            self.assertEqual(ask.call_count,1)

    def test_unknown_request_does_not_execute_legacy_action(self):
        import threading
        from semantic_intent import resolve_request
        ask=Mock(side_effect=['invalid JSON','{"kind":"clarify"}'])
        self.assertEqual(resolve_request(ask,'{}','uk',threading.Event(),self.state('відкрий щось'))[1],'unresolved')

    def test_live_observation_queues_original_command(self):
        from app import Freefall
        from types import SimpleNamespace
        import threading
        token=threading.Event()
        ui=SimpleNamespace(observing=True,semantic_waiting=None,scope=lambda:('virtual-desktop',),
                           cancel=token,idea_recording=False,listener_note=Mock(),
                           line=Mock(),t=lambda uk,ru:uk)
        Freefall.start_semantic(ui,'відкрий калькулятор',False)
        self.assertEqual(ui.semantic_waiting,('відкрий калькулятор',('virtual-desktop',),token,False))
        ui.cancel=token
        ui.busy=True
        ui.screen_feed=None
        ui.set_status=Mock()
        ui.start_semantic=Mock()
        Freefall.finish(ui,token,'observe','screen')
        ui.start_semantic.assert_called_once_with('відкрий калькулятор',False)
        self.assertIsNone(ui.semantic_waiting)
        self.assertFalse(ui.observing)


class TestActionAnswerConflict(unittest.TestCase):
    def test_known_open_goal_does_not_become_tutorial(self):
        import threading
        from semantic_intent import resolve_request,parse
        for text in ('відкрий калькулятор','Відкрий Google','открой блокнот','open Spotify'):
            state=TestSemanticRecovery.state(text)
            for wrong in ('answer','screen','point','task'):
                ask=Mock(return_value='{"kind":"'+wrong+'","text":"","memory_ids":[]}')
                raw,source=resolve_request(ask,'{}','uk',threading.Event(),state)
                self.assertEqual((parse(raw,**state),source),(('task',''),'visual_review'),(text,wrong))
                self.assertEqual(ask.call_count,1)

    def test_compact_answer_cannot_override_known_open_goal(self):
        import threading
        from semantic_intent import resolve_request,parse
        state=TestSemanticRecovery.state('відкрий калькулятор')
        ask=Mock(side_effect=['{"kind":"clarify","text":""}','{"kind":"answer"}'])
        raw,source=resolve_request(ask,'{}','uk',threading.Event(),state)
        self.assertEqual((parse(raw,**state),source),(('task',''),'visual_review'))

    def test_questions_remain_answers(self):
        import threading
        from semantic_intent import resolve_request,parse
        for text in ('Як відкрити калькулятор?','що таке Google','как открыть блокнот?'):
            state=TestSemanticRecovery.state(text)
            ask=Mock(return_value='{"kind":"answer","text":"","memory_ids":[]}')
            raw,source=resolve_request(ask,'{}','uk',threading.Event(),state)
            self.assertEqual((parse(raw,**state),source),(('answer',''),'contextual'))

    def test_other_explicit_goal_gets_second_opinion(self):
        import threading
        from semantic_intent import resolve_request,parse
        state=TestSemanticRecovery.state('перетягни синій ярлик праворуч')
        ask=Mock(side_effect=['{"kind":"answer","text":""}','{"kind":"task"}'])
        raw,source=resolve_request(ask,'{}','uk',threading.Event(),state)
        self.assertEqual((parse(raw,**state),source),(('task',''),'visual_review'))
        ask=Mock(side_effect=['{"kind":"answer","text":""}','{"kind":"answer"}'])
        raw,source=resolve_request(ask,'{}','uk',threading.Event(),state)
        self.assertEqual((parse(raw,**state),source),(('clarify',''),'unresolved'))

    def test_active_and_recording_are_not_reinterpreted(self):
        import threading
        from semantic_intent import resolve_request,parse
        state=TestSemanticRecovery.state('відкрий калькулятор',recording=True)
        ask=Mock(return_value='{"kind":"idea_append","text":"відкрий калькулятор"}')
        raw,source=resolve_request(ask,'{}','uk',threading.Event(),state)
        self.assertEqual((parse(raw,**state),source),(('idea_append','відкрий калькулятор'),'contextual'))
