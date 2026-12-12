"use client";

import { Pause, Play, Square, Volume2 } from "lucide-react";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { fetchPiperVoices, synthesizeAssistantSpeech, type LanguageCode } from "@/lib/api";

type PlaybackStatus = "ready" | "loading" | "playing" | "paused" | "complete" | "unavailable";
let stopCurrentPlayback: (() => void) | null = null;
let playbackRequestId = 0;

const STATUS_LABEL: Record<PlaybackStatus, string> = {
  ready: "سننے کے لیے تیار",
  loading: "پڑھا جا رہا ہے",
  playing: "پڑھا جا رہا ہے",
  paused: "روک دیا گیا",
  complete: "مکمل ہوگیا",
  unavailable: "آڈیو دستیاب نہیں",
};

export function PiperSpeakerButton({
  text,
  language = "auto",
  label = "Listen",
}: {
  text: string;
  language?: LanguageCode | "auto" | "mixed";
  label?: string;
}) {
  const { isLoaded, isSignedIn, getToken } = useSupabaseAuth();
  const [status, setStatus] = useState<PlaybackStatus>("ready");
  const [progress, setProgress] = useState(0);
  const [duration, setDuration] = useState(0);
  const [speed, setSpeed] = useState(1);
  const [voiceId, setVoiceId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const controlId = useId().replace(/[^A-Za-z0-9_-]/g, "");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const ownStopRef = useRef<() => void>(() => undefined);

  const voicesQuery = useQuery({
    queryKey: ["piper-voices"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Please sign in to use Dastak audio.");
      return fetchPiperVoices(token);
    },
    staleTime: 60_000,
  });

  const canSpeak = useMemo(() => Boolean(text.trim()) && language !== "ps", [text, language]);

  const stopLocal = useCallback(() => {
    const audio = audioRef.current;
    if (audio) {
      audio.pause();
      audio.currentTime = 0;
    }
    setProgress(0);
    setStatus("ready");
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
    audioRef.current = null;
    if (stopCurrentPlayback === ownStopRef.current) {
      playbackRequestId += 1;
      stopCurrentPlayback = null;
    }
  }, []);

  useEffect(() => {
    ownStopRef.current = stopLocal;
    return () => stopLocal();
  }, [stopLocal]);

  function setUpAudio(blob: Blob) {
    const objectUrl = URL.createObjectURL(blob);
    objectUrlRef.current = objectUrl;
    const audio = new Audio(objectUrl);
    audio.preload = "auto";
    audio.playbackRate = speed;
    audio.ontimeupdate = () => setProgress(audio.currentTime);
    audio.onloadedmetadata = () => setDuration(Number.isFinite(audio.duration) ? audio.duration : 0);
    audio.onended = () => {
      setProgress(audio.duration || 0);
      setStatus("complete");
      if (stopCurrentPlayback === ownStopRef.current) stopCurrentPlayback = null;
    };
    audio.onerror = () => {
      setStatus("unavailable");
      setError("This audio could not be played. Please try again.");
    };
    audioRef.current = audio;
    return audio;
  }

  async function handlePlayback() {
    setError(null);
    if (!canSpeak) {
      setStatus("unavailable");
      setError(language === "ps" ? "Piper speech is configured for Urdu and English in this deployment." : "There is no text to read.");
      return;
    }
    if (status === "playing") {
      audioRef.current?.pause();
      setStatus("paused");
      return;
    }

    if (!audioRef.current) {
      stopCurrentPlayback?.();
      const requestId = ++playbackRequestId;
      stopCurrentPlayback = ownStopRef.current;
      setStatus("loading");
      try {
        const token = await getToken();
        if (!token) throw new Error("Please sign in to use Dastak audio.");
        const blob = await synthesizeAssistantSpeech(token, {
          text,
          language,
          voice_id: voiceId || undefined,
        });
        if (requestId !== playbackRequestId) return;
        const audio = setUpAudio(blob);
        stopCurrentPlayback = ownStopRef.current;
        await audio.play();
        if (requestId !== playbackRequestId) {
          audio.pause();
          return;
        }
        setStatus("playing");
      } catch (cause) {
        if (requestId !== playbackRequestId) return;
        if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = null;
        audioRef.current = null;
        stopCurrentPlayback = null;
        setStatus("unavailable");
        setError(cause instanceof Error ? cause.message : "Piper audio is unavailable.");
      }
      return;
    }

    if (status === "complete") audioRef.current.currentTime = 0;
    if (stopCurrentPlayback && stopCurrentPlayback !== ownStopRef.current) stopCurrentPlayback();
    stopCurrentPlayback = ownStopRef.current;
    audioRef.current.playbackRate = speed;
    try {
      await audioRef.current.play();
      setStatus("playing");
    } catch {
      setStatus("unavailable");
      setError("Your browser could not start audio playback. Tap Listen to retry.");
    }
  }

  function stopPlayback() {
    stopLocal();
    setError(null);
  }

  function updatePosition(value: number) {
    if (!audioRef.current) return;
    audioRef.current.currentTime = value;
    setProgress(value);
  }

  function updateSpeed(value: number) {
    setSpeed(value);
    if (audioRef.current) audioRef.current.playbackRate = value;
  }

  const unavailableMessage = language === "ps"
    ? "Piper has no configured Pashto voice."
    : voicesQuery.data?.error_message || (voicesQuery.isError ? (voicesQuery.error as Error).message : null);
  const configUnavailable = language === "ps" || !isSignedIn || voicesQuery.isError || (voicesQuery.data !== undefined && !voicesQuery.data.available);
  const displayedStatus: PlaybackStatus = configUnavailable ? "unavailable" : status;

  return (
    <div className="mt-2 flex min-w-0 flex-wrap items-center gap-2" dir="rtl">
      <button
        type="button"
        onClick={handlePlayback}
        disabled={!canSpeak || !isSignedIn || voicesQuery.isLoading || voicesQuery.isError || (voicesQuery.data !== undefined && !voicesQuery.data.available)}
        className="inline-flex min-h-11 items-center justify-center gap-2 rounded-full border border-[#b9d6d1] bg-white px-4 py-2 text-sm font-bold text-[#0f766e] transition-colors hover:bg-[#e7f5f3] disabled:cursor-not-allowed disabled:opacity-55"
        aria-label={status === "playing" ? "Pause audio" : `${label} with Piper`}
      >
        {status === "playing" ? <Pause aria-hidden="true" className="h-4 w-4" /> : status === "loading" ? <Volume2 aria-hidden="true" className="h-4 w-4 animate-pulse" /> : <Play aria-hidden="true" className="h-4 w-4" />}
        <span>{status === "playing" ? "روکیں / Pause" : status === "paused" ? "جاری رکھیں / Resume" : status === "complete" ? "دوبارہ سنیں / Replay" : "سنیں / Listen"}</span>
      </button>

      {(status === "loading" || status === "playing" || status === "paused" || status === "complete") && (
        <>
          <button type="button" onClick={stopPlayback} className="inline-flex min-h-11 items-center justify-center rounded-full border border-[#d9e8e5] bg-white px-3 text-[#52606d]" aria-label="Stop audio">
            <Square aria-hidden="true" className="h-3.5 w-3.5" />
          </button>
          <label className="sr-only" htmlFor={`piper-progress-${controlId}`}>Audio playback progress</label>
          <input
            id={`piper-progress-${controlId}`}
            type="range"
            min={0}
            max={duration || 1}
            step={0.1}
            value={Math.min(progress, duration || 1)}
            onChange={(event) => updatePosition(Number(event.target.value))}
            className="w-28 accent-[#0f766e] sm:w-40"
          />
          <span className="min-w-20 text-xs tabular-nums text-[#52606d]" aria-live="off">{formatTime(progress)} / {formatTime(duration)}</span>
          <label className="sr-only" htmlFor={`piper-speed-${controlId}`}>Playback speed</label>
          <select
            id={`piper-speed-${controlId}`}
            value={speed}
            onChange={(event) => updateSpeed(Number(event.target.value))}
            className="min-h-11 rounded-full border border-[#d9e8e5] bg-white px-2 text-xs text-[#52606d]"
          >
            <option value={0.85}>0.85×</option><option value={1}>1×</option><option value={1.15}>1.15×</option><option value={1.3}>1.3×</option>
          </select>
        </>
      )}

      {voicesQuery.data?.available && voicesQuery.data.voices.length > 1 && (
        <label className="sr-only" htmlFor={`piper-voice-${controlId}`}>Piper voice</label>
      )}
      {voicesQuery.data?.available && voicesQuery.data.voices.length > 1 && (
        <select
          id={`piper-voice-${controlId}`}
          value={voiceId}
          onChange={(event) => setVoiceId(event.target.value)}
          className="min-h-11 max-w-full rounded-full border border-[#d9e8e5] bg-white px-3 text-xs text-[#52606d]"
          aria-label="Choose a Piper voice"
          disabled={status === "playing" || status === "loading"}
        >
          <option value="">Automatic bilingual voice</option>
          {voicesQuery.data.voices.map((voice) => <option key={voice.id} value={voice.id}>{voice.label}</option>)}
        </select>
      )}

      <span className="text-xs text-[#52606d]" role="status" aria-live="polite">{STATUS_LABEL[displayedStatus]}</span>
      {(error || (configUnavailable && unavailableMessage)) && (
        <span className="basis-full text-xs leading-relaxed text-amber-800" role="alert">{error || unavailableMessage}</span>
      )}
    </div>
  );
}

function formatTime(seconds: number) {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const minutes = Math.floor(seconds / 60);
  const remainder = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${minutes}:${remainder}`;
}
