import { Check, Copy, Download, FileCode2 } from 'lucide-react';
import { useState } from 'react';
import { SourceFile } from '../types';

interface CodeViewerProps {
  files: SourceFile[];
  loading: boolean;
}

export function CodeViewer({ files, loading }: CodeViewerProps) {
  const [selected, setSelected] = useState<string>(
    'app/src/main/java/com/streamvault/app/MainActivity.kt',
  );
  const [copied, setCopied] = useState(false);

  const activeFile = files.find((f) => f.path === selected) ?? files[0] ?? null;

  const copyCode = async () => {
    if (!activeFile) return;
    await navigator.clipboard.writeText(activeFile.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#181B22] p-8 text-sm text-slate-500 dark:text-slate-400">
        Loading files...
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#181B22] overflow-hidden flex flex-col lg:flex-row min-h-[540px]">
      <aside className="lg:w-64 border-b lg:border-b-0 lg:border-r border-slate-200 dark:border-white/8 bg-slate-50/70 dark:bg-[#14171D] p-3 overflow-y-auto max-h-[240px] lg:max-h-[600px] sv-scroll shrink-0">
        <div className="px-2 py-1.5 text-xs font-semibold text-slate-500 dark:text-slate-400">
          Project Files
        </div>
        <div className="mt-1 space-y-0.5">
          {files.map((file) => {
            const active = activeFile?.path === file.path;
            return (
              <button
                key={file.path}
                type="button"
                onClick={() => setSelected(file.path)}
                className={`w-full text-left px-2.5 py-2 rounded-xl text-xs flex items-center gap-2 transition-colors cursor-pointer ${
                  active
                    ? 'bg-sky-500/12 text-sky-700 dark:text-sky-300 font-semibold'
                    : 'text-slate-600 dark:text-slate-300 hover:bg-slate-200/60 dark:hover:bg-white/6'
                }`}
              >
                <FileCode2 className="w-3.5 h-3.5 shrink-0 opacity-75" />
                <span className="truncate">{file.name}</span>
              </button>
            );
          })}
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        {activeFile && (
          <>
            <div className="px-4 py-3 border-b border-slate-200 dark:border-white/8 flex items-center justify-between gap-3 bg-slate-50/40 dark:bg-[#1A1D24]">
              <span className="font-mono text-xs text-slate-600 dark:text-slate-300 truncate">
                {activeFile.path}
              </span>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={copyCode}
                  className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-white/10 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-white/8 flex items-center gap-1.5 whitespace-nowrap cursor-pointer"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-500" /> : <Copy className="w-3.5 h-3.5" />}
                  {copied ? 'Copied' : 'Copy'}
                </button>
                <a
                  href="/api/android.zip"
                  download="streamvault-android.zip"
                  className="px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-sky-400 text-white dark:text-slate-950 text-xs font-semibold hover:opacity-90 flex items-center gap-1.5 whitespace-nowrap"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download ZIP
                </a>
              </div>
            </div>
            <pre className="p-4 text-xs font-mono leading-relaxed text-slate-800 dark:text-slate-200 overflow-auto max-h-[540px] sv-scroll bg-slate-50/30 dark:bg-[#12141A]">
              <code>{activeFile.content}</code>
            </pre>
          </>
        )}
      </div>
    </div>
  );
}
