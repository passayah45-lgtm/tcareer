"use client";

import { FormField } from "@/components/shared/FormField";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useMemo } from "react";
import { Navbar } from "@/components/layout/Navbar";
import { getOrganizations } from "@/lib/api/organizations.api";
import { useTenantWorkspace } from "@/lib/auth/tenant-workspace";

const SELECTED_ORG_KEY = "tcareer_enterprise_org_id";

const NAV_ITEMS = [
  { href: "/organization/dashboard", label: "Dashboard" },
  { href: "/organization/settings", label: "Settings" },
  { href: "/organization/roles", label: "Roles" },
  { href: "/organization/audit", label: "Audit" },
  { href: "/organization/reports", label: "Reports" },
  { href: "/organization/departments", label: "Departments" },
  { href: "/organization/teams", label: "Teams" },
  { href: "/organization/cohorts", label: "Cohorts" },
  { href: "/organization/import", label: "Import" },
  { href: "/organization/export", label: "Export" },
  { href: "/organization/branding", label: "Branding" },
  { href: "/organization/policies", label: "Policies" },
  { href: "/organization/analytics", label: "Analytics" },
];


export function useOrganizationContext() {
  return useTenantWorkspace("Organization", SELECTED_ORG_KEY, getOrganizations);
}

export function OrganizationShell({
  children,
  title,
  description,
}: {
  children: React.ReactNode;
  title: string;
  description?: string;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { visible, isAuthenticated, isLoading, allowed, organization, organizations, storageKey, error } = useOrganizationContext();
  const orgQuery = useMemo(() => (organization ? `?org=${organization.id}` : ""), [organization]);

  function switchOrganization(organizationId: string) {
    if (!organizations.some(item => item.id === organizationId)) return;
    window.localStorage.setItem(storageKey, organizationId);
    window.location.assign(`${pathname}?org=${encodeURIComponent(organizationId)}`);
  }

  if (isLoading) {
    return (
      <>
        <Navbar />
        <main className="max-w-7xl mx-auto px-4 py-8">
          <div className="space-y-4 animate-pulse">
            <div className="h-8 w-64 bg-muted rounded" />
            <div className="grid gap-4 md:grid-cols-4">
              {[...Array(4)].map((_, index) => <div key={index} className="h-28 bg-muted rounded-xl" />)}
            </div>
          </div>
        </main>
      </>
    );
  }

  if (!isAuthenticated) {
    return (
      <>
        <Navbar />
        <main className="max-w-3xl mx-auto px-4 py-16 text-center">
          <h1 className="text-2xl font-bold mb-2">Sign in required</h1>
          <p className="text-sm text-muted-foreground mb-6">Organization administration is available after sign in.</p>
          <button onClick={() => router.push("/login")} className="btn-base btn-primary">Sign in</button>
        </main>
      </>
    );
  }

  if (error) return <><Navbar/><main role="alert" className="p-8">{error}</main></>;

  if (!allowed) {
    return (
      <>
        <Navbar />
        <main className="max-w-3xl mx-auto px-4 py-16 text-center">
          <h1 className="text-2xl font-bold mb-2">Organization admin access required</h1>
          <p className="text-sm text-muted-foreground">Your account does not currently have organization administrator permissions.</p>
        </main>
      </>
    );
  }

  if (!organization) {
    return (
      <>
        <Navbar />
        <main className="max-w-3xl mx-auto px-4 py-16 text-center">
          <h1 className="text-2xl font-bold mb-2">No organization found</h1>
          <p className="text-sm text-muted-foreground">Create an organization or accept an admin invitation to use the enterprise console.</p>
        </main>
      </>
    );
  }

  return (
    <>
      <Navbar />
      <main className="max-w-7xl mx-auto px-4 py-8">
        <div className="flex flex-col gap-4 mb-6 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="text-xs text-muted-foreground mb-1">{organization.name}</p>
            <h1 className="text-2xl md:text-3xl font-bold tracking-tight">{title}</h1>
            {description && <p className="text-sm text-muted-foreground mt-1">{description}</p>}
            {error && <p className="text-xs text-destructive mt-2">{error}</p>}
          </div>
          {organizations.length > 1 && (
            <FormField label="Active organization" className="max-w-xs"><select value={organization.id} onChange={(event) => switchOrganization(event.target.value)} className="input max-w-xs">
              {organizations.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select></FormField>
          )}
        </div>

        <div className="flex gap-2 overflow-x-auto border-b border-border mb-6 pb-2">
          {NAV_ITEMS.filter(visible).map((item) => (
            <Link
              key={item.href}
              href={`${item.href}${orgQuery}`}
              className={`px-3 py-2 rounded-lg text-sm font-medium whitespace-nowrap transition-colors ${
                pathname === item.href ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground"
              }`}
            >
              {item.label}
            </Link>
          ))}
        </div>
        {children}
      </main>
    </>
  );
}

export function OrgEmptyState({ title, body }: { title: string; body: string }) {
  return (
    <div className="border border-border rounded-xl bg-card p-10 text-center">
      <p className="font-semibold mb-1">{title}</p>
      <p className="text-sm text-muted-foreground">{body}</p>
    </div>
  );
}
