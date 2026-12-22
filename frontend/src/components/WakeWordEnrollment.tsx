import { useState, useRef, useCallback, useEffect } from 'react';
import {
  Mic,
  MicOff,
  Play,
  Loader2,
  CheckCircle,
  AlertCircle,
  Trash2,
  Volume2,
  VolumeX,
  ArrowRight,
  Settings,
  Download,
} from 'lucide-react';
import { authHeaders } from '../lib/api';
import { useAppStore } from '../lib/store';

interface WakeWordEnrollmentProps {
  /** Current wake word setting */
  wakeWord: string;
  /** Callback when enrollment completes */
  onComplete?: (modelPath: string) => void;
  /** Show as modal */
  isOpen?: boolean;
  onClose?: () => void;
}

interface AudioRecorderState {
  isRecording: boolean;
  isProcessing: boolean;
  audioChunks: Blob[];
  mediaRecorder: MediaRecorder | null;
  stream: MediaStream | null;
  error: string | null;
  samples: EnrollmentSample[];
  trainingJobId: string | null;
  trainingProgress: number;
  trainingStatus: 'idle' | 'pending' | 'running' | 'completed' | 'failed';
  trainingMessage: string;
  trainedModelPath: string | null;
}

interface EnrollmentSample {
  id: string;
  blob: Blob;
  url: string;
  duration: number;
  isUserRecorded: boolean;
}

const API_BASE = '/v1/wake-word';

export function WakeWordEnrollment({
  wakeWord,
  onComplete,
  isOpen = true,
  onClose,
}: WakeWordEnrollmentProps) {
  const updateSettings = useAppStore((s) => s.updateSettings);
  const settings = useAppStore((s) => s.settings);

  const [state, setState] = useState<AudioRecorderState>({
    isRecording: false,
    isProcessing: false,
    audioChunks: [],
    mediaRecorder: null,
    stream: null,
    error: null,
    samples: [],
    trainingJobId: null,
    trainingProgress: 0,
    trainingStatus: 'idle',
    trainingMessage: '',
    trainedModelPath: null,
  });

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const progressPollingRef = useRef<number | null>(null);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      stopRecording();
      if (progressPollingRef.current) {
        clearInterval(progressPollingRef.current);
      }
      if (audioRef.current) {
        audioRef.current.src = '';
      }
    };
  }, []);

  const stopRecording = useCallback(() => {
    setState((prev) => {
      if (prev.mediaRecorder && prev.mediaRecorder.state !== 'inactive') {
        prev.mediaRecorder.stop();
      }
      if (prev.stream) {
        prev.stream.getTracks().forEach((track) => track.stop());
      }
      return {
        ...prev,
        isRecording: false,
        mediaRecorder: null,
        stream: null,
      };
    });
  }, []);

  const startRecording = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
          sampleRate: 16000,
        },
      });

      const mediaRecorder = new MediaRecorder(stream, {
        mimeType: 'audio/webm;codecs=opus',
      });

      const audioChunks: Blob[] = [];

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunks.push(event.data);
        }
      };

      mediaRecorder.onstop = () => {
        const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
        const audioUrl = URL.createObjectURL(audioBlob);

        // Get duration
        const audio = new Audio(audioUrl);
        audio.onloadedmetadata = () => {
          setState((prev) => ({
            ...prev,
            samples: [
              ...prev.samples,
              {
                id: `user_${Date.now()}`,
                blob: audioBlob,
                url: audioUrl,
                duration: audio.duration,
                isUserRecorded: true,
              },
            ],
            audioChunks: [],
          }));
        };
      };

      mediaRecorder.start(100); // Collect data every 100ms

      setState((prev) => ({
        ...prev,
        isRecording: true,
        mediaRecorder,
        stream,
        error: null,
      }));

      // Auto-stop after 5 seconds
      setTimeout(() => {
        stopRecording();
      }, 5000);
    } catch (err) {
      setState((prev) => ({
        ...prev,
        error: err instanceof Error ? err.message : 'Failed to access microphone',
      }));
    }
  }, [stopRecording]);

  const playSample = useCallback((url: string) => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.src = '';
    }
    audioRef.current = new Audio(url);
    audioRef.current.play().catch(console.error);
  }, []);

  const removeSample = useCallback((sampleId: string) => {
    setState((prev) => ({
      ...prev,
      samples: prev.samples.filter((s) => s.id !== sampleId),
    }));
  }, []);

  const clearSamples = useCallback(() => {
    setState((prev) => {
      prev.samples.forEach((s) => URL.revokeObjectURL(s.url));
      return { ...prev, samples: [] };
    });
  }, []);

  const generateTtsSamples = useCallback(async () => {
    setState((prev) => ({ ...prev, isProcessing: true, error: null }));

    try {
      const response = await fetch(`${API_BASE}/train/quick`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
          ...authHeaders(),
        },
        body: new URLSearchParams({
          wake_word: wakeWord,
          generate_samples: '50',
          tts_engine: settings.ttsEngine || 'edge',
        }),
      });

      const result = await response.json();

      if (result.success && result.model_path) {
        setState((prev) => ({
          ...prev,
          isProcessing: false,
          trainingStatus: 'completed',
          trainingMessage: 'TTS-generated model trained successfully',
          trainedModelPath: result.model_path,
        }));
        onComplete?.(result.model_path);
      } else {
        throw new Error(result.error || 'TTS training failed');
      }
    } catch (err) {
      setState((prev) => ({
        ...prev,
        isProcessing: false,
        error: err instanceof Error ? err.message : 'Failed to generate samples',
      }));
    }
  }, [wakeWord, settings.ttsEngine, onComplete]);

  const startTraining = useCallback(async () => {
    const userSamples = state.samples.filter((s) => s.isUserRecorded);
    if (userSamples.length === 0) {
      setState((prev) => ({ ...prev, error: 'Record at least one sample first' }));
      return;
    }

    setState((prev) => ({
      ...prev,
      isProcessing: true,
      trainingStatus: 'pending',
      trainingProgress: 0,
      trainingMessage: 'Preparing training...',
      error: null,
    }));

    try {
      const formData = new FormData();
      formData.append('wake_word', wakeWord);
      formData.append('tts_engine', settings.ttsEngine || 'edge');
      formData.append('generate_samples', '50');

      userSamples.forEach((sample) => {
        formData.append('audio_files', sample.blob, `${sample.id}.wav`);
      });

      const response = await fetch(`${API_BASE}/enroll`, {
        method: 'POST',
        headers: authHeaders(),
        body: formData,
      });

      const result = await response.json();

      if (result.success && result.model_path) {
        setState((prev) => ({
          ...prev,
          isProcessing: false,
          trainingStatus: 'completed',
          trainingProgress: 1,
          trainingMessage: 'Custom model trained successfully!',
          trainedModelPath: result.model_path,
        }));
        onComplete?.(result.model_path);
      } else {
        throw new Error(result.error || 'Training failed');
      }
    } catch (err) {
      setState((prev) => ({
        ...prev,
        isProcessing: false,
        trainingStatus: 'failed',
        trainingMessage: '',
        error: err instanceof Error ? err.message : 'Training failed',
      }));
    }
  }, [state.samples, wakeWord, settings.ttsEngine, onComplete]);

  const applyModel = useCallback(async () => {
    if (!state.trainedModelPath) return;

    updateSettings({
      wakeWordModelPath: state.trainedModelPath,
      wakeWordEngine: 'openwakeword',
    });

    // Trigger hot-reload on desktop app
    try {
      await fetch('/v1/ultron/wake-word/reload', {
        method: 'POST',
        headers: authHeaders(),
      });
    } catch {
      // Ignore if endpoint doesn't exist
    }

    alert('Model applied! Wake word will use your custom model.');
  }, [state.trainedModelPath, updateSettings]);

  const pollTrainingStatus = useCallback(async (jobId: string) => {
    try {
      const response = await fetch(`${API_BASE}/train/status/${jobId}`, {
        headers: authHeaders(),
      });
      const status = await response.json();

      setState((prev) => ({
        ...prev,
        trainingProgress: status.progress,
        trainingStatus: status.status,
        trainingMessage: status.message,
        trainedModelPath: status.model_path || prev.trainedModelPath,
      }));

      if (status.status === 'completed' && status.model_path) {
        if (progressPollingRef.current) {
          clearInterval(progressPollingRef.current);
          progressPollingRef.current = null;
        }
        onComplete?.(status.model_path);
      } else if (status.status === 'failed') {
        if (progressPollingRef.current) {
          clearInterval(progressPollingRef.current);
          progressPollingRef.current = null;
        }
      }
    } catch (err) {
      console.error('Failed to poll training status:', err);
    }
  }, [onComplete]);

  if (!isOpen) return null;

  const userSamples = state.samples.filter((s) => s.isUserRecorded);
  const canTrain = userSamples.length > 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.7)' }}>
      <div
        className="w-full max-w-2xl rounded-2xl overflow-hidden"
        style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}
      >
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b" style={{ borderColor: 'var(--color-border)' }}>
          <div className="flex items-center gap-3">
            <Settings size={24} style={{ color: 'var(--color-accent)' }} />
            <div>
              <h2 className="text-lg font-semibold" style={{ color: 'var(--color-text)' }}>Voice Enrollment</h2>
              <p className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>Train a custom wake word model</p>
            </div>
          </div>
          {onClose && (
            <button
              onClick={onClose}
              className="p-2 rounded-lg hover:bg-white/5 transition-colors"
              style={{ color: 'var(--color-text-secondary)' }}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          )}
        </div>

        {/* Content */}
        <div className="p-4 space-y-6 max-h-[70vh] overflow-y-auto">
          {/* Step 1: Record samples */}
          <div className="space-y-4">
            <h3 className="text-sm font-medium flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <span className="w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold" style={{ background: 'var(--color-accent)', color: 'white' }}>1</span>
              Record Your Voice
            </h3>
            <p className="text-sm" style={{ color: 'var(--color-text-tertiary)' }}>
              Say <strong>"{wakeWord}"</strong> clearly 3-5 times. Each recording is 5 seconds max.
            </p>

            {/* Recording button */}
            <div className="flex flex-col items-center gap-4">
              <button
                onClick={state.isRecording ? stopRecording : startRecording}
                disabled={state.isProcessing}
                className={`relative w-24 h-24 rounded-full flex items-center justify-center transition-all ${
                  state.isRecording
                    ? 'animate-pulse ring-4'
                    : 'hover:scale-105'
                }`}
                style={{
                  background: state.isRecording ? 'var(--color-error)' : 'var(--color-accent)',
                  boxShadow: state.isRecording
                    ? '0 0 30px var(--color-error)'
                    : '0 4px 20px rgba(0,0,0,0.3)',
                }}
              >
                {state.isRecording ? (
                  <MicOff size={32} style={{ color: 'white' }} />
                ) : (
                  <Mic size={32} style={{ color: 'white' }} />
                )}

                {state.isRecording && (
                  <span className="absolute -bottom-8 left-1/2 -translate-x-1/2 text-xs font-mono" style={{ color: 'var(--color-error)' }}>
                    Recording...
                  </span>
                )}
              </button>

              {state.isRecording && (
                <div className="text-center">
                  <div className="h-2 w-48 rounded-full overflow-hidden" style={{ background: 'var(--color-bg-tertiary)' }}>
                    <div
                      className="h-full animate-pulse rounded-full"
                      style={{ background: 'var(--color-error)', width: '100%' }}
                    />
                  </div>
                  <p className="text-xs mt-1" style={{ color: 'var(--color-text-tertiary)' }}>
                    Speak now... (auto-stops in 5s)
                  </p>
                </div>
              )}

              {!state.isRecording && userSamples.length > 0 && (
                <button
                  onClick={clearSamples}
                  className="text-xs text-center"
                  style={{ color: 'var(--color-text-tertiary)' }}
                >
                  Clear all samples
                </button>
              )}
            </div>

            {/* Sample list */}
            {userSamples.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-xs font-medium" style={{ color: 'var(--color-text-secondary)' }}>
                  Your Recordings ({userSamples.length})
                </h4>
                <div className="flex flex-wrap gap-2">
                  {userSamples.map((sample) => (
                    <div
                      key={sample.id}
                      className="flex items-center gap-2 px-3 py-2 rounded-lg"
                      style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}
                    >
                      <button
                        onClick={() => playSample(sample.url)}
                        className="p-1.5 rounded"
                        style={{ color: 'var(--color-text)', background: 'var(--color-bg)' }}
                      >
                        <Play size={16} />
                      </button>
                      <span className="text-xs flex-1 truncate" style={{ color: 'var(--color-text)' }}>
                        {sample.duration.toFixed(1)}s
                      </span>
                      <button
                        onClick={() => removeSample(sample.id)}
                        className="p-1.5 rounded hover:bg-white/5"
                        style={{ color: 'var(--color-text-tertiary)' }}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {state.error && (
              <div className="p-3 rounded-lg text-sm flex items-center gap-2" style={{ background: 'rgba(220,38,38,0.1)', border: '1px solid var(--color-error)', color: 'var(--color-error)' }}>
                <AlertCircle size={16} />
                {state.error}
              </div>
            )}
          </div>

          {/* Step 2: Train */}
          <div className="space-y-4 pt-4 border-t" style={{ borderColor: 'var(--color-border)' }}>
            <h3 className="text-sm font-medium flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <span className="w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold" style={{ background: canTrain || state.samples.length > 0 ? 'var(--color-accent)' : 'var(--color-bg-tertiary)', color: canTrain || state.samples.length > 0 ? 'white' : 'var(--color-text-tertiary)' }}>2</span>
              Train Model
            </h3>

            <div className="grid grid-cols-2 gap-3">
              {/* Option A: Quick TTS training */}
              <button
                onClick={generateTtsSamples}
                disabled={state.isProcessing || state.trainingStatus === 'running'}
                className="p-4 rounded-xl text-left transition-colors border"
                style={{
                  background: 'var(--color-bg-secondary)',
                  borderColor: 'var(--color-border)',
                  color: 'var(--color-text)',
                  opacity: state.isProcessing ? 0.6 : 1,
                }}
              >
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: 'var(--color-accent-subtle)', color: 'var(--color-accent)' }}>
                    <Volume2 size={20} />
                  </div>
                  <div>
                    <p className="font-medium text-sm">Quick TTS Training</p>
                    <p className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>Generate 50 samples with TTS</p>
                  </div>
                </div>
                {state.trainingStatus === 'completed' && state.trainedModelPath && !state.trainedModelPath.includes('user_') && (
                  <CheckCircle size={16} style={{ color: 'var(--color-success)', marginLeft: 'auto' }} />
                )}
              </button>

              {/* Option B: Custom training with recordings */}
              <button
                onClick={startTraining}
                disabled={state.isProcessing || state.trainingStatus === 'running' || !canTrain}
                className="p-4 rounded-xl text-left transition-colors border"
                style={{
                  background: canTrain ? 'var(--color-bg-secondary)' : 'var(--color-bg-tertiary)',
                  borderColor: canTrain ? 'var(--color-border)' : 'var(--color-border-subtle)',
                  color: canTrain ? 'var(--color-text)' : 'var(--color-text-tertiary)',
                  opacity: state.isProcessing ? 0.6 : 1,
                }}
              >
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: canTrain ? 'var(--color-success-subtle)' : 'var(--color-bg-tertiary)', color: canTrain ? 'var(--color-success)' : 'var(--color-text-tertiary)' }}>
                    <Mic size={20} />
                  </div>
                  <div>
                    <p className="font-medium text-sm">Custom Training</p>
                    <p className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>
                      Use {userSamples.length} recording{userSamples.length !== 1 ? 's' : ''} + TTS
                    </p>
                  </div>
                </div>
                {!canTrain && <span className="ml-auto text-xs" style={{ color: 'var(--color-text-tertiary)' }}>Record first</span>}
              </button>
            </div>

            {/* Training progress */}
            {(state.trainingStatus === 'pending' || state.trainingStatus === 'running' || state.trainingStatus === 'failed') && (
              <div className="space-y-3">
                <div className="flex items-center justify-between text-sm">
                  <span style={{ color: 'var(--color-text-secondary)' }}>{state.trainingMessage}</span>
                  <span style={{ color: 'var(--color-text-tertiary)' }}>{Math.round(state.trainingProgress * 100)}%</span>
                </div>
                <div className="h-2 rounded-full overflow-hidden" style={{ background: 'var(--color-bg-tertiary)' }}>
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      background: state.trainingStatus === 'failed' ? 'var(--color-error)' : 'var(--color-accent)',
                      width: `${state.trainingProgress * 100}%`,
                    }}
                  />
                </div>
              </div>
            )}

            {state.trainingStatus === 'completed' && (
              <div className="p-3 rounded-lg flex items-center justify-between" style={{ background: 'rgba(34,197,94,0.1)', border: '1px solid var(--color-success)' }}>
                <div className="flex items-center gap-2">
                  <CheckCircle size={20} style={{ color: 'var(--color-success)' }} />
                  <span className="text-sm font-medium" style={{ color: 'var(--color-success)' }}>Training completed!</span>
                </div>
                {state.trainedModelPath && (
                  <button
                    onClick={applyModel}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium"
                    style={{ background: 'var(--color-accent)', color: 'white' }}
                  >
                    Apply Model
                  </button>
                )}
              </div>
            )}

            {state.trainingStatus === 'failed' && (
              <div className="p-3 rounded-lg flex items-center gap-2" style={{ background: 'rgba(220,38,38,0.1)', border: '1px solid var(--color-error)' }}>
                <AlertCircle size={20} style={{ color: 'var(--color-error)' }} />
                <span className="text-sm" style={{ color: 'var(--color-error)' }}>Training failed: {state.trainingMessage}</span>
              </div>
            )}
          </div>

          {/* Step 3: Manage existing models */}
          <div className="space-y-4 pt-4 border-t" style={{ borderColor: 'var(--color-border)' }}>
            <h3 className="text-sm font-medium flex items-center gap-2" style={{ color: 'var(--color-text)' }}>
              <span className="w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold" style={{ background: 'var(--color-bg-tertiary)', color: 'var(--color-text-tertiary)' }}>3</span>
              Existing Models
            </h3>

            <WakeWordModelList onSelect={(path) => {
              updateSettings({ wakeWordModelPath: path, wakeWordEngine: 'openwakeword' });
              onComplete?.(path);
            }} />
          </div>
        </div>
      </div>
    </div>
  );
}

// Sub-component for listing existing models
function WakeWordModelList({ onSelect }: { onSelect: (path: string) => void }) {
  const [models, setModels] = useState<Array<{ name: string; path: string; wake_word: string; size_mb: number }>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchModels();
  }, []);

  const fetchModels = async () => {
    try {
      const response = await fetch('/v1/wake-word/models', { headers: authHeaders() });
      const data = await response.json();
      setModels(data.models || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load models');
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (name: string) => {
    if (!confirm(`Delete model "${name}"?`)) return;
    try {
      await fetch(`/v1/wake-word/models/${name}`, { method: 'DELETE', headers: authHeaders() });
      fetchModels();
    } catch (err) {
      alert(err instanceof Error ? err.message : 'Delete failed');
    }
  };

  if (loading) {
    return <div className="text-center py-4" style={{ color: 'var(--color-text-tertiary)' }}>Loading models...</div>;
  }

  if (error) {
    return <div className="text-center py-4 text-sm" style={{ color: 'var(--color-error)' }}>Error: {error}</div>;
  }

  if (models.length === 0) {
    return <div className="text-center py-4 text-sm" style={{ color: 'var(--color-text-tertiary)' }}>No custom models trained yet</div>;
  }

  return (
    <div className="space-y-2">
      {models.map((model) => (
        <div
          key={model.name}
          className="flex items-center justify-between p-3 rounded-lg"
          style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}
        >
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: 'var(--color-accent-subtle)', color: 'var(--color-accent)' }}>
              <Mic size={20} />
            </div>
            <div>
              <p className="font-medium text-sm">{model.wake_word}</p>
              <p className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>
                {model.size_mb} MB • {model.path}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => onSelect(model.path)}
              className="px-3 py-1.5 rounded-lg text-xs font-medium"
              style={{ background: 'var(--color-accent)', color: 'white' }}
            >
              Use
            </button>
            <button
              onClick={() => handleDelete(model.name)}
              className="p-1.5 rounded hover:bg-white/5"
              style={{ color: 'var(--color-text-tertiary)' }}
            >
              <Trash2 size={14} />
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
