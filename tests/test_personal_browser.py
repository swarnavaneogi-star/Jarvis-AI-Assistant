import io
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

from tools.browser.bridge import ChromeBridge, BridgeUnavailable, validate_request
from tools.browser.native_host import read_message,write_message
from tools.browser.selection import choose_result
from tools.browser.manager import BrowserManager
from tools.browser.intents import Intent,parse_browser_command


class SelectionTests(unittest.TestCase):
    def test_sports_result_is_rejected_for_a_misheard_song(self):
        candidates=[{'title':'Dallas Cowboys vs. Los Angeles Rams Game Highlights'}]
        self.assertIsNone(choose_result('to senana',candidates))

    def test_correct_title_beats_recommended_first_result(self):
        correct={'title':'Tose Naina - Arijit Singh - Official Music Video'}
        self.assertIs(choose_result('Tose Naina by Arijit Singh',[{'title':'NFL highlights'},correct]),correct)

    def test_small_spelling_difference_can_match_but_artist_alone_cannot(self):
        self.assertIsNotNone(choose_result('Illahi from yejawali',[{'title':'Ilahi (official music)'}]))
        self.assertIsNone(choose_result('Tose Naina by Arijit Singh',[{'title':'Arijit Singh concert'}]))

    def test_explicit_artist_must_match(self):
        self.assertIsNone(choose_result('Tose Naina by Arijit Singh',[{'title':'Tose Naina by another singer'}]))

    def test_caption_can_supply_artist_evidence(self):
        self.assertIsNotNone(choose_result('Tose Naina by Arijit Singh',[{'title':'Tose Naina official video','channel':'Arijit Singh'}]))


class CommandTests(unittest.TestCase):
    def test_media_and_tab_commands(self):
        cases={'pause it':Intent('pause'),'resume':Intent('resume'),'set volume to 0 percent':Intent('volume',value=0),'play the second one':Intent('select_result',value=2),'switch to third tab':Intent('switch_tab',value=3),'skip forward 10 seconds':Intent('seek_forward',value=10),'go to chrome and search instagram':Intent('google_search','instagram'),'now open instagram':Intent('open_instagram')}
        for text,expected in cases.items():
            with self.subTest(text=text): self.assertEqual(parse_browser_command(text),expected)
        self.assertIsNone(parse_browser_command('set volume to 200'))
        self.assertIsNone(parse_browser_command("don't play music"))

    def test_personal_mode_does_not_create_or_close_webdriver(self):
        transport=MagicMock();transport.request.return_value={'success':True,'verified':True,'message':'YouTube is open, sir.'}
        browser=BrowserManager(mode='personal',bridge=transport)
        with patch.object(browser,'start') as start:
            self.assertTrue(browser.execute(Intent('open_youtube')).success)
            browser.close()
            start.assert_not_called()
        transport.request.assert_called_once_with('open_site',site='youtube')

    def test_missing_bridge_does_not_silently_launch_another_browser(self):
        transport=MagicMock();transport.request.side_effect=BridgeUnavailable('Connect Chrome')
        browser=BrowserManager(mode='personal',bridge=transport)
        with patch.object(browser,'start') as start:
            self.assertFalse(browser.execute(Intent('open_youtube')).success)
            start.assert_not_called()

    def test_irrelevant_result_is_never_played(self):
        transport=MagicMock();transport.request.return_value={'success':True,'data':{'results':[{'title':'NFL game highlights','index':1,'url':'https://www.youtube.com/watch?v=12345678901'}]}}
        browser=BrowserManager(mode='personal',bridge=transport)
        self.assertFalse(browser.execute(Intent('youtube_play','to senana')).success)
        transport.request.assert_called_once_with('youtube_search',query='to senana')

    def test_confident_result_uses_observed_id_and_query(self):
        transport=MagicMock();transport.request.side_effect=[{'success':True,'data':{'results':[{'title':'Tose Naina Arijit Singh','index':2,'url':'https://www.youtube.com/watch?v=abcdefghijk'}]}},{'success':True,'verified':True,'message':'Playing'}]
        browser=BrowserManager(mode='personal',bridge=transport)
        self.assertTrue(browser.execute(Intent('youtube_play','tose naina by arijit singh')).verified)
        transport.request.assert_called_with('select_result',index=2,video_id='abcdefghijk',expected_query='tose naina by arijit singh')


    def test_stop_it_is_a_player_command(self):
        self.assertEqual(parse_browser_command('Stop it.'), Intent('stop'))
        transport=MagicMock()
        transport.request.return_value={'success':True,'verified':True,'message':'Stopped'}
        browser=BrowserManager(mode='personal',bridge=transport)
        self.assertTrue(browser.execute(parse_browser_command('stop it')).success)
        transport.request.assert_called_once_with('stop')

    def test_missing_title_prompts_without_opening_or_playing(self):
        self.assertEqual(parse_browser_command('Open YouTube and play.'), Intent('missing_media_query'))
        tts=type(sys)('core.tts')
        tts.speak=MagicMock()
        path=Path(__file__).resolve().parents[1]/'core/brain.py'
        spec=importlib.util.spec_from_file_location('candidate_brain',path)
        module=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{'core.tts':tts}):
            spec.loader.exec_module(module)
        module._browser=MagicMock()
        self.assertTrue(module.handle_command('open youtube and play.'))
        module._browser.execute.assert_not_called()
        tts.speak.assert_called_once_with('Please repeat the command with the song title and artist, sir.')


class ProtocolTests(unittest.TestCase):
    def test_unicode_roundtrip_uses_byte_length(self):
        stream=io.BytesIO();message={'title':'বাংলা গান'}
        write_message(stream,message);stream.seek(0)
        self.assertEqual(read_message(stream),message)

    def test_truncated_and_oversized_frames_are_rejected(self):
        for frame in (struct.pack('<I',65537),struct.pack('<I',8)+b'{}'):
            with self.assertRaises((ValueError,EOFError)): read_message(io.BytesIO(frame))

    def test_arbitrary_code_and_overlong_queries_are_rejected(self):
        with self.assertRaises(ValueError): validate_request({'action':'execute_javascript','code':'anything'})
        with self.assertRaises(ValueError): validate_request({'action':'youtube_search','query':'x'*501})
        with self.assertRaises(ValueError): validate_request({'action':'volume','value':101})
        with self.assertRaises(ValueError): validate_request({'action':'switch_tab','index':True})

    @unittest.skipIf(os.name=='nt','Unix pipe integration is exercised in the Linux development environment')
    def test_native_host_and_authenticated_json_client_end_to_end(self):
        root=Path(__file__).resolve().parents[1]
        origin='chrome-extension://'+'a'*32+'/'
        with tempfile.TemporaryDirectory() as directory:
            state=Path(directory)
            (state/'bridge.key').write_bytes(bytes(range(32)))
            (state/'native_host.json').write_text(json.dumps({'allowed_origins':[origin]}))
            env={**os.environ,'JARVIS_STATE_DIR':directory}
            process=subprocess.Popen([sys.executable,str(root/'tools/browser/native_host.py'),origin],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
            try:
                ready = read_message(process.stdout)
                if ready is None:
                    diagnostic = process.stderr.read().decode('utf-8', errors='replace')
                    if '[Errno 1] Operation not permitted' in diagnostic:
                        self.skipTest('This execution environment forbids opening a local IPC listener.')
                    self.fail('Native host failed to start: ' + diagnostic)
                self.assertEqual(ready,{'event':'ready'})
                responses=[];errors=[]
                def call():
                    try:
                        with patch.dict(os.environ,{'JARVIS_STATE_DIR':directory}): responses.append(ChromeBridge().request('ping'))
                    except Exception as exc: errors.append(exc)
                worker=threading.Thread(target=call,daemon=True);worker.start()
                request=read_message(process.stdout)
                self.assertEqual(request['action'],'ping')
                write_message(process.stdin,{'id':request['id'],'success':True,'verified':True,'message':'Connected','data':{}})
                worker.join(timeout=5)
                self.assertFalse(worker.is_alive())
                self.assertFalse(errors)
                self.assertTrue(responses[0]['verified'])
            finally:
                process.stdin.close()
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: process.kill();process.wait()
                process.stdout.close();process.stderr.close()


if __name__=='__main__': unittest.main()
