import {
  Bell,
  Check,
  ChevronRight,
  Download,
  FolderOpen,
  History,
  Link2,
  Moon,
  Music2,
  Play,
  Radio,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Sun,
  Trash2,
  Video,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { APP_ICON, formatDuration } from '../data/tracks';
import {
  AppConfig,
  HistoryItem,
  MediaAlert,
  MediaInfo,
  PermissionState,
} from '../types';

type Tab = 'download' | 'history' | 'settings';

interface MobileAppProps {
  config: AppConfig;
  permissions: PermissionState;
  history: HistoryItem[];
  confirmItem: MediaAlert | null;
  onUpdateConfig: (patch: Partial<AppConfig>) => void;
  onClearConfirm: () => void;
  onAddHistory: (item: HistoryItem) => void;
  onClearHistory: () => void;
  onOpenSettings: () => void;
  onTriggerAlert: (sampleId: string) => void;
}

export function MobileApp({
  config,
  permissions,
  history,
  confirmItem,
  onUpdateConfig,
  onClearConfirm,
  onAddHistory,
  onClearHistory,
  onOpenSettings,
  onTriggerAlert,
}: MobileAppProps) {
  const [tab, setTab] = useState<Tab>('download');
  const [urlInput, setUrlInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [media, setMedia] = useState<MediaInfo | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [downloading, setDownloading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [statusText, setStatusText] = useState('');
  const [showNotifDialog, setShowNotifDialog] = useState(false);
  const [confirmSelected, setConfirmSelected] = useState<number[]>([]);

  const isDark = config.theme === 'dark';

  useEffect(() => {
    if (confirmItem) {
      setConfirmSelected(confirmItem.preview.entries.map((e) => e.index));
    }
  }, [confirmItem]);

  const activeMode = useMemo(() => {
    if (config.tier === 'default' && media) {
      return media.source === 'spotify' ? 'audio' : config.mode;
    }
    return config.mode;
  }, [config.tier, config.mode, media]);

  const activeFormat = activeMode === 'audio' ? config.audioFormat : config.videoFormat;

  const inspectUrl = async (targetUrl?: string) => {
    const clean = (targetUrl ?? urlInput).trim();
    if (!clean) {
      setError('Paste a Spotify or YouTube link.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const resp = await fetch('/api/inspect', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: clean }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || 'Could not load link.');
      }
      setMedia(data as MediaInfo);
      setSelected((data as MediaInfo).entries.map((e) => e.index));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Request failed.');
    } finally {
      setLoading(false);
    }
  };

  const saveFile = (title: string, artist: string, format: string) => {
    const params = new URLSearchParams({ title, artist, format });
    const a = document.createElement('a');
    a.href = `/api/download?${params.toString()}`;
    a.download = `${artist ? `${artist} - ` : ''}${title}.wav`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };

  const startDownload = (target: MediaInfo, indices: number[]) => {
    if (downloading) return;
    const entries = target.isPlaylist
      ? target.entries.filter((e) => indices.includes(e.index))
      : target.entries;

    if (entries.length === 0) return;

    setDownloading(true);
    setProgress(10);
    setStatusText(`Saving ${entries.length} item(s) to Music/StreamVault...`);

    const steps = [28, 54, 78, 94, 100];
    let idx = 0;
    const timer = window.setInterval(() => {
      const pct = steps[idx];
      setProgress(pct);
      if (pct < 100) {
        setStatusText(`Saving ${entries[0].title} (${pct}%)`);
      } else {
        window.clearInterval(timer);
        setDownloading(false);
        setStatusText('Saved to /storage/emulated/0/Music/StreamVault');

        const first = entries[0];
        const label = target.isPlaylist ? target.title : first.title;
        const safeName = `${first.subtitle ? `${first.subtitle} - ` : ''}${label}`.replace(
          /[<>:"/\\|?*]+/g,
          '_',
        );
        const ext = activeMode === 'audio' ? config.audioFormat : config.videoFormat;
        saveFile(label, first.subtitle, ext);

        onAddHistory({
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          title: target.title,
          subtitle: target.subtitle,
          source: target.source,
          mode: activeMode,
          format: ext.toUpperCase(),
          savedPath: `/storage/emulated/0/Music/StreamVault/${safeName}.${ext}`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          thumbnailUrl: target.thumbnailUrl,
          trackCount: entries.length,
        });
      }
      idx += 1;
    }, 300);
  };

  const toggleAutoDetect = () => {
    if (!config.autoDetect && !permissions.notifications) {
      setShowNotifDialog(true);
      return;
    }
    onUpdateConfig({ autoDetect: !config.autoDetect });
  };

  return (
    <div
      className={`flex flex-col h-full relative select-none transition-colors ${
        isDark ? 'bg-[#121316] text-slate-100' : 'bg-[#F6F7FA] text-slate-900'
      }`}
    >
      <header
        className={`h-12 px-4 flex items-center justify-between shrink-0 border-b ${
          isDark ? 'bg-[#17191E] border-white/8' : 'bg-white border-slate-200'
        }`}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <img
            src={APP_ICON}
            alt="StreamVault"
            referrerPolicy="no-referrer"
            className="w-7 h-7 rounded-lg object-cover shrink-0"
          />
          <span className="font-display font-bold text-base tracking-tight truncate">
            StreamVault
          </span>
        </div>

        <button
          type="button"
          onClick={() => onUpdateConfig({ theme: isDark ? 'light' : 'dark' })}
          aria-label="Toggle theme"
          className={`min-w-[44px] min-h-[44px] -mr-2 flex items-center justify-center rounded-full transition-colors cursor-pointer ${
            isDark ? 'hover:bg-white/8 text-slate-300' : 'hover:bg-slate-100 text-slate-600'
          }`}
        >
          {isDark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>
      </header>

      <main className="flex-1 overflow-y-auto p-4 space-y-4 sv-scroll">
        {tab === 'download' && (
          <>
            <section
              className={`rounded-3xl p-4 space-y-3 border ${
                isDark
                  ? 'bg-[#1B1E25] border-white/8'
                  : 'bg-white border-slate-200 shadow-xs'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold">Paste Spotify or YouTube Link</span>
                <span className={`text-xs font-mono ${isDark ? 'text-sky-300' : 'text-sky-700'}`}>
                  Music/StreamVault
                </span>
              </div>

              <div className="flex gap-2">
                <div className="relative flex-1 min-w-0">
                  <Link2
                    className={`w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 ${
                      isDark ? 'text-slate-400' : 'text-slate-500'
                    }`}
                  />
                  <input
                    type="url"
                    value={urlInput}
                    onChange={(e) => setUrlInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') inspectUrl();
                    }}
                    placeholder="https://open.spotify.com/... or youtube.com/..."
                    className={`w-full h-11 pl-9 pr-3 rounded-2xl text-xs outline-none border transition-colors ${
                      isDark
                        ? 'bg-[#12141A] border-white/10 text-white placeholder:text-slate-500 focus:border-sky-400'
                        : 'bg-slate-50 border-slate-200 text-slate-900 placeholder:text-slate-400 focus:border-sky-600'
                    }`}
                  />
                </div>
                <button
                  type="button"
                  onClick={() => inspectUrl()}
                  disabled={loading}
                  className={`min-h-[44px] px-4 rounded-2xl text-xs font-semibold whitespace-nowrap shrink-0 transition-all cursor-pointer ${
                    isDark
                      ? 'bg-[#78C6FF] text-[#082032] hover:bg-[#8CD0FF]'
                      : 'bg-[#00639B] text-white hover:bg-[#005180]'
                  } disabled:opacity-50`}
                >
                  {loading ? 'Loading...' : 'Fetch'}
                </button>
              </div>

              <div
                className={`grid grid-cols-2 p-1 rounded-2xl ${
                  isDark ? 'bg-[#12141A]' : 'bg-slate-100'
                }`}
              >
                <button
                  type="button"
                  onClick={() => onUpdateConfig({ mode: 'audio' })}
                  className={`min-h-[40px] rounded-xl text-xs font-semibold flex items-center justify-center gap-1.5 transition-all whitespace-nowrap cursor-pointer ${
                    config.mode === 'audio'
                      ? isDark
                        ? 'bg-[#262B36] text-sky-300 shadow-xs'
                        : 'bg-white text-slate-900 shadow-xs'
                      : isDark
                        ? 'text-slate-400'
                        : 'text-slate-600'
                  }`}
                >
                  <Music2 className="w-3.5 h-3.5" />
                  Audio · {config.audioFormat.toUpperCase()}
                </button>
                <button
                  type="button"
                  onClick={() => onUpdateConfig({ mode: 'video' })}
                  className={`min-h-[40px] rounded-xl text-xs font-semibold flex items-center justify-center gap-1.5 transition-all whitespace-nowrap cursor-pointer ${
                    config.mode === 'video'
                      ? isDark
                        ? 'bg-[#262B36] text-sky-300 shadow-xs'
                        : 'bg-white text-slate-900 shadow-xs'
                      : isDark
                        ? 'text-slate-400'
                        : 'text-slate-600'
                  }`}
                >
                  <Video className="w-3.5 h-3.5" />
                  Video · {config.videoFormat.toUpperCase()}
                </button>
              </div>

              {error && (
                <div className="text-xs text-rose-400 bg-rose-500/10 border border-rose-500/20 rounded-xl p-2.5">
                  {error}
                </div>
              )}
            </section>

            {media ? (
              <section
                className={`rounded-3xl p-4 space-y-3.5 border ${
                  isDark
                    ? 'bg-[#1B1E25] border-white/8'
                    : 'bg-white border-slate-200 shadow-xs'
                }`}
              >
                <div className="flex items-start gap-3">
                  <div className="w-16 h-16 rounded-2xl overflow-hidden shrink-0 bg-slate-800 flex items-center justify-center">
                    {media.thumbnailUrl ? (
                      <img
                        src={media.thumbnailUrl}
                        alt={media.title}
                        referrerPolicy="no-referrer"
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <Music2 className="w-6 h-6 text-slate-400" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className={`text-xs font-medium ${isDark ? 'text-sky-300' : 'text-sky-700'}`}>
                      {media.source === 'spotify' ? 'Spotify' : 'YouTube'} ·{' '}
                      {media.isPlaylist ? `${media.itemCount} tracks` : 'Single'} ·{' '}
                      {formatDuration(media.durationSec)}
                    </div>
                    <h3 className="text-sm font-bold leading-snug mt-0.5 line-clamp-2">
                      {media.title}
                    </h3>
                    <p
                      className={`text-xs truncate mt-0.5 ${
                        isDark ? 'text-slate-400' : 'text-slate-500'
                      }`}
                    >
                      {media.subtitle}
                    </p>
                  </div>
                </div>

                {media.isPlaylist && media.entries.length > 0 && (
                  <div
                    className={`rounded-2xl border divide-y max-h-52 overflow-y-auto sv-scroll ${
                      isDark
                        ? 'bg-[#13151B] border-white/8 divide-white/6'
                        : 'bg-slate-50 border-slate-200 divide-slate-200'
                    }`}
                  >
                    {media.entries.map((entry) => {
                      const checked = selected.includes(entry.index);
                      return (
                        <button
                          key={entry.index}
                          type="button"
                          onClick={() => {
                            setSelected((prev) =>
                              prev.includes(entry.index)
                                ? prev.filter((i) => i !== entry.index)
                                : [...prev, entry.index],
                            );
                          }}
                          className="w-full min-h-[48px] px-3 py-2 flex items-center gap-3 text-left cursor-pointer"
                        >
                          <span
                            className={`w-5 h-5 rounded-md flex items-center justify-center shrink-0 border ${
                              checked
                                ? isDark
                                  ? 'bg-sky-400 border-sky-400 text-slate-950'
                                  : 'bg-sky-700 border-sky-700 text-white'
                                : isDark
                                  ? 'border-slate-600'
                                  : 'border-slate-300'
                            }`}
                          >
                            {checked && <Check className="w-3.5 h-3.5" />}
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="text-xs font-medium truncate">{entry.title}</div>
                            <div
                              className={`text-[11px] truncate ${
                                isDark ? 'text-slate-400' : 'text-slate-500'
                              }`}
                            >
                              {entry.subtitle}
                            </div>
                          </div>
                          <span
                            className={`text-[11px] font-mono tabular-nums shrink-0 ${
                              isDark ? 'text-slate-400' : 'text-slate-500'
                            }`}
                          >
                            {formatDuration(entry.durationSec)}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}

                <div
                  className={`flex items-center justify-between text-xs px-1 ${
                    isDark ? 'text-slate-400' : 'text-slate-500'
                  }`}
                >
                  <span className="truncate font-mono">Save: /Music/StreamVault</span>
                  <span className="shrink-0 tabular-nums">
                    {activeMode.toUpperCase()} · {activeFormat.toUpperCase()}
                  </span>
                </div>

                {downloading && (
                  <div className="space-y-1.5">
                    <div className="h-2 rounded-full bg-slate-700/40 overflow-hidden">
                      <div
                        className="h-full bg-sky-400 transition-all duration-200"
                        style={{ width: `${progress}%` }}
                      />
                    </div>
                    <div className="text-[11px] text-sky-300 truncate">{statusText}</div>
                  </div>
                )}

                {!downloading && statusText && (
                  <div className="text-xs text-emerald-400 font-medium">{statusText}</div>
                )}

                <button
                  type="button"
                  disabled={downloading || (media.isPlaylist && selected.length === 0)}
                  onClick={() => startDownload(media, selected)}
                  className={`w-full min-h-[48px] rounded-2xl text-sm font-semibold flex items-center justify-center gap-2 transition-all whitespace-nowrap cursor-pointer ${
                    isDark
                      ? 'bg-[#78C6FF] hover:bg-[#8CD0FF] text-[#082032]'
                      : 'bg-[#00639B] hover:bg-[#005180] text-white'
                  } disabled:opacity-50`}
                >
                  <Download className="w-4 h-4" />
                  {downloading
                    ? 'Downloading...'
                    : `Save to Music Folder (${media.isPlaylist ? selected.length : 1})`}
                </button>
              </section>
            ) : (
              <section
                className={`rounded-3xl p-4 space-y-3 border ${
                  isDark
                    ? 'bg-[#1B1E25] border-white/8'
                    : 'bg-white border-slate-200 shadow-xs'
                }`}
              >
                <div className="flex items-center gap-2.5">
                  <Radio className="w-4 h-4 text-sky-400 shrink-0" />
                  <span className="text-sm font-semibold">YouTube &amp; Spotify Detection</span>
                </div>
                <p
                  className={`text-xs leading-relaxed ${
                    isDark ? 'text-slate-400' : 'text-slate-600'
                  }`}
                >
                  Turn on Auto-Detector in Settings (requires Notifications) to detect active
                  songs and playlists in YouTube or Spotify and tap the alert to confirm.
                </p>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => onTriggerAlert('spotify-playlist')}
                    className={`min-h-[44px] px-3 rounded-2xl text-xs font-medium flex items-center justify-center gap-1.5 border transition-colors whitespace-nowrap cursor-pointer ${
                      isDark
                        ? 'bg-[#14171D] border-white/10 hover:bg-white/6 text-slate-200'
                        : 'bg-slate-50 border-slate-200 hover:bg-slate-100 text-slate-800'
                    }`}
                  >
                    <Play className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                    Spotify Playlist
                  </button>
                  <button
                    type="button"
                    onClick={() => onTriggerAlert('youtube-playlist')}
                    className={`min-h-[44px] px-3 rounded-2xl text-xs font-medium flex items-center justify-center gap-1.5 border transition-colors whitespace-nowrap cursor-pointer ${
                      isDark
                        ? 'bg-[#14171D] border-white/10 hover:bg-white/6 text-slate-200'
                        : 'bg-slate-50 border-slate-200 hover:bg-slate-100 text-slate-800'
                    }`}
                  >
                    <Play className="w-3.5 h-3.5 text-rose-400 shrink-0" />
                    YouTube Playlist
                  </button>
                </div>
              </section>
            )}
          </>
        )}

        {tab === 'history' && (
          <section className="space-y-3">
            <div className="flex items-center justify-between px-1">
              <div>
                <h2 className="text-sm font-bold">Saved in Music Folder</h2>
                <p
                  className={`text-xs font-mono ${
                    isDark ? 'text-slate-400' : 'text-slate-500'
                  }`}
                >
                  /storage/emulated/0/Music/StreamVault
                </p>
              </div>
              {history.length > 0 && (
                <button
                  type="button"
                  onClick={onClearHistory}
                  className="min-h-[40px] px-3 rounded-xl text-xs font-medium text-rose-400 hover:bg-rose-500/10 flex items-center gap-1.5 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Clear
                </button>
              )}
            </div>

            {history.length === 0 ? (
              <div
                className={`rounded-3xl p-6 text-center border ${
                  isDark
                    ? 'bg-[#1B1E25] border-white/8 text-slate-400'
                    : 'bg-white border-slate-200 text-slate-500'
                }`}
              >
                <FolderOpen className="w-8 h-8 mx-auto mb-2 opacity-60" />
                <div className="text-sm font-medium">No downloads yet</div>
                <p className="text-xs mt-1">
                  Saved tracks appear in your phone&apos;s Music folder.
                </p>
              </div>
            ) : (
              <div className="space-y-2.5">
                {history.map((item) => (
                  <div
                    key={item.id}
                    className={`rounded-2xl p-3.5 border flex items-center gap-3 ${
                      isDark
                        ? 'bg-[#1B1E25] border-white/8'
                        : 'bg-white border-slate-200 shadow-xs'
                    }`}
                  >
                    <div className="w-12 h-12 rounded-xl overflow-hidden bg-slate-800 shrink-0 flex items-center justify-center">
                      {item.thumbnailUrl ? (
                        <img
                          src={item.thumbnailUrl}
                          alt={item.title}
                          referrerPolicy="no-referrer"
                          className="w-full h-full object-cover"
                        />
                      ) : (
                        <Music2 className="w-5 h-5 text-slate-400" />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-semibold truncate">{item.title}</div>
                      <div
                        className={`text-[11px] truncate ${
                          isDark ? 'text-slate-400' : 'text-slate-500'
                        }`}
                      >
                        {item.source === 'spotify' ? 'Spotify' : 'YouTube'} · {item.format} ·{' '}
                        {item.trackCount} track{item.trackCount > 1 ? 's' : ''} · {item.timestamp}
                      </div>
                      <div className="text-[10px] font-mono text-sky-400 truncate mt-0.5">
                        {item.savedPath}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {tab === 'settings' && (
          <section className="space-y-3">
            <div
              className={`rounded-3xl p-4 space-y-3 border ${
                isDark
                  ? 'bg-[#1B1E25] border-white/8'
                  : 'bg-white border-slate-200 shadow-xs'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-sm font-semibold">Auto-Detector</div>
                  <p
                    className={`text-xs mt-1 leading-relaxed ${
                      isDark ? 'text-slate-400' : 'text-slate-600'
                    }`}
                  >
                    Off by default. Detects YouTube &amp; Spotify songs and playlists and shows a
                    clickable download notification.
                  </p>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={config.autoDetect}
                  onClick={toggleAutoDetect}
                  className={`w-12 h-7 rounded-full p-0.5 transition-colors shrink-0 flex items-center cursor-pointer ${
                    config.autoDetect ? 'bg-sky-400 justify-end' : 'bg-slate-600 justify-start'
                  }`}
                >
                  <span className="w-6 h-6 rounded-full bg-white shadow" />
                </button>
              </div>

              <div
                className={`rounded-2xl px-3 py-2.5 text-xs flex items-center justify-between gap-2 ${
                  permissions.notifications
                    ? 'bg-emerald-500/10 text-emerald-400'
                    : 'bg-amber-500/12 text-amber-300'
                }`}
              >
                <span className="flex items-center gap-2 min-w-0 truncate">
                  <Bell className="w-3.5 h-3.5 shrink-0" />
                  {permissions.notifications
                    ? 'Notifications allowed'
                    : 'Turn on Notifications to enable'}
                </span>
                <button
                  type="button"
                  onClick={onOpenSettings}
                  className="font-semibold underline shrink-0 cursor-pointer"
                >
                  Settings
                </button>
              </div>
            </div>

            <div
              className={`rounded-3xl p-4 space-y-1.5 border ${
                isDark
                  ? 'bg-[#1B1E25] border-white/8'
                  : 'bg-white border-slate-200 shadow-xs'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold">Download Folder</span>
                <span className="text-xs text-sky-400 font-medium">Music</span>
              </div>
              <div className="text-xs font-mono text-slate-400 break-all">
                {config.downloadDir}
              </div>
            </div>

            <div
              className={`rounded-3xl p-4 space-y-3 border ${
                isDark
                  ? 'bg-[#1B1E25] border-white/8'
                  : 'bg-white border-slate-200 shadow-xs'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold flex items-center gap-2">
                  <SlidersHorizontal className="w-4 h-4 text-sky-400" />
                  Quality Profile
                </span>
              </div>

              <div
                className={`grid grid-cols-2 p-1 rounded-2xl ${
                  isDark ? 'bg-[#12141A]' : 'bg-slate-100'
                }`}
              >
                {(['default', 'advanced'] as const).map((tier) => (
                  <button
                    key={tier}
                    type="button"
                    onClick={() => onUpdateConfig({ tier })}
                    className={`min-h-[40px] rounded-xl text-xs font-semibold capitalize transition-all cursor-pointer ${
                      config.tier === tier
                        ? isDark
                          ? 'bg-[#262B36] text-sky-300'
                          : 'bg-white text-slate-900 shadow-xs'
                        : isDark
                          ? 'text-slate-400'
                          : 'text-slate-600'
                    }`}
                  >
                    {tier}
                  </button>
                ))}
              </div>

              {config.tier === 'advanced' && (
                <div className="space-y-3 pt-1">
                  <div className="grid grid-cols-2 gap-2.5">
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-400">Audio Format</span>
                      <select
                        value={config.audioFormat}
                        onChange={(e) =>
                          onUpdateConfig({
                            audioFormat: e.target.value as AppConfig['audioFormat'],
                          })
                        }
                        className={`w-full h-10 rounded-xl px-2.5 text-xs border outline-none ${
                          isDark
                            ? 'bg-[#12141A] border-white/10 text-white'
                            : 'bg-slate-50 border-slate-200 text-slate-900'
                        }`}
                      >
                        <option value="mp3">MP3</option>
                        <option value="m4a">M4A</option>
                        <option value="flac">FLAC</option>
                        <option value="opus">OPUS</option>
                        <option value="wav">WAV</option>
                      </select>
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-400">Video Format</span>
                      <select
                        value={config.videoFormat}
                        onChange={(e) =>
                          onUpdateConfig({
                            videoFormat: e.target.value as AppConfig['videoFormat'],
                          })
                        }
                        className={`w-full h-10 rounded-xl px-2.5 text-xs border outline-none ${
                          isDark
                            ? 'bg-[#12141A] border-white/10 text-white'
                            : 'bg-slate-50 border-slate-200 text-slate-900'
                        }`}
                      >
                        <option value="mp4">MP4</option>
                        <option value="mkv">MKV</option>
                        <option value="webm">WEBM</option>
                      </select>
                    </label>
                  </div>

                  <div className="flex items-center justify-between text-xs">
                    <span>Spotify Match</span>
                    <div className="flex gap-1.5">
                      {(['strict', 'simple'] as const).map((style) => (
                        <button
                          key={style}
                          type="button"
                          onClick={() => onUpdateConfig({ searchStyle: style })}
                          className={`px-3 py-1.5 rounded-lg capitalize font-medium cursor-pointer ${
                            config.searchStyle === style
                              ? 'bg-sky-400 text-slate-950'
                              : isDark
                                ? 'bg-white/6 text-slate-300'
                                : 'bg-slate-100 text-slate-600'
                          }`}
                        >
                          {style}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={onOpenSettings}
              className={`w-full rounded-3xl p-4 border flex items-center justify-between text-left transition-colors cursor-pointer ${
                isDark
                  ? 'bg-[#1B1E25] border-white/8 hover:bg-[#222630]'
                  : 'bg-white border-slate-200 hover:bg-slate-50 shadow-xs'
              }`}
            >
              <div className="flex items-center gap-3 min-w-0">
                <ShieldCheck className="w-5 h-5 text-sky-400 shrink-0" />
                <div className="min-w-0">
                  <div className="text-sm font-semibold">App Permissions</div>
                  <div className="text-xs text-slate-400 truncate">
                    Music Storage · Notifications · Listener
                  </div>
                </div>
              </div>
              <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
            </button>
          </section>
        )}
      </main>

      <nav
        className={`h-16 px-2 grid grid-cols-3 items-center shrink-0 border-t ${
          isDark ? 'bg-[#17191E] border-white/8' : 'bg-white border-slate-200'
        }`}
      >
        {(
          [
            { id: 'download', label: 'Download', icon: Download },
            { id: 'history', label: 'History', icon: History },
            { id: 'settings', label: 'Settings', icon: Settings },
          ] as const
        ).map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className="min-h-[48px] flex flex-col items-center justify-center gap-1 cursor-pointer"
            >
              <span
                className={`px-4 py-1 rounded-full transition-colors ${
                  active
                    ? isDark
                      ? 'bg-[#78C6FF]/20 text-[#78C6FF]'
                      : 'bg-sky-100 text-sky-800'
                    : isDark
                      ? 'text-slate-400'
                      : 'text-slate-500'
                }`}
              >
                <Icon className="w-5 h-5" />
              </span>
              <span
                className={`text-[11px] font-medium ${
                  active
                    ? isDark
                      ? 'text-white'
                      : 'text-slate-900'
                    : isDark
                      ? 'text-slate-400'
                      : 'text-slate-500'
                }`}
              >
                {item.label}
              </span>
            </button>
          );
        })}
      </nav>

      {confirmItem && (
        <div className="absolute inset-0 z-40 bg-black/60 backdrop-blur-xs flex items-end">
          <div
            className={`w-full rounded-t-3xl p-5 space-y-4 border-t max-h-[85%] overflow-y-auto sv-scroll ${
              isDark
                ? 'bg-[#1C1F27] border-white/12 text-white'
                : 'bg-white border-slate-200 text-slate-900'
            }`}
          >
            <div className="w-10 h-1 rounded-full bg-slate-500/40 mx-auto" />
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-xs font-medium text-sky-400">
                  Detected in {confirmItem.appName}
                </div>
                <h3 className="text-base font-bold mt-0.5">Confirm Download</h3>
              </div>
              <button
                type="button"
                onClick={onClearConfirm}
                className="min-w-[40px] min-h-[40px] flex items-center justify-center rounded-full hover:bg-white/10 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="flex items-center gap-3">
              <img
                src={confirmItem.preview.thumbnailUrl}
                alt={confirmItem.preview.title}
                referrerPolicy="no-referrer"
                className="w-14 h-14 rounded-2xl object-cover shrink-0"
              />
              <div className="min-w-0">
                <div className="text-sm font-semibold truncate">{confirmItem.preview.title}</div>
                <div className="text-xs text-slate-400 truncate">
                  {confirmItem.preview.subtitle}
                </div>
                <div className="text-[11px] font-mono text-sky-400 mt-0.5">
                  /storage/emulated/0/Music/StreamVault
                </div>
              </div>
            </div>

            {confirmItem.isPlaylist && (
              <div
                className={`rounded-2xl border divide-y max-h-40 overflow-y-auto sv-scroll ${
                  isDark
                    ? 'bg-[#13151B] border-white/8 divide-white/6'
                    : 'bg-slate-50 border-slate-200 divide-slate-200'
                }`}
              >
                {confirmItem.preview.entries.map((entry) => {
                  const checked = confirmSelected.includes(entry.index);
                  return (
                    <button
                      key={entry.index}
                      type="button"
                      onClick={() =>
                        setConfirmSelected((prev) =>
                          prev.includes(entry.index)
                            ? prev.filter((i) => i !== entry.index)
                            : [...prev, entry.index],
                        )
                      }
                      className="w-full min-h-[44px] px-3 py-2 flex items-center gap-3 text-left cursor-pointer"
                    >
                      <span
                        className={`w-4 h-4 rounded flex items-center justify-center border ${
                          checked
                            ? 'bg-sky-400 border-sky-400 text-slate-950'
                            : 'border-slate-500'
                        }`}
                      >
                        {checked && <Check className="w-3 h-3" />}
                      </span>
                      <span className="text-xs truncate flex-1">{entry.title}</span>
                      <span className="text-[11px] font-mono text-slate-400 tabular-nums">
                        {formatDuration(entry.durationSec)}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}

            <div className="flex gap-2.5 pt-1">
              <button
                type="button"
                onClick={onClearConfirm}
                className={`flex-1 min-h-[46px] rounded-2xl text-xs font-semibold border cursor-pointer ${
                  isDark
                    ? 'border-white/12 text-slate-300 hover:bg-white/6'
                    : 'border-slate-200 text-slate-700 hover:bg-slate-100'
                }`}
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={confirmItem.isPlaylist && confirmSelected.length === 0}
                onClick={() => {
                  const target = confirmItem.preview;
                  const chosen = [...confirmSelected];
                  setMedia(target);
                  setUrlInput(target.canonicalUrl);
                  setSelected(chosen);
                  setTab('download');
                  onClearConfirm();
                  startDownload(target, chosen);
                }}
                className="flex-[1.5] min-h-[46px] rounded-2xl bg-[#78C6FF] hover:bg-[#8CD0FF] text-[#082032] text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                Confirm &amp; Download
              </button>
            </div>
          </div>
        </div>
      )}

      {showNotifDialog && (
        <div className="absolute inset-0 z-50 bg-black/65 backdrop-blur-xs flex items-center justify-center p-5">
          <div
            className={`w-full rounded-3xl p-5 space-y-4 border ${
              isDark
                ? 'bg-[#1E222B] border-white/12 text-white'
                : 'bg-white border-slate-200 text-slate-900'
            }`}
          >
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-2xl bg-amber-500/15 text-amber-400 flex items-center justify-center shrink-0">
                <Bell className="w-5 h-5" />
              </div>
              <h3 className="text-base font-bold">Notifications Required</h3>
            </div>
            <p
              className={`text-xs leading-relaxed ${
                isDark ? 'text-slate-300' : 'text-slate-600'
              }`}
            >
              Turn on notifications in Settings to enable Auto-Detector alerts for YouTube and
              Spotify.
            </p>
            <div className="flex gap-2 justify-end pt-1">
              <button
                type="button"
                onClick={() => setShowNotifDialog(false)}
                className="min-h-[44px] px-4 rounded-xl text-xs font-medium text-slate-400 hover:bg-white/6 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowNotifDialog(false);
                  onOpenSettings();
                }}
                className="min-h-[44px] px-4 rounded-xl bg-[#78C6FF] text-[#082032] text-xs font-semibold cursor-pointer"
              >
                Open Settings
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
