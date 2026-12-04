import { Moon, Sun, Volume2, VolumeX } from "lucide-react";
import { LANG_NAMES, type Strings } from "../i18n";
import type { Lang } from "../types";
import { IconButton, Logo, SegmentedControl, Stepper } from "./ui";

interface Props {
  t: Strings;
  step: number;             // 0 upload, 1 confirm, 2 tutor
  lang: Lang;
  onLang: (l: Lang) => void;
  dark: boolean;
  onToggleTheme: () => void;
  ttsAvailable: boolean;
  autoRead: boolean;
  onToggleAutoRead: () => void;
}

const SHORT: Record<Lang, string> = { en: "EN", hi: "हि", hinglish: "HI-EN" };

export function Header({ t, step, lang, onLang, dark, onToggleTheme, ttsAvailable, autoRead, onToggleAutoRead }: Props) {
  return (
    <header className="topbar">
      <div className="topbar-inner">
        <div className="brand">
          <Logo />
          <span className="brand-name">MathMind</span>
        </div>
        <Stepper steps={[t.stepPhoto, t.stepConfirm, t.stepFix]} current={step} label={t.progressLabel} />
        <div className="topbar-actions">
          <SegmentedControl label={t.language} value={lang} onChange={onLang}
            options={(Object.keys(LANG_NAMES) as Lang[]).map((l) => ({ value: l, label: LANG_NAMES[l], short: SHORT[l] }))} />
          <div className="toolbar">
            {ttsAvailable && (
              <IconButton icon={autoRead ? Volume2 : VolumeX} label={autoRead ? t.autoReadOn : t.autoReadOff}
                aria-pressed={autoRead} className={`tool-btn${autoRead ? " is-on" : ""}`} onClick={onToggleAutoRead} />
            )}
            <IconButton icon={dark ? Sun : Moon} label={dark ? t.toLight : t.toDark} className="tool-btn" onClick={onToggleTheme} />
          </div>
        </div>
      </div>
    </header>
  );
}
