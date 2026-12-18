import React from 'react';

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="erp-card flex flex-wrap items-center justify-between gap-3 px-6 py-5">
      <div>
        <h1 className="m-0 text-[26px] font-medium text-[#1E2939] leading-tight">
          {title}
        </h1>
        {subtitle ? (
          <p className="mt-1 mb-0 text-[13px] text-[#6A7282]">{subtitle}</p>
        ) : null}
      </div>
      {actions ? (
        <div className="flex flex-wrap items-center gap-2">{actions}</div>
      ) : null}
    </div>
  );
}
