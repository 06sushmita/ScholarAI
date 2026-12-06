import { createContext, useCallback, useContext, useEffect, useState } from "react";
import en from "@/i18n/en.json";
import mr from "@/i18n/mr.json";
import hi from "@/i18n/hi.json";
import { apiClient, getStoredToken } from "@/services/apiClient";

const TRANSLATIONS = { en, mr, hi };
const STORAGE_KEY = "msea_lang";

export const LANGUAGE_OPTIONS = [
  { code: "en", label: "English", speechLang: "en-IN" },
  { code: "mr", label: "मराठी", speechLang: "mr-IN" },
  { code: "hi", label: "हिन्दी", speechLang: "hi-IN" },
];

const I18nContext = createContext({
  lang: "en",
  setLang: () => {},
  t: (key) => key,
});

function lookup(obj, path) {
  return path.split(".").reduce((acc, part) => (acc && acc[part] !== undefined ? acc[part] : undefined), obj);
}

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(() => {
    const saved = typeof window !== "undefined" ? window.localStorage.getItem(STORAGE_KEY) : null;
    return TRANSLATIONS[saved] ? saved : "en";
  });

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = lang;
    }
  }, [lang]);

  const setLang = useCallback(async (nextLang, syncServer = true) => {
    if (!TRANSLATIONS[nextLang]) return;
    setLangState(nextLang);
    if (typeof window !== "undefined") {
      window.localStorage.setItem(STORAGE_KEY, nextLang);
    }
    if (syncServer && getStoredToken()) {
      try {
        await apiClient.patch("/auth/me", { preferred_language: nextLang });
      } catch {
        // Keep local selection even if offline
      }
    }
  }, []);

  const t = useCallback(
    (key, fallback) => {
      const val = lookup(TRANSLATIONS[lang], key) ?? lookup(TRANSLATIONS.en, key);
      return val !== undefined ? val : fallback || key;
    },
    [lang]
  );

  return <I18nContext.Provider value={{ lang, setLang, t }}>{children}</I18nContext.Provider>;
}

export const useI18n = () => useContext(I18nContext);
