import {
  Bell,
  Code2,
  Download,
  FolderOpen,
  Play,
  RotateCcw,
  ShieldAlert,
  Smartphone,
  Wifi,
  X,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { CodeViewer } from './components/CodeViewer';
import { MobileApp } from './components/MobileApp';
import {
  AppSettingsScreen,
  LauncherScreen,
  PermissionGate,
} from './components/SystemScreens';
import { APP_ICON, MEDIA_SAMPLES } from './data/tracks';
import {
  AppConfig,
  HistoryItem,
  MediaAlert,
  PermissionState,
  SourceFile,
} from './types';

type Screen = 'app' | 'settings' | 'closed';
type ViewTab = 'app' | 'code';

const DEFAULT_CONFIG: AppConfig = {
  theme: 'dark',
  downloadDir: '/storage/emulated/0/Music/StreamVault',
  tier: 'default',
  autoDetect: false,
  mode: 'audio',
  videoFormat: 'mp4',
  audioFormat: 'mp3',
  searchStyle: 'strict',
};

const CONFIG_KEY = 'sv_config';
const PERMS_KEY = 'sv_perms';
const HISTORY_KEY = 'sv_history';

export default function App() {
  const [config, setConfig] = useState<AppConfig>(() => {
    try {
      const raw = localStorage.getItem(CONFIG_KEY);
      if (raw) return { ...DEFAULT_CONFIG, ...JSON.parse(raw) };
    } catch {
      // ignore
    }
    return DEFAULT_CONFIG;
  });

  const [permissions, setPermissions] = useState<PermissionState>(() => {
    try {
      const raw = localStorage.getItem(PERMS_KEY);
      if (raw) return JSON.parse(raw) as PermissionState;
    } catch {
      // ignore
    }
    return {
      storage: false,
      notifications: false,
      listener: false,
    };
  });

  const [history, setHistory] = useState<HistoryItem[]>(() => {
    try {
      const raw = localStorage.getItem(HISTORY_KEY);
      if (raw) return JSON.parse(raw) as HistoryItem[];
    } catch {
      // ignore
    }
    return [];
  });

  const [screen, setScreen] = useState<Screen>('app');
  const [closeReason, setCloseReason] = useState<string>('');
  const [gateError, setGateError] = useState<string | null>(null);
  const [alert, setAlert] = useState<MediaAlert | null>(null);
  const [confirmItem, setConfirmItem] = useState<MediaAlert | null>(null);
  const [view, setView] = useState<ViewTab>('app');
  const [files, setFiles] = useState<SourceFile[]>([]);
  const [loadingFiles, setLoadingFiles] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

  const hasPermissions = permissions.storage && permissions.notifications;

  useEffect(() => {
    localStorage.setItem(CONFIG_KEY, JSON.stringify(config));
    if (config.theme === 'dark') {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
  }, [config]);

  useEffect(() => {
    localStorage.setItem(PERMS_KEY, JSON.stringify(permissions));
    if (!permissions.notifications && config.autoDetect) {
      setConfig((prev) => ({ ...prev, autoDetect: false }));
    }
  }, [permissions, config.autoDetect]);

  useEffect(() => {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(history));
  }, [history]);

  useEffect(() => {
    fetch('/api/files')
      .then((r) => r.json())
      .then((d) => setFiles(d.files || []))
      .catch(() => setFiles([]))
      .finally(() => setLoadingFiles(false));
  }, []);

  const updateConfig = (patch: Partial<AppConfig>) => {
    setConfig((prev) => ({ ...prev, ...patch }));
  };

  const closeApp = (reason: string) => {
    setCloseReason(reason);
    setScreen('closed');
    setGateError(null);
  };

  const togglePermission = (key: keyof PermissionState) => {
    setPermissions((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const triggerAlert = (sampleId: string) => {
    const sample = MEDIA_SAMPLES.find((s) => s.id === sampleId);
    if (!sample) return;

    if (!hasPermissions) {
      setNotice('Allow Music Storage and Notifications in Settings first.');
      return;
    }

    if (!config.autoDetect) {
      setNotice('Auto-Detector is disabled by default. Turn it on in Settings first.');
      return;
    }

    if (!permissions.notifications) {
      setNotice('Turn on Notifications in Settings to use Auto-Detector.');
      return;
    }

    setNotice(null);
    setAlert({
      id: `${Date.now()}`,
      appPackage: sample.appPackage,
      appName: sample.appName,
      source: sample.source,
      isPlaylist: sample.isPlaylist,
      preview: sample.preview,
      detectedAt: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    });
  };

  const openFromAlert = () => {
    if (!alert) return;
    setConfirmItem(alert);
    setAlert(null);
    setScreen('app');
  };

  const resetPermissions = () => {
    setPermissions({
      storage: false,
      notifications: false,
      listener: false,
    });
    setConfig((prev) => ({ ...prev, autoDetect: false }));
    setAlert(null);
    setConfirmItem(null);
    setScreen('app');
    setGateError(null);
    setNotice(null);
  };

  const phone = (
    <div className="relative w-full h-full flex flex-col bg-[#0D0F14] text-white overflow-hidden">
      <div className="h-7 px-5 flex items-center justify-between text-[11px] font-medium text-slate-200 bg-[#17191E] shrink-0">
        <span className="tabular-nums">20:33</span>
        <div className="flex items-center gap-2">
          {config.autoDetect && permissions.notifications && (
            <Bell className="w-3 h-3 text-sky-400" />
          )}
          <Wifi className="w-3 h-3" />
          <span className="tabular-nums">94%</span>
        </div>
      </div>

      {alert && (
        <div className="absolute top-8 left-2.5 right-2.5 z-50">
          <div className="rounded-2xl bg-[#222733] border border-sky-400/35 shadow-2xl p-3 flex items-start gap-3">
            <button
              type="button"
              onClick={openFromAlert}
              className="flex items-start gap-3 flex-1 min-w-0 text-left cursor-pointer"
            >
              <img
                src={APP_ICON}
                alt="StreamVault"
                referrerPolicy="no-referrer"
                className="w-9 h-9 rounded-xl object-cover shrink-0 mt-0.5"
              />
              <div className="min-w-0 flex-1">
                <div className="text-[11px] font-medium text-sky-300 truncate">
                  StreamVault · {alert.appName} {alert.isPlaylist ? 'Playlist' : 'Song'}
                </div>
                <div className="text-xs font-semibold text-white truncate">
                  {alert.preview.title}
                </div>
                <div className="text-[11px] text-slate-300 truncate">
                  Tap to confirm download to Music/StreamVault
                </div>
              </div>
            </button>
            <button
              type="button"
              onClick={() => setAlert(null)}
              aria-label="Dismiss"
              className="min-w-[32px] min-h-[32px] flex items-center justify-center rounded-full hover:bg-white/10 text-slate-400 cursor-pointer shrink-0"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}

      <div className="flex-1 min-h-0 relative">
        {screen === 'settings' && (
          <AppSettingsScreen
            permissions={permissions}
            onToggle={togglePermission}
            onBack={() => {
              setScreen('app');
              setGateError(null);
            }}
          />
        )}

        {screen === 'closed' && (
          <LauncherScreen
            reason={closeReason}
            onOpenApp={() => {
              setScreen('app');
              setGateError(null);
            }}
            onOpenSettings={() => setScreen('settings')}
          />
        )}

        {screen === 'app' && !hasPermissions && (
          <PermissionGate
            permissions={permissions}
            error={gateError}
            onOpenSettings={() => setScreen('settings')}
            onContinue={() => {
              if (!hasPermissions) {
                closeApp(
                  'StreamVault closed because Music & Audio or Notifications permissions are still off in Settings.',
                );
              }
            }}
            onExit={() =>
              closeApp(
                'Required permissions were declined. Allow Music & Audio and Notifications in Settings to open StreamVault.',
              )
            }
          />
        )}

        {screen === 'app' && hasPermissions && (
          <MobileApp
            config={config}
            permissions={permissions}
            history={history}
            confirmItem={confirmItem}
            onUpdateConfig={updateConfig}
            onClearConfirm={() => setConfirmItem(null)}
            onAddHistory={(item) => setHistory((prev) => [item, ...prev])}
            onClearHistory={() => setHistory([])}
            onOpenSettings={() => setScreen('settings')}
            onTriggerAlert={triggerAlert}
          />
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F4F6FA] dark:bg-[#0E1015] text-slate-900 dark:text-slate-100">
      <div className="lg:hidden h-dvh w-full flex flex-col">{phone}</div>

      <div className="hidden lg:flex flex-col min-h-screen">
        <header className="h-16 px-8 border-b border-slate-200 dark:border-white/8 bg-white/80 dark:bg-[#14171D]/90 backdrop-blur-md flex items-center justify-between gap-8 sticky top-0 z-30">
          <a
            href="#top"
            className="text-lg font-display font-bold tracking-tight text-slate-900 dark:text-white whitespace-nowrap shrink-0"
          >
            StreamVault
          </a>

          <nav className="flex items-center gap-6 text-sm font-medium text-slate-600 dark:text-slate-300">
            <button
              type="button"
              onClick={() => setView('app')}
              className={`whitespace-nowrap shrink-0 py-1 border-b-2 transition-colors cursor-pointer ${
                view === 'app'
                  ? 'border-sky-500 text-slate-900 dark:text-white'
                  : 'border-transparent hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              App
            </button>
            <button
              type="button"
              onClick={() => setView('code')}
              className={`whitespace-nowrap shrink-0 py-1 border-b-2 transition-colors cursor-pointer ${
                view === 'code'
                  ? 'border-sky-500 text-slate-900 dark:text-white'
                  : 'border-transparent hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              Code
            </button>
          </nav>

          <a
            href="/api/android.zip"
            download="streamvault-android.zip"
            className="px-4 py-2 rounded-xl bg-slate-900 dark:bg-[#78C6FF] text-white dark:text-[#082032] text-xs font-semibold hover:opacity-90 transition-opacity flex items-center gap-2 whitespace-nowrap shrink-0"
          >
            <Download className="w-3.5 h-3.5" />
            Download ZIP
          </a>
        </header>

        <main className="flex-1 max-w-[1400px] w-full mx-auto px-8 py-8 grid grid-cols-[412px_minmax(0,1fr)] gap-10 items-start">
          <div className="sticky top-24">
            <div className="w-[412px] h-[790px] rounded-[36px] border-[8px] border-slate-800 dark:border-[#232732] shadow-2xl overflow-hidden bg-[#0D0F14]">
              {phone}
            </div>
          </div>

          <div className="min-w-0 space-y-6">
            {view === 'app' ? (
              <>
                <section className="space-y-2">
                  <h1 className="text-2xl font-display font-bold tracking-tight text-balance">
                    StreamVault for Android
                  </h1>
                  <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed max-w-3xl">
                    Save Spotify and YouTube songs or playlists directly to your phone&apos;s{' '}
                    <span className="font-mono text-xs">Music/StreamVault</span> folder with
                    mandatory Settings permission checks and clickable playback alerts.
                  </p>
                </section>

                <section className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#171A21] p-6 space-y-5">
                  <div className="flex items-center justify-between gap-4">
                    <div>
                      <h2 className="text-base font-display font-bold">Playback Alerts</h2>
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                        Trigger YouTube or Spotify playback to display a clickable confirmation notification.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={resetPermissions}
                      className="px-3.5 py-2 rounded-xl border border-slate-200 dark:border-white/10 text-xs font-medium hover:bg-slate-100 dark:hover:bg-white/6 flex items-center gap-1.5 whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      Reset Permissions
                    </button>
                  </div>

                  {notice && (
                    <div className="rounded-xl bg-amber-500/12 border border-amber-500/25 px-4 py-3 text-xs text-amber-700 dark:text-amber-300 flex items-center justify-between gap-3">
                      <span>{notice}</span>
                      <button
                        type="button"
                        onClick={() => setNotice(null)}
                        className="text-xs font-semibold underline shrink-0 cursor-pointer"
                      >
                        Dismiss
                      </button>
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-3">
                    {MEDIA_SAMPLES.map((sample) => (
                      <button
                        key={sample.id}
                        type="button"
                        onClick={() => triggerAlert(sample.id)}
                        className="p-3.5 rounded-2xl border border-slate-200 dark:border-white/10 bg-slate-50/70 dark:bg-[#1D212A] hover:border-sky-400/50 text-left flex items-center gap-3 transition-colors cursor-pointer"
                      >
                        <img
                          src={sample.preview.thumbnailUrl}
                          alt={sample.label}
                          referrerPolicy="no-referrer"
                          className="w-11 h-11 rounded-xl object-cover shrink-0"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-semibold truncate">{sample.label}</div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                            {sample.subtitle}
                          </div>
                        </div>
                        <Play className="w-4 h-4 text-sky-400 shrink-0" />
                      </button>
                    ))}
                  </div>
                </section>

                <section className="grid grid-cols-2 gap-4">
                  <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#171A21] p-5 space-y-2">
                    <div className="flex items-center gap-2 text-sm font-semibold">
                      <ShieldAlert className="w-4 h-4 text-sky-400" />
                      Required Permissions
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                      Requires Music Storage and Notifications in Settings before use. Denying them closes the app.
                    </p>
                  </div>

                  <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#171A21] p-5 space-y-2">
                    <div className="flex items-center gap-2 text-sm font-semibold">
                      <FolderOpen className="w-4 h-4 text-emerald-400" />
                      Music Folder Storage
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                      Downloads save directly into <span className="font-mono">Music/StreamVault</span> on phone storage.
                    </p>
                  </div>

                  <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#171A21] p-5 space-y-2">
                    <div className="flex items-center gap-2 text-sm font-semibold">
                      <Smartphone className="w-4 h-4 text-sky-400" />
                      YouTube &amp; Spotify Detector
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                      Detects active songs and playlists in YouTube and Spotify and posts a clickable notification to confirm.
                    </p>
                  </div>

                  <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#171A21] p-5 space-y-2">
                    <div className="flex items-center gap-2 text-sm font-semibold">
                      <Bell className="w-4 h-4 text-amber-400" />
                      Off by Default
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
                      Auto-Detector starts disabled in Settings and requires Notifications to be turned on.
                    </p>
                  </div>
                </section>

                <div className="flex items-center justify-between rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#171A21] px-5 py-4">
                  <div className="text-xs text-slate-600 dark:text-slate-300">
                    View or download the Android Kotlin project files.
                  </div>
                  <button
                    type="button"
                    onClick={() => setView('code')}
                    className="px-4 py-2 rounded-xl border border-slate-200 dark:border-white/12 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-white/6 flex items-center gap-2 whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    <Code2 className="w-4 h-4 text-sky-400" />
                    View Code
                  </button>
                </div>
              </>
            ) : (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h1 className="text-xl font-display font-bold">Android Code</h1>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                      Browse the Kotlin source files or download the ZIP archive.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setView('app')}
                    className="px-3.5 py-2 rounded-xl border border-slate-200 dark:border-white/10 text-xs font-medium hover:bg-slate-100 dark:hover:bg-white/6 whitespace-nowrap cursor-pointer"
                  >
                    Back to App
                  </button>
                </div>
                <CodeViewer files={files} loading={loadingFiles} />
              </div>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
