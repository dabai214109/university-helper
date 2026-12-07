"""A crashed chapter must record why, and the reason must be safe to log.

Chapters used to fail with a generic "Chapter processing crashed" line, get
retried, and finally be dropped — with nothing saying what went wrong. The
exception summary is now kept on the task so the retry and give-up logs name the
real cause.
"""

import app.services.course.chaoxing.learning as learning
from app.services.course.chaoxing.learning import ChapterTask, describe_exception


def test_the_summary_names_the_exception_type_and_message():
    summary = describe_exception(ValueError("boom"))

    assert summary == "ValueError: boom"


def test_query_strings_are_stripped_because_they_can_carry_tokens():
    exc = RuntimeError("HTTP 403 for https://mooc1.chaoxing.com/api?token=SECRET123&x=1")

    summary = describe_exception(exc)

    assert "SECRET123" not in summary, "URL 参数里的 token 不能进日志"
    assert "https://mooc1.chaoxing.com/api" in summary
    assert "RuntimeError" in summary


def test_a_long_message_is_truncated():
    summary = describe_exception(ValueError("x" * 500), limit=50)

    assert len(summary) <= 50 + len("ValueError: ")
    assert summary.endswith("…")


def test_an_exception_without_a_message_still_reports_its_type():
    assert describe_exception(KeyError()) == "KeyError"


def test_a_failed_attempt_records_the_reason_on_the_task():
    task = ChapterTask(index=0, point={"title": "1.1 测试章节"})

    class _Processor:
        chaoxing = None
        course = {}
        speed = 1.0
        config = {}

        def _process_task(self, t):
            learning.JobProcessor._process_task(self, t)

    processor = _Processor()

    def _boom(*args, **kwargs):
        raise ConnectionError("视频请求失败")

    original = learning.process_chapter
    learning.process_chapter = _boom
    try:
        processor._process_task(task)
    finally:
        learning.process_chapter = original

    assert task.error == "ConnectionError: 视频请求失败"
    assert task.error_type == "ConnectionError"
    assert task.result == learning.ChapterResult.ERROR


def test_a_successful_attempt_clears_a_previous_error():
    task = ChapterTask(index=0, point={"title": "1.1"}, error="old", error_type="Old")

    class _Processor:
        chaoxing = None
        course = {}
        speed = 1.0
        config = {}

        def _process_task(self, t):
            learning.JobProcessor._process_task(self, t)

    original = learning.process_chapter
    learning.process_chapter = lambda *a, **k: learning.ChapterResult.SUCCESS
    try:
        _Processor()._process_task(task)
    finally:
        learning.process_chapter = original

    assert task.error == ""
    assert task.error_type == ""
    assert task.result == learning.ChapterResult.SUCCESS
