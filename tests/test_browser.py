import unittest
from tools.browser.intents import Intent, parse_browser_command
from tools.browser.manager import BrowserManager

class FakeSwitch:
    def __init__(self, d): self.d = d
    def new_window(self, kind): self.d.window_handles.append('new'); self.d.current_window_handle = 'new'
    def window(self, handle): self.d.current_window_handle = handle
class FakeDriver:
    def __init__(self):
        self.current_url = 'about:blank'; self.window_handles = ['first']; self.current_window_handle = 'first'; self.switch_to = FakeSwitch(self)
    def get(self, url): self.current_url = url
    def close(self): self.window_handles.remove(self.current_window_handle)
    def quit(self): pass
    def back(self): pass
    def forward(self): pass
    def refresh(self): pass

class BrowserTests(unittest.TestCase):
    def test_parsing(self):
        self.assertEqual(parse_browser_command('Open YouTube and play Tose Naina by Arijit Singh.'), Intent('youtube_play', 'tose naina by arijit singh'))
        self.assertEqual(parse_browser_command('search google for python'), Intent('google_search','python'))
        self.assertIsNone(parse_browser_command('good morning'))
    def test_navigation_and_tabs(self):
        manager = BrowserManager(); manager.driver = FakeDriver()
        result = manager.execute(Intent('google_search', 'hello world'))
        self.assertTrue(result.success and result.verified)
        self.assertIn('hello+world', result.data['url'])
        self.assertTrue(manager.execute(Intent('new_tab')).verified)
        self.assertTrue(manager.execute(Intent('close_tab')).verified)
        self.assertFalse(manager.execute(Intent('close_tab')).success)
    def test_leading_request_words(self):
        self.assertEqual(parse_browser_command('Now open YouTube.'), Intent('open_youtube'))
        self.assertEqual(parse_browser_command('Could you please open Google?'), Intent('open_google'))
        self.assertEqual(parse_browser_command('Please, now open YouTube and play Tose Naina by Arijit Singh.'), Intent('youtube_play', 'tose naina by arijit singh'))
    def test_query_words_are_not_removed(self):
        self.assertEqual(parse_browser_command('play now and then on youtube'), Intent('youtube_play', 'now and then'))
        self.assertIsNone(parse_browser_command("don't open youtube"))
        self.assertIsNone(parse_browser_command('open youtube and'))
    def test_no_browser(self):
        self.assertFalse(BrowserManager().execute(Intent('back')).success)
    def test_bad_browser(self):
        self.assertFalse(BrowserManager('bad').execute(Intent('open_google')).success)

if __name__ == '__main__': unittest.main()

