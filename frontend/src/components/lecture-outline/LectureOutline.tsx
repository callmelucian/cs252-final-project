import { useState, type ReactNode } from 'react';
import { BookOpen, ChevronDown, Play } from 'lucide-react';
import { lectureOutlineApi, type BackendOutlineChapter, type BackendOutlineMoment } from '../../services/api';
import { IndexingProgressBar } from '../IndexingProgressBar';
import { useLectureOutline } from './useLectureOutline';
import './lecture-outline.css';

type ChapterDraft = { title: string; start: string };
type RenderSaveMoment = (moment: BackendOutlineMoment, chapterTitle: string) => ReactNode;

interface OutlineProps {
  videos: { id: string; title: string }[];
  videoId: string;
  focusTime?: number;
  canEdit?: boolean;
  onSelectVideo?: (videoId: string) => void;
  onClose: () => void;
  onJump: (time: number) => void;
  onToast: (message: string) => void;
  renderSaveMoment?: RenderSaveMoment;
}

function formatTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  return `${String(minutes).padStart(2, '0')}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;
}

export function OutlineToggle({ open, onClick }: { open: boolean; onClick: () => void }) {
  return (
    <button type="button" className="new-folder-btn outline-toggle" aria-expanded={open}
      aria-controls={open ? 'lecture-outline-panel' : undefined} onClick={onClick}>
      <BookOpen size={15} aria-hidden="true" /> Lecture outline
    </button>
  );
}

function ChapterRow({ chapter, open, onToggle, onJump, renderSaveMoment }: {
  chapter: BackendOutlineChapter; open: boolean; onToggle: () => void; onJump: (time: number) => void;
  renderSaveMoment?: RenderSaveMoment;
}) {
  return (
    <li className={`outline-chapter${open ? ' is-open' : ''}`}>
      <button type="button" className="outline-chapter-title" aria-expanded={open} onClick={onToggle}>
        <ChevronDown size={15} aria-hidden="true" />
        <span>{chapter.title}</span>
        <span className="outline-time">{formatTime(chapter.start)}–{formatTime(chapter.end)}</span>
      </button>
      {open && (
        <div className="outline-chapter-details">
          <button type="button" className="new-folder-btn outline-toggle" onClick={() => onJump(chapter.start)}>
            <Play size={14} aria-hidden="true" /> Watch from chapter start
          </button>
          {chapter.moments.length > 0 && (
            <>
              <h4>Key moments</h4>
              <ul className="outline-moments">
                {chapter.moments.map((moment, index) => (
                  <li key={`${moment.time}-${index}`}>
                    <button className="outline-moment-jump" type="button" onClick={() => onJump(moment.time)}>
                      <span className="outline-time">{formatTime(moment.time)}</span>
                      <span>{moment.text}</span>
                    </button>
                    {renderSaveMoment?.(moment, chapter.title)}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </li>
  );
}

type OutlineBodyProps = Pick<OutlineProps, 'videoId' | 'focusTime' | 'canEdit' | 'onJump' | 'onToast' | 'renderSaveMoment'>;

function OutlineBody({ videoId, focusTime, canEdit, onJump, onToast, renderSaveMoment }: OutlineBodyProps) {
  const { outline, setOutline, loadError, reload } = useLectureOutline(videoId);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [draft, setDraft] = useState<ChapterDraft[] | null>(null);
  const [saving, setSaving] = useState(false);
  const [editError, setEditError] = useState('');

  async function saveDraft() {
    if (!outline || !draft) return;
    const chapters = draft.map((chapter) => ({ title: chapter.title.trim(), start: Number(chapter.start) }));
    const duration = outline.chapters.at(-1)?.end ?? 0;
    if (chapters.some((chapter, index) => !chapter.title || !draft[index].start.trim()
        || !Number.isFinite(chapter.start) || chapter.start >= duration
        || (index > 0 && chapter.start <= chapters[index - 1].start))) {
      setEditError('Enter a title for each chapter and start times in increasing order within the video.');
      return;
    }
    setSaving(true);
    setEditError('');
    try {
      setOutline(await lectureOutlineApi.save(videoId, outline.version, chapters));
      setDraft(null);
      setExpanded(null);
      onToast('Lecture outline saved.');
    } catch {
      setEditError('Unable to save this outline. You can retry or reload the latest version.');
    } finally {
      setSaving(false);
    }
  }

  if (loadError || outline?.status === 'failed') {
    return <div className="outline-body" role="alert"><p>{loadError ? 'Could not load the lecture outline.' : outline?.message}</p>
      <button type="button" className="new-folder-btn" onClick={reload}>Retry</button></div>;
  }
  if (outline?.status === 'unavailable') {
    return <div className="outline-body" role="status"><p>{outline.message}</p></div>;
  }
  if (outline?.status !== 'ready') {
    const percent = outline?.progress ?? 0;
    return (
      <footer className="corpus-drawer-footer outline-progress">
        <div className="indexing-progress">
          <p role="status">{outline?.message ?? 'Preparing outline…'} <strong>{percent}%</strong></p>
          <IndexingProgressBar percent={percent} label="Building lecture outline" />
        </div>
      </footer>
    );
  }

  const hitChapter = outline.chapters.findIndex((chapter) => focusTime !== undefined && focusTime >= chapter.start && focusTime < chapter.end);
  const openChapter = expanded ?? Math.max(hitChapter, 0);
  const sourceLabel = outline.sources.includes('speech')
    ? outline.sources.includes('slide') ? 'Based on slides and transcript' : 'Based on transcript'
    : 'Based on slide text';

  return (
    <div className="outline-body">
      <div className="outline-actions">
        <span>{sourceLabel}</span>
        {canEdit && !draft && <button type="button" className="new-folder-btn" onClick={() => {
          setEditError('');
          setDraft(outline.chapters.map(({ title, start }) => ({ title, start: String(start) })));
        }}>Edit chapters</button>}
      </div>
      {draft ? (
        <form onSubmit={(event) => { event.preventDefault(); void saveDraft(); }}>
          <fieldset className="outline-edit" disabled={saving}>
            {draft.map((item, index) => (
              <div className="outline-edit-row" key={index}>
                <label>Title<input value={item.title} required maxLength={120} onChange={(event) =>
                  setDraft(draft.map((old, i) => i === index ? { ...old, title: event.target.value } : old))} /></label>
                <label>Start (seconds)<input type="number" min="0" step="any" value={item.start} required disabled={!index}
                  onChange={(event) => setDraft(draft.map((old, i) => i === index ? { ...old, start: event.target.value } : old))} /></label>
                {index > 0 && <button type="button" className="new-folder-btn" onClick={() =>
                  setDraft(draft.filter((_, i) => i !== index))}>Merge with previous</button>}
              </div>
            ))}
            {editError && <p role="alert">{editError}</p>}
            <div className="outline-actions">
              <button type="submit" className="new-folder-btn">{saving ? 'Saving…' : 'Save chapters'}</button>
              <button type="button" className="new-folder-btn" onClick={() => { setDraft(null); setEditError(''); }}>Cancel</button>
              {editError && <button type="button" className="new-folder-btn" onClick={() => { setDraft(null); setEditError(''); reload(); }}>Reload</button>}
            </div>
          </fieldset>
        </form>
      ) : (
        <ul className="outline-chapters">
          {outline.chapters.map((chapter, index) => (
            <ChapterRow key={chapter.start} chapter={chapter} open={openChapter === index}
              onToggle={() => setExpanded(openChapter === index ? -1 : index)} onJump={onJump}
              renderSaveMoment={renderSaveMoment} />
          ))}
        </ul>
      )}
    </div>
  );
}

export function LectureOutline({ videos, videoId, focusTime, canEdit, onSelectVideo, onClose, onJump, onToast, renderSaveMoment }: OutlineProps) {
  return (
    <aside id="lecture-outline-panel" className="corpus-drawer-panel outline-panel" aria-labelledby="lecture-outline-title"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && !(event.target as HTMLElement).closest('.add-notebook-root')) onClose();
      }}>
      <div className="corpus-drawer-header">
        <h3 id="lecture-outline-title" className="corpus-drawer-title">Lecture outline</h3>
        <button type="button" className="modal-close-btn" aria-label="Close lecture outline" onClick={onClose}>×</button>
      </div>
      {onSelectVideo && (videos.length > 1 || (!videoId && videos.length > 0)) && (
        <label className="outline-select">Lecture
          <select value={videoId} onChange={(event) => onSelectVideo(event.target.value)}>
            <option value="">Choose a lecture</option>
            {videos.map((video) => <option key={video.id} value={video.id}>{video.title}</option>)}
          </select>
        </label>
      )}
      {videoId ? (
        <OutlineBody key={`${videoId}:${focusTime ?? ''}`} videoId={videoId} focusTime={focusTime}
          canEdit={canEdit} onJump={onJump} onToast={onToast} renderSaveMoment={renderSaveMoment} />
      ) : <p className="outline-body">{videos.length ? 'Choose a lecture to view its outline.' : 'Upload a lecture to get started.'}</p>}
    </aside>
  );
}
