import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ClerkProvider, useAuth as useClerkAuth } from "@clerk/react";
import { getStoredToken, setAuthTokenGetter, setStoredToken } from "@/services/apiClient";

const appearance = {
  variables: {
    colorPrimary: "#1d4ed8",
    colorForeground: "#0f172a",
    colorBackground: "#ffffff",
    fontFamily: "'Plus Jakarta Sans', sans-serif",
    borderRadius: "0.5rem",
  },
};

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL || "http://localhost:8000";

const LocalAuthContext = createContext({
  mode: "local",
  isLoaded: true,
  isSignedIn: false,
  userId: null,
  setLocalSession: () => {},
  signOut: async () => {},
});

function decodeJwtSub(token) {
  try {
    const payload = JSON.parse(atob(token.split(".")[1]));
    return payload?.sub || null;
  } catch {
    return null;
  }
}

export function useAppAuth() {
  return useContext(LocalAuthContext);
}

function ClerkBridgeProvider({ children }) {
  const clerk = useClerkAuth();
  const [localToken, setLocalToken] = useState(() => getStoredToken());

  const setLocalSession = useCallback((token) => {
    setStoredToken(token);
    setLocalToken(token || null);
  }, []);

  const signOut = useCallback(async () => {
    setStoredToken(null);
    setLocalToken(null);
    if (clerk.isSignedIn) {
      await clerk.signOut();
    }
  }, [clerk]);

  const isSignedIn = Boolean(clerk.isSignedIn || localToken);
  const userId = clerk.userId || (localToken ? decodeJwtSub(localToken) : null);

  useEffect(() => {
    if (clerk.isSignedIn) {
      setAuthTokenGetter(clerk.getToken);
    } else {
      setAuthTokenGetter(null);
    }
  }, [clerk.isSignedIn, clerk.getToken]);

  return (
    <LocalAuthContext.Provider
      value={{
        mode: clerk.isSignedIn ? "clerk" : "local",
        isLoaded: clerk.isLoaded,
        isSignedIn,
        userId,
        setLocalSession,
        signOut,
      }}
    >
      {children}
    </LocalAuthContext.Provider>
  );
}

function LocalOnlyAuthProvider({ children }) {
  const [localToken, setLocalToken] = useState(() => getStoredToken());

  const setLocalSession = useCallback((token) => {
    setStoredToken(token);
    setLocalToken(token || null);
  }, []);

  const signOut = useCallback(async () => {
    setStoredToken(null);
    setLocalToken(null);
  }, []);

  return (
    <LocalAuthContext.Provider
      value={{
        mode: "local",
        isLoaded: true,
        isSignedIn: Boolean(localToken),
        userId: localToken ? decodeJwtSub(localToken) : null,
        setLocalSession,
        signOut,
      }}
    >
      {children}
    </LocalAuthContext.Provider>
  );
}

export default function ClerkAuthProvider({ children }) {
  const navigate = useNavigate();
  const [config, setConfig] = useState(null);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const res = await fetch(`${BACKEND_URL}/api/clerk/config`);
        const cfg = await res.json();
        if (!cancelled) {
          setConfig(cfg?.enabled ? cfg : null);
          setChecked(true);
        }
      } catch {
        if (!cancelled) {
          setConfig(null);
          setChecked(true);
        }
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  if (!checked) return null;
  if (!config) {
    return <LocalOnlyAuthProvider>{children}</LocalOnlyAuthProvider>;
  }
  return (
    <ClerkProvider
      publishableKey={config.publishable_key}
      proxyUrl={config.proxy_url || undefined}
      appearance={appearance}
      routerPush={(to) => navigate(to)}
      routerReplace={(to) => navigate(to, { replace: true })}
      signInUrl="/sign-in"
      signUpUrl="/sign-up"
      signInFallbackRedirectUrl="/"
      signUpFallbackRedirectUrl="/"
      afterSignOutUrl="/"
    >
      <ClerkBridgeProvider>{children}</ClerkBridgeProvider>
    </ClerkProvider>
  );
}
