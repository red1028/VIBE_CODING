"""Model reuse, loopback isolation, prompt handling and child lifecycle without native inference."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock,patch
from urllib.error import URLError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from ai_provider import AIError
from local_ai import LocalAI
from resident_ai import ResidentEngine,INFERENCE_ACTIVE,_NoRedirect
from engine_worker import worker_main


class ResidentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        exe=root/'llama-cli';exe.touch();(root/'llama-server').touch()
        model=root/'model.gguf';model.write_bytes(b'GGUF')
        self.config=LocalAI(exe,model)
        self.engine=ResidentEngine();self.engine._watcher_started=True
        self.addCleanup(self.engine.stop)
        self.process=MagicMock();self.process.poll.return_value=None;self.process.wait.return_value=0;self.process.returncode=None

    def startup_mocks(self):
        socket_factory=patch('resident_ai.socket.socket')
        sockets=socket_factory.start();self.addCleanup(socket_factory.stop)
        sockets.return_value.__enter__.return_value.getsockname.return_value=('127.0.0.1',45678)
        return sockets

    def test_reuses_one_worker_and_never_writes_prompt_into_control_files(self):
        sockets=self.startup_mocks()
        def request(route,payload=None,timeout=2):
            if route=='/health':return {'status':'ok'}
            self.assertEqual(payload['id_slot'],0);self.assertTrue(payload['cache_prompt'])
            self.assertIn('비공개 본문',payload['prompt'])
            folder=Path(self.engine._directory.name)
            for path in folder.iterdir():self.assertNotIn('비공개 본문',path.read_text())
            return {'content':'안전한 답변','stop_type':'eos'}
        with patch('resident_ai.subprocess.Popen',return_value=self.process) as launch,patch.object(self.engine,'_request',side_effect=request):
            self.assertEqual(self.engine.complete('비공개 본문',self.config,128),'안전한 답변')
            first_directory=self.engine._directory.name
            self.assertEqual(self.engine.complete('다른 비공개 본문',self.config,128),'안전한 답변')
            self.assertEqual(launch.call_count,1)
            sockets.return_value.__enter__.return_value.bind.assert_called_once_with(('127.0.0.1',0))
            command=launch.call_args.args[0]
            self.assertFalse(any('비공개' in arg for arg in command))
            self.engine.stop()
            self.assertFalse(Path(first_directory).exists())
            self.process.stdin.close.assert_called_once()
        self.assertFalse(INFERENCE_ACTIVE.is_set())

    def test_timeout_stops_worker_and_clears_busy_state(self):
        self.startup_mocks()
        with patch('resident_ai.subprocess.Popen',return_value=self.process),patch.object(self.engine,'_request',side_effect=[{'status':'ok'},URLError('private engine body')]):
            with self.assertRaises(AIError) as error:self.engine.complete('비공개 본문',self.config,128)
        self.assertNotIn('private',str(error.exception))
        self.assertFalse(self.engine.status()['running']);self.assertFalse(INFERENCE_ACTIVE.is_set())
        self.process.stdin.close.assert_called_once()

    def test_incomplete_generation_is_not_presented_as_complete(self):
        self.startup_mocks()
        with patch('resident_ai.subprocess.Popen',return_value=self.process),patch.object(self.engine,'_request',side_effect=[{'status':'ok'},{'content':'잘린 문장','stop_type':'limit'}]):
            with self.assertRaisesRegex(AIError,'길이 한도'):self.engine.complete('문서',self.config,128)
        self.assertFalse(INFERENCE_ACTIVE.is_set())

    def test_request_is_authenticated_loopback_without_redirects(self):
        self.engine._port=45678;self.engine._key='test-private-key'
        response=MagicMock();response.read.return_value=b'{"content":"ok"}'
        self.engine._opener=MagicMock();self.engine._opener.open.return_value.__enter__.return_value=response
        self.engine._request('/completion',{'prompt':'local-only'})
        request=self.engine._opener.open.call_args.args[0]
        self.assertEqual(request.full_url,'http://127.0.0.1:45678/completion')
        self.assertEqual(request.get_header('Authorization'),'Bearer test-private-key')
        self.assertIsNone(_NoRedirect().redirect_request(None,None,302,'',{},'https://external.invalid'))

    def test_supervisor_ends_native_engine_on_owner_pipe_eof(self):
        with tempfile.TemporaryDirectory(prefix='workbaton-ai-') as directory:
            folder=Path(directory);settings=folder/'resident.json'
            settings.write_text(json.dumps({'executable':str(self.config.server_executable),'model':str(self.config.model),'threads':4,'port':45678}))
            (folder/'api-key.txt').write_text('private-key')
            stdin=io.TextIOWrapper(io.BytesIO(b''),encoding='utf-8')
            with patch('engine_worker.sys.stdin',stdin),patch('engine_worker.subprocess.Popen',return_value=self.process) as native,patch.dict(os.environ,{'LLAMA_ARG_HOST':'0.0.0.0','LLAMA_ARG_MODEL_URL':'https://external.invalid/model'}):
                self.assertEqual(worker_main(settings),0)
            args=native.call_args.args[0]
            self.assertEqual(args[args.index('--host')+1],'127.0.0.1')
            self.assertNotIn('LLAMA_ARG_MODEL_URL',native.call_args.kwargs['env'])
            self.assertNotIn('LLAMA_ARG_HOST',native.call_args.kwargs['env'])
            self.assertIn('--no-webui',args)
            self.assertFalse(settings.exists());self.process.terminate.assert_called_once()

    def test_idle_release_only_after_configured_inactivity(self):
        self.engine._process=self.process;self.engine._ready=True;self.engine._last_used=100
        self.assertFalse(self.engine.expire_idle(now=999))
        self.assertTrue(self.engine.expire_idle(now=1001))
        self.assertFalse(self.engine.status()['running'])
        self.process.stdin.close.assert_called_once()
