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
