import React from 'react';
import { NotebookPen } from 'lucide-react';
import brandIconSvg from '../assets/figma/brand-icon.svg';
import manageCorpusSvg from '../assets/figma/manage-corpus.svg';
import settingsSvg from '../assets/figma/settings.svg';

export interface MainHeaderProps {
  isAuthenticated?: boolean;
  onOpenManageCorpus: () => void;
  onOpenNotebooks?: () => void;
  onOpenSettings?: () => void;
  onGoToLogin?: () => void;
}

export const MainHeader: React.FC<MainHeaderProps> = ({
  isAuthenticated = true,
  onOpenManageCorpus,
  onOpenNotebooks,
  onOpenSettings,
  onGoToLogin,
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
        {!isAuthenticated && onGoToLogin && (
          <button
            type="button"
            className="header-signin-pill"
            onClick={onGoToLogin}
          >
            Sign In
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
