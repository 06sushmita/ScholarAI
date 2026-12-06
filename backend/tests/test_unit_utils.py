import json
import logging

import pytest
from bson import ObjectId

from llm import LLMResponseError, parse_json_response
from models.base import BaseDocument
from services.mahadbt_recon import robots_allows
from utils.logging import JsonFormatter, redact
from utils.source_policy import is_allowed_source, is_gr_link


class TestParseJson:
    def test_plain(self):
        assert parse_json_response('{"a": 1}', ["a"]) == {"a": 1}

    def test_fenced(self):
        assert parse_json_response('```json\n{"status": "ok"}\n```') == {"status": "ok"}

    @pytest.mark.parametrize("text", ["", "   ", "not json", "[1,2]", None])
    def test_invalid(self, text):
        with pytest.raises(LLMResponseError):
            parse_json_response(text)

    def test_missing_keys(self):
        with pytest.raises(LLMResponseError, match="b"):
            parse_json_response('{"a": 1}', ["a", "b"])


class TestSourcePolicy:
    def test_allowed(self):
        assert is_allowed_source("https://mahadbt2.maharashtra.gov.in/college-student")

    @pytest.mark.parametrize("url", ["http://mahadbt2.maharashtra.gov.in/", "https://mahadbt.maharashtra.gov.in/",
                                     "https://evil.com/mahadbt2.maharashtra.gov.in", "", None])
    def test_not_allowed(self, url):
        assert not is_allowed_source(url)

    @pytest.mark.parametrize("url,label", [("https://gr.maharashtra.gov.in/x.pdf", ""), ("https://mahadbt2.maharashtra.gov.in/doc.pdf", "GR"),
                                           ("https://mahadbt2.maharashtra.gov.in/d", "G.R."), ("https://x", "Government Resolution"),
                                           ("https://x", "शासन निर्णय"), ("https://x", " grs ")])
    def test_gr_detected(self, url, label):
        assert is_gr_link(url, label)

    @pytest.mark.parametrize("label", ["Details", "Tentative Benefit", "Guidelines", "Apply"])
    def test_non_gr(self, label):
        assert not is_gr_link("https://mahadbt2.maharashtra.gov.in/d", label)


class TestLoggingUtils:
    def test_redact(self):
        out = redact("key sk-emergent-abc123XYZ and mongodb://user:pw@host:27017/db")
        assert "sk-emergent" not in out and "pw@host" not in out

    def test_json_formatter(self):
        rec = logging.LogRecord("app", logging.INFO, "f", 1, "hello %s", ("sk-emergent-secret999",), None)
        rec.request_id = "r1"
        data = json.loads(JsonFormatter().format(rec))
        assert data["level"] == "INFO" and data["request_id"] == "r1" and "secret999" not in data["message"]


class TestBaseDocument:
    def test_roundtrip(self):
        oid = ObjectId()
        doc = BaseDocument.from_mongo({"_id": oid, "junk": 1})
        assert doc.id == str(oid)
        assert doc.to_mongo()["_id"] == oid

    def test_none(self):
        assert BaseDocument.from_mongo(None) is None


class TestRobots:
    def test_disallow(self):
        txt = "User-agent: *\nDisallow: /private"
        assert robots_allows(txt, "https://mahadbt2.maharashtra.gov.in/college-student")
        assert not robots_allows(txt, "https://mahadbt2.maharashtra.gov.in/private/x")
