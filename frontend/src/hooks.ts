import { useCallback, useEffect, useState } from "react";
import type { Lang } from "./types";

function read(key: string): string | null {
  try { return localStorage.getItem(key); } catch { return null; }
}
function write(key: string, value: string) {
  try { localStorage.setItem(key, value); } catch { /* private mode: keep it in memory only */ }
}

/** Read new tutor messages aloud automatically. Off by default; remembered per browser. */
export function useAutoRead() {
  const [on, setOn] = useState(() => read("autoread") === "on");
  const toggle = useCallback(() => {
    setOn((v) => { write("autoread", v ? "off" : "on"); return !v; });
  }, []);
  return { autoRead: on, toggleAutoRead: toggle };
}

/** Light by default; dark only when the user picks it. Remembered per browser. */
export function useTheme() {
  const [dark, setDark] = useState(() => read("theme") === "dark");
  useEffect(() => {
    if (dark) document.documentElement.dataset.theme = "dark";
    else delete document.documentElement.dataset.theme;
  }, [dark]);
  const toggle = useCallback(() => {
    setDark((d) => { write("theme", d ? "light" : "dark"); return !d; });
  }, []);
  return { dark, toggle };
}

export function useLang() {
  const [lang, setLangState] = useState<Lang>(() => {
    const v = read("lang");
    return v === "hi" || v === "hinglish" ? v : "en";
  });
  useEffect(() => { document.documentElement.lang = lang === "hi" ? "hi" : "en"; }, [lang]);
  const setLang = useCallback((l: Lang) => { write("lang", l); setLangState(l); }, []);
  return { lang, setLang };
}
