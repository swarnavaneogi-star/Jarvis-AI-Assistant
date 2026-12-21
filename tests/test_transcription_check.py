import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import types
import unittest
import wave
from unittest.mock import MagicMock


class TranscriptionCheckTests(unittest.TestCase):
    def test_compares_models_on_identical_recording_without_editing_it(self):
        script=Path(__file__).resolve().parents[1]/'scripts/check_transcription.py'
        spec=importlib.util.spec_from_file_location('check_transcription',script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        segment=types.SimpleNamespace(start=0,end=1,text=' Open YouTube and play Moho.',avg_logprob=-.2,no_speech_prob=.01)
        def factory(*args,**kwargs):
            model=MagicMock()
            model.transcribe.return_value=(iter([segment]),types.SimpleNamespace(language='en'))
            models.append(model)
            return model
        models=[]
        with tempfile.TemporaryDirectory() as directory:
            recording=Path(directory)/'sample.wav'
            with wave.open(str(recording),'wb') as writer:
                writer.setnchannels(1);writer.setsampwidth(2);writer.setframerate(16000);writer.writeframes(bytes(32000))
            before=recording.read_bytes()
            output=io.StringIO()
            with contextlib.redirect_stdout(output):
                module.main([str(recording),'--models','tiny','base','--device','cpu'],model_factory=factory)
            self.assertEqual(recording.read_bytes(),before)
            self.assertEqual(len(models),2)
            for model in models:
                args,kwargs=model.transcribe.call_args
                self.assertEqual(args[0],str(recording.resolve()))
                self.assertEqual(kwargs['language'],'en')
                self.assertFalse(kwargs['vad_filter'])
            self.assertIn('"model": "tiny"',output.getvalue())
            self.assertIn('"model": "base"',output.getvalue())


if __name__=='__main__': unittest.main()
