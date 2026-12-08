import React, { useState } from 'react';
import { Eye } from 'lucide-react';
import type { UserProfile } from '../types';
import { authService } from '../services/auth';
import loginBrandSvg from '../assets/figma/login-brand.svg';
import loginAtSvg from '../assets/figma/login-at.svg';
import loginLockSvg from '../assets/figma/login-lock.svg';
import loginEyeOffSvg from '../assets/figma/login-eye-off.svg';
import loginArrowRightSvg from '../assets/figma/login-arrow-right.svg';
import checkboxCheckSvg from '../assets/figma/checkbox-check.svg';

export interface LoginPageProps {
  allowRegistration?: boolean;
  initialMode?: 'login' | 'register';
  onLoginSuccess: (user: UserProfile) => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({
  allowRegistration = true,
  initialMode = 'login',
  onLoginSuccess,
}) => {
  const [mode, setMode] = useState<'login' | 'register'>(
    allowRegistration && initialMode === 'register' ? 'register' : 'login'
  );
  const [identifier, setIdentifier] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberSession, setRememberSession] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const isRegister = allowRegistration && mode === 'register';

  const switchMode = (nextMode: 'login' | 'register') => {
    setMode(nextMode);
    setErrorMessage(null);
    setConfirmPassword('');
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSubmitting) return;
    setErrorMessage(null);

    if (isRegister && password !== confirmPassword) {
      setErrorMessage('Passwords do not match.');
      return;
    }

    setIsSubmitting(true);
    try {
      const user = isRegister
        ? await authService.registerAccount(identifier, password, displayName, rememberSession)
        : await authService.loginWithPassword(identifier, password, rememberSession);
      onLoginSuccess(user);
    } catch (err) {
      setErrorMessage(
        err instanceof Error
          ? err.message
          : isRegister
          ? 'Unable to create account.'
          : 'Unable to sign in.'
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="login-page-shell" data-node-id="201:282" data-name="Html → Body">
      <main className="login-main-container" data-node-id="201:283">
        <div className="login-panel-card" data-node-id="201:285">
          {/* Brand Header */}
          <div className="login-brand-header" data-node-id="201:287">
            <div className="login-brand-icon-box" data-node-id="201:288">
              <img src={loginBrandSvg} width={22} height={22} alt="" />
            </div>

            <div className="login-brand-titles">
              <h1 className="login-title" data-node-id="201:294">
                Lecture Segmentation Tool
              </h1>
              <p className="login-subtitle" data-node-id="201:296">
                CORPUS SEGMENTATION &amp; SEMANTIC VIDEO RETRIEVAL
                <br />
                ARCHITECTURE
              </p>
            </div>
          </div>

          {/* Horizontal Divider */}
          <div className="login-divider" data-node-id="201:299" />

          {allowRegistration && (
            <div className="login-mode-tabs" role="tablist" aria-label="Authentication mode">
              <button
                type="button"
                role="tab"
                aria-selected={!isRegister}
                className={`login-mode-tab ${!isRegister ? 'is-active' : ''}`}
                onClick={() => switchMode('login')}
              >
                Sign In
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={isRegister}
                className={`login-mode-tab ${isRegister ? 'is-active' : ''}`}
                onClick={() => switchMode('register')}
              >
                Create Account
              </button>
            </div>
          )}

          {/* Password Auth Form */}
          <form className="login-form" data-node-id="201:303" onSubmit={handleSubmit}>
            <div className="login-field-group" data-node-id="201:304">
              <label htmlFor="login-identifier" className="login-field-label">
                {isRegister ? 'Username or Institutional Email' : 'Username / Institutional Email'}
              </label>
              <div className="login-input-wrap">
                <img
                  src={loginAtSvg}
                  width={15}
                  height={15}
                  className="login-input-icon-left"
                  alt=""
                />
                <input
                  id="login-identifier"
                  type="text"
                  className="login-text-input"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder={isRegister ? 'e.g. alice or alice@university.edu' : 'admin or you@university.edu'}
                  autoComplete="username"
                  required
                />
              </div>
            </div>

            {isRegister && (
              <div className="login-field-group">
                <label htmlFor="login-display-name" className="login-field-label">
                  Display Name (optional)
                </label>
                <div className="login-input-wrap">
                  <input
                    id="login-display-name"
                    type="text"
                    className="login-text-input login-text-input-plain"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="e.g. Alice Chen"
                    autoComplete="name"
                  />
                </div>
              </div>
            )}

            <div className="login-field-group" data-node-id="201:312">
              <label htmlFor="login-password" className="login-field-label">
                Password {isRegister ? '(minimum 8 characters)' : ''}
              </label>
              <div className="login-input-wrap">
                <img
                  src={loginLockSvg}
                  width={12}
                  height={16}
                  className="login-input-icon-left login-lock-icon"
                  alt=""
                />
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  className="login-text-input login-password-input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={isRegister ? 'Choose a password (min 8 chars)' : 'Enter your password'}
                  autoComplete={isRegister ? 'new-password' : 'current-password'}
                  minLength={isRegister ? 8 : 1}
                  required
                />
                <button
                  type="button"
                  className="login-toggle-password-btn"
                  data-node-id="201:321"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  onClick={() => setShowPassword((prev) => !prev)}
                >
                  {showPassword ? (
                    <Eye size={16} color="#d4d4d8" />
                  ) : (
                    <img src={loginEyeOffSvg} width={17} height={15} alt="" />
                  )}
                </button>
              </div>
            </div>

            {isRegister && (
              <div className="login-field-group">
                <label htmlFor="login-confirm-password" className="login-field-label">
                  Confirm Password
                </label>
                <div className="login-input-wrap">
                  <img
                    src={loginLockSvg}
                    width={12}
                    height={16}
                    className="login-input-icon-left login-lock-icon"
                    alt=""
                  />
                  <input
                    id="login-confirm-password"
                    type={showPassword ? 'text' : 'password'}
                    className="login-text-input login-password-input"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter your password"
                    autoComplete="new-password"
                    minLength={8}
                    required
                  />
                </div>
              </div>
            )}

            <label className="login-remember-row" data-node-id="201:324">
              <button
                type="button"
                role="checkbox"
                aria-checked={rememberSession}
                className={`login-remember-checkbox ${rememberSession ? 'is-checked' : ''}`}
                onClick={() => setRememberSession((prev) => !prev)}
              >
                {rememberSession && <img src={checkboxCheckSvg} width={14} height={14} alt="" />}
              </button>
              <span className="login-remember-label">Remember session for 30 days</span>
            </label>

            {errorMessage && (
              <p className="login-error-banner" role="alert">
                {errorMessage}
              </p>
            )}

            <button
              type="submit"
              className="login-submit-btn"
              data-node-id="201:328"
              disabled={isSubmitting}
            >
              <span>
                {isSubmitting
                  ? isRegister
                    ? 'Creating Account…'
                    : 'Signing In…'
                  : isRegister
                  ? 'Create Account & Sign In'
                  : 'Sign In to Workspace'}
              </span>
              <img src={loginArrowRightSvg} width={12} height={12} alt="" />
            </button>
          </form>
        </div>
      </main>
    </div>
  );
};
