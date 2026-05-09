import io
import json
import unittest
from unittest.mock import patch

from backend.http_api.app import create_app
from backend.translate.service import is_chinese_dominant_text


class AsrTranslatePostprocessTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

    def test_chinese_dominant_detection(self):
        self.assertTrue(is_chinese_dominant_text("嗯 我我我觉得 这个这个问题可以继续"))
        self.assertFalse(is_chinese_dominant_text("hello world"))
        self.assertFalse(is_chinese_dominant_text("ab中文"))

    @patch("backend.http_api.routes.asr.touch_service")
    @patch("backend.http_api.routes.asr.ensure_service_ready")
    @patch("backend.http_api.routes.asr.process_asr_text_for_translate_mode")
    @patch("backend.http_api.routes.asr.transcribe_wav_bytes")
    def test_transcribe_and_translate_returns_cleanup_mode(
        self,
        mock_transcribe,
        mock_process,
        mock_ensure_ready,
        mock_touch_service,
    ):
        mock_transcribe.return_value = {
            "text": "嗯 我我我觉得 这个这个问题可以继续",
            "duration": 1.2,
            "language": "zh-CN",
            "confidence": 0.93,
            "audio_stats": None,
        }
        mock_process.return_value = {
            "text": "我觉得这个问题可以继续",
            "translated_text": "我觉得这个问题可以继续",
            "translate_target": "zh",
            "postprocess_mode": "cleanup",
            "translation_success": True,
            "translation_error": None,
            "enhanced_by_ai": True,
        }

        response = self.client.post(
            "/api/asr/transcribe-and-translate",
            data={
                "audio": (io.BytesIO(b"fake wav"), "sample.wav"),
                "translate_target": "zh",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["postprocess_mode"], "cleanup")
        self.assertEqual(payload["text"], "我觉得这个问题可以继续")
        self.assertEqual(payload["asr_text"], "嗯 我我我觉得 这个这个问题可以继续")
        mock_process.assert_called_once_with("嗯 我我我觉得 这个这个问题可以继续", "zh")

    @patch("backend.http_api.routes.asr.touch_service")
    @patch("backend.http_api.routes.asr.ensure_service_ready")
    @patch("backend.http_api.routes.asr.process_asr_text_for_translate_mode")
    @patch("backend.http_api.routes.asr.transcribe_wav_bytes")
    def test_stream_done_payload_includes_postprocess_mode(
        self,
        mock_transcribe,
        mock_process,
        mock_ensure_ready,
        mock_touch_service,
    ):
        mock_transcribe.return_value = {
            "text": "我要去上海，不对，去杭州",
            "duration": 1.5,
            "language": "zh-CN",
            "confidence": 0.95,
            "audio_stats": None,
        }
        mock_process.return_value = {
            "text": "我要去杭州",
            "translated_text": "我要去杭州",
            "translate_target": "zh",
            "postprocess_mode": "cleanup",
            "translation_success": True,
            "translation_error": None,
            "enhanced_by_ai": True,
        }

        response = self.client.post(
            "/api/asr/transcribe-and-optimize-stream",
            data={
                "audio": (io.BytesIO(b"fake wav"), "sample.wav"),
                "optimize_mode": "translate",
                "translate_target": "zh",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        done_events = []
        for line in body.splitlines():
            if not line.startswith("data: "):
                continue
            payload = json.loads(line[6:])
            if payload.get("stage") == "done":
                done_events.append(payload)

        self.assertEqual(len(done_events), 1)
        self.assertEqual(done_events[0]["postprocess_mode"], "cleanup")
        self.assertEqual(done_events[0]["final_text"], "我要去杭州")


if __name__ == "__main__":
    unittest.main()
