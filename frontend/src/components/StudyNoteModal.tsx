import React, { useEffect } from 'react';
import { Download, Sparkles } from 'lucide-react';
import type { StudyNote } from '../types';
import { MarkdownView } from './MarkdownView';

export interface StudyNoteModalProps {
  note: StudyNote | null;
  isGenerating: boolean;
  onRegenerate: (note: StudyNote) => void;
  onClose: () => void;
}

export function studyNoteFilename(notebookName: string): string {
  const slug = notebookName
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return `${slug || 'notebook'}-study-note.md`;
}

export function downloadStudyNote(note: StudyNote): void {
  const blob = new Blob([note.markdown], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = studyNoteFilename(note.notebookName);
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function formatDate(iso: string): string {
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`);
  return isNaN(d.getTime()) ? '' : d.toLocaleString();
}

export const StudyNoteModal: React.FC<StudyNoteModalProps> = ({ note, isGenerating, onRegenerate, onClose }) => {
  useEffect(() => {
    if (!note) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [note, onClose]);

  if (!note) return null;

  return (
    <div
      className="modal-backdrop study-note-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="study-note-title"
      onClick={onClose}
    >
      <div className="upload-modal-card study-note-card" onClick={(e) => e.stopPropagation()}>
        <div className="upload-modal-header">
          <div className="study-note-header-text">
            <h3 id="study-note-title" className="upload-modal-title">
              Study note — {note.notebookName}
            </h3>
            <p className="study-note-meta">
              {note.aiGenerated ? `AI-generated with ${note.engine}` : 'Outline (no AI)'} • from {note.itemCount}{' '}
              {note.itemCount === 1 ? 'moment' : 'moments'} • {formatDate(note.generatedAt)}
            </p>
          </div>
          <button type="button" className="modal-close-btn" aria-label="Close study note" onClick={onClose}>
            ×
          </button>
        </div>

        {note.warning && (
          <p className="study-note-warning" role="status">
            ⚠️ {note.warning}
          </p>
        )}

        <div className="study-note-body">
          <MarkdownView markdown={note.markdown} />
        </div>

        <div className="upload-modal-footer study-note-footer">
          <p className="study-note-disclaimer">
            {note.aiGenerated
              ? 'AI-written from the lecture transcripts and slides; check important details against the lecture.'
              : ''}
          </p>
          <div className="study-note-footer-actions">
            <button
              type="button"
              className="drawer-action-btn study-note-regenerate-btn"
              disabled={isGenerating}
              onClick={() => onRegenerate(note)}
              title="Sends one request to the AI model"
            >
              <Sparkles size={13} aria-hidden="true" />
              <span>{isGenerating ? 'Writing…' : 'Regenerate'}</span>
            </button>
            <button type="button" className="modal-primary-btn study-note-download-btn" onClick={() => downloadStudyNote(note)}>
              <Download size={14} aria-hidden="true" />
              <span>Download .md</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
