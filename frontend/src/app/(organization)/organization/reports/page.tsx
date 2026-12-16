"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";


import { useCallback, useEffect, useState } from "react";
import { OrganizationShell, OrgEmptyState, useOrganizationContext } from "@/components/organization/OrganizationShell";
import { createEnterpriseReport, downloadExport, getEnterpriseReports, getEnterpriseWorkerJobs } from "@/lib/api/organizations.api";
import type { EnterpriseReportJob, EnterpriseWorkerJobs } from "@/types/organization.types";

const REPORT_TYPES = [
  "enrollment_report",
  "placement_report",
  "hiring_report",
  "recruiter_activity_report",
  "certificate_completion_report",
  "course_completion_report",
  "department_summary_report",
  "cohort_summary_report",
  "organization_summary_report",
  "engagement_summary_report",
  "export_summary_report",
];

export default function OrganizationReportsPage() {
  const { organization } = useOrganizationContext();
  const [reportType, setReportType] = useState("organization_summary_report");
  const [fileFormat, setFileFormat] = useState("xlsx");
  const [reports, setReports] = useState<EnterpriseReportJob[]>([]);
  const [workerJobs, setWorkerJobs] = useState<EnterpriseWorkerJobs | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!organization) return;
    const [reportItems, workerItems] = await Promise.all([getEnterpriseReports(organization.id), getEnterpriseWorkerJobs(organization.id)]);
    setReports(reportItems);
    setWorkerJobs(workerItems);
  }, [organization]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      load().catch(() => setError("Unable to load enterprise reports."));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  async function queueReport() {
    if (!organization) return;
    await createEnterpriseReport(organization.id, reportType, fileFormat);
    await load();
  }

  async function download(report: EnterpriseReportJob) {
    if (!organization || !report.export) return;
    const blob = await downloadExport(organization.id, report.export.id);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = report.export.file_name || `${report.report_type}.xlsx`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <OrganizationShell title="Enterprise reports" description="Queue asynchronous enterprise reports and monitor worker-backed operations.">
      {error && <p className="text-sm text-destructive mb-4">{error}</p>}
      <section className="rounded-xl border border-border bg-card p-5 flex flex-col gap-3 md:flex-row md:items-end mb-6"><RequiredFieldsKey/>
        <label className="block text-sm flex-1"><span>Report type<FieldMark required={true}/></span><select aria-required={true} className="input mt-1" value={reportType} onChange={(event) => setReportType(event.target.value)}>{REPORT_TYPES.map((item) => <option key={item} value={item}>{item.replaceAll("_", " ")}</option>)}</select></label>
        <label className="block text-sm md:w-36"><span>Format<FieldMark required={false}/></span><select aria-required={false} className="input mt-1" value={fileFormat} onChange={(event) => setFileFormat(event.target.value)}><option value="xlsx">XLSX</option><option value="csv">CSV</option></select></label>
        <button onClick={() => queueReport().catch(() => setError("The report could not be confirmed. Check recent reports."))} className="btn-base btn-primary">Queue report</button>
      </section>
      <div className="grid gap-4 md:grid-cols-3 mb-6">
        <div className="stat-card"><span className="stat-value">{workerJobs?.exports.length ?? 0}</span><span className="stat-label">Export jobs</span></div>
        <div className="stat-card"><span className="stat-value">{workerJobs?.imports.length ?? 0}</span><span className="stat-label">Import jobs</span></div>
        <div className="stat-card"><span className="stat-value">{workerJobs?.reports.length ?? 0}</span><span className="stat-label">Report jobs</span></div>
      </div>
      {workerJobs && Object.values(workerJobs.stuck_counts).some(count => count > 0) && (
        <p role="status">Some jobs are taking longer than expected. Check their status before starting another.</p>
      )}
      {reports.length === 0 ? <OrgEmptyState title="No reports yet" body="Queue an enterprise report to generate a downloadable file." /> : (
        <section className="rounded-xl border border-border bg-card p-5">
          <div className="divide-y divide-border">
            {reports.map((report) => (
              <div key={report.id} className="py-3 grid gap-2 md:grid-cols-[1fr_120px_120px_1fr_auto] md:items-center text-sm">
                <span>{report.report_type.replaceAll("_", " ")}</span>
                <span>{report.status}</span>
                <span>{report.progress_percentage}%</span>
                <span className="text-muted-foreground">{new Date(report.created_at).toLocaleString()}</span>
                <button disabled={!report.export?.file_url} onClick={() => download(report).catch(() => setError("This report is unavailable. Check your access or generate a new copy."))} className="btn-sm btn-secondary disabled:opacity-50">Download</button>
              </div>
            ))}
          </div>
        </section>
      )}
    </OrganizationShell>
  );
}
