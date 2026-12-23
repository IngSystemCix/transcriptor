import io
import os
import queue
import threading
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import main


class AudioDecodeCompatibilityTests(unittest.TestCase):
    def test_faster_whisper_pyav_metadata_argument_decodes_audio(self):
        from faster_whisper.audio import decode_audio

        audio_file = io.BytesIO()
        with wave.open(audio_file, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b"\x00\x00" * 16000)

        audio = decode_audio(io.BytesIO(audio_file.getvalue()))

        self.assertEqual(len(audio), 16000)


class InstalledModelCacheTests(unittest.TestCase):
    def test_finds_valid_snapshot_without_optional_preprocessor_config(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = Path(temp_dir)
            entry = cache / "models--Systran--faster-whisper-small"
            snapshot = entry / "snapshots" / "local-revision"
            snapshot.mkdir(parents=True)
            (snapshot / "model.bin").write_bytes(b"weights")
            (snapshot / "config.json").write_text("{}", encoding="utf-8")
            (snapshot / "tokenizer.json").write_text("{}", encoding="utf-8")
            incomplete = entry / "snapshots" / "incomplete"
            incomplete.mkdir()
            (incomplete / "model.bin").write_bytes(b"weights")
            (incomplete / "config.json").write_text("{}", encoding="utf-8")
            ref = entry / "refs" / "main"
            ref.parent.mkdir()
            ref.write_text("local-revision", encoding="utf-8")

            with patch.dict(os.environ, {"HF_HUB_CACHE": temp_dir}):
                models = main.installed_whisper_models()

        self.assertEqual(len(models), 1)
        self.assertEqual(models[0]["name"], "small")
        self.assertEqual(models[0]["revision"], "local-revision")
        self.assertEqual(models[0]["snapshot"].name, "local-revision")
        self.assertFalse((models[0]["snapshot"] / "preprocessor_config.json").exists())

    def _run_worker_update_decision(self, remote_revision, decision=None):
        options = main.Options(
            path="audio.wav",
            model="small",
            language=None,
            device="cpu",
            vad=False,
            cached_model_path="C:\\cache\\small\\snapshots\\local",
            cached_revision="local",
        )
        events = queue.Queue()
        decisions = queue.Queue()
        if decision is not None:
            decisions.put(decision)
        info = SimpleNamespace(
            language="es",
            language_probability=1.0,
            duration=1.0,
        )
        fake_model = SimpleNamespace(transcribe=lambda *args, **kwargs: (iter(()), info))

        with (
            patch("main.av_available", return_value=True),
            patch("main.get_model", return_value=fake_model) as get_model,
            patch("huggingface_hub.HfApi") as hf_api,
        ):
            if isinstance(remote_revision, Exception):
                hf_api.return_value.model_info.side_effect = remote_revision
            else:
                hf_api.return_value.model_info.return_value.sha = remote_revision
            worker = main.Worker(options, events, threading.Event(), decisions)
            worker.run()

        observed_events = []
        while not events.empty():
            observed_events.append(events.get_nowait())
        return get_model.call_args.args, observed_events

    def test_matching_remote_revision_uses_local_snapshot(self):
        args, events = self._run_worker_update_decision("local")

        self.assertEqual(args, ("C:\\cache\\small\\snapshots\\local", "cpu", None))
        self.assertFalse(any(event[0] == "update_available" for event in events))

    def test_declining_update_uses_local_snapshot(self):
        args, events = self._run_worker_update_decision("new", decision=False)

        self.assertEqual(args, ("C:\\cache\\small\\snapshots\\local", "cpu", None))
        self.assertTrue(any(event[0] == "update_available" for event in events))

    def test_accepting_update_requests_remote_revision(self):
        args, events = self._run_worker_update_decision("new", decision=True)

        self.assertEqual(args, ("small", "cpu", "new"))
        self.assertTrue(any(event[0] == "update_available" for event in events))

    def test_offline_check_falls_back_to_local_snapshot(self):
        import httpx

        args, events = self._run_worker_update_decision(httpx.ConnectError("offline"))

        self.assertEqual(args, ("C:\\cache\\small\\snapshots\\local", "cpu", None))
        self.assertTrue(any(event[0] == "update_check_unavailable" for event in events))


if __name__ == "__main__":
    unittest.main()
