import React, { useEffect, useState } from 'react';
import { ArrowLeft, FileText, Sparkles } from 'lucide-react';
import type { NotebookDetail, NotebookMoment, NotebookSummary } from '../types';

export interface NotebooksDrawerProps {
  isOpen: boolean;
  notebooks: NotebookSummary[];
  /** Notebook shown in detail (kept by the parent so it survives opening a video). */
  openNotebookId: string | null;
  onOpenNotebook: (notebookId: string | null) => void;
  /** Loads a notebook with its moments; bump `refreshToken` to reload the open one. */
  loadNotebook: (notebookId: string) => Promise<NotebookDetail>;
  refreshToken: number;
  generatingIds: Set<string>;
  onCreateNotebook: (name: string) => Promise<void>;
  onRenameNotebook: (notebookId: string, name: string) => Promise<void>;
  onDeleteNotebook: (notebookId: string) => Promise<void>;
  onRemoveMoment: (moment: NotebookMoment) => Promise<void>;
  onOpenMoment: (moment: NotebookMoment, all: NotebookMoment[]) => void;
  onCreateStudyNote: (notebook: NotebookSummary) => void;
  onViewStudyNote: (notebook: NotebookSummary) => void;
  onClose: () => void;
}

function formatTime(totalSecs: number): string {
  const safe = Math.max(0, Math.floor(totalSecs));
  const h = Math.floor(safe / 3600);
  const m = Math.floor((safe % 3600) / 60);
  const s = safe % 60;
  const mm = m.toString().padStart(2, '0');
  const ss = s.toString().padStart(2, '0');
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

function formatDate(iso?: string): string {
  if (!iso) return '';
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`);
  return isNaN(d.getTime()) ? '' : d.toLocaleString();
}

export const NotebooksDrawer: React.FC<NotebooksDrawerProps> = ({
  isOpen,
  notebooks,
  openNotebookId,
  onOpenNotebook,
  loadNotebook,
  refreshToken,
  generatingIds,
  onCreateNotebook,
  onRenameNotebook,
  onDeleteNotebook,
  onRemoveMoment,
  onOpenMoment,
  onCreateStudyNote,
  onViewStudyNote,
  onClose,
}) => {
  const [isCreating, setIsCreating] = useState(false);
  const [newName, setNewName] = useState('');
  const [busy, setBusy] = useState(false);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');

  const [detail, setDetail] = useState<NotebookDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!isOpen || !openNotebookId) {
      setDetail(null);
      setDetailError(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setDetailError(null);
    loadNotebook(openNotebookId)
      .then((d) => {
        if (!cancelled) setDetail(d);
      })
      .catch(() => {
        if (!cancelled) setDetailError('Could not load this notebook.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // loadNotebook is recreated on every parent render; refreshToken drives reloads.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, openNotebookId, refreshToken]);

  if (!isOpen) return null;

  const summary = openNotebookId ? notebooks.find((n) => n.id === openNotebookId) : undefined;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = newName.trim();
    if (!name || busy) return;
    setBusy(true);
    try {
      await onCreateNotebook(name);
      setNewName('');
      setIsCreating(false);
    } finally {
      setBusy(false);
    }
  };

  const renderList = () => (
    <div className="corpus-drawer-list">
      {notebooks.length === 0 && (
        <div className="notebook-empty-state">
          <p className="drawer-folder-name">No notebooks yet</p>
          <p className="drawer-folder-meta">
            Create a notebook, then use “Add to notebook” on search results to collect lecture moments.
          </p>
        </div>
      )}
      {notebooks.map((nb) => {
        const isRenaming = renamingId === nb.id;
        return (
          <div key={nb.id} className="drawer-folder-card notebook-card">
            <div className="drawer-folder-top">
              <div className="drawer-folder-info">
                {isRenaming ? (
                  <form
                    className="drawer-rename-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const name = renameValue.trim();
                      if (name && name !== nb.name) void onRenameNotebook(nb.id, name);
                      setRenamingId(null);
                    }}
                  >
                    <input
                      type="text"
                      className="drawer-inline-input"
                      value={renameValue}
                      maxLength={255}
                      onChange={(e) => setRenameValue(e.target.value)}
                      autoFocus
                    />
                    <button type="submit" className="drawer-inline-save-btn">
                      Save
                    </button>
                  </form>
                ) : (
                  <button type="button" className="notebook-open-link" onClick={() => onOpenNotebook(nb.id)}>
                    {nb.name}
                  </button>
                )}
                <p className="drawer-folder-meta">
                  {nb.itemCount} {nb.itemCount === 1 ? 'moment' : 'moments'}
                  {nb.studyNote ? ' • study note ready' : ''}
                </p>
              </div>
              {generatingIds.has(nb.id) ? (
                <span className="drawer-status-pill is-partial">Writing note…</span>
              ) : nb.studyNote ? (
                <span className="drawer-status-pill">{nb.studyNote.aiGenerated ? 'AI note' : 'Outline'}</span>
              ) : null}
            </div>
            <div className="drawer-folder-actions">
              <div className="drawer-folder-actions-left">
                <button type="button" className="drawer-action-btn" onClick={() => onOpenNotebook(nb.id)}>
                  Open
                </button>
                <button
                  type="button"
                  className="drawer-action-btn"
                  onClick={() => {
                    setRenamingId(nb.id);
                    setRenameValue(nb.name);
                  }}
                >
                  Rename
                </button>
                {nb.studyNote && (
                  <button type="button" className="drawer-action-btn" onClick={() => onViewStudyNote(nb)}>
                    View study note
                  </button>
                )}
              </div>
              <button
                type="button"
                className="drawer-action-btn drawer-delete-btn"
                onClick={() => void onDeleteNotebook(nb.id)}
              >
                Delete
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );

  const renderDetail = () => {
    const nb = summary;
    const items = detail?.items ?? [];
    const generating = nb ? generatingIds.has(nb.id) : false;
    return (
      <>
        <div className="notebook-detail-head">
          <button type="button" className="notebook-back-btn" onClick={() => onOpenNotebook(null)}>
            <ArrowLeft size={14} aria-hidden="true" />
            <span>All notebooks</span>
          </button>
          <h4 className="notebook-detail-title">{nb?.name ?? detail?.name ?? 'Notebook'}</h4>
          <p className="drawer-folder-meta">
            {items.length} {items.length === 1 ? 'moment' : 'moments'}
            {nb?.studyNote
              ? ` • note from ${nb.studyNote.itemCount} ${nb.studyNote.itemCount === 1 ? 'moment' : 'moments'}, ${formatDate(nb.studyNote.generatedAt)}`
              : ''}
          </p>
          <div className="notebook-note-actions">
            <button
              type="button"
              className="modal-primary-btn notebook-generate-btn"
              disabled={!nb || items.length === 0 || generating}
              onClick={() => nb && onCreateStudyNote(nb)}
              title="Sends one request to the AI model"
            >
              <Sparkles size={14} aria-hidden="true" />
              <span>{generating ? 'Writing study note…' : nb?.studyNote ? 'Regenerate study note' : 'Create study note'}</span>
            </button>
            {nb?.studyNote && (
              <button
                type="button"
                className="drawer-action-btn notebook-view-note-btn"
                onClick={() => onViewStudyNote(nb)}
              >
                <FileText size={13} aria-hidden="true" />
                <span>View study note</span>
              </button>
            )}
          </div>
          {nb?.studyNote && detail && items.length !== nb.studyNote.itemCount && (
            <p className="notebook-stale-hint">The moments changed since the note was written.</p>
          )}
        </div>

        <div className="corpus-drawer-list">
          {loading && !detail && <p className="drawer-folder-meta">Loading moments…</p>}
          {detailError && <p className="notebook-error">{detailError}</p>}
          {detail && items.length === 0 && (
            <div className="notebook-empty-state">
              <p className="drawer-folder-name">This notebook is empty</p>
              <p className="drawer-folder-meta">Search your lectures and click “Add to notebook” on a result.</p>
            </div>
          )}
          {items.map((m) => (
            <div key={m.id} className="notebook-moment-card">
              <button
                type="button"
                className="notebook-moment-thumb"
                onClick={() => onOpenMoment(m, items)}
                title={`Open ${m.videoTitle} at ${formatTime(m.timestamp)}`}
              >
                {m.thumbnailUrl ? (
                  <img
                    src={m.thumbnailUrl}
                    alt=""
                    onError={(e) => {
                      e.currentTarget.style.display = 'none';
                    }}
                  />
                ) : null}
                <span className="notebook-moment-time">{formatTime(m.timestamp)}</span>
              </button>
              <div className="notebook-moment-body">
                <p className="notebook-moment-title">{m.videoTitle}</p>
                <p className="drawer-folder-meta">
                  {formatTime(m.timestamp)}–{formatTime(m.endTimestamp)}
                  {m.query ? ` • from “${m.query}”` : ''}
                </p>
                {(m.slideSnippet || m.speechSnippet || m.reason) && (
                  <p className="notebook-moment-snippet">{m.slideSnippet || m.speechSnippet || m.reason}</p>
                )}
                <div className="notebook-moment-actions">
                  <button type="button" className="drawer-action-btn" onClick={() => onOpenMoment(m, items)}>
                    Jump to {formatTime(m.timestamp)}
                  </button>
                  <button
                    type="button"
                    className="drawer-action-btn drawer-delete-btn"
                    onClick={() => void onRemoveMoment(m)}
                  >
                    Remove
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </>
    );
  };

  return (
    <div
      className="drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="notebooks-drawer-title"
      onClick={onClose}
    >
      <div className="corpus-drawer-panel notebooks-drawer-panel" onClick={(e) => e.stopPropagation()}>
        <div className="corpus-drawer-header">
          <h3 id="notebooks-drawer-title" className="corpus-drawer-title">
            Notebooks
          </h3>
          <div className="corpus-drawer-header-actions">
            {!openNotebookId && (
              <button type="button" className="new-folder-btn" onClick={() => setIsCreating((v) => !v)}>
                + New Notebook
              </button>
            )}
            <button type="button" className="modal-close-btn" aria-label="Close notebooks" onClick={onClose}>
              ×
            </button>
          </div>
        </div>

        {isCreating && !openNotebookId && (
          <form className="new-folder-inline-form" onSubmit={handleCreate}>
            <input
              type="text"
              className="drawer-inline-input"
              placeholder="e.g. Midterm review — CNNs"
              value={newName}
              maxLength={255}
              onChange={(e) => setNewName(e.target.value)}
              autoFocus
            />
            <button type="submit" className="drawer-inline-save-btn" disabled={!newName.trim() || busy}>
              {busy ? 'Creating…' : 'Create'}
            </button>
            <button
              type="button"
              className="drawer-inline-cancel-btn"
              onClick={() => {
                setIsCreating(false);
                setNewName('');
              }}
            >
              Cancel
            </button>
          </form>
        )}

        {openNotebookId ? renderDetail() : renderList()}

        <div className="corpus-drawer-footer">
          <button type="button" className="modal-primary-btn" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
