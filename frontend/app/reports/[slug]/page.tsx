import { ReportView } from '@/components/reports/ReportView';

export default async function ReportSlugPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <ReportView slug={slug} />;
}
