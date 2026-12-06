import pytest

from config import ConfigError, load_settings
from tests.conftest import BASE_ENV


class TestConfigLoading:
    def test_loads_valid_env(self, make_settings):
        s = make_settings()
        assert s.mongo_url == BASE_ENV["MONGO_URL"]
        assert s.db_name == "msea_phase0_tests"
        assert s.cors_origins == ("http://localhost:3000",)
        assert s.llm_configured is True

    def test_defaults_applied(self):
        s = load_settings({"MONGO_URL": "mongodb://x", "DB_NAME": "d", "CORS_ORIGINS": "http://a"})
        assert (s.llm_provider, s.llm_model, s.llm_timeout_seconds, s.db_timeout_ms, s.log_level) == (
            "anthropic", "claude-sonnet-5-5", 60.0, 3000, "INFO")
        assert s.llm_configured is False

    def test_multiple_cors_origins_trimmed(self, make_settings):
        assert make_settings(CORS_ORIGINS=" http://a , http://b ,").cors_origins == ("http://a", "http://b")


class TestEnvValidation:
    @pytest.mark.parametrize("name", ["MONGO_URL", "DB_NAME", "CORS_ORIGINS"])
    def test_missing_required(self, make_settings, name):
        with pytest.raises(ConfigError, match=name):
            make_settings(**{name: None})

    @pytest.mark.parametrize("name", ["MONGO_URL", "DB_NAME"])
    def test_blank_required(self, make_settings, name):
        with pytest.raises(ConfigError, match=name):
            make_settings(**{name: "   "})

    def test_cors_only_commas(self, make_settings):
        with pytest.raises(ConfigError, match="CORS_ORIGINS"):
            make_settings(CORS_ORIGINS=" , ,")

    def test_invalid_provider(self, make_settings):
        with pytest.raises(ConfigError, match="LLM_PROVIDER"):
            make_settings(LLM_PROVIDER="foo")

    @pytest.mark.parametrize("value", ["abc", "0", "-5"])
    def test_invalid_timeout(self, make_settings, value):
        with pytest.raises(ConfigError, match="LLM_TIMEOUT_SECONDS"):
            make_settings(LLM_TIMEOUT_SECONDS=value)

    def test_invalid_db_timeout(self, make_settings):
        with pytest.raises(ConfigError, match="DB_TIMEOUT_MS"):
            make_settings(DB_TIMEOUT_MS="1.5")

    def test_invalid_log_level(self, make_settings):
        with pytest.raises(ConfigError, match="LOG_LEVEL"):
            make_settings(LOG_LEVEL="LOUD")

    def test_blank_llm_key_means_not_configured(self, make_settings):
        assert make_settings(EMERGENT_LLM_KEY="  ").llm_configured is False

    def test_real_environment_is_valid(self, real_settings):
        assert real_settings.mongo_url and real_settings.db_name
