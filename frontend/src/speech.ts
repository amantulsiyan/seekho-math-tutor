import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Lang } from "./types";

export type SpeechState = { id: string | null; phase: "idle" | "loading" | "playing"; error: string | null };

/**
 * Read tutor messages aloud through the server's voice.
 *
 * The <audio> element is pointed at a streaming URL, so playback starts as soon as
 * the first chunk arrives instead of after the whole file (about 2 s instead of 7 s
 * with Deepgram). One voice at a time: starting a new message stops the old one.
 */
export function useSpeech(lang: Lang) {
  const [state, setState] = useState<SpeechState>({ id: null, phase: "idle", error: null });
  const audio = useRef<HTMLAudioElement | null>(null);
  const urls = useRef(new Map<string, string>());         // lang|text -> stream URL (server caches the audio)
  const request = useRef(0);                               // drops replies to requests we've moved past

  const stop = useCallback(() => {
    request.current++;
    const a = audio.current;
    audio.current = null;
    if (a) { a.pause(); a.removeAttribute("src"); a.load(); }   // also cancels a stream still downloading
    setState((s) => ({ ...s, id: null, phase: "idle" }));
  }, []);

  const speak = useCallback(async (id: string, text: string) => {
    stop();
    const mine = request.current;
    const key = `${lang}|${text}`;
    setState({ id, phase: "loading", error: null });
    try {
      let url = urls.current.get(key);
      if (!url) {
        url = await api.ttsUrl(text, lang);
        urls.current.set(key, url);
      }
      if (mine !== request.current) return;                 // stopped or replaced while loading
      const a = new Audio();
      a.preload = "auto";
      audio.current = a;
      const done = (error: string | null) => {
        if (audio.current !== a) return;
        audio.current = null;
        setState({ id: null, phase: "idle", error });
      };
      a.onplaying = () => { if (audio.current === a) setState({ id, phase: "playing", error: null }); };
      a.onended = () => done(null);
      a.onerror = () => { urls.current.delete(key); done("Couldn't play this message. Try again."); };
      a.src = url;
      await a.play();
    } catch (e) {
      if (mine !== request.current) return;
      urls.current.delete(key);
      audio.current = null;
      setState({ id: null, phase: "idle", error: e instanceof Error ? e.message : "Couldn't play audio." });
    }
  }, [lang, stop]);

  // stop when the page goes away, and when the language changes (different voice)
  useEffect(() => () => { audio.current?.pause(); }, []);
  useEffect(() => { stop(); }, [lang, stop]);

  return { state, speak, stop };
}
