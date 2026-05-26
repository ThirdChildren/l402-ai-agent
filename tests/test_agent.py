"""Tests for agent spending log and tool handler."""

import pytest

from agent.spending_log import SpendingLog


def test_spending_log_empty():
    log = SpendingLog()
    assert log.total_sats == 0


def test_spending_log_record():
    log = SpendingLog()
    log.record("http://server/api/btc/price", 1, "abc123" * 10)
    log.record("http://server/api/btc/fees", 2, "def456" * 10)
    assert log.total_sats == 3
    assert len(log._records) == 2


def test_spending_log_print_summary(capsys):
    log = SpendingLog()
    log.record("http://server/api/btc/price", 1, "a" * 64)
    log.print_summary()
    captured = capsys.readouterr()
    assert "1" in captured.out
    assert "Total" in captured.out


def test_spending_log_empty_summary(capsys):
    log = SpendingLog()
    log.print_summary()
    captured = capsys.readouterr()
    assert "no payments" in captured.out
