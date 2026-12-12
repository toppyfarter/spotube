import {
  ArrowLeft,
  Bell,
  CheckCircle2,
  FolderOpen,
  Radio,
  Settings,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { APP_ICON } from '../data/tracks';
import { PermissionState } from '../types';

interface PermissionGateProps {
  permissions: PermissionState;
  error: string | null;
  onOpenSettings: () => void;
  onContinue: () => void;
  onExit: () => void;
}

export function PermissionGate({
  permissions,
  error,
  onOpenSettings,
  onContinue,
  onExit,
}: PermissionGateProps) {
  return (
    <div className="flex flex-col justify-between h-full bg-[#13151B] text-slate-100 p-5 overflow-y-auto sv-scroll">
      <div className="pt-4 space-y-5">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-sky-500/15 border border-sky-400/25 flex items-center justify-center shrink-0">
            <ShieldAlert className="w-6 h-6 text-sky-400" />
          </div>
          <div>
            <h2 className="text-lg font-bold tracking-tight text-white">
              Permissions Required
            </h2>
            <p className="text-xs text-slate-400">Android Settings</p>
          </div>
        </div>

        <p className="text-sm leading-relaxed text-slate-300">
          StreamVault requires <span className="text-white font-medium">Music &amp; Audio</span> and{' '}
          <span className="text-white font-medium">Notifications</span> permissions to save tracks into{' '}
          <span className="font-mono text-xs text-sky-300">Music/StreamVault</span>. Allow them in
          Settings to continue, or the app will close.
        </p>

        {error && (
          <div className="rounded-2xl bg-rose-500/12 border border-rose-500/30 p-3.5 text-xs text-rose-200 flex items-start gap-2.5">
            <XCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <div className="space-y-2.5">
          <div className="rounded-2xl bg-[#1C1F27] border border-white/8 p-4 flex items-center gap-3.5">
            <div
              className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
                permissions.storage ? 'bg-emerald-500/15 text-emerald-400' : 'bg-rose-500/15 text-rose-400'
              }`}
            >
              <FolderOpen className="w-5 h-5" />
            </div>
            <div className="min-w-0 flex-1">
              <div className="text-sm font-semibold text-white">Music &amp; Audio</div>
              <div className="text-xs text-slate-400 truncate">Save tracks to Music/StreamVault</div>
            </div>
            <span
              className={`text-xs font-medium shrink-0 ${
                permissions.storage ? 'text-emerald-400' : 'text-rose-400'
              }`}
            >
              {permissions.storage ? 'Allowed' : 'Required'}
            </span>
          </div>

          <div className="rounded-2xl bg-[#1C1F27] border border-white/8 p-4 flex items-center gap-3.5">
            <div
              className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
                permissions.notifications ? 'bg-emerald-500/15 text-emerald-400' : 'bg-rose-500/15 text-rose-400'
              }`}
            >
              <Bell className="w-5 h-5" />
            </div>
            <div className="min-w-0 flex-1">
              <div className="text-sm font-semibold text-white">Notifications</div>
              <div className="text-xs text-slate-400 truncate">Download &amp; playback alerts</div>
            </div>
            <span
              className={`text-xs font-medium shrink-0 ${
                permissions.notifications ? 'text-emerald-400' : 'text-rose-400'
              }`}
            >
              {permissions.notifications ? 'Allowed' : 'Required'}
            </span>
          </div>
        </div>
      </div>

      <div className="pt-6 space-y-2.5">
        <button
          type="button"
          onClick={onOpenSettings}
          className="w-full min-h-[48px] rounded-2xl bg-[#78C6FF] hover:bg-[#8CD0FF] active:scale-[0.99] text-[#082032] font-semibold text-sm flex items-center justify-center gap-2 transition-all whitespace-nowrap cursor-pointer"
        >
          <Settings className="w-4 h-4" />
          Go to Settings
        </button>

        <button
          type="button"
          onClick={onContinue}
          className="w-full min-h-[46px] rounded-2xl bg-[#232732] hover:bg-[#2B303D] text-slate-100 font-medium text-sm flex items-center justify-center gap-2 border border-white/10 transition-colors whitespace-nowrap cursor-pointer"
        >
          <ShieldCheck className="w-4 h-4 text-sky-400" />
          Continue
        </button>

        <button
          type="button"
          onClick={onExit}
          className="w-full min-h-[46px] rounded-2xl bg-transparent hover:bg-rose-500/10 text-rose-400 font-medium text-sm flex items-center justify-center transition-colors whitespace-nowrap cursor-pointer"
        >
          Exit App
        </button>
      </div>
    </div>
  );
}

interface LauncherProps {
  reason: string;
  onOpenApp: () => void;
  onOpenSettings: () => void;
}

export function LauncherScreen({
  reason,
  onOpenApp,
  onOpenSettings,
}: LauncherProps) {
  return (
    <div className="flex flex-col justify-between h-full bg-gradient-to-b from-[#0E131E] via-[#131926] to-[#0D1017] text-white p-5">
      <div className="pt-4">
        <div className="rounded-3xl bg-white/6 backdrop-blur-md border border-white/10 p-4 space-y-2">
          <div className="flex items-center gap-2 text-rose-300 text-xs font-semibold">
            <XCircle className="w-4 h-4 shrink-0" />
            <span>StreamVault Closed</span>
          </div>
          <p className="text-xs leading-relaxed text-slate-300">{reason}</p>
        </div>
      </div>

      <div className="grid grid-cols-3 gap-4 my-auto py-8">
        <button
          type="button"
          onClick={onOpenApp}
          className="flex flex-col items-center gap-2 group cursor-pointer"
        >
          <div className="w-16 h-16 rounded-2xl overflow-hidden shadow-lg ring-1 ring-white/15 group-hover:scale-105 transition-transform bg-[#181B22]">
            <img
              src={APP_ICON}
              alt="StreamVault"
              referrerPolicy="no-referrer"
              className="w-full h-full object-cover"
            />
          </div>
          <span className="text-xs font-medium text-slate-200">StreamVault</span>
        </button>

        <button
          type="button"
          onClick={onOpenSettings}
          className="flex flex-col items-center gap-2 group cursor-pointer"
        >
          <div className="w-16 h-16 rounded-2xl bg-[#2B3344] border border-white/12 flex items-center justify-center shadow-lg group-hover:scale-105 transition-transform">
            <Settings className="w-7 h-7 text-sky-300" />
          </div>
          <span className="text-xs font-medium text-slate-200">Settings</span>
        </button>

        <div className="flex flex-col items-center gap-2 opacity-60">
          <div className="w-16 h-16 rounded-2xl bg-emerald-950/80 border border-emerald-500/20 flex items-center justify-center">
            <Radio className="w-7 h-7 text-emerald-400" />
          </div>
          <span className="text-xs text-slate-400">Music</span>
        </div>
      </div>

      <div className="space-y-2 pb-2">
        <button
          type="button"
          onClick={onOpenSettings}
          className="w-full min-h-[46px] rounded-2xl bg-white/12 hover:bg-white/18 text-white text-sm font-medium flex items-center justify-center gap-2 transition-colors whitespace-nowrap cursor-pointer"
        >
          <Settings className="w-4 h-4" />
          Open App Settings
        </button>
        <p className="text-[11px] text-center text-slate-400">
          Allow Music &amp; Audio and Notifications in Settings, then reopen StreamVault.
        </p>
      </div>
    </div>
  );
}

interface AppSettingsProps {
  permissions: PermissionState;
  onToggle: (key: keyof PermissionState) => void;
  onBack: () => void;
}

export function AppSettingsScreen({
  permissions,
  onToggle,
  onBack,
}: AppSettingsProps) {
  const ready = permissions.storage && permissions.notifications;

  return (
    <div className="flex flex-col h-full bg-[#121316] text-slate-100">
      <div className="flex items-center gap-3 px-4 py-3.5 border-b border-white/8 bg-[#17191E]">
        <button
          type="button"
          onClick={onBack}
          aria-label="Back"
          className="min-w-[44px] min-h-[44px] -ml-2 flex items-center justify-center rounded-full hover:bg-white/8 transition-colors cursor-pointer"
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <div className="min-w-0">
          <h2 className="text-base font-semibold truncate">App Info</h2>
          <p className="text-xs text-slate-400 truncate">Settings · Apps · StreamVault</p>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4 sv-scroll">
        <div className="flex items-center gap-3.5 pb-2">
          <img
            src={APP_ICON}
            alt="StreamVault"
            referrerPolicy="no-referrer"
            className="w-12 h-12 rounded-2xl object-cover ring-1 ring-white/10"
          />
          <div>
            <div className="text-base font-semibold text-white">StreamVault</div>
            <div className="text-xs font-mono text-slate-400">com.streamvault.app</div>
          </div>
        </div>

        <div className="text-xs font-medium text-sky-400 pt-1">Permissions</div>

        <div className="rounded-2xl bg-[#1C1E24] border border-white/8 divide-y divide-white/8">
          <button
            type="button"
            onClick={() => onToggle('storage')}
            className="w-full p-4 flex items-center justify-between gap-3 text-left hover:bg-white/4 transition-colors cursor-pointer"
          >
            <div className="min-w-0">
              <div className="text-sm font-medium text-white">Music and audio</div>
              <div className="text-xs text-slate-400">
                Save downloads directly to /Music/StreamVault
              </div>
            </div>
            <span
              className={`w-11 h-6 rounded-full p-0.5 transition-colors shrink-0 flex items-center ${
                permissions.storage ? 'bg-sky-400 justify-end' : 'bg-slate-600 justify-start'
              }`}
            >
              <span className="w-5 h-5 rounded-full bg-white shadow" />
            </span>
          </button>

          <button
            type="button"
            onClick={() => onToggle('notifications')}
            className="w-full p-4 flex items-center justify-between gap-3 text-left hover:bg-white/4 transition-colors cursor-pointer"
          >
            <div className="min-w-0">
              <div className="text-sm font-medium text-white">Notifications</div>
              <div className="text-xs text-slate-400">
                Download alerts &amp; Auto-Detector notifications
              </div>
            </div>
            <span
              className={`w-11 h-6 rounded-full p-0.5 transition-colors shrink-0 flex items-center ${
                permissions.notifications ? 'bg-sky-400 justify-end' : 'bg-slate-600 justify-start'
              }`}
            >
              <span className="w-5 h-5 rounded-full bg-white shadow" />
            </span>
          </button>

          <button
            type="button"
            onClick={() => onToggle('listener')}
            className="w-full p-4 flex items-center justify-between gap-3 text-left hover:bg-white/4 transition-colors cursor-pointer"
          >
            <div className="min-w-0">
              <div className="text-sm font-medium text-white">Notification access</div>
              <div className="text-xs text-slate-400">
                Detect active YouTube &amp; Spotify playback
              </div>
            </div>
            <span
              className={`w-11 h-6 rounded-full p-0.5 transition-colors shrink-0 flex items-center ${
                permissions.listener ? 'bg-sky-400 justify-end' : 'bg-slate-600 justify-start'
              }`}
            >
              <span className="w-5 h-5 rounded-full bg-white shadow" />
            </span>
          </button>
        </div>

        <div className="rounded-2xl bg-[#1C1E24] border border-white/8 p-4 flex items-center gap-3">
          {ready ? (
            <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
          ) : (
            <ShieldAlert className="w-5 h-5 text-amber-400 shrink-0" />
          )}
          <div className="text-xs text-slate-300 leading-relaxed">
            {ready
              ? 'Required permissions allowed. You can now return to StreamVault.'
              : 'Music & Audio and Notifications must both be enabled.'}
          </div>
        </div>
      </div>

      <div className="p-4 border-t border-white/8 bg-[#17191E]">
        <button
          type="button"
          onClick={onBack}
          className="w-full min-h-[48px] rounded-2xl bg-[#78C6FF] hover:bg-[#8CD0FF] text-[#082032] font-semibold text-sm flex items-center justify-center transition-colors whitespace-nowrap cursor-pointer"
        >
          Back to StreamVault
        </button>
      </div>
    </div>
  );
}
