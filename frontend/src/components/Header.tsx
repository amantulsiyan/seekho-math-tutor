import { Globe, Moon, Sun, Volume2, VolumeX } from "lucide-react";
import { LANG_NAMES, type Strings } from "../i18n";
import type { Lang } from "../types";
import { IconButton, Logo } from "./ui";

interface Props {
  t: Strings;
  lang: Lang;
  onLang: (l: Lang) => void;
  dark: boolean;
  onToggleTheme: () => void;
  ttsAvailable: boolean;
  autoRead: boolean;
  onToggleAutoRead: () => void;
}

export function Header({ t, lang, onLang, dark, onToggleTheme, ttsAvailable, autoRead, onToggleAutoRead }: Props) {
  return (
    <header className="topbar">
      <div className="brand">
        <Logo />
        <span className="brand-name">MathMind</span>
      </div>
      <div className="topbar-actions">
        <label className="lang-select">
          <Globe size={16} aria-hidden />
          <select value={lang} onChange={(e) => onLang(e.target.value as Lang)} aria-label={t.language}>
            {(Object.keys(LANG_NAMES) as Lang[]).map((l) => <option key={l} value={l}>{LANG_NAMES[l]}</option>)}
          </select>
        </label>
        {ttsAvailable && (
          <IconButton icon={autoRead ? Volume2 : VolumeX} label={autoRead ? t.autoReadOn : t.autoReadOff}
            aria-pressed={autoRead} className={`icon-btn${autoRead ? " is-on" : ""}`} onClick={onToggleAutoRead} />
        )}
        <IconButton icon={dark ? Sun : Moon} label={dark ? t.toLight : t.toDark} onClick={onToggleTheme} />
      </div>
    </header>
  );
}
