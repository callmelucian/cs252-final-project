import React from 'react';
import signinIconSvg from '../assets/figma/signin-icon.svg';

export interface AuthGateModalProps {
  isOpen: boolean;
  onGoToLogin: () => void;
  onExplorePreview: () => void;
}

export const AuthGateModal: React.FC<AuthGateModalProps> = ({
  isOpen,
  onGoToLogin,
  onExplorePreview,
}) => {
  if (!isOpen) return null;

  return (
    <div
      className="modal-backdrop auth-gate-backdrop"
      data-node-id="204:338"
      data-name="Dialog - AuthGate"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-gate-title"
    >
      <div className="auth-gate-card" data-node-id="204:339">
        <h2 id="auth-gate-title" className="auth-gate-title" data-node-id="204:342">
          Sign in to access workspace
        </h2>

        <p className="auth-gate-description" data-node-id="204:344">
          You are currently viewing in read-only preview mode. Please sign in with your
          institutional credentials to search, segment, or manage corpus recordings.
        </p>

        <button
          type="button"
          className="auth-gate-signin-btn"
          data-node-id="204:345"
          onClick={onGoToLogin}
        >
          <img src={signinIconSvg} width={16} height={16} alt="" />
          <span>Sign In to Workspace</span>
        </button>

        <div className="auth-gate-divider-row" data-node-id="204:353">
          <button
            type="button"
            className="auth-gate-preview-link"
            data-node-id="204:354"
            onClick={onExplorePreview}
          >
            Explore demo corpus in preview mode
          </button>
        </div>
      </div>
    </div>
  );
};
