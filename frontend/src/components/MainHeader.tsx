import React from 'react';
import { NotebookPen } from 'lucide-react';
import type { UserProfile } from '../types';
import brandIconSvg from '../assets/figma/brand-icon.svg';
import manageCorpusSvg from '../assets/figma/manage-corpus.svg';
import settingsSvg from '../assets/figma/settings.svg';

export interface MainHeaderProps {
  user?: UserProfile | null;
  onOpenManageCorpus: () => void;
  onOpenNotebooks?: () => void;
  onOpenSettings?: () => void;
}

export const MainHeader: React.FC<MainHeaderProps> = ({
  user = null,
  onOpenManageCorpus,
  onOpenNotebooks,
  onOpenSettings,
}) => {
  return (
    <header className="main-header" data-node-id="176:631" data-name="MainHeader">
      <div className="main-header-brand" data-node-id="176:632">
        <div className="brand-icon-box" data-node-id="176:634">
          <img src={brandIconSvg} width={14} height={14} alt="" />
        </div>
        <h1 className="brand-title" data-node-id="176:639">
          Lecture Segmentation
        </h1>
      </div>

      <div className="main-header-utilities" data-node-id="176:649">
        {user && (
          <button
            type="button"
            className="header-user-pill"
            title={`${user.name} (${user.role}) — Open Settings`}
            onClick={onOpenSettings}
          >
            <span className="header-user-avatar">{user.initials}</span>
            <span className="header-user-name">{user.name}</span>
            {user.role === 'admin' && <span className="role-pill is-admin">Admin</span>}
          </button>
        )}

        {onOpenNotebooks && (
          <button type="button" className="manage-corpus-btn" onClick={onOpenNotebooks}>
            <NotebookPen size={14} aria-hidden="true" />
            <span>Notebooks</span>
          </button>
        )}

        <button
          type="button"
          className="manage-corpus-btn"
          data-node-id="176:655"
          onClick={onOpenManageCorpus}
        >
          <img src={manageCorpusSvg} width={14} height={14} alt="" />
          <span>Manage Corpus</span>
        </button>

        <button
          type="button"
          className="header-settings-btn"
          data-node-id="176:662"
          title="Settings & Preferences"
          aria-label="Settings & Preferences"
          onClick={onOpenSettings}
        >
          <img src={settingsSvg} width={16} height={16} alt="" />
        </button>
      </div>
    </header>
  );
};
