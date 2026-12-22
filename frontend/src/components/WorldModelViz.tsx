/**
 * World Model Visualization - Perception → Prediction Graph
 * Visualizes the multi-modal world model state transitions
 */

import { useEffect, useRef, useState, useCallback } from 'react';
import { Eye, Mic, Cpu, Zap, ArrowRight, Layers, RefreshCw, Play, Pause, Search, Minus, Plus, X } from 'lucide-react';

export interface PerceptionData {
  timestamp: number;
  modalities: {
    vision?: { objects: string[]; scene: string; confidence: number };
    audio?: { transcript: string; speaker: string; confidence: number };
    system?: { activeApp: string; cpu: number; memory: number };
    text?: { input: string; intent: string };
  };
  fusedState: string;
}

export interface PredictionData {
  timestamp: number;
  currentState: string;
  predictedStates: Array<{ state: string; probability: number; timeHorizon: number }>;
  actions: Array<{ action: string; expectedOutcome: string; confidence: number }>;
}

export interface WorldModelState {
  perception: PerceptionData | null;
  prediction: PredictionData | null;
  history: Array<{ perception: PerceptionData; prediction: PredictionData }>;
  isLive: boolean;
  playbackIndex: number;
}

const MOCK_PERCEPTIONS: PerceptionData[] = [
  {
    timestamp: Date.now() - 300000,
    modalities: {
      vision: { objects: ['laptop', 'coffee mug', 'notebook'], scene: 'desk', confidence: 0.92 },
      audio: { transcript: 'Ultron, what time is it?', speaker: 'owner', confidence: 0.98 },
      system: { activeApp: 'VS Code', cpu: 15, memory: 42 },
    },
    fusedState: 'user_at_desk_asking_time',
  },
  {
    timestamp: Date.now() - 240000,
    modalities: {
      vision: { objects: ['laptop', 'phone'], scene: 'desk', confidence: 0.89 },
      audio: { transcript: 'Set a reminder for 3pm', speaker: 'owner', confidence: 0.95 },
      system: { activeApp: 'Chrome', cpu: 22, memory: 58 },
      text: { input: 'reminder 3pm meeting', intent: 'create_reminder' },
    },
    fusedState: 'user_creating_reminder',
  },
  {
    timestamp: Date.now() - 180000,
    modalities: {
      vision: { objects: ['laptop'], scene: 'desk', confidence: 0.91 },
      audio: { transcript: '', speaker: '', confidence: 0 },
      system: { activeApp: 'Terminal', cpu: 35, memory: 61 },
    },
    fusedState: 'user_coding',
  },
  {
    timestamp: Date.now() - 120000,
    modalities: {
      vision: { objects: ['laptop', 'headphones'], scene: 'desk', confidence: 0.88 },
      audio: { transcript: 'Play some music', speaker: 'owner', confidence: 0.94 },
      system: { activeApp: 'Spotify', cpu: 18, memory: 45 },
    },
    fusedState: 'user_requesting_music',
  },
  {
    timestamp: Date.now() - 60000,
    modalities: {
      vision: { objects: ['laptop', 'headphones'], scene: 'desk', confidence: 0.9 },
      audio: { transcript: 'What\'s my next meeting?', speaker: 'owner', confidence: 0.96 },
      system: { activeApp: 'Calendar', cpu: 12, memory: 38 },
    },
    fusedState: 'user_checking_calendar',
  },
];

const MOCK_PREDICTIONS: PredictionData[] = [
  {
    timestamp: Date.now() - 300000,
    currentState: 'user_at_desk_asking_time',
    predictedStates: [
      { state: 'user_receives_time', probability: 0.95, timeHorizon: 1 },
      { state: 'user_asks_followup', probability: 0.3, timeHorizon: 5 },
      { state: 'user_continues_work', probability: 0.6, timeHorizon: 30 },
    ],
    actions: [
      { action: 'speak_time', expectedOutcome: 'user_satisfied', confidence: 0.98 },
    ],
  },
  {
    timestamp: Date.now() - 240000,
    currentState: 'user_creating_reminder',
    predictedStates: [
      { state: 'reminder_created', probability: 0.99, timeHorizon: 2 },
      { state: 'user_confirms', probability: 0.85, timeHorizon: 3 },
      { state: 'user_modifies_reminder', probability: 0.15, timeHorizon: 5 },
    ],
    actions: [
      { action: 'create_reminder', expectedOutcome: 'reminder_saved', confidence: 0.97 },
      { action: 'confirm_with_user', expectedOutcome: 'user_acknowledges', confidence: 0.9 },
    ],
  },
  {
    timestamp: Date.now() - 180000,
    currentState: 'user_coding',
    predictedStates: [
      { state: 'user_continues_coding', probability: 0.8, timeHorizon: 60 },
      { state: 'user_asks_help', probability: 0.2, timeHorizon: 120 },
      { state: 'user_takes_break', probability: 0.1, timeHorizon: 300 },
    ],
    actions: [
      { action: 'monitor_for_errors', expectedOutcome: 'detect_issues', confidence: 0.7 },
      { action: 'suggest_optimizations', expectedOutcome: 'user_accepts', confidence: 0.4 },
    ],
  },
  {
    timestamp: Date.now() - 120000,
    currentState: 'user_requesting_music',
    predictedStates: [
      { state: 'music_playing', probability: 0.98, timeHorizon: 2 },
      { state: 'user_skips_track', probability: 0.25, timeHorizon: 30 },
      { state: 'user_adjusts_volume', probability: 0.3, timeHorizon: 10 },
    ],
    actions: [
      { action: 'play_music', expectedOutcome: 'audio_streaming', confidence: 0.99 },
      { action: 'announce_track', expectedOutcome: 'user_informed', confidence: 0.85 },
    ],
  },
  {
    timestamp: Date.now() - 60000,
    currentState: 'user_checking_calendar',
    predictedStates: [
      { state: 'meeting_info_provided', probability: 0.97, timeHorizon: 2 },
      { state: 'user_asks_details', probability: 0.4, timeHorizon: 5 },
      { state: 'user_schedules_new', probability: 0.15, timeHorizon: 60 },
    ],
    actions: [
      { action: 'read_calendar', expectedOutcome: 'events_retrieved', confidence: 0.95 },
      { action: 'speak_next_meeting', expectedOutcome: 'user_informed', confidence: 0.93 },
    ],
  },
];

const MODALITY_COLORS = {
  vision: '#3dffa8',
  audio: '#ff6b35',
  system: '#b388ff',
  text: '#ffc247',
};

const STATE_COLORS: Record<string, string> = {
  user_at_desk_asking_time: '#ff6b35',
  user_creating_reminder: '#ffc247',
  user_coding: '#3dffa8',
  user_requesting_music: '#b388ff',
  user_checking_calendar: '#ff4d5e',
};

export function WorldModelViz({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const [worldModel, setWorldModel] = useState<WorldModelState>({
    perception: null,
    prediction: null,
    history: [],
    isLive: false,
    playbackIndex: -1,
  });
  const [selectedTimeIndex, setSelectedTimeIndex] = useState<number | null>(null);
  const [showDetails, setShowDetails] = useState<'perception' | 'prediction' | 'both'>('both');
  const [speed, setSpeed] = useState(1);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number | undefined>(undefined);

  // Initialize with mock data
  useEffect(() => {
    const history = MOCK_PERCEPTIONS.map((p, i) => ({
      perception: p,
      prediction: MOCK_PREDICTIONS[i],
    }));
    setWorldModel({
      perception: history[history.length - 1].perception,
      prediction: history[history.length - 1].prediction,
      history,
      isLive: false,
      playbackIndex: history.length - 1,
    });
    setSelectedTimeIndex(history.length - 1);
  }, []);

  // Live simulation
  useEffect(() => {
    if (!worldModel.isLive) return;

    const interval = setInterval(() => {
      setWorldModel(prev => {
        const nextIndex = Math.min(prev.playbackIndex + 1, prev.history.length - 1);
        if (nextIndex === prev.playbackIndex) return { ...prev, isLive: false };
        return {
          ...prev,
          playbackIndex: nextIndex,
          perception: prev.history[nextIndex].perception,
          prediction: prev.history[nextIndex].prediction,
        };
      });
      setSelectedTimeIndex(prev => {
        if (prev === null) return 0;
        return Math.min(prev + 1, worldModel.history.length - 1);
      });
    }, 2000 / speed);

    return () => clearInterval(interval);
  }, [worldModel.isLive, speed, worldModel.history.length]);

  // Draw canvas
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const resize = () => {
      const rect = canvas.parentElement?.getBoundingClientRect();
      if (rect) {
        canvas.width = rect.width * window.devicePixelRatio;
        canvas.height = rect.height * window.devicePixelRatio;
        canvas.style.width = `${rect.width}px`;
        canvas.style.height = `${rect.height}px`;
        ctx.scale(window.devicePixelRatio, window.devicePixelRatio);
      }
    };
    resize();
    window.addEventListener('resize', resize);

    const draw = () => {
      if (!ctx) return;
      const width = canvas.width / window.devicePixelRatio;
      const height = canvas.height / window.devicePixelRatio;

      ctx.clearRect(0, 0, width, height);

      // Draw background grid
      ctx.strokeStyle = 'rgba(255,255,255,0.02)';
      ctx.lineWidth = 1;
      for (let x = 0; x < width; x += 40) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, height);
        ctx.stroke();
      }
      for (let y = 0; y < height; y += 40) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(width, y);
        ctx.stroke();
      }

      const history = worldModel.history;
      if (history.length === 0) return;

      // Layout: timeline horizontally
      const nodeRadius = 28;
      const spacing = 180;
      const startX = 80;
      const centerY = height / 2;
      const perceptionY = centerY - 100;
      const predictionY = centerY + 100;

      // Draw timeline axis
      ctx.strokeStyle = 'rgba(255,255,255,0.15)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(startX - 40, centerY);
      ctx.lineTo(startX + history.length * spacing + 40, centerY);
      ctx.stroke();

      // Draw time markers
      ctx.font = '11px "Cascadia Mono", monospace';
      ctx.fillStyle = 'rgba(255,255,255,0.4)';
      ctx.textAlign = 'center';
      history.forEach((_, i) => {
        const x = startX + i * spacing;
        ctx.beginPath();
        ctx.moveTo(x, centerY - 10);
        ctx.lineTo(x, centerY + 10);
        ctx.stroke();
        const time = new Date(history[i].perception.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        ctx.fillText(time, x, centerY + 28);
      });

      // Draw connections between perception and prediction
      history.forEach((entry, i) => {
        const x = startX + i * spacing;
        // Perception to prediction vertical line
        ctx.strokeStyle = 'rgba(255,255,255,0.1)';
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(x, perceptionY + nodeRadius);
        ctx.lineTo(x, predictionY - nodeRadius);
        ctx.stroke();
        ctx.setLineDash([]);

        // Horizontal connections between time steps
        if (i < history.length - 1) {
          const nextX = startX + (i + 1) * spacing;

          // Perception to perception
          ctx.strokeStyle = 'rgba(61,255,168,0.3)';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(x + nodeRadius, perceptionY);
          ctx.bezierCurveTo(x + spacing * 0.5, perceptionY, nextX - spacing * 0.5, perceptionY, nextX - nodeRadius, perceptionY);
          ctx.stroke();

          // Prediction to prediction
          ctx.strokeStyle = 'rgba(255,107,53,0.3)';
          ctx.beginPath();
          ctx.moveTo(x + nodeRadius, predictionY);
          ctx.bezierCurveTo(x + spacing * 0.5, predictionY, nextX - spacing * 0.5, predictionY, nextX - nodeRadius, predictionY);
          ctx.stroke();

          // Cross-modal influence (prediction influences next perception)
          ctx.strokeStyle = 'rgba(179,136,255,0.2)';
          ctx.lineWidth = 1;
          ctx.setLineDash([2, 4]);
          ctx.beginPath();
          ctx.moveTo(x, predictionY + nodeRadius);
          ctx.lineTo(nextX, perceptionY - nodeRadius);
          ctx.stroke();
          ctx.setLineDash([]);
        }
      });

      // Draw nodes
      history.forEach((entry, i) => {
        const x = startX + i * spacing;
        const isCurrent = i === worldModel.playbackIndex;
        const isSelected = i === selectedTimeIndex;

        // Perception node
        if (showDetails === 'perception' || showDetails === 'both') {
          const pColor = STATE_COLORS[entry.perception.fusedState] || '#888';
          ctx.beginPath();
          ctx.arc(x, perceptionY, nodeRadius + (isCurrent ? 4 * Math.sin(Date.now() / 200) : 0) + (isSelected ? 3 : 0), 0, Math.PI * 2);
          ctx.fillStyle = isSelected ? 'rgba(255,255,255,0.1)' : 'rgba(0,0,0,0.5)';
          ctx.fill();
          ctx.strokeStyle = isCurrent ? pColor : (isSelected ? '#fff' : pColor + '80');
          ctx.lineWidth = isCurrent || isSelected ? 3 : 2;
          ctx.stroke();

          // Modality indicators
          const modalities = entry.perception.modalities;
          let angle = -Math.PI / 2;
          const modEntries = Object.entries(modalities).filter(([_, v]) => v);
          modEntries.forEach(([mod, data]) => {
            if (!data) return;
            const modColor = MODALITY_COLORS[mod as keyof typeof MODALITY_COLORS];
            const modAngle = angle + (Math.PI * 2 / modEntries.length) / 2;
            const rx = x + Math.cos(modAngle) * (nodeRadius + 12);
            const ry = perceptionY + Math.sin(modAngle) * (nodeRadius + 12);

            ctx.beginPath();
            ctx.arc(rx, ry, 8, 0, Math.PI * 2);
            ctx.fillStyle = modColor + '30';
            ctx.fill();
            ctx.strokeStyle = modColor;
            ctx.lineWidth = 2;
            ctx.stroke();

            // Modality icon
            ctx.fillStyle = modColor;
            ctx.font = '10px "Cascadia Mono", monospace';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(mod[0].toUpperCase(), rx, ry);

            angle += Math.PI * 2 / modEntries.length;
          });

          // State label
          ctx.fillStyle = 'rgba(255,255,255,0.7)';
          ctx.font = '10px "Cascadia Mono", monospace';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'top';
          const label = entry.perception.fusedState.replace(/_/g, ' ').slice(0, 20);
          ctx.fillText(label, x, perceptionY + nodeRadius + 8);
        }

        // Prediction node
        if (showDetails === 'prediction' || showDetails === 'both') {
          ctx.beginPath();
          ctx.arc(x, predictionY, nodeRadius + (isCurrent ? 4 * Math.sin(Date.now() / 200 + 1) : 0) + (isSelected ? 3 : 0), 0, Math.PI * 2);
          ctx.fillStyle = isSelected ? 'rgba(255,255,255,0.1)' : 'rgba(0,0,0,0.5)';
          ctx.fill();
          ctx.strokeStyle = isCurrent ? '#ff6b35' : (isSelected ? '#fff' : '#ff6b3580');
          ctx.lineWidth = isCurrent || isSelected ? 3 : 2;
          ctx.stroke();

          // Predicted states as small orbiting dots
          entry.prediction.predictedStates.forEach((pred, pi) => {
            const angle = (Date.now() / 3000 + pi * Math.PI * 2 / entry.prediction.predictedStates.length) % (Math.PI * 2);
            const radius = nodeRadius + 22;
            const px = x + Math.cos(angle) * radius;
            const py = predictionY + Math.sin(angle) * radius;
            const alpha = pred.probability;

            ctx.beginPath();
            ctx.arc(px, py, 6 + pred.probability * 4, 0, Math.PI * 2);
            ctx.fillStyle = `rgba(255,107,53,${0.3 + alpha * 0.5})`;
            ctx.fill();
            ctx.strokeStyle = `rgba(255,107,53,${alpha})`;
            ctx.lineWidth = 1;
            ctx.stroke();
          });

          // Action indicators
          entry.prediction.actions.forEach((action, ai) => {
            const angle = -Math.PI / 2 + ai * 0.8;
            const radius = nodeRadius + 14;
            const ax = x + Math.cos(angle) * radius;
            const ay = predictionY + Math.sin(angle) * radius;

            ctx.beginPath();
            ctx.arc(ax, ay, 5, 0, Math.PI * 2);
            ctx.fillStyle = `rgba(255,194,71,${action.confidence})`;
            ctx.fill();
            ctx.strokeStyle = `rgba(255,194,71,${action.confidence})`;
            ctx.lineWidth = 1;
            ctx.stroke();
          });

          // Label
          ctx.fillStyle = 'rgba(255,255,255,0.7)';
          ctx.font = '10px "Cascadia Mono", monospace';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'bottom';
          ctx.fillText('PREDICTIONS', x, predictionY - nodeRadius - 8);
        }
      });

      // Current time indicator
      if (worldModel.playbackIndex >= 0) {
        const x = startX + worldModel.playbackIndex * spacing;
        ctx.strokeStyle = '#ff6b35';
        ctx.lineWidth = 2;
        ctx.setLineDash([8, 4]);
        ctx.beginPath();
        ctx.moveTo(x, 20);
        ctx.lineTo(x, height - 20);
        ctx.stroke();
        ctx.setLineDash([]);

        ctx.fillStyle = '#ff6b35';
        ctx.font = 'bold 11px "Cascadia Mono", monospace';
        ctx.textAlign = 'center';
        ctx.fillText('NOW', x, 15);
      }
    };

    const animate = () => {
      draw();
      animationRef.current = requestAnimationFrame(animate);
    };
    animate();

    return () => {
      window.removeEventListener('resize', resize);
      if (animationRef.current) cancelAnimationFrame(animationRef.current);
    };
  }, [worldModel, selectedTimeIndex, showDetails, speed]);

  const handleCanvasClick = useCallback((e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const history = worldModel.history;
    const spacing = 180;
    const startX = 80;

    history.forEach((_, i) => {
      const nodeX = startX + i * spacing;
      if (Math.abs(x - nodeX) < 60) {
        setSelectedTimeIndex(i);
      }
    });
  }, [worldModel.history]);

  const selectedEntry = worldModel.history[selectedTimeIndex ?? worldModel.playbackIndex] ?? worldModel.history[worldModel.history.length - 1];

  return (
    <div className="world-model-viz" style={{
      height: '100%', display: 'flex', flexDirection: 'column',
      background: 'var(--color-bg)', color: 'var(--color-text)'
    }}>
      {/* Header */}
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: '12px 16px', borderBottom: '1px solid var(--color-border)',
        background: 'var(--color-bg-secondary)'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <button onClick={onClose} style={{ background: 'none', border: 'none', color: 'var(--color-text-tertiary)', cursor: 'pointer' }}>
            <X size={20} />
          </button>
          <div>
            <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>World Model</h2>
            <p style={{ margin: 0, fontSize: 11, color: 'var(--color-text-tertiary)' }}>
              Perception → Prediction graph · {worldModel.history.length} time steps
            </p>
          </div>
        </div>

        {/* View controls */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <select
            value={showDetails}
            onChange={(e) => setShowDetails(e.target.value as 'perception' | 'prediction' | 'both')}
            style={{ padding: '6px 10px', background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 6, color: 'var(--color-text)', fontSize: 12 }}
          >
            <option value="both">Both</option>
            <option value="perception">Perception only</option>
            <option value="prediction">Prediction only</option>
          </select>

          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 8 }}>
            <span style={{ fontSize: 11, color: 'var(--color-text-tertiary)' }}>{speed.toFixed(1)}x</span>
            <input
              type="range"
              min="0.5"
              max="3"
              step="0.1"
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
              style={{ width: 80 }}
            />
          </div>

          <button
            onClick={() => setWorldModel(p => ({ ...p, isLive: !p.isLive }))}
            style={{
              padding: '6px 12px', background: worldModel.isLive ? 'var(--color-accent)' : 'var(--color-bg)',
              border: '1px solid var(--color-border)', borderRadius: 6, color: worldModel.isLive ? '#000' : 'var(--color-text)',
              fontSize: 12, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 6
            }}
          >
            {worldModel.isLive ? <Pause size={14} /> : <Play size={14} />}
            {worldModel.isLive ? 'Pause' : 'Play'}
          </button>

          <button
            onClick={() => setWorldModel(p => ({ ...p, playbackIndex: 0, perception: p.history[0]?.perception ?? null, prediction: p.history[0]?.prediction ?? null }))}
            style={{ padding: '6px 10px', background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 6, color: 'var(--color-text)', cursor: 'pointer' }}
            title="Reset to start"
          >
            <RefreshCw size={14} />
          </button>
        </div>
      </div>

      {/* Canvas */}
      <div style={{ flex: 1, position: 'relative', overflow: 'hidden' }}>
        <canvas
          ref={canvasRef}
          onClick={handleCanvasClick}
          style={{ width: '100%', height: '100%', cursor: 'crosshair', touchAction: 'none' }}
        />

        {/* Legend */}
        <div style={{
          position: 'absolute', bottom: 16, left: 16, right: 16,
          display: 'flex', flexWrap: 'wrap', gap: 16, justifyContent: 'center',
          pointerEvents: 'none'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, pointerEvents: 'auto' }}>
            <div style={{ width: 16, height: 16, borderRadius: '50%', background: '#3dffa8', border: '2px solid var(--color-bg)' }} />
            <span style={{ fontSize: 11, color: 'var(--color-text-secondary)' }}>Vision</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, pointerEvents: 'auto' }}>
            <div style={{ width: 16, height: 16, borderRadius: '50%', background: '#ff6b35', border: '2px solid var(--color-bg)' }} />
            <span style={{ fontSize: 11, color: 'var(--color-text-secondary)' }}>Audio</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, pointerEvents: 'auto' }}>
            <div style={{ width: 16, height: 16, borderRadius: '50%', background: '#b388ff', border: '2px solid var(--color-bg)' }} />
            <span style={{ fontSize: 11, color: 'var(--color-text-secondary)' }}>System</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, pointerEvents: 'auto' }}>
            <div style={{ width: 16, height: 16, borderRadius: '50%', background: '#ffc247', border: '2px solid var(--color-bg)' }} />
            <span style={{ fontSize: 11, color: 'var(--color-text-secondary)' }}>Text</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginLeft: 16, pointerEvents: 'auto' }}>
            <div style={{ width: 12, height: 12, borderRadius: '50%', border: '2px solid #ff6b35', background: 'transparent' }} />
            <span style={{ fontSize: 11, color: 'var(--color-text-secondary)' }}>Predicted</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, pointerEvents: 'auto' }}>
            <div style={{ width: 12, height: 12, borderRadius: '50%', border: '2px solid #ffc247', background: 'transparent' }} />
            <span style={{ fontSize: 11, color: 'var(--color-text-secondary)' }}>Actions</span>
          </div>
        </div>
      </div>

      {/* Details Panel */}
      {selectedEntry && (
        <div style={{
          borderTop: '1px solid var(--color-border)',
          background: 'var(--color-bg-secondary)',
          padding: 16,
          maxHeight: 300,
          overflowY: 'auto',
        }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24 }}>
            {/* Perception Details */}
            <div>
              <h4 style={{ margin: '0 0 12px', fontSize: 13, fontWeight: 600, color: 'var(--color-accent)', display: 'flex', alignItems: 'center', gap: 6 }}>
                <Eye size={14} /> Perception
              </h4>
              <div style={{ fontSize: 12, color: 'var(--color-text-tertiary)', marginBottom: 8 }}>
                State: <span style={{ color: 'var(--color-text)', fontFamily: 'monospace' }}>{selectedEntry.perception.fusedState}</span>
              </div>
              <div style={{ fontSize: 12, color: 'var(--color-text-tertiary)', marginBottom: 12 }}>
                Time: <span style={{ color: 'var(--color-text)' }}>{new Date(selectedEntry.perception.timestamp).toLocaleString()}</span>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {Object.entries(selectedEntry.perception.modalities).map(([mod, data]) => {
                  if (!data) return null;
                  const modColor = MODALITY_COLORS[mod as keyof typeof MODALITY_COLORS];
                  return (
                    <div key={mod} style={{
                      padding: '8px 10px', background: 'var(--color-bg)', borderRadius: 6,
                      borderLeft: `3px solid ${modColor}`
                    }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                        <span style={{ color: modColor, fontWeight: 600, textTransform: 'uppercase', fontSize: 10 }}>{mod}</span>
                        <span style={{ color: 'var(--color-text-tertiary)', fontSize: 11 }}>conf: {(data as any).confidence?.toFixed(2) || 'N/A'}</span>
                      </div>
                      <div style={{ fontSize: 11, color: 'var(--color-text-secondary)', fontFamily: 'monospace' }}>
                        {JSON.stringify(data).slice(0, 120)}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Prediction Details */}
            <div>
              <h4 style={{ margin: '0 0 12px', fontSize: 13, fontWeight: 600, color: '#ff6b35', display: 'flex', alignItems: 'center', gap: 6 }}>
                <Zap size={14} /> Predictions
              </h4>
              <div style={{ fontSize: 12, color: 'var(--color-text-tertiary)', marginBottom: 8 }}>
                Current: <span style={{ color: 'var(--color-text)', fontFamily: 'monospace' }}>{selectedEntry.prediction.currentState}</span>
              </div>

              <div style={{ marginBottom: 16 }}>
                <div style={{ fontSize: 11, color: 'var(--color-text-tertiary)', marginBottom: 6, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Predicted States</div>
                {selectedEntry.prediction.predictedStates.map((pred, i) => (
                  <div key={i} style={{
                    display: 'flex', alignItems: 'center', gap: 8, padding: '6px 8px',
                    background: 'var(--color-bg)', borderRadius: 4, marginBottom: 4
                  }}>
                    <div style={{
                      width: 8, height: 8, borderRadius: '50%',
                      background: `rgba(255,107,53,${pred.probability})`
                    }} />
                    <div style={{ flex: 1, fontSize: 11, fontFamily: 'monospace', color: 'var(--color-text)' }}>
                      {pred.state}
                    </div>
                    <div style={{
                      width: 60, height: 4, background: 'var(--color-border)', borderRadius: 2, overflow: 'hidden'
                    }}>
                      <div style={{
                        width: `${pred.probability * 100}%`, height: '100%',
                        background: `rgba(255,107,53,${pred.probability})`
                      }} />
                    </div>
                    <span style={{ fontSize: 10, color: 'var(--color-text-tertiary)', fontFamily: 'monospace' }}>
                      {(pred.probability * 100).toFixed(0)}% · {pred.timeHorizon}s
                    </span>
                  </div>
                ))}
              </div>

              <div>
                <div style={{ fontSize: 11, color: 'var(--color-text-tertiary)', marginBottom: 6, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Planned Actions</div>
                {selectedEntry.prediction.actions.map((action, i) => (
                  <div key={i} style={{
                    display: 'flex', alignItems: 'center', gap: 8, padding: '6px 8px',
                    background: 'var(--color-bg)', borderRadius: 4, marginBottom: 4
                  }}>
                    <div style={{
                      width: 8, height: 8, borderRadius: '50%',
                      background: `rgba(255,194,71,${action.confidence})`
                    }} />
                    <div style={{ flex: 1, fontSize: 11, fontFamily: 'monospace', color: 'var(--color-text)' }}>
                      {action.action}
                    </div>
                    <span style={{ fontSize: 10, color: 'var(--color-text-tertiary)' }}>
                      → {action.expectedOutcome}
                    </span>
                    <span style={{ fontSize: 10, color: 'var(--color-text-tertiary)', fontFamily: 'monospace' }}>
                      {(action.confidence * 100).toFixed(0)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}