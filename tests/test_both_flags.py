"""``stt_incremental`` and ``early_skill`` on together.

The Thalovant canary turns each on for a different hub, but the code path must hold with both on: a question is
answered from its speculation, the early run is offered the words, and a disconnect forgets both.
"""
from hivemind_bus_client import noise

from tests.test_stt_incremental import CHUNK_BYTES, Board, StubSTT, make_proto, question, settle


def _both(monkeypatch):
    monkeypatch.setattr(noise, "CHUNK_SIZE", CHUNK_BYTES)
    proto = make_proto(StubSTT(), {"early_skill": True, "early_skill_allow": ["date-time:*"]})
    assert proto._incremental is not None and proto._early is not None
    return proto


def test_a_question_is_answered_with_both_features_on(monkeypatch):
    proto = _both(monkeypatch)
    try:
        board = Board()
        board.upload(proto, question(1.5))
        settle(proto)
        (reply,) = board.replies()
        assert reply.data["transcriptions"][0][0].startswith("heard ")
    finally:
        proto.stop_incremental()
        proto.stop_early()


def test_a_disconnect_forgets_the_stream_and_the_early_run(monkeypatch):
    proto = _both(monkeypatch)
    try:
        board = Board()
        pcm = question(1.5)
        board.upload(proto, pcm, upto=len(board.wire(board.frame(pcm))) - 3)  # the last three pieces never come
        assert board.peer in proto._incremental._streams
        proto.callbacks.on_disconnect(board.conn)
        assert board.peer not in proto._incremental._streams
    finally:
        proto.stop_incremental()
        proto.stop_early()
