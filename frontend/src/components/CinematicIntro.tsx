import React, { useCallback, useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { Pause, Play, RotateCcw, SkipForward, Sparkles, Volume2, VolumeX } from "lucide-react";
import { UI_TAGLINE } from "../version";
import { ZennoLogo } from "./ZennoLogo";

export const INTRO_DURATION_SEC = 7.5;

interface CinematicIntroProps {
  onComplete: () => void;
  reducedMotion: boolean;
  onToggleReducedMotion: () => void;
  muted: boolean;
  onToggleMute: () => void;
  volume: number;
  onVolumeChange: (val: number) => void;
}

interface BeatMeta {
  id: number;
  range: [number, number];
  eyebrow: string;
  title: string;
  subtitle: string;
}

const BEATS: BeatMeta[] = [
  {
    id: 1,
    range: [0, 2.5],
    eyebrow: "01 · SIGNAL PRECISION",
    title: "DETERMINISTIC AC LEDGER",
    subtitle: "Exact interval physics, timezone-normalized telemetry, and zero silent synthetic fallbacks.",
  },
  {
    id: 2,
    range: [2.5, 5.0],
    eyebrow: "02 · DECISION INTELLIGENCE",
    title: "OPTIMIZATION TO DIGITAL TWIN",
    subtitle: "HiGHS MILP dispatch, conformal risk frontiers, electro-thermal twins, and verifiable reports.",
  },
  {
    id: 3,
    range: [5.0, 7.6],
    eyebrow: "03 · ZENNOFAB PLATFORM",
    title: "ZENNOFAB",
    subtitle: UI_TAGLINE,
  },
];

function clamp01(v: number) {
  return Math.max(0, Math.min(1, v));
}

export const CinematicIntro: React.FC<CinematicIntroProps> = ({
  onComplete,
  reducedMotion,
  onToggleReducedMotion,
  muted,
  onToggleMute,
  volume,
  onVolumeChange,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const rafRef = useRef<number | null>(null);
  const lastTickRef = useRef<number | null>(null);
  const completedRef = useRef(false);

  const [elapsed, setElapsed] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [audioUnavailable, setAudioUnavailable] = useState(false);

  const beat = BEATS.find((b) => elapsed >= b.range[0] && elapsed < b.range[1]) || BEATS[2];

  const finishIntro = useCallback(() => {
    if (completedRef.current) return;
    completedRef.current = true;
    audioRef.current?.pause();
    onComplete();
  }, [onComplete]);

  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;
    el.muted = muted;
    el.volume = clamp01(volume);
  }, [muted, volume]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" || e.key === "Enter" || e.key === " ") {
        finishIntro();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [finishIntro]);

  const startSynchronizedAudio = useCallback(
    async (seekSec?: number) => {
      const el = audioRef.current;
      if (!el || audioUnavailable) return;
      try {
        if (typeof seekSec === "number") {
          el.currentTime = Math.min(INTRO_DURATION_SEC - 0.1, Math.max(0, seekSec));
        }
        el.muted = muted;
        el.volume = clamp01(volume);
        await el.play();
        setAudioBlocked(false);
      } catch {
        setAudioBlocked(true);
      }
    },
    [audioUnavailable, muted, volume]
  );

  useEffect(() => {
    void startSynchronizedAudio(0);
    return () => {
      audioRef.current?.pause();
    };
  }, [startSynchronizedAudio]);

  useEffect(() => {
    if (!playing) {
      lastTickRef.current = null;
      return;
    }
    const step = (now: number) => {
      if (lastTickRef.current === null) lastTickRef.current = now;
      const dt = Math.min(0.1, (now - lastTickRef.current) / 1000);
      lastTickRef.current = now;
      setElapsed((prev) => {
        const next = prev + dt;
        if (next >= INTRO_DURATION_SEC) {
          window.setTimeout(finishIntro, 150);
          return INTRO_DURATION_SEC;
        }
        return next;
      });
      rafRef.current = window.requestAnimationFrame(step);
    };
    rafRef.current = window.requestAnimationFrame(step);
    return () => {
      if (rafRef.current !== null) window.cancelAnimationFrame(rafRef.current);
    };
  }, [playing, finishIntro]);

  // Minimalist geometric light-field resonance canvas (no synthetic cartoon clips)
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(640, Math.floor(rect.width));
    const h = Math.max(360, Math.floor(rect.height));
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.save();
    ctx.scale(dpr, dpr);

    // Clean deep obsidian gradient frame aligned with official ZENNOFAB dark canvas (#071D25)
    const bg = ctx.createRadialGradient(w * 0.5, h * 0.45, 20, w * 0.5, h * 0.5, Math.max(w, h) * 0.72);
    bg.addColorStop(0, "#0E343C");
    bg.addColorStop(0.55, "#09252E");
    bg.addColorStop(1, "#071D25");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    const cx = w * 0.5;
    const cy = h * 0.46;

    // Subtle precision coordinate grid
    ctx.strokeStyle = "rgba(38, 185, 170, 0.06)";
    ctx.lineWidth = 1;
    const step = 48;
    for (let x = (cx % step) - step; x < w; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, h);
      ctx.stroke();
    }
    for (let y = (cy % step) - step; y < h; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    // Precision sine signal wave across horizon (no hexagonal/circular enclosures)
    ctx.beginPath();
    for (let x = 0; x <= w; x += 6) {
      const env = Math.exp(-Math.pow((x - cx) / (w * 0.36), 2));
      const y =
        cy +
        Math.sin((x - cx) * 0.022 - (reducedMotion ? 0 : elapsed * 3.4)) * 22 * env +
        Math.cos((x - cx) * 0.044 + (reducedMotion ? 0 : elapsed * 2.0)) * 9 * env;
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = "rgba(38, 185, 170, 0.42)";
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.restore();
  }, [elapsed, reducedMotion]);

  const progressPct = clamp01(elapsed / INTRO_DURATION_SEC) * 100;

  return (
    <div
      role="dialog"
      data-theme="dark"
      aria-label="ZENNOFAB platform introduction"
      className="fixed inset-0 z-50 bg-[#071D25] text-white flex flex-col justify-between overflow-hidden select-none"
    >
      <audio
        ref={audioRef}
        src="/audio/zenno-intro-20s.wav"
        preload="auto"
        onError={() => setAudioUnavailable(true)}
      />

      <canvas ref={canvasRef} className="absolute inset-0 w-full h-full pointer-events-none" />

      {/* Top controls */}
      <div className="relative z-10 flex items-center justify-between px-5 sm:px-8 py-4">
        <ZennoLogo size={32} compact showTagline={false} />
        <div className="flex items-center gap-2">
          {audioBlocked && !muted && !audioUnavailable && (
            <button
              type="button"
              onClick={() => void startSynchronizedAudio(elapsed)}
              className="rounded-lg bg-white/10 hover:bg-white/20 px-3 py-1.5 text-[11px] font-medium text-emerald-300 border border-emerald-400/30 transition cursor-pointer"
            >
              Enable Audio
            </button>
          )}
          <button
            type="button"
            onClick={onToggleReducedMotion}
            className="rounded-lg bg-white/5 hover:bg-white/15 px-3 py-1.5 text-[11px] font-medium text-slate-300 border border-white/10 transition cursor-pointer"
          >
            {reducedMotion ? "Motion: Reduced" : "Motion: Full"}
          </button>
          <button
            type="button"
            onClick={finishIntro}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B6E52] hover:bg-[#0E8A67] px-3.5 py-1.5 text-xs font-semibold text-white transition cursor-pointer"
          >
            Skip Intro
            <SkipForward className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Center Minimalist Narrative */}
      <div className="relative z-10 flex-1 flex flex-col items-center justify-center text-center px-6 pointer-events-none">
        <motion.div
          key={beat.id}
          initial={reducedMotion ? false : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
          className="max-w-2xl space-y-4 flex flex-col items-center"
        >
          <ZennoLogo size={120} animated={!reducedMotion} showTagline={false} />
          <div className="inline-flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-[0.22em] text-[#61DEC0]">
            <Sparkles className="w-3.5 h-3.5" />
            {beat.eyebrow}
          </div>
          <h1 className="text-3xl sm:text-5xl font-display font-semibold tracking-tight text-white">
            {beat.title}
          </h1>
          <p className="text-sm sm:text-base text-slate-300 max-w-xl mx-auto leading-relaxed">
            {beat.subtitle}
          </p>
        </motion.div>
      </div>

      {/* Bottom Transport & Progress */}
      <div className="relative z-10 px-5 sm:px-8 py-5 space-y-3 bg-gradient-to-t from-black/60 to-transparent">
        <div className="h-1 w-full rounded-full bg-white/10 overflow-hidden">
          <div
            className="h-full bg-gradient-to-r from-[#14B8A6] to-[#10B981] transition-[width] duration-75"
            style={{ width: `${progressPct}%` }}
          />
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-300">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                if (playing) {
                  setPlaying(false);
                  audioRef.current?.pause();
                } else {
                  setPlaying(true);
                  void startSynchronizedAudio(elapsed);
                }
              }}
              className="p-1.5 rounded-lg bg-white/10 hover:bg-white/20 cursor-pointer"
              aria-label={playing ? "Pause intro" : "Play intro"}
            >
              {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            </button>
            <button
              type="button"
              onClick={() => {
                setElapsed(0);
                setPlaying(true);
                void startSynchronizedAudio(0);
              }}
              className="p-1.5 rounded-lg bg-white/10 hover:bg-white/20 cursor-pointer"
              aria-label="Restart intro"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
            <span className="font-mono text-[11px] tabular-nums">
              {elapsed.toFixed(1)}s / {INTRO_DURATION_SEC.toFixed(1)}s
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onToggleMute}
              className="p-1.5 rounded-lg bg-white/10 hover:bg-white/20 cursor-pointer"
              aria-label={muted ? "Unmute audio" : "Mute audio"}
            >
              {muted ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
            </button>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={muted ? 0 : volume}
              onChange={(e) => onVolumeChange(Number(e.target.value))}
              aria-label="Intro audio volume"
              className="w-20 accent-[#10B981]"
            />
          </div>
        </div>
      </div>
    </div>
  );
};
