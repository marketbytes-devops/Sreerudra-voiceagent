'use client';

import React, { useMemo, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft, CheckCircle2, Download, FileSpreadsheet } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { USE_MOCK, apiRequest, getAuthToken } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';

const STEPS = ['Upload', 'Map columns', 'Validate', 'Preview duplicates', 'Confirm'];

interface ParsedCsvRow {
  cols: string[];
}

interface ImportApiResponse {
  committed: boolean;
  total_rows: number;
  created_count: number;
  duplicate_count: number;
  duplicates: Array<{ row: number; name: string; phone: string }>;
  rejected: Array<{ row: number; name: string; phone: string; reason: string }>;
}

function parseCsvLines(text: string): { headers: string[]; rows: ParsedCsvRow[] } {
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length === 0) return { headers: [], rows: [] };
  const splitLine = (line: string) =>
    line.split(',').map((c) => c.trim().replace(/^"|"$/g, ''));
  const headers = splitLine(lines[0]);
  const rows = lines.slice(1).map((l) => ({ cols: splitLine(l) }));
  return { headers, rows };
}

export default function LeadImportPage() {
  const { branches, hydrateFoundation } = useApp();
  const [step, setStep] = useState(0);
  const [fileName, setFileName] = useState('sample_leads.csv');
  const [headers, setHeaders] = useState<string[]>(['Patient Name', 'Mobile', 'Location', 'Enquiry']);
  const [rawRows, setRawRows] = useState<ParsedCsvRow[]>([
    { cols: ['Gopalakrishnan Nair', '+91 98470 71234', 'Alappuzha', 'Lower back pain'] },
    { cols: ['Lakshmi Amma', '+91 98471 22310', 'Alappuzha', 'Follow-up'] },
  ]);
  const [nameCol, setNameCol] = useState(0);
  const [phoneCol, setPhoneCol] = useState(1);
  const [branchCol, setBranchCol] = useState(2);
  const [concernCol, setConcernCol] = useState(3);
  const [preview, setPreview] = useState<ImportApiResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);

  const mappedRows = useMemo(() => {
    return rawRows.map((r) => {
      const bText = (r.cols[branchCol] || '').toLowerCase();
      const matchedBranch =
        branches.find((b) => b.name.toLowerCase().includes(bText) || bText.includes(b.id.replace('br-', '')))
          ?.id || 'br-alappuzha';
      return {
        name: r.cols[nameCol] || '',
        phone: r.cols[phoneCol] || '',
        branch_id: matchedBranch,
        concern: r.cols[concernCol] || 'Excel/CSV enquiry',
        source: 'import',
      };
    });
  }, [rawRows, nameCol, phoneCol, branchCol, concernCol, branches]);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setFileName(file.name);
    const text = await file.text();
    const parsed = parseCsvLines(text);
    if (parsed.headers.length > 0 && parsed.rows.length > 0) {
      setHeaders(parsed.headers);
      setRawRows(parsed.rows);
      const findCol = (kws: string[], fallback: number) => {
        const idx = parsed.headers.findIndex((h) => kws.some((k) => h.toLowerCase().includes(k)));
        return idx >= 0 ? idx : Math.min(fallback, parsed.headers.length - 1);
      };
      setNameCol(findCol(['name', 'patient'], 0));
      setPhoneCol(findCol(['phone', 'mobile', 'tel'], 1));
      setBranchCol(findCol(['branch', 'location', 'city'], 2));
      setConcernCol(findCol(['concern', 'enquiry', 'symptom', 'notes'], 3));
    }
  };

  const runPreviewOrCommit = async (commit: boolean) => {
    setError('');
    setLoading(true);
    try {
      if (!USE_MOCK && getAuthToken()) {
        const res = await apiRequest<ImportApiResponse>('/leads/import', {
          method: 'POST',
          body: JSON.stringify({ commit, rows: mappedRows }),
        });
        setPreview(res);
        if (commit) {
          await hydrateFoundation();
          setDone(true);
        }
      } else {
        setPreview({
          committed: commit,
          total_rows: mappedRows.length,
          created_count: commit ? mappedRows.length : 0,
          duplicate_count: 0,
          duplicates: [],
          rejected: [],
        });
        if (commit) setDone(true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Import failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleContinue = async () => {
    const nextStep = step + 1;
    if (nextStep === 2 || nextStep === 3) {
      await runPreviewOrCommit(false);
    }
    setStep(nextStep);
  };

  const downloadRejectedCsv = () => {
    if (!preview || preview.rejected.length === 0) return;
    const csv = [
      'row,name,phone,reason',
      ...preview.rejected.map((r) => `${r.row},"${r.name}","${r.phone}","${r.reason}"`),
    ].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `rejected_${fileName}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AppShell>
      <div>
        <Link
          href="/leads"
          className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[#1447E6] no-underline hover:underline"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to lead inbox</span>
        </Link>
      </div>

      <PageHeader
        title="Import Excel or CSV leads (P05)"
        subtitle="5-step import · checks phone duplicates · never sends automated calls or messages unless consent is recorded"
      />

      <div className="erp-card p-5 flex flex-wrap gap-2">
        {STEPS.map((label, idx) => (
          <div
            key={label}
            className={`px-3.5 py-2 rounded-xl text-[12px] font-medium border ${
              idx === step
                ? 'bg-black text-white border-black'
                : idx < step
                  ? 'bg-[#ECFDF5] text-[#007A55] border-[#A7F3D0]'
                  : 'bg-[#F9FAFB] text-[#6A7282] border-[#E5E7EB]'
            }`}
          >
            {idx + 1}. {label}
          </div>
        ))}
      </div>

      {error ? (
        <div className="p-3.5 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[13px]">
          {error}
        </div>
      ) : null}

      <section className="erp-card p-6 flex flex-col gap-4">
        {done ? (
          <div className="flex flex-col items-center py-6 gap-2 text-center">
            <CheckCircle2 className="w-10 h-10 text-[#009966]" />
            <h2 className="m-0 text-[18px] font-semibold">Import complete</h2>
            <p className="m-0 text-[13px] text-[#4A5565] max-w-[480px]">
              Processed {preview?.total_rows ?? mappedRows.length} rows: created/updated{' '}
              <strong>{preview?.created_count ?? 0}</strong> leads, matched{' '}
              <strong>{preview?.duplicate_count ?? 0}</strong> existing contacts as new touches, rejected{' '}
              <strong>{preview?.rejected.length ?? 0}</strong> invalid rows.
            </p>
            <Link
              href="/leads"
              className="mt-2 inline-flex items-center min-h-[44px] px-5 rounded-xl bg-black text-white no-underline text-[13px] font-medium"
            >
              Return to Lead inbox
            </Link>
          </div>
        ) : (
          <>
            {step === 0 && (
              <div className="p-6 rounded-xl border-2 border-dashed border-[#D1D5DC] bg-[#F9FAFB] flex flex-col items-center gap-3 text-center">
                <FileSpreadsheet className="w-8 h-8 text-[#155DFC]" />
                <div className="text-[14px] font-medium">
                  Selected: {fileName} ({rawRows.length} row(s) ready)
                </div>
                <input
                  type="file"
                  accept=".csv,text/csv"
                  onChange={handleFileChange}
                  className="text-[13px]"
                />
                <div className="text-[12px] text-[#6A7282]">
                  Upload a CSV file or continue with the preloaded 2-row sample CSV to test end-to-end.
                </div>
              </div>
            )}

            {step === 1 && (
              <table className="erp-table">
                <thead>
                  <tr>
                    <th>Platform Field</th>
                    <th>CSV Column</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ['Patient Name', nameCol, setNameCol],
                    ['Mobile Phone', phoneCol, setPhoneCol],
                    ['Branch / Location', branchCol, setBranchCol],
                    ['Concern / Enquiry', concernCol, setConcernCol],
                  ].map(([label, val, setter]) => (
                    <tr key={String(label)}>
                      <td className="font-medium">{String(label)}</td>
                      <td>
                        <select
                          value={Number(val)}
                          onChange={(e) => (setter as React.Dispatch<React.SetStateAction<number>>)(Number(e.target.value))}
                          className="min-h-[38px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
                        >
                          {headers.map((h, i) => (
                            <option key={h} value={i}>
                              {h}
                            </option>
                          ))}
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {step === 2 && (
              <div className="flex flex-wrap items-center gap-3 text-[13px]">
                <StatusPill tone="green">
                  {(preview?.total_rows ?? mappedRows.length) - (preview?.rejected.length ?? 0)} valid rows
                </StatusPill>
                <StatusPill tone="red">{preview?.rejected.length ?? 0} invalid phone/name rows</StatusPill>
                {preview && preview.rejected.length > 0 ? (
                  <button
                    type="button"
                    onClick={downloadRejectedCsv}
                    className="inline-flex items-center gap-1.5 min-h-[36px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Download rejected CSV</span>
                  </button>
                ) : null}
              </div>
            )}

            {step === 3 && (
              <div className="text-[13px] text-[#364153] flex flex-col gap-2">
                <div>
                  <strong>{preview?.duplicate_count ?? 0} existing phone number(s) matched:</strong> they will be
                  attached as new source touches instead of creating duplicate leads.
                </div>
                {preview?.duplicates.map((d) => (
                  <div key={`${d.row}-${d.phone}`} className="text-[12px] text-[#6A7282]">
                    Row {d.row}: {d.name} ({d.phone})
                  </div>
                ))}
              </div>
            )}

            {step === 4 && (
              <div className="text-[13px] text-[#364153]">
                Importing <strong>{mappedRows.length}</strong> row(s) with{' '}
                <strong>consent_whatsapp = false</strong>. No automated WhatsApp or AI calls will trigger.
              </div>
            )}

            <div className="flex justify-between pt-2">
              <button
                type="button"
                disabled={step === 0 || loading}
                onClick={() => setStep((s) => Math.max(0, s - 1))}
                className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] disabled:opacity-40 cursor-pointer"
              >
                Back
              </button>
              {step < 4 ? (
                <button
                  type="button"
                  disabled={loading}
                  onClick={handleContinue}
                  className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
                >
                  {loading ? 'Checking...' : 'Continue'}
                </button>
              ) : (
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => runPreviewOrCommit(true)}
                  className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
                >
                  {loading ? 'Importing...' : 'Confirm import'}
                </button>
              )}
            </div>
          </>
        )}
      </section>
    </AppShell>
  );
}
