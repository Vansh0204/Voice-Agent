"use client";

import { useEffect, useRef, useState, useCallback } from "react";

// ── Types ─────────────────────────────────────────────────────────────────────

interface Message {
    role: "user" | "agent";
    text: string;
    ts: number;
}

interface Appointment {
    id: number;
    doctor: string;
    datetime: string;
    status: string;
}

interface LatencyReport {
    stt_latency_ms: number | null;
    llm_latency_ms: number | null;
    tts_latency_ms: number | null;
    e2e_latency_ms: number | null;
}

// ── Constants ─────────────────────────────────────────────────────────────────

const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const SAMPLE_RATE = 16000;

const LANG_LABELS: Record<string, string> = {
    en: "🇬🇧 English",
    hi: "🇮🇳 Hindi",
    ta: "🇮🇳 Tamil",
};

// ── Helpers ───────────────────────────────────────────────────────────────────

function latencyColor(ms: number | null): string {
    if (ms === null) return "";
    if (ms < 300) return "good";
    if (ms < 450) return "warn";
    return "bad";
}

function fmtMs(ms: number | null): string {
    return ms !== null ? `${ms}ms` : "—";
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function Home() {
    const [phone, setPhone] = useState("");
    const [patientId, setPatientId] = useState<number | null>(null);
    const [connected, setConnected] = useState(false);
    const [listening, setListening] = useState(false);
    const [agentSpeaking, setAgentSpeaking] = useState(false);
    const [messages, setMessages] = useState<Message[]>([]);
    const [appointments, setAppointments] = useState<Appointment[]>([]);
    const [latency, setLatency] = useState<LatencyReport | null>(null);
    const [status, setStatus] = useState("Not connected");
    const [language, setLanguage] = useState("en");

    const wsRef = useRef<WebSocket | null>(null);
    const mediaStreamRef = useRef<MediaStream | null>(null);
    const audioContextRef = useRef<AudioContext | null>(null);
    const processorRef = useRef<AudioWorkletNode | null>(null);
    const audioQueueRef = useRef<Uint8Array[]>([]);
    const playingRef = useRef(false);
    const transcriptEndRef = useRef<HTMLDivElement>(null);

    // ── Audio playback ─────────────────────────────────────────────────────────

    const playNextChunk = useCallback(async () => {
        if (playingRef.current || audioQueueRef.current.length === 0) return;
        playingRef.current = true;
        const chunk = audioQueueRef.current.shift()!;
        
        // Detect MP3 (ID3 tag or MPEG sync word)
        const isMP3 = chunk.length > 2 && (
            (chunk[0] === 0xFF && (chunk[1] & 0xE0) === 0xE0) || 
            (chunk[0] === 0x49 && chunk[1] === 0x44 && chunk[2] === 0x33)
        );

        if (isMP3) {
            const blob = new Blob([chunk as unknown as BlobPart], { type: "audio/mpeg" });
            const url = URL.createObjectURL(blob);
            const audio = new Audio(url);
            audio.onended = () => {
                URL.revokeObjectURL(url);
                playingRef.current = false;
                playNextChunk();
            };
            await audio.play().catch(() => {
                playingRef.current = false;
                playNextChunk();
            });
        } else {
            // Treat as raw 16-bit PCM, 16kHz mono (ElevenLabs Agent output)
            let ctx = audioContextRef.current || new (window.AudioContext || (window as any).webkitAudioContext)({ sampleRate: SAMPLE_RATE });
            if (ctx.state === 'closed') {
                ctx = new (window.AudioContext || (window as any).webkitAudioContext)({ sampleRate: SAMPLE_RATE });
            }
            audioContextRef.current = ctx;

            const int16Buffer = new Int16Array(chunk.buffer, chunk.byteOffset, chunk.byteLength / 2);
            const audioBuffer = ctx.createBuffer(1, int16Buffer.length, SAMPLE_RATE);
            const channelData = audioBuffer.getChannelData(0);
            for (let i = 0; i < int16Buffer.length; i++) {
                channelData[i] = int16Buffer[i] / 32768.0;
            }

            const source = ctx.createBufferSource();
            source.buffer = audioBuffer;
            source.connect(ctx.destination);
            source.onended = () => {
                playingRef.current = false;
                playNextChunk();
            };
            source.start();
        }
    }, []);

    // ── WebSocket ──────────────────────────────────────────────────────────────

    const connect = useCallback(() => {
        if (wsRef.current?.readyState === WebSocket.OPEN) return;
        const phoneParam = phone ? `?phone=${encodeURIComponent(phone)}` : "";
        const ws = new WebSocket(`${WS_URL}/ws/call${phoneParam}`);
        ws.binaryType = "arraybuffer";
        wsRef.current = ws;

        ws.onopen = () => {
            setConnected(true);
            setStatus("Connected — press mic to speak");
        };

        ws.onclose = () => {
            setConnected(false);
            setListening(false);
            setAgentSpeaking(false);
            setStatus("Disconnected");
        };

        ws.onerror = () => setStatus("Connection error");

        ws.onmessage = (event) => {
            if (event.data instanceof ArrayBuffer) {
                // Audio chunk
                audioQueueRef.current.push(new Uint8Array(event.data));
                playNextChunk();
                return;
            }
            try {
                const msg = JSON.parse(event.data as string);
                if (msg.type === "session_info") {
                    setPatientId(msg.patient_id);
                    setLanguage(msg.language || "en");
                    fetchAppointments(msg.patient_id);
                } else if (msg.type === "transcript") {
                    setListening(false);
                    setMessages((prev) => [
                        ...prev,
                        { role: "user", text: msg.text, ts: Date.now() },
                    ]);
                    if (msg.language) setLanguage(msg.language);
                } else if (msg.type === "agent_text") {
                    setMessages((prev) => {
                        const last = prev[prev.length - 1];
                        if (last?.role === "agent") {
                            return [
                                ...prev.slice(0, -1),
                                { ...last, text: last.text + " " + msg.text },
                            ];
                        }
                        return [...prev, { role: "agent", text: msg.text, ts: Date.now() }];
                    });
                } else if (msg.type === "audio_start") {
                    setAgentSpeaking(true);
                } else if (msg.type === "audio_end") {
                    setAgentSpeaking(false);
                    if (patientId) fetchAppointments(patientId);
                } else if (msg.type === "latency") {
                    setLatency({
                        stt_latency_ms: msg.stt_latency_ms,
                        llm_latency_ms: msg.llm_latency_ms,
                        tts_latency_ms: msg.tts_latency_ms,
                        e2e_latency_ms: msg.e2e_latency_ms,
                    });
                }
            } catch {
                // binary non-JSON, ignore
            }
        };
    }, [phone, patientId, playNextChunk]);

    // ── Mic handling ───────────────────────────────────────────────────────────

    const startListening = useCallback(async () => {
        if (!connected || listening) return;
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            mediaStreamRef.current = stream;
            const ctx = new AudioContext({ sampleRate: SAMPLE_RATE });
            audioContextRef.current = ctx;

            // Load worklet from blob
            const workletCode = `
                class MicProcessor extends AudioWorkletProcessor {
                    process(inputs) {
                        const input = inputs[0];
                        if (input.length > 0) {
                            const channelData = input[0];
                            const pcm = new Int16Array(channelData.length);
                            for (let i = 0; i < channelData.length; i++) {
                                pcm[i] = Math.max(-32768, Math.min(32767, channelData[i] * 32768));
                            }
                            this.port.postMessage(pcm.buffer, [pcm.buffer]);
                        }
                        return true;
                    }
                }
                registerProcessor('mic-processor', MicProcessor);
            `;
            const blob = new Blob([workletCode], { type: 'application/javascript' });
            const url = URL.createObjectURL(blob);
            await ctx.audioWorklet.addModule(url);
            URL.revokeObjectURL(url);

            const source = ctx.createMediaStreamSource(stream);
            const processor = new AudioWorkletNode(ctx, 'mic-processor');
            processorRef.current = processor;

            processor.port.onmessage = (e) => {
                if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
                wsRef.current.send(e.data);
            };

            source.connect(processor);
            processor.connect(ctx.destination);
            setListening(true);
            setStatus("Listening...");
        } catch {
            setStatus("Microphone access denied");
        }
    }, [connected, listening]);

    const stopListening = useCallback(() => {
        mediaStreamRef.current?.getTracks().forEach((t) => t.stop());
        processorRef.current?.disconnect();
        audioContextRef.current?.close();
        setListening(false);
        setStatus(connected ? "Processing..." : "Disconnected");
    }, [connected]);

    const toggleMic = useCallback(() => {
        if (listening) {
            stopListening();
        } else {
            if (!connected) connect();
            else startListening();
        }
    }, [listening, connected, connect, startListening, stopListening]);

    // After connecting, auto-start mic (Disabled upon request)
    // useEffect(() => {
    //     if (connected && !listening) {
    //         startListening();
    //     }
    // }, [connected]); // eslint-disable-line

    // ── Appointments ───────────────────────────────────────────────────────────

    const fetchAppointments = useCallback(async (pid: number) => {
        try {
            const res = await fetch(`${API_URL}/api/appointments/${pid}`);
            const data = await res.json();
            setAppointments(data.appointments || []);
        } catch {
            // ignore
        }
    }, []);

    // ── Scroll to bottom ───────────────────────────────────────────────────────

    useEffect(() => {
        transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }, [messages]);

    // ── Render ─────────────────────────────────────────────────────────────────

    const micLabel = listening ? "Listening…" : agentSpeaking ? "Agent speaking…" : "Tap to speak";
    const micClass = `mic-button ${listening ? "listening" : ""} ${agentSpeaking ? "speaking" : ""}`;
    const dotClass = `status-dot ${connected ? "connected" : ""} ${listening ? "listening" : ""} ${agentSpeaking ? "speaking" : ""}`;

    return (
        <div className="app">
            {/* Header */}
            <header className="header">
                <div>
                    <div className="header-title">2Care AI — Voice Agent</div>
                    <div className="header-subtitle">Real-time clinical appointment booking</div>
                </div>
                {language && (
                    <span className="lang-badge">{LANG_LABELS[language] || language.toUpperCase()}</span>
                )}
            </header>

            {/* Main */}
            <main className="main">
                {/* Left: Voice + Transcript */}
                <div className="voice-panel">
                    {/* Phone + Connect */}
                    <div className="appt-panel" style={{ flexDirection: "row", alignItems: "center" }}>
                        <span style={{ fontSize: "0.85rem", color: "var(--text-muted)", marginRight: 8 }}>Patient phone:</span>
                        <input
                            className="phone-input"
                            value={phone}
                            onChange={(e) => setPhone(e.target.value)}
                            placeholder="+91 98765 43210"
                            disabled={connected}
                        />
                        <button
                            className="btn"
                            onClick={connected ? () => wsRef.current?.close() : connect}
                            style={{ marginLeft: 8 }}
                        >
                            {connected ? "Disconnect" : "Connect"}
                        </button>
                    </div>

                    {/* Status */}
                    <div className="status-banner">
                        <span className={dotClass} />
                        {status}
                        {patientId && (
                            <span style={{ marginLeft: "auto", fontSize: "0.75rem" }}>
                                Patient ID: {patientId}
                            </span>
                        )}
                    </div>

                    {/* Mic */}
                    <div className="mic-wrapper">
                        <button className={micClass} onClick={toggleMic} id="mic-btn" aria-label="Toggle microphone">
                            {listening ? "🔴" : agentSpeaking ? "🔊" : "🎙️"}
                        </button>
                        <span className="mic-label">{micLabel}</span>
                    </div>

                    {/* Transcript */}
                    <div className="transcript-box" id="transcript">
                        {messages.length === 0 ? (
                            <div className="transcript-empty">
                                Connect and tap the mic to start a conversation…
                            </div>
                        ) : (
                            messages.map((m, i) => (
                                <div key={i} className={`bubble ${m.role}`}>
                                    {m.text}
                                </div>
                            ))
                        )}
                        <div ref={transcriptEndRef} />
                    </div>

                    {/* Latency */}
                    {latency && (
                        <div className="latency-bar">
                            <div className="latency-item">
                                <span className="latency-label">STT</span>
                                <span className={`latency-value ${latencyColor(latency.stt_latency_ms)}`}>
                                    {fmtMs(latency.stt_latency_ms)}
                                </span>
                            </div>
                            <div className="latency-item">
                                <span className="latency-label">LLM</span>
                                <span className={`latency-value ${latencyColor(latency.llm_latency_ms)}`}>
                                    {fmtMs(latency.llm_latency_ms)}
                                </span>
                            </div>
                            <div className="latency-item">
                                <span className="latency-label">TTS</span>
                                <span className={`latency-value ${latencyColor(latency.tts_latency_ms)}`}>
                                    {fmtMs(latency.tts_latency_ms)}
                                </span>
                            </div>
                            <div className="latency-item">
                                <span className="latency-label">End-to-End</span>
                                <span className={`latency-value ${latencyColor(latency.e2e_latency_ms)}`}>
                                    {fmtMs(latency.e2e_latency_ms)}
                                </span>
                            </div>
                        </div>
                    )}
                </div>

                {/* Right: Appointments */}
                <div className="appt-panel">
                    <div className="panel-title">📅 Appointments</div>
                    {appointments.length === 0 ? (
                        <p style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
                            No appointments yet. Start a conversation to book one!
                        </p>
                    ) : (
                        appointments.map((a) => (
                            <div key={a.id} className={`appt-card ${a.status !== "confirmed" ? a.status : ""}`}>
                                <div className="appt-doctor">👨‍⚕️ {a.doctor}</div>
                                <div className="appt-time">
                                    {new Date(a.datetime).toLocaleString("en-IN", {
                                        weekday: "short",
                                        day: "numeric",
                                        month: "short",
                                        hour: "2-digit",
                                        minute: "2-digit",
                                    })}
                                </div>
                                <div className={`appt-status ${a.status !== "confirmed" ? a.status : ""}`}>
                                    {a.status}
                                </div>
                            </div>
                        ))
                    )}
                    <div
                        style={{
                            marginTop: "auto",
                            paddingTop: 12,
                            borderTop: "1px solid var(--surface-2)",
                            fontSize: "0.75rem",
                            color: "var(--text-muted)",
                        }}
                    >
                        💡 Say "Book an appointment with Dr. Sharma" to get started
                    </div>
                </div>
            </main>
        </div>
    );
}
