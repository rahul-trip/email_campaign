import { useCallback, useEffect, useRef, useState } from "react";

/**
 * The browser's own speech recognition (Chrome, Edge and Safari have it; Firefox does not). The
 * DOM types do not include it yet, so the little we use is typed here.
 */
type Alternative = { transcript: string };
type Result = { isFinal: boolean; 0: Alternative; length: number };
type ResultEvent = { resultIndex: number; results: { length: number; [i: number]: Result } };
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: ResultEvent) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
type RecognitionClass = new () => Recognition;

function recognitionClass(): RecognitionClass | null {
  const w = window as unknown as { SpeechRecognition?: RecognitionClass; webkitSpeechRecognition?: RecognitionClass };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export const speechAvailable = () => typeof window !== "undefined" && recognitionClass() !== null;

/**
 * Dictation into a text box. `start(before)` keeps what is already typed and adds the spoken words
 * after it, live (interim results included), through `onText`. The person can edit afterwards.
 */
export function useSpeech(onText: (text: string) => void) {
  const [listening, setListening] = useState(false);
  const [failed, setFailed] = useState(false);
  const rec = useRef<Recognition | null>(null);
  const push = useRef(onText);
  push.current = onText;

  const stop = useCallback(() => rec.current?.stop(), []);
  useEffect(() => () => rec.current?.abort(), []);

  const start = useCallback((before: string) => {
    const Klass = recognitionClass();
    if (!Klass) return;
    rec.current?.abort();
    const r = new Klass();
    r.lang = navigator.language || "en-US";
    r.continuous = true;
    r.interimResults = true;
    const lead = before && !/\s$/.test(before) ? `${before} ` : before;
    r.onresult = (e) => {
      let spoken = "";
      for (let i = 0; i < e.results.length; i++) spoken += e.results[i][0].transcript;
      push.current(lead + spoken.trimStart());
    };
    r.onerror = () => setFailed(true);
    r.onend = () => setListening(false);
    rec.current = r;
    setFailed(false);
    try {
      r.start();
      setListening(true);
    } catch {
      setFailed(true);
    }
  }, []);

  return { listening, failed, start, stop };
}
