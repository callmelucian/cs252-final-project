import React, { useEffect, useRef, useState } from 'react';
import { BookmarkPlus, Check } from 'lucide-react';
import type { NotebookSummary } from '../types';

export interface AddToNotebookMenuProps {
  notebooks: NotebookSummary[];
  /** Notebooks that already hold this moment. */
  savedIn: Set<string>;
  onAdd: (notebookId: string) => Promise<void>;
  onCreateAndAdd: (name: string) => Promise<void>;
}

/** "Add to notebook" button with a small menu of notebooks and an inline "new notebook" form. */
export const AddToNotebookMenu: React.FC<AddToNotebookMenuProps> = ({
  notebooks,
  savedIn,
  onAdd,
  onCreateAndAdd,
}) => {
  const [open, setOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [busy, setBusy] = useState(false);
  // Open upwards unless the button is near the top of the window (the results list clips overflow).
  const [dropUp, setDropUp] = useState(true);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const run = async (action: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    try {
      await action();
      setOpen(false);
      setNewName('');
    } finally {
      setBusy(false);
    }
  };

  const savedCount = savedIn.size;

  return (
    <div className="add-notebook-root" ref={rootRef} onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        className={`add-notebook-btn ${savedCount > 0 ? 'is-saved' : ''}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={(e) => {
          setDropUp(e.currentTarget.getBoundingClientRect().top > 360);
          setOpen((v) => !v);
        }}
        title="Save this moment in a notebook"
      >
        {savedCount > 0 ? <Check size={14} aria-hidden="true" /> : <BookmarkPlus size={14} aria-hidden="true" />}
        <span>{savedCount > 0 ? `In ${savedCount} ${savedCount === 1 ? 'notebook' : 'notebooks'}` : 'Add to notebook'}</span>
      </button>

      {open && (
        <div className={`add-notebook-menu ${dropUp ? '' : 'is-below'}`} role="menu">
          <p className="add-notebook-menu-label">Save moment to</p>
          {notebooks.length === 0 && <p className="add-notebook-empty">No notebooks yet. Create one below.</p>}
          <div className="add-notebook-list">
            {notebooks.map((nb) => {
              const saved = savedIn.has(nb.id);
              return (
                <button
                  key={nb.id}
                  type="button"
                  role="menuitem"
                  className="add-notebook-option"
                  disabled={busy || saved}
                  onClick={() => run(() => onAdd(nb.id))}
                >
                  <span className="add-notebook-option-name">{nb.name}</span>
                  <span className="add-notebook-option-meta">
                    {saved ? (
                      <>
                        <Check size={12} aria-hidden="true" /> Saved
                      </>
                    ) : (
                      `${nb.itemCount} ${nb.itemCount === 1 ? 'moment' : 'moments'}`
                    )}
                  </span>
                </button>
              );
            })}
          </div>
          <form
            className="add-notebook-new"
            onSubmit={(e) => {
              e.preventDefault();
              const name = newName.trim();
              if (name) void run(() => onCreateAndAdd(name));
            }}
          >
            <input
              type="text"
              className="drawer-inline-input"
              placeholder="New notebook name"
              value={newName}
              maxLength={255}
              onChange={(e) => setNewName(e.target.value)}
            />
            <button type="submit" className="drawer-inline-save-btn" disabled={busy || !newName.trim()}>
              {busy ? 'Saving…' : 'Create & add'}
            </button>
          </form>
        </div>
      )}
    </div>
  );
};
