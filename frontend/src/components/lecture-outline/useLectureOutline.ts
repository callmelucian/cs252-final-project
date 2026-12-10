import { useEffect, useState } from 'react';
import { lectureOutlineApi, type BackendOutlineState } from '../../services/api';

export function useLectureOutline(videoId: string) {
  const [outline, setOutline] = useState<BackendOutlineState | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    setOutline(null);
    setLoadError(false);

    async function refresh(start: boolean) {
      try {
        const { signal } = controller;
        const state = start
          ? await lectureOutlineApi.start(videoId, signal)
          : await lectureOutlineApi.read(videoId, signal);
        if (signal.aborted) return;
        setOutline(state);
        if (['idle', 'waiting', 'queued', 'running'].includes(state.status)) {
          // A click during ingestion can wait for the complete source without
          // asking the outline worker to process partial results.
          timer = window.setTimeout(() => void refresh(state.status === 'idle'), state.status === 'waiting' ? 1500 : 500);
        }
      } catch {
        if (!controller.signal.aborted) setLoadError(true);
      }
    }

    void refresh(true);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [videoId, attempt]);

  return { outline, setOutline, loadError, reload: () => setAttempt((count) => count + 1) };
}
